"""Accès au Data Lake UrbanMarket.

Deux modes, choisis dans le fichier .env :
  LAKE_MODE=azure  -> ADLS Gen2 sur Azure (mode principal)
  LAKE_MODE=local  -> RustFS sur votre PC (solution de secours, avec Docker)
  LAKE_MODE=dossier -> un simple dossier du disque (Google Colab, PC sans Docker)
Et pour Azure, deux façons de s'authentifier :
  LAKE_AUTH=key    -> clé du compte de stockage (TP 1 à 3)
  LAKE_AUTH=entra  -> votre identité Microsoft Entra (TP 4 et suivants)

Version 100 % locale (mode dossier) : contrôle d'accès simulé, sur le modèle d'ADLS Gen2
  LAKE_IDENTITE=karim  -> on agit sous cette identité ; ses droits sont lus dans
                          securite/acces.yaml (RBAC par zone, puis ACL par répertoire).
  LAKE_IDENTITE vide   -> accès par « clé du compte » : tous les droits, sauf si la clé
                          est désactivée dans securite/acces.yaml (cle_compte_active: false).
  Chaque accès contrôlé est écrit dans <LAKE_DIR>/_journal_acces.csv (qui a fait quoi, où).
"""
import io
import json
import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

load_dotenv()
MODE = os.getenv("LAKE_MODE", "azure").lower()
AUTH = os.getenv("LAKE_AUTH", "key").lower()
ZONES = ("bronze", "silver", "gold")
_client = None
IDENTITE = os.getenv("LAKE_IDENTITE", "").strip()
POLITIQUE = Path(os.getenv("LAKE_POLITIQUE", "securite/acces.yaml"))


# ------------------------------------------------- contrôle d'accès (mode dossier)
class AccesRefuse(PermissionError):
    """Refus d'accès, avec un code d'erreur au format Azure pour les scripts de test."""
    def __init__(self, code, message):
        super().__init__(f"{code} : {message}")
        self.error_code = code


ROLES = {   # rôles RBAC simulés (noms des rôles Azure entre parenthèses)
    "lecteur": {"lister", "lire"},                                   # Lecteur des données Blob
    "contributeur": {"lister", "lire", "ecrire"},                    # Contributeur aux données Blob
    "proprietaire": {"lister", "lire", "ecrire", "gerer_acl"},       # Propriétaire des données Blob
}
BESOIN_ACL = {"lister": "r", "lire": "r", "ecrire": "w"}


def _politique():
    if not POLITIQUE.exists():
        return None
    import yaml
    return yaml.safe_load(POLITIQUE.read_text(encoding="utf-8")) or {}


def _journaliser(operation, zone, cle, resultat):
    journal = Path(os.getenv("LAKE_DIR", "lake")) / "_journal_acces.csv"
    journal.parent.mkdir(parents=True, exist_ok=True)
    nouveau = not journal.exists()
    from datetime import datetime, timezone
    with journal.open("a", encoding="utf-8") as f:
        if nouveau:
            f.write("horodatage_utc,identite,operation,zone,cle,resultat\n")
        f.write(f"{datetime.now(timezone.utc).isoformat(timespec='seconds')},"
                f"{IDENTITE or 'cle_compte'},{operation},{zone},{cle},{resultat}\n")


def _droits_acl(acl, chemin):
    """Droits rwx du répertoire ou fichier : entrée ACL du plus long préfixe (héritage)."""
    meilleur, droits = -1, "---"
    for prefixe, d in (acl or {}).items():
        p = prefixe.strip("/")
        if (p == "" or chemin == p or chemin.startswith(p + "/")) and len(p) > meilleur:
            meilleur, droits = len(p), d
    return droits


def _controler(operation, zone, cle):
    """Évalue l'accès comme ADLS Gen2 : 1) clé du compte, 2) RBAC sur la zone, 3) ACL."""
    if MODE != "dossier":
        return
    pol = _politique()
    if pol is None:
        return
    if not IDENTITE:                                  # accès par clé du compte
        if pol.get("cle_compte_active", True):
            return
        _journaliser(operation, zone, cle, "REFUSE_cle")
        raise AccesRefuse("KeyBasedAuthenticationNotPermitted",
                          "l'accès par clé du compte est désactivé")
    ident = (pol.get("identites") or {}).get(IDENTITE) or {}
    role = (ident.get("rbac") or {}).get(zone)
    if role and operation in ROLES.get(role, set()):
        _journaliser(operation, zone, cle, "OK_rbac")
        return
    acl = (ident.get("acl") or {}).get(zone)
    chemin = cle.strip("/")
    cible = chemin if operation != "ecrire" else chemin.rsplit("/", 1)[0] if "/" in chemin else ""
    parties = cible.split("/") if cible else []
    ancetres = [""] + ["/".join(parties[:i]) for i in range(1, len(parties))]
    if operation == "ecrire":
        ancetres.append(cible) if cible else None
    traverse = all("x" in _droits_acl(acl, a) for a in ancetres) if acl else False
    droit = BESOIN_ACL.get(operation)
    if acl and traverse and droit and droit in _droits_acl(acl, cible):
        _journaliser(operation, zone, cle, "OK_acl")
        return
    _journaliser(operation, zone, cle, "REFUSE")
    raise AccesRefuse("AuthorizationPermissionMismatch",
                      f"{IDENTITE} n'a pas le droit « {operation} » sur {zone}/{cle}")


