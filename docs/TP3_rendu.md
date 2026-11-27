# TP 3 — Construire la chaîne décisionnelle

Binôme Olive & Alex · UrbanMarket

Livrables :
1. Le modèle en étoile, avec son grain (§1)
2. Le modèle en gold et l'entrepôt PostgreSQL chargé (§2) : `scripts/tp3_modele_etoile.py`, `sql/data_marts.sql`
3. Le tableau de bord Power BI de Sophie (§3)
4. L'architecture logique annotée (§4)

---

## 1. Le modèle en étoile

### 1.1 Le grain

> **Une ligne de `fait_ventes` = une ligne de ticket** : un `id_vente`, c'est-à-dire un produit vendu (ou retourné), en une quantité donnée, dans un magasin ou sur le web, à un instant donné, pour un client identifié ou anonyme.

### 1.2 Schéma

Version éditable : `docs/TP3_modele_etoile.drawio`, à ouvrir sur app.diagrams.net ou dans draw.io Desktop.

```mermaid
erDiagram
    fait_ventes }o--|| dim_date : cle_date
    fait_ventes }o--|| dim_magasin : id_magasin
    fait_ventes }o--|| dim_produit : id_produit
    fait_ventes }o--|| dim_client : id_client
    fait_ventes {
        text id_vente PK
        int cle_date FK
        text id_magasin FK
        text id_produit FK
        text id_client FK
        int quantite
        float montant
        bool est_retour
    }
    dim_date {
        int cle_date PK "AAAAMMJJ"
        date date
        int annee
        int trimestre
        int mois
        text nom_mois "AAAA-MM"
        int semaine_iso
        int annee_iso
        int jour_semaine
        bool est_weekend
    }
    dim_magasin {
        text id_magasin PK "20 + WEB"
        text nom
        text ville
        text region
        int surface_m2
        text canal "MAGASIN / WEB"
    }
    dim_produit {
        text id_produit PK
        text nom
        text categorie
        float prix_catalogue
    }
    dim_client {
        text id_client PK "5000 + ANONYME"
        text ville
        text tranche_age
        bool consentement_marketing
    }
```

### 1.3 Les quatre questions de conception (slide 32)

| Question | Décision | Pourquoi |
|---|---|---|
| Que fait-on des ventes du **site web**, qui n'ont pas de magasin ? | Membre **`WEB`** dans `dim_magasin` (canal = WEB, ville « Internet », surface vide) | Sinon la jointure fait → magasin perd ≈ 60 000 ventes (20 % du CA) |
| Que fait-on des ventes **sans client** ? | Membre **`ANONYME`** dans `dim_client` ; `fait_ventes.id_client` n'est jamais vide | Une clé étrangère vide casse les jointures et fausse le CA ; on peut quand même compter « CA anonyme » |
| Les **retours** sont-ils dans le CA ? | **Oui, en négatif** (`quantite` et `montant` < 0), avec `est_retour` pour les isoler | `SUM(montant)` = CA net = chiffre de la compta |
| Faut-il le **nom du client** dans le modèle ? | **Non** : `dim_client` = ville, tranche d'âge, consentement | Minimisation RGPD : aucun rapport de Sophie n'a besoin de l'identité. Elle reste en silver, sous accès restreint |

### 1.4 Les contrôles intégrés au script

Avant d'écrire en gold, `tp3_modele_etoile.py` vérifie qu'il n'y a **aucun fait orphelin** (chaque clé existe dans sa dimension) et que **CA gold = CA silver**. Sinon il s'arrête sans rien publier.

---

## 2. Gold, entrepôt, data marts

```bash
python scripts/tp3_modele_etoile.py
cd docker && docker compose up -d && cd ..
python scripts/tp3_charger_entrepot.py
```

| Table gold | Lignes attendues |
|---|---:|
| dim_date | 638 (du 01/01/2025 au 30/09/2026) |
| dim_magasin | **21** (dont WEB) |
| dim_produit | 200 |
| dim_client | **5 001** (dont ANONYME) |
| fait_ventes | **300 000** |

Entrepôt : schéma `dwh`, clés primaires et étrangères posées par le script fourni.

**Data marts** (`sql/data_marts.sql`, schéma `mart`) :

