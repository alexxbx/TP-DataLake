"""TP 1 : passage bronze -> silver avec nos règles de qualité (complété).

Les règles appliquées ici sont décrites et justifiées dans docs/TP1_regles_de_passage.md
(une règle = une anomalie trouvée au profilage, cf. notebook de profilage).

Trois décisions possibles pour chaque anomalie :
  CORRIGER            -> la ligne est réparée de façon sûre (ex. doublon technique)
  QUARANTAINE         -> la ligne est écartée dans silver/_quarantaine/ avec son motif
  GARDER ET SIGNALER  -> la ligne est conservée et une colonne booléenne la marque

Contrat à respecter (les TP suivants en dépendent) :
  silver/commerce/ventes/ventes.parquet doit contenir au minimum les colonnes
  id_vente, date_vente, canal, id_magasin, id_client, id_produit, quantite,
  prix_unitaire, montant, est_retour (booléen), annee_mois (texte AAAA-MM).
"""
from datetime import datetime, timezone

import pandas as pd

from lake import decrire, dernier, ecrire_json, ecrire_parquet, lire_csv, lire_json_lignes

print("Cible :", decrire())
rapport = {"execution_utc": datetime.now(timezone.utc).isoformat(), "entites": {}}
CODE_WEB = "WEB"          # code magasin du site internet : valide, même s'il n'est pas dans magasins
TOLERANCE_MONTANT = 0.01  # écart d'arrondi toléré entre montant et quantite x prix_unitaire


def charger(prefixe, ext=".csv"):
    """Lit le fichier le plus récent d'une entité en bronze. (fourni)"""
    cle = dernier("bronze", prefixe, ext)
    df = lire_csv("bronze", cle) if ext == ".csv" else lire_json_lignes("bronze", cle)
    return df, cle


def publier(df, cle_silver, entite, source, lus, rejets=None, notes=None):
    """Écrit en silver, met les rejets en quarantaine et remplit le rapport. (fourni)"""
    taille = ecrire_parquet(df, "silver", cle_silver)
    if rejets is not None and len(rejets):
        ecrire_parquet(rejets, "silver", f"_quarantaine/{entite}/{entite}_rejets.parquet")
    rapport["entites"][entite] = {
        "source_bronze": source, "cible_silver": cle_silver, "lignes_lues": lus,
        "lignes_ecrites": len(df), "lignes_rejetees": 0 if rejets is None else len(rejets),
        "octets": taille, "notes": notes or [],
    }
    print(f"  {entite:<9} {lus:>7} lues -> {len(df):>7} écrites"
          + (f", {len(rejets)} en quarantaine" if rejets is not None and len(rejets) else ""))


def isoler(df, masque, motif, rejets):
    """Retire de df les lignes du masque et les ajoute aux rejets avec leur motif."""
    if masque.any():
        rejets.append(df[masque].assign(motif_rejet=motif))
    return df[~masque]


# ---- Référentiels (fourni) -------------------------------------------------
magasins, src = charger("referentiel/magasins/")
publier(magasins, "referentiel/magasins/magasins.parquet", "magasins", src, len(magasins))
produits, src = charger("erp/produits/")
publier(produits, "referentiel/produits/produits.parquet", "produits", src, len(produits))

# ---- Clients -----------------------------------------------------------------
clients, src = charger("crm/clients/")
lus = len(clients)
notes_clients = []

# C1 - typage des dates (sans cela, ni âge ni comparaison avec date_vente)
clients["date_naissance"] = pd.to_datetime(clients["date_naissance"], errors="coerce")
clients["date_inscription"] = pd.to_datetime(clients["date_inscription"], errors="coerce")

# C2 - unicité de id_client : un doublon exact est supprimé, un conflit (même id,
#      contenus différents) part en quarantaine car on ne sait pas quelle fiche est la bonne
rejets_c = []
avant = len(clients)
clients = clients.drop_duplicates()
if avant - len(clients):
    notes_clients.append(f"C2 : {avant - len(clients)} doublons exacts supprimés")
clients = isoler(clients, clients["id_client"].duplicated(keep=False),
                 "C2 id_client en conflit", rejets_c)

