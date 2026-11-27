"""TP 2 : le problème des petits fichiers, puis sa correction par compaction Delta."""
import shutil
import time
from pathlib import Path

import duckdb
import pandas as pd
from deltalake import DeltaTable, write_deltalake

CHEMIN = Path("data/banc/delta_petits_fichiers")
shutil.rmtree(CHEMIN, ignore_errors=True)

ventes = pd.read_csv("data/source/ventes.csv", parse_dates=["date_vente"])
ventes["date_vente"] = ventes["date_vente"].astype("datetime64[us]")
ventes = ventes.sort_values("date_vente")

# On simule un chargement "au fil de l'eau" : 600 petits lots, comme un flux toutes les heures
lots = [ventes.iloc[i::600] for i in range(600)]
for lot in lots:
    write_deltalake(str(CHEMIN), lot, mode="append")


def mesurer(titre):
    dt = DeltaTable(str(CHEMIN))
    nb = len(dt.file_uris())
    src = dt.to_pyarrow_dataset()  # DuckDB lit directement cette variable Python (noqa)
    debut = time.perf_counter()
    for _ in range(3):
        duckdb.sql("SELECT id_magasin, SUM(montant) FROM src GROUP BY id_magasin").fetchall()
    ms = (time.perf_counter() - debut) / 3 * 1000
    print(f"{titre:<28} version {dt.version():>3} · {nb:>4} fichiers actifs · requête {ms:6.0f} ms")


mesurer("Après 600 petits chargements")

dt = DeltaTable(str(CHEMIN))
stats = dt.optimize.compact()
print(f"\nCompaction : {stats['numFilesRemoved']} fichiers fusionnés en {stats['numFilesAdded']}")
mesurer("Après compaction")

supprimes = DeltaTable(str(CHEMIN)).vacuum(retention_hours=0, enforce_retention_duration=False,
                                           dry_run=False)
print(f"\nVacuum : {len(supprimes)} anciens fichiers supprimés physiquement du disque")
