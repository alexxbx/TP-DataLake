"""Pipeline de nuit UrbanMarket (version locale) : enchaîne les étapes, chacune sous son identité.

  python scripts/pipeline_nuit.py              # tout, y compris le chargement PostgreSQL
  python scripts/pipeline_nuit.py --sans-pg    # sans l'entrepôt (Docker arrêté)

Le pipeline s'arrête à la première étape en échec : si un contrôle qualité bloquant échoue,
gold n'est PAS republié et Power BI garde les chiffres de la veille (jamais des chiffres faux).
À planifier chaque nuit : cron (Linux/Mac) ou Planificateur de tâches (Windows).
"""
import os
import subprocess
import sys
from datetime import datetime

ETAPES = [   # (script, identité utilisée, description)
    ("tp1_ingerer_bronze.py", "pipeline_ingestion", "sources -> bronze"),
    ("tp1_bronze_vers_silver.py", "pipeline_transfo", "bronze -> silver (règles, quarantaine)"),
    ("tp3_modele_etoile.py", "pipeline_transfo", "silver -> gold (étoile, contrôles)"),
    ("tp5_controles_qualite.py", "pipeline_transfo", "contrôles qualité aux frontières"),
    ("tp3_charger_entrepot.py", "powerbi", "gold -> PostgreSQL (dwh + mart)"),
    ("tp5_supervision.py", "pipeline_transfo", "volumes et historique"),
]
if "--sans-pg" in sys.argv:
    ETAPES = [e for e in ETAPES if e[0] != "tp3_charger_entrepot.py"]

debut = datetime.now()
for script, identite, quoi in ETAPES:
    print(f"\n[{datetime.now():%H:%M:%S}] {script:<28} ({identite}) : {quoi}")
    env = {**os.environ, "LAKE_IDENTITE": identite}
    code = subprocess.run([sys.executable, os.path.join("scripts", script)], env=env).returncode
    if code != 0:
        print(f"\nÉCHEC de {script} (code {code}) : pipeline arrêté, les étapes suivantes ne sont pas lancées.")
        sys.exit(code)
print(f"\nPipeline terminé en {(datetime.now() - debut).seconds} s.")
