"""TP 2 : trois stratégies de partitionnement comparées sur les mêmes requêtes."""
import shutil
import time
from pathlib import Path

import duckdb
import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds

BANC = Path("data/banc/partitions")
shutil.rmtree(BANC, ignore_errors=True)

ventes = pd.read_csv("data/source/ventes.csv", parse_dates=["date_vente"])
ventes["annee_mois"] = ventes["date_vente"].dt.strftime("%Y-%m")
ventes["jour"] = ventes["date_vente"].dt.strftime("%Y-%m-%d")
table = pa.Table.from_pandas(ventes, preserve_index=False)

STRATEGIES = {
    "aucune": [],
    "par_mois": ["annee_mois"],
    "par_jour": ["jour"],
    "par_magasin_et_jour": ["id_magasin", "jour"],   # le piège du sur-partitionnement
}
REQUETES = {
    "mars_2026": "SELECT SUM(montant) FROM src WHERE annee_mois = '2026-03'",
    "tout_par_canal": "SELECT canal, SUM(montant) FROM src GROUP BY canal",
}


def chrono(sql, essais=3):
    meilleur = float("inf")
    for _ in range(essais):
        debut = time.perf_counter()
        duckdb.sql(sql).fetchall()
        meilleur = min(meilleur, time.perf_counter() - debut)
    return round(meilleur * 1000)


lignes = []
for nom, colonnes in STRATEGIES.items():
    dossier = BANC / nom
    debut = time.perf_counter()
    ds.write_dataset(table, dossier, format="parquet",
                     partitioning=colonnes or None, partitioning_flavor="hive" if colonnes else None,
                     existing_data_behavior="overwrite_or_ignore",
                     max_partitions=20_000)
    ecriture = round(time.perf_counter() - debut, 1)
    fichiers = list(dossier.rglob("*.parquet"))
    taille = sum(f.stat().st_size for f in fichiers) / 1_048_576
    src = f"read_parquet('{dossier}/**/*.parquet', hive_partitioning = true)"
    ligne = {"strategie": nom, "fichiers": len(fichiers), "taille_Mo": round(taille, 1),
             "taille_moy_Ko": round(taille * 1024 / len(fichiers), 1), "ecriture_s": ecriture}
    for q, sql in REQUETES.items():
        sql = sql.replace("FROM src", f"FROM {src}")
        if "annee_mois" in sql and "annee_mois" not in colonnes:
            sql = sql.replace("annee_mois = '2026-03'", "strftime(date_vente, '%Y-%m') = '2026-03'")
        ligne[f"{q}_ms"] = chrono(sql)
    lignes.append(ligne)
    print(f"  {nom} : {len(fichiers)} fichiers")

resultat = pd.DataFrame(lignes)
print()
print(resultat.to_string(index=False))
resultat.to_csv("data/banc/resultats_partitions.csv", index=False)
