# Dossier d'architecture — Plateforme data UrbanMarket

Binôme Olive & Alex · DATE731 · TP 6

> Ce dossier assemble les TP 1 à 5. Le détail (tableaux complets, commandes, sorties de scripts) est dans `docs/TP1_rendu.md` … `docs/TP5_rendu.md`.

---

## 1. Contexte et besoins (TP 1)

UrbanMarket, ce sont 20 magasins de proximité et un site e-commerce. Les données sont éparpillées dans 6 sources : caisses, site web, CRM, ERP (produits et stocks), référentiel magasins. Cela représente environ 300 000 ventes sur 21 mois, 5 000 clients fidélité et 100 000 événements web.

| Usage | Persona | Exigence qui structure l'architecture |
|---|---|---|
| BI | Sophie, directrice commerciale | CA hebdomadaire par magasin vs N-1, lundi matin, sur mobile, **identique à la compta** |
| Analytique | Karim, analyste e-commerce | croiser logs, ventes et clients en SQL, J-1 |
| Data science | Léa, supply chain | tout l'historique au grain le plus fin, en Python |
| Gouvernance | Marc, DPO | savoir où sont les données personnelles et qui y accède ; effacer sous un mois |
| Partage | fournisseur | données agrégées, contrôlées |

**Conséquences :** traitement **par lots chaque nuit** (aucun besoin temps réel) ; conserver le grain le plus fin ; une couche décisionnelle aux définitions figées ; des données personnelles isolées et minimisées.

## 2. Architecture (TP 3)

Toute la plateforme tourne **en local** : Python, un dossier pour le lake, PostgreSQL dans Docker, Power BI Desktop. Le schéma détaillé est dans `TP3_rendu.md` §4.

```mermaid
flowchart LR
    S[data/source<br/>6 fichiers] --> ING[ingestion<br/>pipeline_ingestion]
    ING --> B[(lake/bronze)]
    B --> T[transformations<br/>pipeline_transfo] --> SV[(lake/silver)] --> Q{contrôles<br/>qualité} --> G[(lake/gold)]
    G --> PG[PostgreSQL<br/>dwh + mart] --> PBI[Power BI Desktop<br/>+ mobile]
    SV --> PY[DuckDB · Python<br/>Karim, Léa]
    G --> P[Fournisseur<br/>ACL]
    SEC[securite/acces.yaml<br/>+ journal] -.-> B & SV & G
```

| Couche | Composant local | Justification | Équivalent en production |
|---|---|---|---|
| Ingestion | `tp1_ingerer_bronze.py`, lancé chaque nuit par `pipeline_nuit.py` | lots nocturnes (J-1 suffit), relançable depuis bronze | orchestrateur |
| Stockage | dossier `lake/` en 3 zones | vrais répertoires, droits par répertoire, coût nul | stockage objet hiérarchique |
| Transformation | pandas, DuckDB, Parquet / Delta | stockage et calcul séparés : n'importe quel moteur lit les mêmes fichiers | Spark |
| Entrepôt | PostgreSQL (Docker) | pic du lundi matin, définitions métier stables | entrepôt managé |
| BI | Power BI Desktop | page unique + disposition mobile pour Sophie | Power BI Service |
| Sécurité | identités, RBAC + ACL simulés, journal, secret HMAC | moindre privilège, traçabilité | annuaire d'identités, coffre-fort de secrets |
| Gouvernance | `catalogue.yaml`, `tp5_*.py` | catalogue, lineage, qualité, volumes | outil de catalogue, supervision |

**Pourquoi un lake et un entrepôt ?** Le lake (Parquet / Delta) sert Léa et Karim sur une seule copie des données. L'entrepôt sert le tableau de bord avec une sémantique figée (« CA net ») et des requêtes rapides. Chaque couche a sa responsabilité.

## 3. Organisation du lake (TP 1)

| Zone | Règle | Écrit par | Nommage |
|---|---|---|---|
| bronze | copie exacte, jamais modifiée (sauf effacement RGPD tracé) | ingestion | `<source>/<entité>/ingestion_date=AAAA-MM-JJ/<entité>_<horodatage>` |
| silver | nettoyé, typé, dédoublonné ; chaque contrôle est écrit | transformations | `<domaine>/<entité>/<entité>.parquet` |
| gold | prêt pour un usage ; chaque jeu a un propriétaire | transformations | `<usage>/<produit>/…` |

