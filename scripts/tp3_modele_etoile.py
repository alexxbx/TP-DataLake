"""TP 3 : construire le modèle en étoile en zone gold (complété).

Avant de coder : dessinez le modèle sur papier et écrivez le GRAIN de la table de faits.

Contrat (le chargement de l'entrepôt et le TP 4 en dépendent) : 5 fichiers dans
gold/decisionnel/etoile/
  dim_date.parquet     clé cle_date (entier AAAAMMJJ) + date, annee, trimestre, mois,
                       nom_mois (AAAA-MM), semaine_iso, annee_iso, jour_semaine, est_weekend
  dim_magasin.parquet  clé id_magasin + nom, ville, region, surface_m2, canal
  dim_produit.parquet  clé id_produit + nom, categorie, prix_catalogue
  dim_client.parquet   clé id_client + ville, tranche_age, consentement_marketing
  fait_ventes.parquet  id_vente, cle_date, id_magasin, id_produit, id_client,
                       quantite, montant, est_retour
"""
import pandas as pd

from lake import decrire, ecrire_parquet, lire_parquet

print("Cible :", decrire())
ventes = lire_parquet("silver", "commerce/ventes/ventes.parquet")
produits = lire_parquet("silver", "referentiel/produits/produits.parquet")
magasins = lire_parquet("silver", "referentiel/magasins/magasins.parquet")
clients = lire_parquet("silver", "crm/clients/clients.parquet")

# ---- dim_date : une ligne par jour (fourni) ----------------------------------------
jours = pd.date_range(pd.to_datetime(ventes["date_vente"]).min().normalize(),
                      pd.to_datetime(ventes["date_vente"]).max().normalize())
iso = jours.isocalendar()
dim_date = pd.DataFrame({
    "cle_date": jours.strftime("%Y%m%d").astype(int), "date": jours.date, "annee": jours.year,
    "trimestre": jours.quarter, "mois": jours.month, "nom_mois": jours.strftime("%Y-%m"),
    "semaine_iso": iso["week"].values, "annee_iso": iso["year"].values,
    "jour_semaine": jours.dayofweek + 1, "est_weekend": jours.dayofweek >= 5,
})

# GRAIN de fait_ventes : UNE LIGNE = UNE LIGNE DE TICKET (un id_vente = un produit vendu
# ou retourné, dans un magasin ou sur le web, à un instant donné). Les retours sont des lignes
# à quantité et montant négatifs : SUM(montant) donne directement le CA net de la compta.

# ---- dim_magasin -------------------------------------------------------------
# Le site web devient un « magasin » à part entière (membre WEB, canal WEB) : sans lui,
# les ventes web disparaîtraient de toute jointure ventes-magasins (~20 % du CA).
dim_magasin = magasins[["id_magasin", "nom", "ville", "region", "surface_m2"]].copy()
dim_magasin["canal"] = "MAGASIN"
web = pd.DataFrame([{"id_magasin": "WEB", "nom": "UrbanMarket Web", "ville": "Internet",
                     "region": "Web", "surface_m2": None, "canal": "WEB"}])
dim_magasin = pd.concat([dim_magasin, web], ignore_index=True)
dim_magasin["surface_m2"] = dim_magasin["surface_m2"].astype("Int64")

# ---- dim_produit -------------------------------------------------------------
# prix_catalogue = prix actuel de la fiche produit ; le prix payé reste dans le fait (montant)
dim_produit = (produits[["id_produit", "nom", "categorie", "prix_unitaire"]]
               .rename(columns={"prix_unitaire": "prix_catalogue"}))

# ---- dim_client --------------------------------------------------------------
# Minimisation RGPD : ni nom, ni prénom, ni email, ni date de naissance exacte en gold.
# On ne garde que ce qui sert l'analyse : ville, tranche d'âge, consentement.
naissance = pd.to_datetime(clients["date_naissance"])
age = ((pd.Timestamp.now() - naissance).dt.days // 365.25).astype(int)
tranches = pd.cut(age, bins=[0, 24, 34, 44, 54, 64, 200],
                  labels=["18-24", "25-34", "35-44", "45-54", "55-64", "65+"])
dim_client = pd.DataFrame({
    "id_client": clients["id_client"],
    "ville": clients["ville"],
    "tranche_age": tranches.astype(str),
    "consentement_marketing": clients["consentement_marketing"].astype(bool),
})
# Ventes sans client (magasin, client sans carte) : membre « ANONYME » plutôt qu'une clé vide,
# pour que la clé étrangère soit toujours renseignée et que ces ventes restent dans le CA.
anonyme = pd.DataFrame([{"id_client": "ANONYME", "ville": "Inconnue",
                         "tranche_age": "Inconnue", "consentement_marketing": False}])
dim_client = pd.concat([dim_client, anonyme], ignore_index=True)

# ---- fait_ventes -------------------------------------------------------------
dates_vente = pd.to_datetime(ventes["date_vente"])
fait_ventes = pd.DataFrame({
    "id_vente": ventes["id_vente"],
    "cle_date": dates_vente.dt.strftime("%Y%m%d").astype(int),
    "id_magasin": ventes["id_magasin"],
    "id_produit": ventes["id_produit"],
    "id_client": ventes["id_client"].fillna("ANONYME"),
    "quantite": ventes["quantite"].astype(int),
    "montant": ventes["montant"].astype(float),
    "est_retour": ventes["est_retour"].astype(bool),
})

# Contrôles avant publication : aucune clé orpheline, CA identique à silver
for col, dim in [("cle_date", dim_date), ("id_magasin", dim_magasin),
                 ("id_produit", dim_produit), ("id_client", dim_client)]:
    orphelins = (~fait_ventes[col].isin(dim[col])).sum()
    if orphelins:
        raise SystemExit(f"{orphelins} faits sans correspondance dans la dimension pour {col}")
assert abs(fait_ventes["montant"].sum() - ventes["montant"].sum()) < 0.01, "CA gold != CA silver"
print(f"Contrôles OK · CA net gold : {fait_ventes['montant'].sum():,.2f} €")

for nom, df in {"dim_date": dim_date, "dim_magasin": dim_magasin, "dim_produit": dim_produit,
                "dim_client": dim_client, "fait_ventes": fait_ventes}.items():
    if df is None:
        print(f"  {nom} : à compléter")
        continue
    taille = ecrire_parquet(df, "gold", f"decisionnel/etoile/{nom}.parquet")
    print(f"  gold/decisionnel/etoile/{nom}.parquet : {len(df):>7} lignes, {taille/1024:,.0f} Ko")
