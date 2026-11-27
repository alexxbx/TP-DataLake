"""TP 5 : supervision du lake (volumes, petits fichiers, coût estimé), avec historique."""
from datetime import datetime, timezone

import pandas as pd

from lake import ZONES, lire_csv, lister, deposer

PRIX_GO_MOIS = 0.021   # USD, ordre de grandeur ADLS Gen2 LRS niveau chaud (à vérifier sur la page de tarifs)
PETIT = 1_048_576      # un fichier de moins de 1 Mo est considéré comme "petit"

lignes = []
for zone in ZONES:
    objets = [(k, t) for k, t in lister(zone) if not k.startswith("_")]
    total = sum(t for _, t in objets)
    lignes.append({
        "date": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
        "zone": zone, "fichiers": len(objets),
        "petits_fichiers": sum(1 for _, t in objets if t < PETIT),
        "taille_Mo": round(total / 1_048_576, 1),
        "cout_mois_usd": round(total / 1024**3 * PRIX_GO_MOIS, 4),
    })

mesure = pd.DataFrame(lignes)
print(mesure.to_string(index=False))

try:                                     # on ajoute la mesure à l'historique
    historique = pd.concat([lire_csv("gold", "_supervision/historique.csv"), mesure])
except Exception:
    historique = mesure
deposer("gold", "_supervision/historique.csv", historique.to_csv(index=False).encode("utf-8"))
print(f"\nHistorique : {len(historique)} mesures dans gold/_supervision/historique.csv")
