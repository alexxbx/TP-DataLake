"""TP 2 : ce que Delta Lake apporte à un Data Lake (transactions, historique, MERGE, schéma)."""
import shutil
from pathlib import Path

import pandas as pd
from deltalake import DeltaTable, write_deltalake

CHEMIN = "data/delta/ventes"
shutil.rmtree(CHEMIN, ignore_errors=True)

ventes = pd.read_csv("data/source/ventes.csv", parse_dates=["date_vente"]).drop_duplicates("id_vente")
ventes["date_vente"] = ventes["date_vente"].astype("datetime64[us]")
write_deltalake(CHEMIN, ventes)
print("Version 0 : table créée,", len(ventes), "lignes")

# 1. UPDATE : le prix du produit PRD0001 était faux, on le corrige
dt = DeltaTable(CHEMIN)
dt.update(predicate="id_produit = 'PRD0001'",
          updates={"prix_unitaire": "prix_unitaire * 1.10",
                   "montant": "round(quantite * prix_unitaire * 1.10, 2)"})
print("Version 1 : prix de PRD0001 corrigé (+10 %)")

# 2. MERGE : un nouveau fichier arrive, avec des ventes nouvelles ET une correction
nouvelles = ventes.sample(3, random_state=1).copy()
nouvelles["id_vente"] = ["V9000001", "V9000002", "V9000003"]
nouvelles["date_vente"] = pd.Timestamp("2026-10-01 10:00").as_unit("us")
correction = ventes[ventes["quantite"] == 5].head(1).copy()   # une vente saisie à 5 au lieu de 4
ID_CORRIGE = correction["id_vente"].iloc[0]
correction["quantite"] = 4
correction["montant"] = (correction["quantite"] * correction["prix_unitaire"]).round(2)
arrivee = pd.concat([nouvelles, correction])

(DeltaTable(CHEMIN).merge(source=arrivee, predicate="t.id_vente = s.id_vente",
                          source_alias="s", target_alias="t")
 .when_matched_update_all()
 .when_not_matched_insert_all()
 .execute())
print("Version 2 : MERGE de 3 nouvelles ventes + 1 correction")

# 3. Historique et voyage dans le temps
dt = DeltaTable(CHEMIN)
print("\nHistorique des opérations :")
for h in dt.history():
    print(f"  version {h['version']} : {h['operation']}")

v0 = DeltaTable(CHEMIN, version=0).to_pandas()
v2 = dt.to_pandas()
print(f"\nLignes version 0 : {len(v0)} · version actuelle : {len(v2)}")
print(f"{ID_CORRIGE}, quantité en version 0 :", int(v0.loc[v0.id_vente == ID_CORRIGE, "quantite"].iloc[0]),
      "· maintenant :", int(v2.loc[v2.id_vente == ID_CORRIGE, "quantite"].iloc[0]))

# 4. Le schéma est protégé : une colonne inattendue est refusée
intrus = nouvelles.assign(colonne_inattendue="test", id_vente="V9999999")
try:
    write_deltalake(CHEMIN, intrus, mode="append")
    print("\nÉcriture acceptée (anormal)")
except Exception as erreur:
    print(f"\nÉcriture refusée, le schéma est protégé : {type(erreur).__name__}")

# 5. Ce qui se cache derrière : le journal de transactions
journal = sorted(Path(CHEMIN, "_delta_log").glob("*.json"))
print(f"\nJournal _delta_log : {[f.name for f in journal]}")