**Règles de passage principales** (22 au total, voir TP 1 §3) :
- 1 500 doublons techniques supprimés (sinon **+250 724 €** de CA) ;
- 2 924 retours **gardés en négatif** (`est_retour`) ;
- 84 233 ventes magasin anonymes **gardées** ;
- WEB reconnu comme canal ;
- 108 221 ventes « avant inscription » **signalées**, avec une question posée au métier ;
- tout ce qui est incohérent part en **quarantaine** avec son motif.

Manifeste md5 à l'ingestion, rapport JSON à chaque passage.

## 4. Formats et partitionnement (TP 2)

| Zone | Format | Compression | Partition |
|---|---|---|---|
| bronze | d'origine (CSV, JSON) | — | `ingestion_date` |
| silver | Delta | zstd | aucun aujourd'hui (`annee_mois` prêt pour plus tard) |
| gold | Delta | snappy | aucun |

**Appuyé sur nos mesures** (301 500 ventes) :
- Parquet zstd est **4,4 fois plus petit** que le CSV (4,7 Mo contre 20,7 Mo) et **36 fois plus rapide** sur la requête complète (6 ms contre 218 ms) ;
- le JSON est le pire format : 2,7 fois plus gros que le CSV ;
- **partitionner par mois est 3 fois plus lent à notre volume** (40 ms contre 13 ms : 21 fichiers de 345 Ko) ;
- par magasin et jour : 13 422 fichiers, 1 600 fois plus lent et 13,5 fois plus gros ;
- compaction : de 600 fichiers (13,6 Mo) à **1 fichier (5,1 Mo)** ;
- Delta : UPDATE, MERGE (3 insertions + 1 correction), schéma protégé, time travel, pour environ 10 ms de plus par requête.

**Compromis :** pas de partition aujourd'hui, parce que c'est mesuré plus rapide. Il faudra repartitionner par mois quand le volume aura été multiplié par environ 300, au moment où une partition mensuelle approchera 100 Mo.

## 5. Modèle décisionnel (TP 3)

