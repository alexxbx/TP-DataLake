"""TP 1 : dépose les fichiers sources en bronze, sans les modifier, avec un manifeste."""
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from lake import decrire, deposer, ecrire_json

SOURCES = {                       # fichier -> (système source, entité)
    "magasins.csv": ("referentiel", "magasins"),
    "produits.csv": ("erp", "produits"),
    "stocks.csv": ("erp", "stocks"),
    "clients.csv": ("crm", "clients"),
    "ventes.csv": ("caisse", "ventes"),
    "logs_web.json": ("web", "logs"),
}

maintenant = datetime.now(timezone.utc)
jour, horo = maintenant.strftime("%Y-%m-%d"), maintenant.strftime("%Y%m%dT%H%M%S")
manifeste = {"ingestion": horo, "date_utc": maintenant.isoformat(), "fichiers": []}
print("Cible :", decrire())

for nom, (systeme, entite) in SOURCES.items():
    chemin = Path("data/source") / nom
    contenu = chemin.read_bytes()
    cle = f"{systeme}/{entite}/ingestion_date={jour}/{entite}_{horo}{chemin.suffix}"
    deposer("bronze", cle, contenu, {"systeme_source": systeme, "ingestion": horo})
    lignes = contenu.count(b"\n") - (1 if chemin.suffix == ".csv" else 0)
    manifeste["fichiers"].append({
        "cle": cle, "systeme_source": systeme, "entite": entite,
        "lignes": lignes, "octets": len(contenu),
        "md5": hashlib.md5(contenu).hexdigest(),
    })
    print(f"  {cle:<66} {lignes:>8} lignes")

ecrire_json(manifeste, "bronze", f"_manifestes/ingestion_{horo}.json")
print(f"Manifeste écrit : bronze/_manifestes/ingestion_{horo}.json")
