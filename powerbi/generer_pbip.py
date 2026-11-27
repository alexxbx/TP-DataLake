"""Génère le projet Power BI (PBIP) du tableau de bord de Sophie."""
import json
from pathlib import Path

RACINE = Path(__file__).resolve().parent
NOM = "UrbanMarket_Sophie"
SM, RP = RACINE / f"{NOM}.SemanticModel", RACINE / f"{NOM}.Report"
for d in (SM, RP):
    d.mkdir(parents=True, exist_ok=True)

# ------------------------------------------------------------------ modèle sémantique
def col(nom, type_, cache=False, resume="none", categorie=None, fmt=None, cle=False):
    c = {"name": nom, "dataType": type_, "sourceColumn": nom, "summarizeBy": resume,
         "lineageTag": f"col-{nom}"}
    if cache:
        c["isHidden"] = True
    if categorie:
        c["dataCategory"] = categorie
    if fmt:
        c["formatString"] = fmt
    if cle:
        c["isKey"] = True
    return c


def partition(table):
    m = ("let\n"
         "    Source = PostgreSQL.Database(Serveur, Base),\n"
         f"    t = Source{{[Schema=\"dwh\",Item=\"{table}\"]}}[Data]\n"
         "in\n"
         "    t")
    return [{"name": table, "mode": "import", "source": {"type": "m", "expression": m}}]


EURO, EURO2, PCT = "#,0 €", "#,0.00 €", "0.0%"
MESURES = [
    ("CA", "SUM ( fait_ventes[montant] )", EURO, "Chiffre d'affaires net (retours déduits)"),
    ("CA N-1", "CALCULATE ( [CA], SAMEPERIODLASTYEAR ( dim_date[date] ) )", EURO,
     "CA de la même période l'année précédente"),
    ("Évolution %", "DIVIDE ( [CA] - [CA N-1], [CA N-1] )", PCT, "Évolution du CA sur un an"),
    ("Panier moyen", "DIVIDE ( [CA], COUNTROWS ( fait_ventes ) )", EURO2,
     "Montant moyen par ligne de vente (grain du modèle : pas d'identifiant de ticket)"),
    ("Nb ventes", "COUNTROWS ( fait_ventes )", "#,0", "Nombre de lignes de vente"),
    ("CA retours", "CALCULATE ( [CA], fait_ventes[est_retour] = TRUE () )", EURO, "Montant des retours (négatif)"),
    ("Taux de retour %", "DIVIDE ( - [CA retours], CALCULATE ( [CA], fait_ventes[est_retour] = FALSE () ) )", PCT,
     "Retours / ventes brutes"),
    ("Part web %", "DIVIDE ( CALCULATE ( [CA], dim_magasin[canal] = \"WEB\" ), CALCULATE ( [CA], ALL ( dim_magasin ) ) )",
     PCT, "Part du site web dans le CA"),
    ("CA même semaine N-1", "CALCULATE ( [CA], DATEADD ( dim_date[date], -364, DAY ) )", EURO,
     "Comparaison hebdomadaire : même jour de semaine, 52 semaines plus tôt"),
    ("Évolution semaine %", "DIVIDE ( [CA] - [CA même semaine N-1], [CA même semaine N-1] )", PCT,
     "À utiliser avec le segment semaine"),
]