- **Grain** : une ligne de `fait_ventes` = une ligne de ticket (un `id_vente`).
- **4 dimensions** : date (638 jours, semaine ISO), magasin (20 + **WEB**), produit (200), client (5 000 + **ANONYME** ; ville, tranche d'âge, consentement, **sans nom ni email**).
- **Mesures** : quantité, montant (négatif pour un retour), est_retour.
- **Data marts** : `v_ca_mensuel_magasin` (évolution N-1), `v_top_produits_mois` (rang), `v_parts_canal`.
- **Contrôle** : mars 2026, web = 20,4 % du CA, Nice 1 = +14,3 % sur un an.
- **Tableau de bord** : 3 cartes (CA, Évolution %, Panier moyen), courbe CA vs N-1, CA par région, matrice magasins × mois, segments année et canal, disposition mobile.

## 6. Sécurité et RGPD (TP 4)

- **Clé du compte désactivée** (`cle_compte_active: false`) : chaque script et chaque personne agit sous une **identité nominative**.
- **RBAC** par zone (pipelines, data engineers, DPO), puis **ACL** par répertoire (analystes sans `crm/`, partenaire limité à `gold/partage/fournisseur_alpha/`). Même ordre d'évaluation qu'ADLS Gen2, prouvé par `tp4_tester_acces.py` et `tp4_tester_acl.py`.
- **Une identité par pipeline** : l'ingestion n'écrit que dans bronze.
- **Journal des accès** (`lake/_journal_acces.csv`) : qui a lu quoi, refus compris.
- **Pseudonymisation** HMAC-SHA256 + secret (hors git) pour les analystes ; pas d'identité en gold (minimisation).
- **Effacement** : fiche supprimée, ventes détachées (obligation comptable), bronze corrigé et tracé, journal sous pseudonyme, `VACUUM` J+7.
- **7 sur-autorisations corrigées**, dont la plus grave : le `lecteur` sur tout silver ouvrait `crm/clients` aux analystes.
- **Limite assumée** : en local, le contrôle est fait par le code (`lake.py`) et non par le stockage. Quelqu'un qui ouvre le dossier directement le contourne. En production, les droits sont appliqués côté serveur.

## 7. Gouvernance et exploitation (TP 5)

- Catalogue : **20 jeux, 0 alerte**. Chaque jeu a un propriétaire, une sensibilité, une rétention et son lineage.
- Qualité : **19 règles** (14 bloquantes) contrôlées entre silver et gold. Si une règle bloquante échoue, **gold n'est pas publié** (preuve faite) et Sophie voit les chiffres de la veille, jamais des chiffres faux.
- Supervision : volumes, petits fichiers, coût estimé et historique ; journal des accès (qui a lu quoi) ; `pipeline_nuit.py` s'arrête à la première étape en échec.
- Plan : propriétaires métier, data stewards, procédure par type d'échec, revue trimestrielle des accès.

## 8. Risques, SPOF et roadmap (TP 6)

### 8.1 Points de défaillance unique (SPOF)

| SPOF / contention | Impact si défaillance | Probabilité | Remédiation | Coût |
|---|---|---|---|---|
| **Un seul PC / un seul disque** pour tout le lake | panne ou vol = tout est perdu, plus de tableau de bord | moyenne | sauvegarde quotidienne de `lake/bronze` (le reste se recalcule) sur un second support ; en production, stockage redondant | faible |
| **Pipeline nocturne sans reprise** | pas de chiffres lundi matin | moyenne | `pipeline_nuit.py` s'arrête proprement à l'étape en échec ; relance idempotente depuis bronze ; alerte | faible |
| **Secret de pseudonymisation** (dans un seul `.env`) | perdu = plus de suivi client ; volé = ré-identification | faible | copie chiffrée chez le DPO ; en production, coffre-fort de secrets | faible |
| **Une seule personne sait** (binôme) | personne pour corriger un incident | moyenne | documentation (ce dossier, catalogue, LISEZMOI), code versionné, astreinte à 2 | temps |
| **PostgreSQL unique le lundi matin** (contention) | tableau de bord lent pour toute la direction | forte | Power BI en mode **Importer** (rafraîchi la nuit, ne sollicite pas la base à 8 h), data marts pré-agrégés | faible |
| **Un seul environnement** (dev = prod) | une erreur de test casse les chiffres de Sophie | moyenne | deux dossiers de lake (`LAKE_DIR`) et deux bases : dev et prod | faible |
| **Docker** pour l'entrepôt | base indisponible si Docker ne démarre pas | faible | `restart: unless-stopped` (déjà dans le compose), volume persistant `pg-data` ; Power BI garde le dernier import | — |

### 8.2 Roadmap

| Horizon | Action | Usage / risque servi |
|---|---|---|
| **0-3 mois** | sauvegarde de bronze ; lake et base séparés dev / prod ; planification de `pipeline_nuit.py` ; secret hors du poste ; pseudonymiser `silver/web/evenements` ; publication du rapport pour le mobile de Sophie | Sophie, Marc, SPOF |
| **3-6 mois** | passage sur une plateforme partagée (stockage objet, droits côté serveur, catalogue outillé) si l'usage s'étend ; revue trimestrielle de `acces.yaml` ; réponse du métier sur la règle V8 | Marc, qualité |
| **6-12 mois** | modèle de prévision des ruptures (Léa) sur Delta ; Delta Sharing pour les fournisseurs ; identifiant de **ticket** à la caisse pour un vrai panier moyen | Léa, partage, Sophie |
| **Si ×10 données ou nouvelle source** | toujours pas de partition (≈ 3,5 Mo par mois) : `OPTIMIZE` suffit ; partition par mois à partir de ×300 environ ; une nouvelle source = un nouveau préfixe bronze + une entrée de catalogue + des règles silver ; le streaming (Event Hubs) seulement si un besoin temps réel apparaît | évolutivité |

### 8.3 Revue croisée avec la grille

| Critère | Notre réponse | Point faible assumé |
|---|---|---|
| Besoins | chaque usage de la matrice a son composant (§1, §2) | « panier moyen » par ligne, faute d'identifiant de ticket |
| Sécurité | clé coupée, RBAC + ACL, une identité par pipeline, journal, HMAC, minimisation | contrôle applicatif (local) ; logs web encore en clair en silver |
| Qualité | contrôles à chaque frontière, quarantaine, blocage de la publication | règle V8 en attente du métier |
| Disponibilité | SPOF identifiés, reprise depuis bronze, sauvegarde | tout sur un seul poste |
| Performance et coût | Parquet/Delta zstd, pas de sur-partitionnement, compaction : tout est mesuré (TP 2) | gain de la partition mensuelle non démontré à notre volume |
| Évolutivité | stockage et calcul séparés, conventions, catalogue | — |
| Exploitabilité | rapports JSON, supervision, plan d'échec | pas encore de tableau de bord d'exploitation unique |

