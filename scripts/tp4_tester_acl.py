"""TP 4 : vérifie qu'une ACL donne accès à gold/partage/ et à rien d'autre dans gold."""
from lake import decrire, lire_octets, lister


def essai(prefixe):
    try:
        cles = [k for k, _ in lister("gold", prefixe)]
        if not cles:
            return "vide (rien à lire)"
        lire_octets("gold", cles[0])
        return f"OK ({len(cles)} fichier(s) lisible(s))"
    except Exception as erreur:
        return f"REFUSÉ ({getattr(erreur, 'error_code', None) or type(erreur).__name__})"


print("Identité testée sur :", decrire())
print("  gold/partage/fournisseur_alpha/ :", essai("partage/fournisseur_alpha/"))
print("  gold/decisionnel/               :", essai("decisionnel/"))