# ---------------------------------------------------------------- connexion
def _connexion():
    global _client
    if _client is not None:
        return _client
    if MODE == "azure":
        from azure.storage.blob import BlobServiceClient
        if os.getenv("AZURE_STORAGE_CONNECTION_STRING"):
            _client = BlobServiceClient.from_connection_string(
                os.environ["AZURE_STORAGE_CONNECTION_STRING"])
        else:
            compte = os.environ["AZURE_STORAGE_ACCOUNT"]
            url = f"https://{compte}.blob.core.windows.net"
            if AUTH == "entra":
                from azure.identity import InteractiveBrowserCredential
                cred = InteractiveBrowserCredential(tenant_id=os.environ["AZURE_TENANT_ID"])
            else:
                cred = os.environ["AZURE_STORAGE_KEY"]
            _client = BlobServiceClient(account_url=url, credential=cred)
    elif MODE == "dossier":
        _client = Path(os.getenv("LAKE_DIR", "lake"))
    elif MODE == "local":
        import boto3
        _client = boto3.client(
            "s3",
            endpoint_url=os.getenv("S3_ENDPOINT", "http://localhost:9000"),
            aws_access_key_id=os.getenv("S3_ACCESS_KEY", "urbanadmin"),
            aws_secret_access_key=os.getenv("S3_SECRET_KEY", "urbanadmin2026"),
            region_name="us-east-1",
        )
    else:
        raise ValueError("LAKE_MODE doit valoir azure, local ou dossier")
    return _client


def decrire():
    if MODE == "azure":
        cible = os.getenv("AZURE_STORAGE_ACCOUNT", "émulateur")
        return f"Azure ADLS Gen2 · compte {cible} · authentification {AUTH}"
    if MODE == "dossier":
        qui = f"identité {IDENTITE}" if IDENTITE else "clé du compte"
        return f"Dossier local · {Path(os.getenv('LAKE_DIR', 'lake')).resolve()} · {qui}"
    return f"RustFS local · {os.getenv('S3_ENDPOINT', 'http://localhost:9000')}"


# ------------------------------------------------------------ opérations
def creer_zone(zone):
    """Crée le conteneur (Azure) ou le bucket (local). Renvoie False s'il existait."""
    c = _connexion()
    if MODE == "dossier":
        _controler("ecrire", zone, "_zone")
        existe = (c / zone).exists()
        (c / zone).mkdir(parents=True, exist_ok=True)
        return not existe
    if MODE == "azure":
        from azure.core.exceptions import ResourceExistsError
        try:
            c.create_container(zone)
            return True
        except ResourceExistsError:
            return False
    existants = {b["Name"] for b in c.list_buckets()["Buckets"]}
    if zone in existants:
        return False
    c.create_bucket(Bucket=zone)
    return True


def deposer(zone, cle, contenu, metadonnees=None):
    """Écrit des octets à l'emplacement zone/cle."""
    c = _connexion()
    _controler("ecrire", zone, cle)
    if MODE == "dossier":
        (c / zone / cle).parent.mkdir(parents=True, exist_ok=True)
        (c / zone / cle).write_bytes(contenu)
    elif MODE == "azure":
        c.get_blob_client(zone, cle).upload_blob(contenu, overwrite=True, metadata=metadonnees)
    else:
        c.put_object(Bucket=zone, Key=cle, Body=contenu, Metadata=metadonnees or {})


def lister(zone, prefixe=""):
    """Liste (cle, taille) sous un préfixe, triés par clé."""
    c = _connexion()
    _controler("lister", zone, prefixe)
    if MODE == "dossier":
        racine = c / zone
        objets = [(f.relative_to(racine).as_posix(), f.stat().st_size)
                  for f in racine.rglob("*") if f.is_file()]
        objets = [(k, t) for k, t in objets if k.startswith(prefixe)]
    elif MODE == "azure":
        objets = [(b.name, b.size) for b in
                  c.get_container_client(zone).list_blobs(name_starts_with=prefixe or None)
                  if b.size]          # ignore les répertoires vides d'ADLS Gen2
    else:
        pages = c.get_paginator("list_objects_v2").paginate(Bucket=zone, Prefix=prefixe)
        objets = [(o["Key"], o["Size"]) for p in pages for o in p.get("Contents", [])]
    return sorted(objets)


def lire_octets(zone, cle):
    c = _connexion()
    _controler("lire", zone, cle)
    if MODE == "dossier":
        return (c / zone / cle).read_bytes()
    if MODE == "azure":
        return c.get_blob_client(zone, cle).download_blob().readall()
    return c.get_object(Bucket=zone, Key=cle)["Body"].read()


def dernier(zone, prefixe, extension):
    """Clé du fichier le plus récent sous un préfixe (les noms contiennent la date)."""
    cles = [k for k, _ in lister(zone, prefixe) if k.endswith(extension)]
    if not cles:
        raise FileNotFoundError(f"Aucun fichier {extension} dans {zone}/{prefixe}")
    return cles[-1]


def lire_csv(zone, cle, **options):
    return pd.read_csv(io.BytesIO(lire_octets(zone, cle)), **options)


def lire_json_lignes(zone, cle):
    return pd.read_json(io.BytesIO(lire_octets(zone, cle)), lines=True)


def lire_parquet(zone, cle):
    return pd.read_parquet(io.BytesIO(lire_octets(zone, cle)))


def ecrire_parquet(df, zone, cle):
    tampon = io.BytesIO()
    df.to_parquet(tampon, index=False, compression="snappy")
    deposer(zone, cle, tampon.getvalue())
    return len(tampon.getvalue())


def ecrire_json(objet, zone, cle):
    deposer(zone, cle, json.dumps(objet, indent=2, ensure_ascii=False, default=str).encode("utf-8"))


def supprimer(zone, cle):
    c = _connexion()
    _controler("ecrire", zone, cle)
    if MODE == "dossier":
        (c / zone / cle).unlink()
    elif MODE == "azure":
        c.get_blob_client(zone, cle).delete_blob()
    else:
        c.delete_object(Bucket=zone, Key=cle)
