"""TP 2 : banc d'essai des formats. Même données, cinq formats, mêmes requêtes."""
import shutil
import time
from pathlib import Path

import duckdb
import pandas as pd
from deltalake import DeltaTable, write_deltalake

BANC = Path("data/banc/formats")
shutil.rmtree(BANC, ignore_errors=True)
BANC.mkdir(parents=True)

ventes = pd.read_csv("data/source/ventes.csv", parse_dates=["date_vente"])
ventes["date_vente"] = ventes["date_vente"].astype("datetime64[us]")


def taille(chemin):
    p = Path(chemin)
    octets = p.stat().st_size if p.is_file() else sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
    return octets / 1_048_576


def chrono(fonction, essais=3):
    meilleur = float("inf")
    for _ in range(essais):
        debut = time.perf_counter()
        fonction()
        meilleur = min(meilleur, time.perf_counter() - debut)
    return meilleur * 1000


# 1. Écriture des cinq formats
ventes.to_csv(BANC / "ventes.csv", index=False)
ventes.to_json(BANC / "ventes.json", orient="records", lines=True, date_format="iso")
ventes.to_parquet(BANC / "ventes_snappy.parquet", compression="snappy", index=False)
ventes.to_parquet(BANC / "ventes_zstd.parquet", compression="zstd", index=False)
write_deltalake(str(BANC / "ventes_delta"), ventes)

# 2. Deux requêtes typiques
Q_COMPLETE = "SELECT canal, SUM(montant) FROM {src} GROUP BY canal"
Q_CIBLEE = ("SELECT id_magasin, SUM(montant) FROM {src} "
            "WHERE date_vente >= '2026-03-01' AND date_vente < '2026-04-01' GROUP BY id_magasin")

delta = DeltaTable(str(BANC / "ventes_delta")).to_pyarrow_dataset()
sources = {
    "CSV": f"read_csv('{BANC}/ventes.csv')",
    "JSON": f"read_json('{BANC}/ventes.json')",
    "Parquet snappy": f"'{BANC}/ventes_snappy.parquet'",
    "Parquet zstd": f"'{BANC}/ventes_zstd.parquet'",
    "Delta": "delta",
}
fichiers = {"CSV": "ventes.csv", "JSON": "ventes.json", "Parquet snappy": "ventes_snappy.parquet",
            "Parquet zstd": "ventes_zstd.parquet", "Delta": "ventes_delta"}

lignes = []
for nom, src in sources.items():
    lignes.append({
        "format": nom,
        "taille_Mo": round(taille(BANC / fichiers[nom]), 1),
        "requete_complete_ms": round(chrono(lambda: duckdb.sql(Q_COMPLETE.format(src=src)).fetchall())),
        "requete_ciblee_ms": round(chrono(lambda: duckdb.sql(Q_CIBLEE.format(src=src)).fetchall())),
    })

resultat = pd.DataFrame(lignes)
print(resultat.to_string(index=False))
resultat.to_csv("data/banc/resultats_formats.csv", index=False)
print("\nRésultats enregistrés dans data/banc/resultats_formats.csv")