tables = [
    {"name": "fait_ventes", "lineageTag": "t-fait", "columns": [
        col("id_vente", "string", cache=True), col("cle_date", "int64", cache=True),
        col("id_magasin", "string", cache=True), col("id_produit", "string", cache=True),
        col("id_client", "string", cache=True), col("quantite", "int64", resume="sum", fmt="#,0"),
        col("montant", "double", resume="sum", fmt=EURO2), col("est_retour", "boolean")],
     "measures": [{"name": n, "expression": e, "formatString": f, "description": d,
                   "displayFolder": "Indicateurs", "lineageTag": f"m-{i}"}
                  for i, (n, e, f, d) in enumerate(MESURES)],
     "partitions": partition("fait_ventes")},
    {"name": "dim_date", "lineageTag": "t-date", "dataCategory": "Time", "columns": [
        col("cle_date", "int64", cache=True), col("date", "dateTime", cle=True, fmt="dd/mm/yyyy"),
        col("annee", "int64"), col("trimestre", "int64"), col("mois", "int64"), col("nom_mois", "string"),
        col("semaine_iso", "int64"), col("annee_iso", "int64"), col("jour_semaine", "int64"),
        col("est_weekend", "boolean")],
     "partitions": partition("dim_date")},
    {"name": "dim_magasin", "lineageTag": "t-mag", "columns": [
        col("id_magasin", "string"), col("nom", "string"), col("ville", "string", categorie="City"),
        col("region", "string", categorie="StateOrProvince"), col("surface_m2", "int64"),
        col("canal", "string")],
     "partitions": partition("dim_magasin")},
    {"name": "dim_produit", "lineageTag": "t-prod", "columns": [
        col("id_produit", "string"), col("nom", "string"), col("categorie", "string"),
        col("prix_catalogue", "double", fmt=EURO2)],
     "partitions": partition("dim_produit")},
    {"name": "dim_client", "lineageTag": "t-cli", "columns": [
        col("id_client", "string"), col("ville", "string", categorie="City"), col("tranche_age", "string"),
        col("consentement_marketing", "boolean")],
     "partitions": partition("dim_client")},
]
relations = [{"name": f"r_{dim}", "fromTable": "fait_ventes", "fromColumn": c, "toTable": dim, "toColumn": c}
             for dim, c in [("dim_date", "cle_date"), ("dim_magasin", "id_magasin"),
                            ("dim_produit", "id_produit"), ("dim_client", "id_client")]]
parametres = [
    {"name": "Serveur", "kind": "m", "lineageTag": "p-serveur",
     "expression": "\"localhost:5432\" meta [IsParameterQuery=true, Type=\"Text\", IsParameterQueryRequired=true]"},
    {"name": "Base", "kind": "m", "lineageTag": "p-base",
     "expression": "\"urbanmarket\" meta [IsParameterQuery=true, Type=\"Text\", IsParameterQueryRequired=true]"},
]
modele = {
    "compatibilityLevel": 1567,
    "model": {
        "culture": "fr-FR",
        "defaultPowerBIDataSourceVersion": "powerBI_V3",
        "sourceQueryCulture": "fr-FR",
        "dataAccessOptions": {"legacyRedirects": True, "returnErrorValuesAsNull": True},
        "tables": tables,
        "relationships": relations,
        "expressions": parametres,
        "annotations": [
            {"name": "PBI_QueryOrder",
             "value": json.dumps(["Serveur", "Base"] + [t["name"] for t in tables])},
            {"name": "__PBI_TimeIntelligenceEnabled", "value": "0"},
        ],
    },
}
(SM / "model.bim").write_text(json.dumps(modele, ensure_ascii=False, indent=2), encoding="utf-8")
(SM / "definition.pbism").write_text(json.dumps({"version": "1.0", "settings": {}}, indent=2), encoding="utf-8")

# ------------------------------------------------------------------ rapport
ALIAS = {"fait_ventes": "f", "dim_date": "d", "dim_magasin": "m"}


def champ(table, prop, mesure=False):
    cle = "Measure" if mesure else "Column"
    return {cle: {"Expression": {"SourceRef": {"Source": ALIAS[table]}}, "Property": prop},
            "Name": f"{table}.{prop}"}


def litteral(v):
    return {"expr": {"Literal": {"Value": v}}}


def visuel(nom, type_, bureau, mobile, projections, titre=None, objets=None, tri=None):
    """projections : {rôle: [(table, propriété, est_mesure)]}"""
    tables_utilisees = sorted({t for liste in projections.values() for t, _, _ in liste})
    select = []
    for liste in projections.values():
        for t, p, m in liste:
            s = champ(t, p, m)
            if s not in select:
                select.append(s)
    single = {
        "visualType": type_,
        "projections": {r: [{"queryRef": f"{t}.{p}"} for t, p, _ in l] for r, l in projections.items()},
        "prototypeQuery": {"Version": 2,
                           "From": [{"Name": ALIAS[t], "Entity": t, "Type": 0} for t in tables_utilisees],
                           "Select": select},
        "drillFilterOtherVisuals": True,
    }
    if tri:
        single["prototypeQuery"]["OrderBy"] = tri
    if objets:
        single["objects"] = objets
    if titre:
        single["vcObjects"] = {"title": [{"properties": {"show": litteral("true"),
                                                         "text": litteral(f"'{titre}'")}}]}
    x, y, w, h = bureau
    layouts = [{"id": 0, "position": {"x": x, "y": y, "z": 0, "width": w, "height": h}}]
    if mobile:
        mx, my, mw, mh = mobile
        layouts.append({"id": 1, "position": {"x": mx, "y": my, "z": 0, "width": mw, "height": mh}})
    config = {"name": nom, "layouts": layouts, "singleVisual": single}
    return {"x": x, "y": y, "z": 0, "width": w, "height": h,
            "config": json.dumps(config, ensure_ascii=False), "filters": "[]"}