# C3 - dates impossibles (illisible, âge < 18 ou > 110 ans, inscription dans le futur) -> quarantaine
aujourd_hui = pd.Timestamp.now().normalize()
age = (aujourd_hui - clients["date_naissance"]).dt.days / 365.25
clients = isoler(clients, clients["date_naissance"].isna() | (age < 18) | (age > 110),
                 "C3 date de naissance invalide", rejets_c)
clients = isoler(clients, clients["date_inscription"].isna()
                 | (clients["date_inscription"] > aujourd_hui),
                 "C3 date d'inscription invalide", rejets_c)

# C4 - email manquant : réalité métier (non obligatoire) -> on garde, on n'invente rien
notes_clients.append(f"C4 : {int(clients['email'].isna().sum())} clients sans email, conservés")

# C5 - email partagé par plusieurs clients : garder et signaler, jamais fusionner
clients["email_partage"] = clients["email"].notna() & clients["email"].duplicated(keep=False)
notes_clients.append(f"C5 : {int(clients['email_partage'].sum())} clients avec un email partagé, "
                     "signalés (colonne email_partage), non fusionnés")

rejets_clients = pd.concat(rejets_c) if rejets_c else None
publier(clients, "crm/clients/clients.parquet", "clients", src, lus, rejets_clients, notes_clients)

# ---- Ventes ------------------------------------------------------------------
ventes, src = charger("caisse/ventes/")
lus = len(ventes)
notes_ventes = []
rejets_v = []

# V1 - typage de date_vente ; une date illisible part en quarantaine
ventes["date_vente"] = pd.to_datetime(ventes["date_vente"], errors="coerce")
ventes = isoler(ventes, ventes["date_vente"].isna(), "V1 date_vente illisible", rejets_v)

# V2 - doublons : lignes 100 % identiques = export envoyé deux fois -> CORRIGER (une seule ligne)
#      même id_vente mais contenu différent -> QUARANTAINE (on ne sait pas laquelle est juste)
exacts = ventes.duplicated()
notes_ventes.append(f"V2 : {int(exacts.sum())} doublons exacts supprimés "
                    f"(CA compté en trop évité : {ventes.loc[exacts, 'montant'].sum():,.2f} €)")
ventes = ventes[~exacts]
ventes = isoler(ventes, ventes["id_vente"].duplicated(keep=False),
                "V2 id_vente en conflit", rejets_v)

# V3 - quantité négative = retour produit : réalité métier -> garder et signaler
#      (le CA net doit être le même que celui de la comptabilité)
ventes["est_retour"] = ventes["quantite"] < 0
notes_ventes.append(f"V3 : {int(ventes['est_retour'].sum())} retours conservés (est_retour)")
ventes = isoler(ventes, ventes["quantite"] == 0, "V3 quantité nulle", rejets_v)

# V4 - montant = quantite x prix_unitaire, sinon quarantaine (on ne sait pas quel champ est faux)
ecart = (ventes["montant"] - ventes["quantite"] * ventes["prix_unitaire"]).abs()
ventes = isoler(ventes, ecart > TOLERANCE_MONTANT, "V4 montant incohérent", rejets_v)
ventes = isoler(ventes, ventes["prix_unitaire"] <= 0, "V4 prix unitaire <= 0", rejets_v)

# V5 - intégrité référentielle : produit, magasin (WEB valide) et client connus
mag_ok = ventes["id_magasin"].isin(magasins["id_magasin"]) | (ventes["id_magasin"] == CODE_WEB)
ventes = isoler(ventes, ~ventes["id_produit"].isin(produits["id_produit"]),
                "V5 produit inconnu", rejets_v)
ventes = isoler(ventes, ~mag_ok, "V5 magasin inconnu", rejets_v)
ventes = isoler(ventes, ventes["id_client"].notna() & ~ventes["id_client"].isin(clients["id_client"]),
                "V5 client inconnu", rejets_v)

# V6 - cohérence canal / magasin : canal WEB <=> id_magasin WEB
incoherent = (ventes["canal"] == "WEB") != (ventes["id_magasin"] == CODE_WEB)
ventes = isoler(ventes, incoherent, "V6 canal et magasin incohérents", rejets_v)

# V7 - vente sans client : normal en magasin (client anonyme), anormal sur le web (compte obligatoire)
ventes = isoler(ventes, (ventes["canal"] == "WEB") & ventes["id_client"].isna(),
                "V7 vente web sans client", rejets_v)
