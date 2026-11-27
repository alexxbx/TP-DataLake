# TP 5 — Gouvernance et exploitation

Binôme Olive & Alex · UrbanMarket

Livrables :
1. Le catalogue complet, avec zéro alerte de gouvernance (§1) : `catalogue.yaml`, `docs/catalogue.html`
2. Trois règles de qualité ajoutées (nous en avons ajouté 10), et la preuve qu'une règle bloquante arrête la publication (§2) : `scripts/tp5_controles_qualite.py`, `scripts/tp5_simuler_anomalie.py`
3. La supervision (§3) et le plan de gouvernance et d'exploitation (§4)

---

## 1. Catalogue et lineage

```bash
python scripts/tp5_catalogue.py
# -> 20 jeux catalogués, 0 alertes
```

Le catalogue fourni contenait 7 jeux et levait **13 alertes** (« non catalogué »). Nous avons ajouté les **13 jeux manquants** :

| Zone | Jeux ajoutés | Sensibilité |
|---|---|---|
| bronze | magasins_bruts, produits_bruts, stocks_bruts, logs_web_bruts | interne ; **personnelle** pour les logs (id_client) |
| silver | magasins, produits, stocks, evenements_web, clients_pseudo | interne ; **personnelle** pour les événements web |
| gold | dim_date, dim_magasin, dim_produit, export_fournisseur_alpha | publique / interne / **confidentielle** (partenaire) |

Chaque jeu a un **propriétaire métier** (une direction, pas une personne), une **sensibilité**, une **rétention** et ses **sources**, ce qui produit le lineage. Le graphe Mermaid de `docs/catalogue.html` permet de remonter de `export_fournisseur_alpha` jusqu'à `systeme_caisse` et `site_web`.

Rétentions retenues :

| Données | Rétention | Base |
|---|---|---|
| Ventes, stocks, référentiels | 5 ans (ventes comptables : 10 ans dans le système comptable) | besoins d'historique de Léa, Code de commerce |
| Clients | 3 ans après le dernier achat | recommandation CNIL (prospection commerciale) |
| Logs web | 13 mois | recommandation CNIL sur les traceurs |
| Export partenaire | durée du contrat | contrat fournisseur |

> Capture à ajouter : `docs/catalogue.html` (tableau + lineage + « Alertes de gouvernance (0) »).
![Catalogue de données](image-4.png)
---

## 2. Qualité : les règles ajoutées

Les 9 règles fournies, plus **10 règles ajoutées**, chacune traduisant une décision du TP 1 ou du TP 3 :

| Table | Dimension | Règle | Gravité | Pourquoi |
|---|---|---|---|---|
| ventes | cohérence | `est_retour` ⇔ quantité < 0 | bloquant | règle V3 : sinon le CA « hors retours » est faux |
| ventes | cohérence | canal WEB ⇔ magasin WEB | bloquant | règle V6 |
| ventes | complétude | toute vente web a un client | bloquant | règle V7 : un compte est obligatoire sur le web |
| ventes | intégrité | client connu ou anonyme | bloquant | règle V5 |
| ventes | complétude | part des ventes anonymes ≤ 35 % | alerte | aujourd'hui 28 % : une hausse brutale signale une panne du lecteur de cartes fidélité |
| clients | unicité | `id_client` unique | bloquant | règle C2 |
| clients | validité | âge entre 18 et 110 ans | alerte | règle C3 |
| fait_ventes | cohérence | autant de faits que de ventes silver | bloquant | grain : une ligne de vente = un fait |
| fait_ventes | intégrité | chaque fait a un client (ANONYME compris) et un magasin (WEB compris) en dimension | bloquant | membres inconnus du TP 3 : sinon Power BI perd des ventes |

**Résultat sur des données propres** : toutes les règles bloquantes passent. Une seule **alerte** reste : *fraîcheur* (« dernière vente de moins de 45 jours »). Le jeu s'arrête au 30/09/2026, ce qui est normal pour un jeu de TP, mais en production cela déclencherait une enquête sur l'ingestion.

### Preuve qu'une règle bloquante arrête la publication

```bash
export LAKE_IDENTITE=pipeline_transfo       # PowerShell : $env:LAKE_IDENTITE="pipeline_transfo"
python scripts/tp5_simuler_anomalie.py     # injecte 10 ventes en double dans silver
python scripts/tp5_controles_qualite.py && LAKE_IDENTITE=powerbi python scripts/tp3_charger_entrepot.py
#   ventes  unicité  id_vente unique   10  ...  ÉCHEC
#   Au moins une règle bloquante échoue : la publication en gold doit être stoppée.
#   (code retour 1 -> le chargement de l'entrepôt n'est PAS lancé : Power BI garde les chiffres sains de la veille)
python scripts/pipeline_nuit.py            # rejoue tout : silver est reconstruit depuis bronze, les contrôles passent, l'entrepôt est publié
```

> Coller vos sorties réelles. L'enchaînement `&&` est exactement ce que fait `scripts/pipeline_nuit.py` (et tout orchestrateur) : l'étape de publication ne démarre que si les contrôles renvoient le code 0. `tp3_modele_etoile.py` a en plus ses propres garde-fous (clés orphelines, CA gold = CA silver) et n'écrit rien en gold s'ils échouent. Chaque exécution laisse un rapport `gold/_qualite/rapport_<horodatage>.json`.

---

## 3. Supervision

```bash
python scripts/tp5_supervision.py
```