tri_mois = [{"Direction": 1, "Expression": {"Column": {"Expression": {"SourceRef": {"Source": "d"}},
                                                      "Property": "nom_mois"}}}]
F, D, M = "fait_ventes", "dim_date", "dim_magasin"
visuels = [
    # segments (en haut)
    visuel("segAnnee", "slicer", (20, 10, 290, 70), (10, 10, 175, 60), {"Values": [(D, "annee", False)]},
           "Année", objets={"data": [{"properties": {"mode": litteral("'Dropdown'")}}]}),
    visuel("segCanal", "slicer", (320, 10, 290, 70), (195, 10, 175, 60), {"Values": [(M, "canal", False)]},
           "Canal", objets={"data": [{"properties": {"mode": litteral("'Dropdown'")}}]}),
    visuel("segSemaine", "slicer", (620, 10, 290, 70), None, {"Values": [(D, "semaine_iso", False)]},
           "Semaine ISO", objets={"data": [{"properties": {"mode": litteral("'Dropdown'")}}]}),
    # cartes
    visuel("carteCA", "card", (20, 90, 400, 110), (10, 80, 360, 90), {"Values": [(F, "CA", True)]}, "CA"),
    visuel("carteEvol", "card", (440, 90, 400, 110), (10, 180, 175, 90), {"Values": [(F, "Évolution %", True)]},
           "Évolution vs N-1"),
    visuel("cartePanier", "card", (860, 90, 400, 110), (195, 180, 175, 90), {"Values": [(F, "Panier moyen", True)]},
           "Panier moyen"),
    # courbe CA vs N-1
    visuel("courbe", "lineChart", (20, 210, 620, 250), (10, 280, 360, 220),
           {"Category": [(D, "nom_mois", False)], "Y": [(F, "CA", True), (F, "CA N-1", True)]},
           "CA et CA N-1 par mois", tri=tri_mois),
    # histogramme région
    visuel("region", "clusteredColumnChart", (660, 210, 600, 250), (10, 510, 360, 260),
           {"Category": [(M, "region", False)], "Y": [(F, "CA", True)]}, "CA par région",
           tri=[{"Direction": 2, "Expression": {"Measure": {"Expression": {"SourceRef": {"Source": "f"}},
                                                            "Property": "CA"}}}]),
    # matrice magasins x mois (bureau uniquement)
    visuel("matrice", "pivotTable", (20, 470, 1240, 240), None,
           {"Rows": [(M, "nom", False)], "Columns": [(D, "nom_mois", False)], "Values": [(F, "CA", True)]},
           "CA par magasin et par mois"),
]
section = {"name": "ReportSectionSophie", "displayName": "Lundi matin", "displayOption": 1,
           "width": 1280, "height": 720, "filters": "[]", "config": "{}", "visualContainers": visuels}
rapport = {
    "config": json.dumps({"version": "5.43", "themeCollection": {}, "activeSectionIndex": 0,
                          "defaultDrillFilterOtherVisuals": True,
                          "settings": {"useStylableVisualContainerHeader": True}}),
    "layoutOptimization": 0,
    "sections": [section],
    "filters": "[]",
}
(RP / "report.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8")
(RP / "definition.pbir").write_text(json.dumps(
    {"version": "1.0", "datasetReference": {"byPath": {"path": f"../{NOM}.SemanticModel"}, "byConnection": None}},
    indent=2), encoding="utf-8")
(RACINE / f"{NOM}.pbip").write_text(json.dumps(
    {"version": "1.0", "artifacts": [{"report": {"path": f"{NOM}.Report"}}],
     "settings": {"enableAutoRecovery": True}}, indent=2), encoding="utf-8")
(RACINE / ".gitignore").write_text("**/.pbi/localSettings.json\n**/.pbi/cache.abf\n", encoding="utf-8")
print("PBIP généré dans", RACINE)