| Vue | Pour qui | Contenu |
|---|---|---|
| `v_ca_mensuel_magasin` (fournie) | Sophie | CA et nombre de ventes par magasin et par mois, CA N-1, évolution % |
| `v_top_produits_mois` | Achats, Léa | par mois et par produit : quantité nette, quantité retournée, CA, **rang dans le mois** et **rang dans la catégorie** (`RANK() OVER (PARTITION BY nom_mois …)`) |
| `v_parts_canal` | Sophie, Karim | par mois : CA web, CA magasins, CA total, part web %, part magasins % |

**Contrôle demandé (mars 2026), testé sur le jeu de données :**

| Vérification | Attendu | Obtenu |
|---|---|---|
| Part du web dans le CA (mars 2026) | ≈ 20 % | **20,4 %** (501 546 € sur 2 463 645 €) |
| Évolution de Nice sur un an | ≈ +14 % | UrbanMarket Nice 1 : **+14,3 %** |
| Lignes des vues | — | v_ca_mensuel_magasin : 441 (21 × 21 mois) · v_top_produits_mois : 4 200 (200 × 21) · v_parts_canal : 21 |

Requêtes de vérification :

```sql
SELECT * FROM mart.v_parts_canal WHERE nom_mois = '2026-03';
SELECT magasin, ca, ca_annee_precedente, evolution_pct
FROM mart.v_ca_mensuel_magasin WHERE nom_mois = '2026-03' ORDER BY evolution_pct DESC;
SELECT * FROM mart.v_top_produits_mois WHERE nom_mois = '2026-03' AND rang_ca <= 10 ORDER BY rang_ca;
```

---

## 3. Le tableau de bord de Sophie (Power BI Desktop)

> **Projet prêt à ouvrir :** `powerbi/UrbanMarket_Sophie.pbip`. Il contient le modèle, les relations, les mesures, la page et la disposition mobile décrits ci-dessous. Le mode d'emploi et les valeurs de contrôle sont dans `powerbi/LISEZMOI.md`.

### 3.1 Connexion

*Obtenir les données → Base de données PostgreSQL* → serveur `localhost:5432`, base `urbanmarket`, mode **Importer**. On coche les 5 tables du schéma `dwh`.

Dans la vue Modèle, il faut vérifier les 4 relations (plusieurs vers un, filtrage simple, de la dimension vers le fait), puis marquer `dim_date` comme **table de dates** (colonne `date`). Sans cela, `SAMEPERIODLASTYEAR` ne fonctionne pas correctement.

### 3.2 Mesures DAX

```dax
CA = SUM ( fait_ventes[montant] )

CA N-1 = CALCULATE ( [CA], SAMEPERIODLASTYEAR ( dim_date[date] ) )

Évolution % = DIVIDE ( [CA] - [CA N-1], [CA N-1] )

Panier moyen = DIVIDE ( [CA], COUNTROWS ( fait_ventes ) )

// Mesures complémentaires utiles
CA retours = CALCULATE ( [CA], fait_ventes[est_retour] = TRUE () )
Taux de retour % = DIVIDE ( - [CA retours], CALCULATE ( [CA], fait_ventes[est_retour] = FALSE () ) )
Part web % = DIVIDE ( CALCULATE ( [CA], dim_magasin[canal] = "WEB" ), [CA] )
```

Formats : CA en euros sans décimale, Évolution % et Part web % en pourcentage à 1 décimale.

> Remarque : le « panier moyen » est ici un montant moyen **par ligne de vente**, puisque le grain est la ligne de ticket et qu'il n'existe pas d'identifiant de ticket. C'est à dire tel quel à Sophie.

### 3.3 La page (une seule, lisible sur téléphone)

| Visuel | Champs |
|---|---|
| 3 cartes | CA · Évolution % · Panier moyen |
| Courbe | Axe `dim_date[nom_mois]` ; valeurs CA et CA N-1 |
| Histogramme | Axe `dim_magasin[region]` ; valeur CA |
| Matrice | Lignes `dim_magasin[nom]` ; colonnes `dim_date[nom_mois]` ; valeur CA (mise en forme conditionnelle sur Évolution %) |
| Segments | `dim_date[annee]` · `dim_magasin[canal]` |