| date | zone | fichiers | petits fichiers (< 1 Mo) | taille (Mo) | coût / mois (USD) |
|---|---|---:|---:|---:|---:|
| 2026-11-27 08:49 | bronze | 6 | 3 | 36,8 | 0,0008 |
| 2026-11-27 08:49 | silver | 8 | 5 | 13,4 | 0,0003 |
| 2026-11-27 08:49 | gold | 6 | 5 | 3,4 | 0,0001 |

Lecture : le lake entier pèse **53,6 Mo** et coûterait **0,0012 USD par mois** en stockage cloud (0,021 USD/Go/mois). Le passage de bronze (CSV/JSON, 36,8 Mo) à gold (Parquet, 3,4 Mo) divise la taille par 11 : c'est la mesure du TP 2 vue sur le lake réel. Ce qui coûtera en production, ce sont **les transactions** (lectures, listings, donc les petits fichiers) et **le calcul**. Les petits fichiers de silver et gold sont les référentiels (quelques Ko) : c'est normal, il ne faut pas les partitionner. Chaque exécution ajoute une ligne à `gold/_supervision/historique.csv` pour suivre la tendance.

**Compléments en local :**
- **Qui a lu quoi ?** (question de Marc) : chaque accès contrôlé est journalisé dans `lake/_journal_acces.csv`.
  ```python
  import pandas as pd
  j = pd.read_csv("lake/_journal_acces.csv")
  print(j[j.resultat.str.startswith("REFUSE")].groupby(["identite", "zone"]).size())   # refus
  print(j[j.cle.str.startswith("crm/")].groupby("identite").size())                      # accès aux clients
  ```
  Une hausse des refus signale une tentative d'accès anormale (ou un droit oublié).
- **Seuil de volume** : `tp5_supervision.py` garde l'historique. Une alerte simple consiste à comparer la dernière mesure à un seuil (par exemple 5 Go) ou à la précédente (+50 % en une nuit = ingestion en double ?).
- **Pipeline de nuit** : `python scripts/pipeline_nuit.py` enchaîne ingestion → silver → **contrôles qualité** → gold → entrepôt → supervision. Chaque étape tourne sous son identité, et le pipeline **s'arrête à la première étape en échec**. Il se planifie avec cron (Linux/Mac) ou le Planificateur de tâches (Windows).

> Captures à ajouter : `docs/catalogue.html`, une sortie de `tp5_supervision.py` et un extrait du journal des accès.

---

## 4. Plan de gouvernance et d'exploitation

### 4.1 Rôles et responsabilités

| Rôle | Qui | Responsabilités |
|---|---|---|
| **Propriétaire métier** (data owner) | une direction par jeu (catalogue) | définit les règles métier, valide les accès, tranche les anomalies incertaines (ex. ventes avant inscription : direction marketing) |
| **Data steward** | un référent par domaine (commerce, CRM, supply) | tient le catalogue à jour, suit les rapports de qualité |
| **Équipe data** (Olive, Alex) | data engineers | pipelines, règles silver, modèle gold, correction des incidents techniques |
| **DPO** (Marc) | Marc | registre des traitements, revue des accès aux données personnelles, effacements RGPD |
| **Exploitation** | équipe data, astreinte | supervision, budget, sauvegardes, reprise |

### 4.2 Les contrôles, et quand ils tournent

| Moment | Contrôle | Outil (local → équivalent en production) |
|---|---|---|
| Ingestion (nuit, ≈ 2 h) | fichier reçu, nombre de lignes et md5 dans le manifeste | `tp1_ingerer_bronze.py` dans `pipeline_nuit.py` → orchestrateur |
| bronze → silver | règles V1-V8, C1-C6, S1-S3, quarantaine, rapport JSON | `tp1_bronze_vers_silver.py` → Spark / Databricks |
| silver → gold | 19 règles, dont 14 bloquantes | `tp5_controles_qualite.py` → outil de qualité du pipeline |
| Après publication | fraîcheur, CA gold = CA silver = CA entrepôt | rapport qualité, data marts |
| Chaque semaine | catalogue à 0 alerte, `OPTIMIZE` / `VACUUM`, volumes et coûts | `tp5_catalogue.py`, `tp5_supervision.py` → catalogue, supervision |
| Chaque trimestre | revue des accès (`securite/acces.yaml` relu avec le DPO, analyse du journal des accès), test de restauration | revue des accès |

### 4.3 Que faire en cas d'échec ?

| Situation | Réaction automatique | Action humaine | Délai |
|---|---|---|---|
| Règle **bloquante** en échec | publication gold **stoppée** ; Power BI affiche les données de la veille | l'équipe data analyse le rapport qualité ; correction de la règle ou de la source ; relance | avant 8 h (tableau de bord de Sophie) |
| Règle en **alerte** | publication maintenue, notification | data steward : enquête sous 48 h | 48 h |
| Lignes en **quarantaine** (> 0) | lignes écartées, comptées dans le rapport | data steward : analyse ; le propriétaire métier décide (corriger à la source ou adapter la règle) | 1 semaine |
| Ingestion absente | alerte de fraîcheur | contacter le système source, relancer ; bronze permet de rejouer | J+1 |
| Volume en hausse anormale | seuil dans l'historique de supervision | revue des ingestions et des fichiers (doublons, petits fichiers) | 1 semaine |
| Demande d'effacement RGPD | — | DPO → `tp4_droit_effacement.py`, journal, `VACUUM` J+7 | < 1 mois |
| Accès refusés en hausse | journal `_journal_acces.csv` | analyse sécurité : tentative d'accès ou droit manquant | 24 h |

**Communication** : en cas de blocage, un message est envoyé à Sophie avant 8 h (« chiffres de la veille, mise à jour en cours ») plutôt que de publier des chiffres faux.
