"""TP 5 : génère le catalogue de données (HTML) avec lineage, et contrôle la gouvernance."""
from html import escape
from pathlib import Path

import yaml

from lake import ZONES, lister

catalogue = yaml.safe_load(Path("catalogue.yaml").read_text(encoding="utf-8"))
alertes = []

for jeu in catalogue:                         # 1. Enrichissement avec l'état réel du lake
    objets = lister(jeu["zone"], jeu["chemin"])
    jeu["fichiers"] = len(objets)
    jeu["taille_Mo"] = round(sum(t for _, t in objets) / 1_048_576, 2)
    if not objets:
        alertes.append(f"{jeu['nom']} : catalogué mais introuvable dans {jeu['zone']}/{jeu['chemin']}")
    if jeu["zone"] == "gold" and not jeu.get("proprietaire"):
        alertes.append(f"{jeu['nom']} : jeu gold sans propriétaire")

connus = {(j["zone"], j["chemin"].rstrip("/")) for j in catalogue}
for zone in ZONES:                             # 2. Données présentes mais non cataloguées
    for cle, _ in lister(zone):
        if cle.startswith("_"):
            continue
        if not any(cle.startswith(c) for z, c in connus if z == zone):
            alertes.append(f"non catalogué : {zone}/{cle}")

# 3. Lineage : qui alimente qui, au format Mermaid
liens = "\n".join(f"  {src} --> {j['nom']}" for j in catalogue for src in j.get("sources", []))
couleurs = {"bronze": "#cd7f32", "silver": "#9aa5ad", "gold": "#d4a017"}
styles = "\n".join(f"  style {j['nom']} fill:{couleurs[j['zone']]},color:#000" for j in catalogue)

lignes = "".join(
    f"<tr><td><b>{escape(j['nom'])}</b></td><td>{j['zone']}</td><td><code>{escape(j['chemin'])}</code></td>"
    f"<td>{escape(j['description'])}</td><td>{escape(j['proprietaire'])}</td>"
    f"<td class='{j['sensibilite']}'>{j['sensibilite']}</td><td>{escape(j['retention'])}</td>"
    f"<td>{j['fichiers']}</td><td>{j['taille_Mo']}</td></tr>" for j in catalogue)
html = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Catalogue UrbanMarket</title>
<script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.min.js"></script>
<style>body{{font-family:Segoe UI,Arial,sans-serif;margin:2rem;color:#1d2b33}} table{{border-collapse:collapse;width:100%}}
td,th{{border:1px solid #ccd;padding:6px;font-size:14px;vertical-align:top}} th{{background:#0b3c49;color:#fff}}
.personnelle{{background:#f8d7da}} .interne{{background:#e9f2f3}} .alerte{{color:#a30000}}</style></head><body>
<h1>Catalogue des données UrbanMarket</h1>
<table><tr><th>Jeu</th><th>Zone</th><th>Chemin</th><th>Description</th><th>Propriétaire</th>
<th>Sensibilité</th><th>Rétention</th><th>Fichiers</th><th>Mo</th></tr>{lignes}</table>
<h2>Lineage</h2><pre class="mermaid">graph LR
{liens}
{styles}</pre>
<h2>Alertes de gouvernance ({len(alertes)})</h2><ul>{''.join(f"<li class='alerte'>{escape(a)}</li>" for a in alertes)}</ul>
<script>mermaid.initialize({{startOnLoad:true}});</script></body></html>"""
Path("docs").mkdir(exist_ok=True)
Path("docs/catalogue.html").write_text(html, encoding="utf-8")
print(f"{len(catalogue)} jeux catalogués, {len(alertes)} alertes")
for a in alertes[:10]:
    print("  -", a)
print("Ouvrez docs/catalogue.html dans votre navigateur.")
