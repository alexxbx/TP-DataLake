"""TP 4 : vérifie ce que l'identité connectée peut réellement faire sur chaque zone."""
from lake import ZONES, decrire, deposer, lire_octets, lister, supprimer

CIBLES = {   # un fichier connu par zone, pour tester la lecture
    "bronze": "caisse/ventes/",
    "silver": "crm/clients/clients.parquet",
    "gold": "decisionnel/etoile/fait_ventes.parquet",
}


def essai(action):
    try:
        action()
        return "OK"
    except Exception as erreur:
        code = getattr(erreur, "error_code", None) or type(erreur).__name__
        return f"REFUSÉ ({code})"


print("Identité testée sur :", decrire())
print(f"{'zone':<8}{'lister':<38}{'lire':<38}{'écrire':<38}")
for zone in ZONES:
    lister_ok = essai(lambda: lister(zone, CIBLES[zone])[:1])

    def lire():
        cles = [k for k, _ in lister(zone, CIBLES[zone])]
        lire_octets(zone, cles[0])

    def ecrire():
        deposer(zone, "_test_acces/test.txt", b"test")
        supprimer(zone, "_test_acces/test.txt")

    print(f"{zone:<8}{lister_ok:<38}{essai(lire):<38}{essai(ecrire):<38}")