notes_ventes.append(f"V7 : {int(ventes['id_client'].isna().sum())} ventes magasin anonymes "
                    "conservées (id_client vide)")

# V8 - date dans le futur -> quarantaine ; vente antérieure à l'inscription -> garder et signaler
ventes = isoler(ventes, ventes["date_vente"] > pd.Timestamp.now(), "V8 vente dans le futur", rejets_v)
inscription = ventes["id_client"].map(clients.set_index("id_client")["date_inscription"])
ventes["avant_inscription"] = (ventes["date_vente"] < inscription).fillna(False).astype(bool)
notes_ventes.append(f"V8 : {int(ventes['avant_inscription'].sum())} ventes antérieures à "
                    "l'inscription du client, signalées (question posée au métier)")

# Colonne de partitionnement attendue par le contrat
ventes["annee_mois"] = ventes["date_vente"].dt.strftime("%Y-%m")
ventes = ventes.sort_values("date_vente").reset_index(drop=True)

rejets = pd.concat(rejets_v) if rejets_v else None
if rejets is not None:
    for motif, n in rejets["motif_rejet"].value_counts().items():
        notes_ventes.append(f"quarantaine : {n} x {motif}")
publier(ventes, "commerce/ventes/ventes.parquet", "ventes", src, lus, rejets, notes_ventes)

# ---- Stocks ------------------------------------------------------------------
stocks, src = charger("erp/stocks/")
lus = len(stocks)
rejets_s = []
# S1 - typage de la date d'inventaire
stocks["date_stock"] = pd.to_datetime(stocks["date_stock"], errors="coerce")
stocks = isoler(stocks, stocks["date_stock"].isna(), "S1 date_stock illisible", rejets_s)
# S2 - un stock physique ne peut pas être négatif -> quarantaine ; stock à 0 = rupture -> signaler
stocks = isoler(stocks, stocks["quantite_stock"] < 0, "S2 stock négatif", rejets_s)
stocks["est_rupture"] = stocks["quantite_stock"] == 0
# S3 - unicité de (date, magasin, produit) et références connues
stocks = stocks.drop_duplicates()
stocks = isoler(stocks, stocks.duplicated(["date_stock", "id_magasin", "id_produit"], keep=False),
                "S3 inventaire en double", rejets_s)
stocks = isoler(stocks, ~stocks["id_magasin"].isin(magasins["id_magasin"])
                | ~stocks["id_produit"].isin(produits["id_produit"]),
                "S3 magasin ou produit inconnu", rejets_s)
notes_stocks = [f"S2 : {int(stocks['est_rupture'].sum())} lignes en rupture (stock = 0), signalées"]
publier(stocks, "supply/stocks/stocks.parquet", "stocks", src, lus,
        pd.concat(rejets_s) if rejets_s else None, notes_stocks)

# ---- Logs web (fourni, complété) ----------------------------------------------
logs, src = charger("web/logs/", ".json")
logs["event_time"] = pd.to_datetime(logs["event_time"])
# L1 - visiteur non connecté = id_client vide : réalité métier, conservé
notes_logs = [f"L1 : {int(logs['id_client'].isna().sum())} événements de visiteurs non connectés"]
# L2 - doublons exacts d'événements supprimés
avant = len(logs)
logs = logs.drop_duplicates()
notes_logs.append(f"L2 : {avant - len(logs)} événements en double supprimés")
publier(logs, "web/evenements/evenements.parquet", "logs", src, len(logs) + (avant - len(logs)),
        notes=notes_logs)

# ---- Vérification du contrat -------------------------------------------------
attendues = {"id_vente", "date_vente", "canal", "id_magasin", "id_client", "id_produit", "quantite",
             "prix_unitaire", "montant", "est_retour", "annee_mois"}
manquantes = attendues - set(ventes.columns)
if manquantes:
    print(f"\nATTENTION : il manque {manquantes} dans les ventes silver. Le TP 3 en aura besoin.")
else:
    print(f"\nContrat respecté. CA net silver : {ventes['montant'].sum():,.2f} €")

ecrire_json(rapport, "silver", "_rapports/bronze_vers_silver_dernier.json")
print("Rapport : silver/_rapports/bronze_vers_silver_dernier.json")
