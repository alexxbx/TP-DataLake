"""TP 4 : pseudonymiser les données clients pour les analystes (RGPD) — complété.

Produit
  silver/analytique/clients_pseudo/clients_pseudo.parquet  (aucune donnée directement identifiante)
  silver/analytique/ventes_pseudo/ventes_pseudo.parquet    (id_client remplacé par un pseudonyme)

Pourquoi un HMAC avec secret, et pas un simple SHA-256 ?
  Les identifiants clients sont prévisibles (CLI00001 à CLI05000). Sans secret, n'importe qui
  peut hacher les 5 000 valeurs possibles et retrouver chaque client en quelques millisecondes
  (attaque par dictionnaire). Avec HMAC-SHA256 + PSEUDO_SECRET, il faut connaître le secret
  pour refaire le calcul : le secret reste chez le DPO / dans un coffre (Azure Key Vault).
Attention : c'est une PSEUDONYMISATION, pas une anonymisation. Les données restent personnelles
au sens du RGPD (on peut ré-identifier avec le secret) : elles restent sous contrôle d'accès.
"""
import hashlib
import hmac
import os

import pandas as pd

from lake import decrire, ecrire_parquet, lire_parquet

SECRET = os.environ.get("PSEUDO_SECRET", "")
if len(SECRET) < 20:
    raise SystemExit("Définissez PSEUDO_SECRET dans .env (au moins 20 caractères).")


def pseudo(valeur):
    """Pseudonyme stable de 16 caractères hexadécimaux (None si la valeur est vide)."""
    if valeur is None or pd.isna(valeur):
        return None
    signature = hmac.new(SECRET.encode("utf-8"), str(valeur).encode("utf-8"), hashlib.sha256)
    return signature.hexdigest()[:16]


print("Cible :", decrire())
clients = lire_parquet("silver", "crm/clients/clients.parquet")
ventes = lire_parquet("silver", "commerce/ventes/ventes.parquet")

# ---- clients_pseudo ----------------------------------------------------------
# Supprimées : prenom, nom, email (directement identifiantes).
# Généralisées : date_naissance -> tranche d'âge ; date_inscription -> mois d'inscription.
# Conservées : ville (10 valeurs, peu discriminante), consentement_marketing.
naissance = pd.to_datetime(clients["date_naissance"])
age = ((pd.Timestamp.now() - naissance).dt.days // 365.25).astype(int)
clients_pseudo = pd.DataFrame({
    "client_pseudo": clients["id_client"].map(pseudo),
    "ville": clients["ville"],
    "tranche_age": pd.cut(age, bins=[0, 24, 34, 44, 54, 64, 200],
                          labels=["18-24", "25-34", "35-44", "45-54", "55-64", "65+"]).astype(str),
    "mois_inscription": pd.to_datetime(clients["date_inscription"]).dt.strftime("%Y-%m"),
    "consentement_marketing": clients["consentement_marketing"].astype(bool),
})

# ---- ventes_pseudo -----------------------------------------------------------
ventes_pseudo = ventes.copy()
ventes_pseudo.insert(ventes_pseudo.columns.get_loc("id_client"), "client_pseudo",
                     ventes_pseudo["id_client"].map(pseudo))
ventes_pseudo = ventes_pseudo.drop(columns=["id_client"])

# ---- Vérifications -------------------------------------------------------------
assert clients_pseudo["client_pseudo"].is_unique, "collision de pseudonymes"
interdites = {"prenom", "nom", "email", "date_naissance", "id_client"}
assert not interdites & set(clients_pseudo.columns), "donnée identifiante restante"
assert "id_client" not in ventes_pseudo.columns
connus = set(clients_pseudo["client_pseudo"])
orphelins = ventes_pseudo["client_pseudo"].notna() & ~ventes_pseudo["client_pseudo"].isin(connus)
assert not orphelins.any(), "pseudonyme de vente sans client correspondant"

t1 = ecrire_parquet(clients_pseudo, "silver", "analytique/clients_pseudo/clients_pseudo.parquet")
t2 = ecrire_parquet(ventes_pseudo, "silver", "analytique/ventes_pseudo/ventes_pseudo.parquet")
print(f"  silver/analytique/clients_pseudo : {len(clients_pseudo):>7} lignes, {t1/1024:,.0f} Ko")
print(f"  silver/analytique/ventes_pseudo  : {len(ventes_pseudo):>7} lignes, {t2/1024:,.0f} Ko")
print("Exemple :", clients["id_client"].iloc[0], "->", clients_pseudo["client_pseudo"].iloc[0])
