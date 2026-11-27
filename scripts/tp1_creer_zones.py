"""TP 1 : crée les trois zones du Data Lake et y dépose leur règle de fonctionnement."""
from lake import ZONES, creer_zone, decrire, deposer

REGLES = {
    "bronze": "Copie exacte des sources. Ecriture : pipeline d'ingestion uniquement. "
              "Jamais modifie, sauf effacement RGPD trace.",
    "silver": "Donnees nettoyees, typees, dedoublonnees et controlees. "
              "Ecriture : jobs de transformation uniquement.",
    "gold": "Donnees pretes pour un usage metier. Chaque jeu a un proprietaire et une description.",
}

print("Cible :", decrire())
for zone in ZONES:
    etat = "créée" if creer_zone(zone) else "existe déjà"
    deposer(zone, "_LISEZMOI.txt", REGLES[zone].encode("utf-8"))
    print(f"  zone {zone:<7} {etat}")
