"""TP 5 : preuve qu'une règle bloquante arrête la publication.

  python scripts/tp5_simuler_anomalie.py      -> injecte 10 ventes en double dans silver
  python scripts/tp5_controles_qualite.py     -> ÉCHEC "id_vente unique", code retour 1
  python scripts/pipeline_nuit.py             -> silver reconstruit depuis bronze, tout repasse

La publication vers l'entrepôt (ce que voit Sophie) n'est lancée que si les contrôles passent :
  python scripts/tp5_controles_qualite.py && python scripts/tp3_charger_entrepot.py
(&& : la seconde commande ne s'exécute que si la première renvoie le code 0)
À lancer sous une identité qui peut écrire en silver (LAKE_IDENTITE=pipeline_transfo).
"""
import pandas as pd

from lake import decrire, ecrire_parquet, lire_parquet

print("Cible :", decrire())
cle = "commerce/ventes/ventes.parquet"
ventes = lire_parquet("silver", cle)
ventes = pd.concat([ventes, ventes.head(10)], ignore_index=True)
ecrire_parquet(ventes, "silver", cle)
print(f"10 doublons injectés dans silver/{cle} ({len(ventes)} lignes). Lancez les contrôles.")