**Disposition mobile** : *Affichage → Disposition mobile*. On empile les 3 cartes en haut, puis la courbe, l'histogramme et les segments. La matrice est réservée au bureau (trop large pour un téléphone).

**Besoin « CA de la semaine »** : on ajoute un segment `dim_date[annee_iso]` + `semaine_iso` (ou un filtre relatif « semaine dernière » sur `dim_date[date]`). La comparaison N-1 pour une semaine se fait avec `CALCULATE([CA], DATEADD(dim_date[date], -364, DAY))`, qui compare le même jour de la semaine.

> Captures à ajouter : la page bureau, la disposition mobile, la vue Modèle.
![PowerBI](image-1.png)
![PowerBI Mobile](image-2.png)
![PowerBI Modèle](image-3.png)

---

## 4. Architecture logique (version locale)

Tout tourne sur un seul PC : Python, un dossier pour le lake, PostgreSQL dans Docker, Power BI Desktop.

```mermaid
flowchart LR
    subgraph Sources["data/source/"]
        CA[ventes.csv]:::src
        WEB[logs_web.json]:::src
        CRM[clients.csv]:::src
        ERP[produits · stocks · magasins]:::src
    end
    ING["tp1_ingerer_bronze.py<br/>identité pipeline_ingestion<br/>manifeste md5"]
    subgraph LAKE["lake/ (LAKE_MODE=dossier)"]
        B[(bronze<br/>CSV / JSON brut)]
        S[(silver<br/>Parquet / Delta)]
        G[(gold<br/>étoile + partage)]
    end
    T1["tp1_bronze_vers_silver.py<br/>règles + quarantaine"]
    Q["tp5_controles_qualite.py<br/>règles bloquantes"]
    T3["tp3_modele_etoile.py"]
    PG["PostgreSQL (Docker)<br/>dwh + mart"]
    PBI["Power BI Desktop<br/>+ disposition mobile"]
    PY["DuckDB · Python<br/>(Karim, Léa)"]
    PART["Fournisseur<br/>gold/partage (ACL)"]
    SEC["securite/acces.yaml<br/>RBAC + ACL + journal"]
    CAT["catalogue.yaml<br/>docs/catalogue.html"]

    CA & WEB & CRM & ERP --> ING --> B --> T1 --> S --> Q --> T3 --> G
    G --> PG --> PBI
    S --> PY
    G --> PART
    SEC -.-> LAKE
    CAT -.-> LAKE
    classDef src fill:#eee,stroke:#999
```

| Couche | Rôle | Composant local | Équivalent en production | Pourquoi (usage du TP 1) |
|---|---|---|---|---|
| Ingestion | amener les sources en bronze | `tp1_ingerer_bronze.py` (planifiable chaque nuit : cron ou Planificateur de tâches) | outil d'orchestration (Data Factory, Airflow) | J-1 suffit pour tous les usages, le temps réel n'est pas justifié |
| Lake | garder le brut | `lake/bronze` | stockage objet hiérarchique | recalculer si une règle est fausse ; historique complet pour Léa |
| Lakehouse | nettoyer, fiabiliser, modéliser | Parquet / Delta + DuckDB + pandas | Delta + Spark (Databricks, Fabric) | une seule copie des données pour la BI et la data science ; stockage et calcul séparés |
| Entrepôt / data marts | servir la BI avec des définitions figées | **PostgreSQL** (Docker), schémas `dwh` et `mart` | entrepôt managé | définitions métier stables (« CA net »), nombreux utilisateurs le lundi |
| Restitution | tableau de bord | **Power BI Desktop** (mode Importer) | Power BI Service + application mobile | Sophie, sur téléphone |
| Sécurité | identités et droits | `securite/acces.yaml` + contrôle dans `lake.py`, journal des accès, secret HMAC dans `.env` | annuaire d'identités, RBAC/ACL natifs, coffre-fort de secrets | Marc : moindre privilège, traçabilité |
| Gouvernance | catalogue, lineage, qualité, supervision | `catalogue.yaml`, `tp5_*.py` | outil de catalogue (Purview…), supervision et budget | Marc : savoir où sont les données personnelles |
