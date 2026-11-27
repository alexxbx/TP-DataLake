# Rendu DATE731 — Binôme Olive & Alex (version 100 % locale)

Aucun compte Azure n'est nécessaire.
- **Le lake** est le dossier `lake/` (`LAKE_MODE=dossier`).
- **L'entrepôt** tourne dans PostgreSQL via Docker.
- **Le tableau de bord** se fait dans Power BI Desktop.
- **La sécurité** (identités, RBAC, ACL, clé du compte) est simulée par `scripts/lake.py` à partir de `securite/acces.yaml`.

## Ce qui a été complété ou ajouté dans le kit

| Fichier | TP | Contenu |
|---|---|---|
| `scripts/tp1_bronze_vers_silver.py` | 1 | 22 règles de passage (corriger / quarantaine / garder et signaler), rapport JSON |
| `scripts/tp3_modele_etoile.py` | 3 | dimensions (WEB, ANONYME, minimisation RGPD), table de faits, contrôles avant publication |
| `sql/data_marts.sql` | 3 | `v_top_produits_mois` (rang), `v_parts_canal` |
| `scripts/tp4_pseudonymiser.py` | 4 | HMAC-SHA256 + secret, clients et ventes pseudonymisés |
| `scripts/tp4_droit_effacement.py` | 4 | défi : effacement silver, gold et bronze, avec journal |
| `scripts/lake.py` | 4 | **ajout** : contrôle d'accès local (clé → RBAC → ACL), journal `lake/_journal_acces.csv` |
| `securite/acces.yaml` | 4 | **nouveau** : la matrice des droits, appliquée |
| `catalogue.yaml` | 5 | 13 jeux ajoutés → 20 jeux, 0 alerte |
| `scripts/tp5_controles_qualite.py` | 5 | 10 règles ajoutées (8 bloquantes, 2 alertes) |
| `scripts/tp5_simuler_anomalie.py` | 5 | **nouveau** : preuve qu'une règle bloquante arrête la publication |
| `scripts/pipeline_nuit.py` | 5 | **nouveau** : toute la chaîne, une identité par étape, arrêt au premier échec |
| `powerbi/UrbanMarket_Sophie.pbip` | 3 | **nouveau** : projet Power BI (modèle, 10 mesures DAX, page + disposition mobile), voir `powerbi/LISEZMOI.md` |
| `.env.exemple` | — | configuré pour le local (`LAKE_MODE=dossier`, `LAKE_IDENTITE`) |

## Documents de rendu (`docs/`)

| Fichier | Contenu |
|---|---|
| `TP1_profilage_complet_Alexandre_Olive_corrige.ipynb` | notebook corrigé : logs ajoutés, contrôles croisés, numérotation, contradiction supprimée, synthèse |
| `TP1_rendu.md` | matrice usages → exigences → composants, zones, règles de passage |
| `TP2_rendu.md` | **vos mesures** (formats, partitions, compaction, Delta) et la décision par zone |
| `TP3_modele_etoile.drawio` | votre schéma draw.io, corrigé (XML réparé, cardinalités, grain, WEB / ANONYME) |
| `TP3_rendu.md` | modèle en étoile + grain, data marts, DAX, tableau de bord, architecture locale |
| `TP4_rendu.md` | matrice des droits, preuves, pseudonymisation, sur-autorisations, effacement |
| `TP5_rendu.md` | catalogue, règles qualité, preuve de blocage, supervision, plan de gouvernance |
| `TP6_dossier_architecture.md` | dossier en 8 parties, SPOF, roadmap, plan de soutenance et questions probables |

## Installation

```bash
python -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
pip install -r requirements.txt
cp .env.exemple .env               # Windows : copy .env.exemple .env
# dans .env : remplacer PSEUDO_SECRET par une longue phrase secrète
python scripts/check_env.py        # les modules azure/boto3 peuvent manquer, ils ne servent pas
```

## Ordre d'exécution (depuis la racine du kit)

```bash
# TP 1 à 3 : la clé du compte est active (cle_compte_active: true, LAKE_IDENTITE vide)
python scripts/generate_data.py
python scripts/tp1_creer_zones.py
python scripts/tp1_ingerer_bronze.py
python scripts/tp1_profiler.py
python scripts/tp1_bronze_vers_silver.py
python scripts/tp2_formats.py
python scripts/tp2_partitionnement.py
python scripts/tp2_petits_fichiers.py
python scripts/tp2_delta.py
python scripts/tp3_modele_etoile.py
cd docker && docker compose up -d && cd ..
python scripts/tp3_charger_entrepot.py
python scripts/tp4_export_partenaire.py

# TP 4 : suivre les 5 étapes de docs/TP4_rendu.md (LAKE_IDENTITE=…), puis cle_compte_active: false
LAKE_IDENTITE=data_engineer python scripts/tp4_pseudonymiser.py

# TP 5 : sous l'identité du pipeline
LAKE_IDENTITE=pipeline_transfo python scripts/tp5_catalogue.py
LAKE_IDENTITE=pipeline_transfo python scripts/tp5_controles_qualite.py
python scripts/pipeline_nuit.py    # toute la chaîne, chaque étape sous son identité

# Défi RGPD, en dernier (il modifie les données)
LAKE_IDENTITE=data_engineer python scripts/tp4_droit_effacement.py CLI00042
```

Sous Windows PowerShell, remplacer `LAKE_IDENTITE=x python …` par `$env:LAKE_IDENTITE="x"; python …`, ou modifier la ligne `LAKE_IDENTITE=` du fichier `.env`.

## Ce qu'il reste à faire vous-mêmes

- [ ] **Notebook** : *Exécution → Redémarrer et tout exécuter* (mettre `DOSSIER = "data/source/"` si vous l'exécutez dans le kit, et non sur Colab).
- [x] **TP 2** : toutes vos mesures sont reprises.
- [ ] **TP 4** : rejouer les 5 étapes et coller vos sorties de `tp4_tester_acces.py` et `tp4_tester_acl.py`.
- [ ] **Power BI** (TP 3) : ouvrir `powerbi/UrbanMarket_Sophie.pbip`, actualiser, vérifier les valeurs de `powerbi/LISEZMOI.md`, enregistrer en .pbix.
- [ ] **Captures** aux endroits marqués « Captures à ajouter ».
- [ ] Répéter la soutenance (annexe du TP 6) et **savoir expliquer chaque règle** : le jury pose des questions.
