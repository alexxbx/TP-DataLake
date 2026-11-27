"""TP 4 : prépare un export pour un fournisseur partenaire dans gold/partage/ (protégé par ACL)."""
from lake import decrire, ecrire_parquet, lire_parquet

print("Cible :", decrire())
fait = lire_parquet("gold", "decisionnel/etoile/fait_ventes.parquet")
produits = lire_parquet("gold", "decisionnel/etoile/dim_produit.parquet")
dates = lire_parquet("gold", "decisionnel/etoile/dim_date.parquet")

# Le fournisseur ne voit que SA catégorie, agrégée par mois : ni client, ni magasin détaillé
epicerie = (fait.merge(produits, on="id_produit").merge(dates, on="cle_date")
            .query("categorie == 'Épicerie'")
            .groupby(["nom_mois", "id_produit", "nom"], as_index=False)
            .agg(quantite=("quantite", "sum"), ca=("montant", "sum")))

cle = "partage/fournisseur_alpha/ventes_epicerie_mensuelles.parquet"
ecrire_parquet(epicerie, "gold", cle)
print(f"  gold/{cle} : {len(epicerie)} lignes")
