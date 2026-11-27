"""TP 1 : profil des données brutes, pour repérer les anomalies avant d'écrire les règles."""
import duckdb

FICHIERS = {
    "ventes": ("data/source/ventes.csv", "id_vente"),
    "clients": ("data/source/clients.csv", "id_client"),
    "produits": ("data/source/produits.csv", "id_produit"),
    "magasins": ("data/source/magasins.csv", "id_magasin"),
    "stocks": ("data/source/stocks.csv", None),
    "logs": ("data/source/logs_web.json", None),
}

for nom, (chemin, cle) in FICHIERS.items():
    print(f"\n===== {nom} =====")
    rel = duckdb.sql(f"SELECT * FROM '{chemin}'")
    print(f"lignes : {rel.count('*').fetchone()[0]}")
    if cle:
        dup = duckdb.sql(f"SELECT COUNT(*) - COUNT(DISTINCT {cle}) FROM '{chemin}'").fetchone()[0]
        print(f"doublons sur {cle} : {dup}")
    # SUMMARIZE donne, pour chaque colonne : type, min, max, nb de valeurs distinctes, % de nulls
    print(duckdb.sql(f"SELECT column_name, column_type, min, max, approx_unique, null_percentage "
                     f"FROM (SUMMARIZE SELECT * FROM '{chemin}')"))
