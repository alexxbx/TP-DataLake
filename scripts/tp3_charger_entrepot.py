"""TP 3 : charge le modèle en étoile de gold dans l'entrepôt PostgreSQL, puis crée les data marts."""
import os
from pathlib import Path

from sqlalchemy import create_engine, text

from lake import lire_parquet

moteur = create_engine(os.getenv("PG_URL", "postgresql+psycopg://urban:urban2026@localhost:5432/urbanmarket"))

TABLES = ["dim_date", "dim_magasin", "dim_produit", "dim_client", "fait_ventes"]
with moteur.begin() as cx:
    cx.execute(text("DROP SCHEMA IF EXISTS mart CASCADE"))
    cx.execute(text("DROP SCHEMA IF EXISTS dwh CASCADE"))
    cx.execute(text("CREATE SCHEMA dwh"))

for nom in TABLES:
    df = lire_parquet("gold", f"decisionnel/etoile/{nom}.parquet")
    df.to_sql(nom, moteur, schema="dwh", index=False, chunksize=5_000, method="multi")
    print(f"  dwh.{nom:<12} {len(df):>7} lignes chargées")

# Clés primaires et étrangères : elles documentent le modèle et protègent sa cohérence
CONTRAINTES = """
ALTER TABLE dwh.dim_date    ADD PRIMARY KEY (cle_date);
ALTER TABLE dwh.dim_magasin ADD PRIMARY KEY (id_magasin);
ALTER TABLE dwh.dim_produit ADD PRIMARY KEY (id_produit);
ALTER TABLE dwh.dim_client  ADD PRIMARY KEY (id_client);
ALTER TABLE dwh.fait_ventes ADD PRIMARY KEY (id_vente);
ALTER TABLE dwh.fait_ventes ADD FOREIGN KEY (cle_date)   REFERENCES dwh.dim_date;
ALTER TABLE dwh.fait_ventes ADD FOREIGN KEY (id_magasin) REFERENCES dwh.dim_magasin;
ALTER TABLE dwh.fait_ventes ADD FOREIGN KEY (id_produit) REFERENCES dwh.dim_produit;
ALTER TABLE dwh.fait_ventes ADD FOREIGN KEY (id_client)  REFERENCES dwh.dim_client;
"""
with moteur.begin() as cx:
    for ordre in filter(str.strip, CONTRAINTES.split(";")):
        cx.execute(text(ordre))
    cx.execute(text(Path("sql/data_marts.sql").read_text(encoding="utf-8")))
print("Contraintes posées, data marts créés (schéma mart).")

with moteur.connect() as cx:
    for vue in ("v_ca_mensuel_magasin", "v_top_produits_mois", "v_parts_canal"):
        existe = cx.execute(text("SELECT to_regclass(:v)"), {"v": f"mart.{vue}"}).scalar()
        if existe is None:
            print(f"  mart.{vue:<22} à créer dans sql/data_marts.sql")
            continue
        n = cx.execute(text(f"SELECT COUNT(*) FROM mart.{vue}")).scalar()
        print(f"  mart.{vue:<22} {n:>5} lignes")
