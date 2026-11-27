"""TP 4 (défi) : appliquer le droit à l'effacement d'un client (RGPD, article 17) — complété.

Usage : python scripts/tp4_droit_effacement.py CLI00042

Choix faits (et justification) :
  1. silver/crm/clients : la fiche est SUPPRIMÉE.
  2. silver/commerce/ventes : les ventes sont DÉTACHÉES (id_client vidé), pas supprimées.
     Une vente est aussi une pièce comptable (obligation de conservation 10 ans, Code de commerce
     L123-22) : on garde le fait économique, on efface le lien avec la personne. Le CA est inchangé.
     Même traitement dans silver/analytique/ventes_pseudo et clients_pseudo, et en gold
     (id_client -> ANONYME, ligne retirée de dim_client).
  3. bronze : seule exception à la règle « on ne modifie jamais ». Chaque fichier CRM et caisse
     est réécrit sans la personne (CRM) ou avec id_client vidé (caisse). L'empreinte md5 change :
     c'est tracé dans le journal.
  4. Journal dans silver/_rgpd/ : on écrit QUI a été effacé sous forme de pseudonyme (HMAC),
     jamais l'identifiant en clair, sinon le journal lui-même contiendrait la donnée effacée.
Questions ouvertes (à traiter dans le plan de gouvernance) :
  - Delta Lake : les anciennes versions contiennent encore la personne -> VACUUM après la
    période de rétention (ex. 7 jours) ; le délai d'un mois du RGPD le permet.
  - Sauvegardes / snapshots / soft delete Azure : on ne les réécrit pas ; on documente leur durée
    de vie et on rejoue l'effacement si une sauvegarde est restaurée (liste des effacements).
"""
import hashlib
import hmac
import io
import os
import sys
from datetime import datetime, timezone

import pandas as pd

from lake import decrire, deposer, ecrire_json, ecrire_parquet, lire_octets, lire_parquet, lister

if len(sys.argv) != 2:
    raise SystemExit("Usage : python scripts/tp4_droit_effacement.py CLI00042")
ID = sys.argv[1]
SECRET = os.environ.get("PSEUDO_SECRET", "")
if len(SECRET) < 20:
    raise SystemExit("Définissez PSEUDO_SECRET dans .env (au moins 20 caractères).")
PSEUDO = hmac.new(SECRET.encode(), ID.encode(), hashlib.sha256).hexdigest()[:16]
print("Cible :", decrire())
journal = {"date_utc": datetime.now(timezone.utc).isoformat(), "client_pseudo": PSEUDO,
           "operations": []}


def tracer(zone, cle, action, lignes):
    journal["operations"].append({"zone": zone, "cle": cle, "action": action, "lignes": int(lignes)})
    print(f"  {zone}/{cle:<60} {action:<10} {lignes:>5} ligne(s)")


def essayer_lire(zone, cle):
    try:
        return lire_parquet(zone, cle)
    except Exception:
        return None


# ---- 1. silver : fiche client supprimée -----------------------------------------
cle = "crm/clients/clients.parquet"
clients = lire_parquet("silver", cle)
if ID not in set(clients["id_client"]):
    raise SystemExit(f"{ID} absent de silver/{cle} : rien à effacer (ou déjà effacé).")
masque = clients["id_client"] == ID
ecrire_parquet(clients[~masque], "silver", cle)
tracer("silver", cle, "supprimé", masque.sum())

# ---- 2. silver : ventes détachées --------------------------------------------------
cle = "commerce/ventes/ventes.parquet"
ventes = lire_parquet("silver", cle)
masque = ventes["id_client"] == ID
ventes.loc[masque, "id_client"] = None
if "avant_inscription" in ventes.columns:
    ventes.loc[masque, "avant_inscription"] = False
ecrire_parquet(ventes, "silver", cle)
tracer("silver", cle, "détaché", masque.sum())

for cle, col, action in [("analytique/clients_pseudo/clients_pseudo.parquet", "client_pseudo", "supprimé"),
                         ("analytique/ventes_pseudo/ventes_pseudo.parquet", "client_pseudo", "détaché")]:
    df = essayer_lire("silver", cle)
    if df is None:
        continue
    masque = df[col] == PSEUDO
    df = df[~masque] if action == "supprimé" else df.assign(**{col: df[col].where(~masque, None)})
    ecrire_parquet(df, "silver", cle)
    tracer("silver", cle, action, masque.sum())

# ---- gold : membre ANONYME dans le fait, ligne retirée de la dimension --------------
for cle, action in [("decisionnel/etoile/dim_client.parquet", "supprimé"),
                    ("decisionnel/etoile/fait_ventes.parquet", "détaché")]:
    df = essayer_lire("gold", cle)
    if df is None:
        continue
    masque = df["id_client"] == ID
    df = df[~masque] if action == "supprimé" else df.assign(id_client=df["id_client"].where(~masque, "ANONYME"))
    ecrire_parquet(df, "gold", cle)
    tracer("gold", cle, action, masque.sum())

# ---- 3. bronze : l'exception tracée ----------------------------------------------
for prefixe, action in [("crm/clients/", "supprimé"), ("caisse/ventes/", "détaché")]:
    for cle, _ in lister("bronze", prefixe):
        if not cle.endswith(".csv"):
            continue
        brut = lire_octets("bronze", cle)
        df = pd.read_csv(io.BytesIO(brut), dtype=str, keep_default_na=False)
        masque = df["id_client"] == ID
        if not masque.any():
            continue
        df = df[~masque] if action == "supprimé" else df.assign(id_client=df["id_client"].where(~masque, ""))
        nouveau = df.to_csv(index=False).encode("utf-8")
        deposer("bronze", cle, nouveau, {"effacement_rgpd": journal["date_utc"][:19]})
        tracer("bronze", cle, action, masque.sum())
        journal["operations"][-1].update(md5_avant=hashlib.md5(brut).hexdigest(),
                                         md5_apres=hashlib.md5(nouveau).hexdigest())

# ---- 4. journal ------------------------------------------------------------------
horo = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
journal["a_faire"] = ["VACUUM des tables Delta après la rétention",
                      "rejouer l'effacement en cas de restauration d'une sauvegarde"]
ecrire_json(journal, "silver", f"_rgpd/effacement_{horo}_{PSEUDO}.json")
print(f"Journal : silver/_rgpd/effacement_{horo}_{PSEUDO}.json")
