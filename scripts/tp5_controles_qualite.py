"""TP 5 : contrôles qualité automatiques aux frontières des zones, avec rapport."""
import sys
from datetime import datetime, timezone

import duckdb
import pandas as pd

from lake import ecrire_json, lire_parquet

SOURCES = {
    "ventes": ("silver", "commerce/ventes/ventes.parquet"),
    "clients": ("silver", "crm/clients/clients.parquet"),
    "produits": ("silver", "referentiel/produits/produits.parquet"),
    "fait_ventes": ("gold", "decisionnel/etoile/fait_ventes.parquet"),
    "dim_produit": ("gold", "decisionnel/etoile/dim_produit.parquet"),
    "dim_client": ("gold", "decisionnel/etoile/dim_client.parquet"),
    "dim_magasin": ("gold", "decisionnel/etoile/dim_magasin.parquet"),
}
tables = {}
for nom, (zone, cle) in SOURCES.items():
    try:
        tables[nom] = lire_parquet(zone, cle)
    except Exception:
        sys.exit(f"Introuvable : {zone}/{cle}. Terminez d'abord le TP 1 (silver) et le TP 3 (gold).")
db = duckdb.connect()
for nom, df in tables.items():
    db.register(nom, df)

# Chaque règle : la requête compte les lignes EN ÉCHEC ; seuil = taux d'échec toléré
REGLES = [
    ("ventes", "unicité", "id_vente unique",
     "SELECT COUNT(*) - COUNT(DISTINCT id_vente) FROM ventes", 0.0, "bloquant"),
    ("ventes", "validité", "montant = quantité x prix",
     "SELECT COUNT(*) FROM ventes WHERE abs(montant - quantite*prix_unitaire) > 0.01", 0.0, "bloquant"),
    ("ventes", "intégrité", "produit connu",
     "SELECT COUNT(*) FROM ventes v LEFT JOIN produits p USING(id_produit) WHERE p.id_produit IS NULL", 0.0, "bloquant"),
    ("ventes", "validité", "quantité entre -10 et 50",
     "SELECT COUNT(*) FROM ventes WHERE quantite NOT BETWEEN -10 AND 50", 0.0, "bloquant"),
    ("ventes", "fraîcheur", "dernière vente de moins de 45 jours",
     "SELECT CASE WHEN MAX(date_vente) < now()::TIMESTAMP - INTERVAL 45 DAY THEN COUNT(*) ELSE 0 END FROM ventes", 0.0, "alerte"),
    ("clients", "complétude", "email renseigné",
     "SELECT COUNT(*) FROM clients WHERE email IS NULL", 0.05, "alerte"),
    ("clients", "validité", "format d'email",
     "SELECT COUNT(*) FROM clients WHERE email IS NOT NULL AND NOT regexp_matches(email, '^[^@ ]+@[^@ ]+\\.[^@ ]+$')", 0.0, "alerte"),
    ("fait_ventes", "cohérence", "CA gold = CA silver",
     "SELECT CASE WHEN abs((SELECT SUM(montant) FROM fait_ventes) - (SELECT SUM(montant) FROM ventes)) > 1 THEN 1 ELSE 0 END", 0.0, "bloquant"),
    ("fait_ventes", "intégrité", "chaque fait a un produit en dimension",
     "SELECT COUNT(*) FROM fait_ventes f LEFT JOIN dim_produit d USING(id_produit) WHERE d.id_produit IS NULL", 0.0, "bloquant"),
    # ---- Règles ajoutées (TP 5) : chacune traduit une décision du TP 1 ou du TP 3 ----------
    ("ventes", "cohérence", "est_retour <=> quantité négative",
     "SELECT COUNT(*) FROM ventes WHERE est_retour <> (quantite < 0)", 0.0, "bloquant"),
    ("ventes", "cohérence", "canal WEB <=> magasin WEB",
     "SELECT COUNT(*) FROM ventes WHERE (canal = 'WEB') <> (id_magasin = 'WEB')", 0.0, "bloquant"),
    ("ventes", "complétude", "toute vente web a un client",
     "SELECT COUNT(*) FROM ventes WHERE canal = 'WEB' AND id_client IS NULL", 0.0, "bloquant"),
    ("ventes", "intégrité", "client connu ou anonyme",
     "SELECT COUNT(*) FROM ventes v LEFT JOIN clients c USING(id_client) "
     "WHERE v.id_client IS NOT NULL AND c.id_client IS NULL", 0.0, "bloquant"),
    ("ventes", "complétude", "part des ventes anonymes <= 35 %",
     "SELECT COUNT(*) FROM ventes WHERE id_client IS NULL", 0.35, "alerte"),
    ("clients", "unicité", "id_client unique",
     "SELECT COUNT(*) - COUNT(DISTINCT id_client) FROM clients", 0.0, "bloquant"),
    ("clients", "validité", "âge entre 18 et 110 ans",
     "SELECT COUNT(*) FROM clients WHERE date_naissance > current_date - INTERVAL '18 years' "
     "OR date_naissance < current_date - INTERVAL '110 years'", 0.0, "alerte"),
    ("fait_ventes", "cohérence", "autant de faits que de ventes silver",
     "SELECT abs((SELECT COUNT(*) FROM fait_ventes) - (SELECT COUNT(*) FROM ventes))", 0.0, "bloquant"),
    ("fait_ventes", "intégrité", "chaque fait a un client en dimension (ANONYME compris)",
     "SELECT COUNT(*) FROM fait_ventes f LEFT JOIN dim_client d USING(id_client) WHERE d.id_client IS NULL",
     0.0, "bloquant"),
    ("fait_ventes", "intégrité", "chaque fait a un magasin en dimension (WEB compris)",
     "SELECT COUNT(*) FROM fait_ventes f LEFT JOIN dim_magasin d USING(id_magasin) WHERE d.id_magasin IS NULL",
     0.0, "bloquant"),
]

resultats = []
for table, dimension, regle, sql, seuil, gravite in REGLES:
    echecs = db.execute(sql).fetchone()[0]
    taux = echecs / max(len(tables[table]), 1)
    statut = "OK" if taux <= seuil else ("ÉCHEC" if gravite == "bloquant" else "ALERTE")
    resultats.append({"table": table, "dimension": dimension, "regle": regle, "echecs": int(echecs),
                      "taux_pct": round(taux * 100, 2), "seuil_pct": seuil * 100,
                      "gravite": gravite, "statut": statut})

rapport = pd.DataFrame(resultats)
print(rapport[["table", "dimension", "regle", "echecs", "taux_pct", "statut"]].to_string(index=False))
horo = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
ecrire_json({"execution": horo, "resultats": resultats}, "gold", f"_qualite/rapport_{horo}.json")
print(f"\nRapport : gold/_qualite/rapport_{horo}.json")

if (rapport["statut"] == "ÉCHEC").any():
    print("Au moins une règle bloquante échoue : la publication en gold doit être stoppée.")
    sys.exit(1)
print("Toutes les règles bloquantes passent.")
