# TP 1 — Du besoin métier au Data Lake (version locale)

Binôme Olive & Alex · UrbanMarket

Livrables :
1. Matrice usages → exigences → composants (§1)
2. Le Data Lake local avec ses trois zones, sources ingérées en bronze (§2)
3. Document des règles de passage, justifié par les anomalies trouvées (§3)
4. Script de passage en silver : `scripts/tp1_bronze_vers_silver.py`

---

## 1. Matrice usages → exigences → composants

### 1.1 Les usages (personas)

| Persona | Usage | Besoin exprimé |
|---|---|---|
| **Sophie**, directrice commerciale | BI / reporting | CA de la semaine par magasin comparé à N-1, chaque lundi, sur téléphone, mêmes chiffres que la compta |
| **Karim**, analyste e-commerce | Analytique | Comprendre les paniers abandonnés en croisant logs, ventes et clients en SQL ; données J-1 |
| **Léa**, data scientist supply chain | Data science | Prévoir les ruptures produit par produit, tout l'historique au grain le plus fin, en Python |
| **Marc**, DPO | Gouvernance / conformité | Savoir qui accède aux données clients et où elles sont ; effacer un client sous un mois |

### 1.2 Matrice

| Usage | Volumétrie | Fréquence | Fraîcheur | Disponibilité | Sécurité | Historique | Composants (local → équivalent en production) |
|---|---|---|---|---|---|---|---|
| **Sophie : BI** | Agrégats (≈ 21 magasins × 52 semaines) | 1 rafraîchissement par nuit | J-1 (lundi 8 h) | Forte le lundi matin (pic de connexions) | Pas de donnée personnelle, CA confidentiel | ≥ 2 ans (comparaison N-1) | gold étoile → PostgreSQL + data marts → Power BI Desktop / **Fabric Warehouse ou Synapse → Power BI Service** (application mobile) |
| **Karim : analytique** | 100 000 événements + 300 000 ventes, croissance continue | Nuit | J-1 | Moyenne (une panne de 2 h est acceptable) | Logs et ventes liés à un client → **pseudonymisés** | 13 mois pour les logs (CNIL) | silver (événements web, ventes pseudo) + DuckDB SQL / **Databricks SQL ou Fabric SQL endpoint** |
| **Léa : data science** | 300 000 ventes + 84 000 stocks, tout l'historique | Hebdomadaire (entraînement) | J-1 suffit | Faible | Pas besoin de l'identité client | Tout (21 mois et plus) | silver Parquet/Delta lu en Python / **Databricks notebooks + Delta** |
| **Marc : DPO** | 5 000 clients | À la demande | Immédiat pour savoir où sont les données | Moyenne | Données personnelles (nom, email, naissance) : accès restreint, journalisé | Clients : 3 ans après le dernier achat | catalogue + lineage, RBAC/ACL, script d'effacement / **Purview, Entra ID, journaux de diagnostic** |
| **Partage** (fournisseur) | Agrégats mensuels | Mensuelle | M-1 | Faible | Pas de client, pas de magasin | Durée du contrat | gold/partage + ACL / **ADLS Gen2 ACL ou Delta Sharing** |

### 1.3 Ce que la matrice impose à l'architecture

- **J-1 partout** → un traitement par lots chaque nuit suffit. Pas de temps réel (trop cher pour aucun besoin exprimé).
- **Sophie veut « les mêmes chiffres que la compta »** → dédoublonnage, retours conservés en négatif, membre WEB et client ANONYME pour ne perdre aucune vente.
- **Léa veut tout l'historique au détail** → on garde le grain « ligne de vente » en silver et on ne purge pas les anciennes données.
- **Karim croise des sources en SQL** → formats colonnes (Parquet/Delta) et clés communes (`id_client`, `id_vente`).
- **Marc** → les données personnelles restent en silver, avec un accès restreint. Seules des versions minimisées ou pseudonymisées en sortent.

---

## 2. Le Data Lake local

| Élément | Valeur |
|---|---|
| Mode | `LAKE_MODE=dossier` dans `.env` : aucun service cloud nécessaire |
| Emplacement | dossier `lake/` à la racine du kit (exclu de git par `.gitignore`) |
| Zones | `lake/bronze`, `lake/silver`, `lake/gold`, chacune avec son `_LISEZMOI.txt` |
| Structure | de vrais répertoires, comme un stockage avec espace de noms hiérarchique (ADLS Gen2) : renommage instantané, droits par répertoire (TP 4) |
| Équivalent en production | un compte de stockage objet hiérarchique (ADLS Gen2, S3…), un conteneur par zone |

```bash
python scripts/tp1_creer_zones.py
python scripts/tp1_ingerer_bronze.py
```

**Règles des zones** :

| Zone | Contenu | Règle | Écrit par | Convention de nommage |
|---|---|---|---|---|
| bronze | Copie exacte des sources | On ne modifie jamais, sauf effacement RGPD tracé | Ingestion uniquement | `<source>/<entité>/ingestion_date=AAAA-MM-JJ/<entité>_<horodatage>.<ext>` |
| silver | Nettoyé, typé, dédoublonné | Chaque contrôle est écrit (ce document + rapport JSON) | Transformations uniquement | `<domaine>/<entité>/<entité>.parquet` |
| gold | Prêt pour un usage métier | Chaque jeu a un propriétaire | Transformations ; lu par la BI, les métiers et les partenaires | `<usage>/<produit de données>/…` |

**Ingestion** (`tp1_ingerer_bronze.py`) : 6 fichiers déposés tels quels, avec leurs métadonnées (système source, horodatage). Un manifeste `bronze/_manifestes/ingestion_<horodatage>.json` donne pour chaque fichier le nombre de lignes et l'empreinte md5. C'est le début de la traçabilité : on peut prouver que bronze est identique à la source.

> Capture à ajouter : l'arborescence `lake/bronze/caisse/ventes/ingestion_date=…/` (explorateur de fichiers ou `tree lake`) et le manifeste.
![alt text](image.png)

**Pourquoi garder le brut ?** Si une règle de nettoyage se révèle fausse (par exemple si le métier répond que les ventes « avant inscription » sont des erreurs), on recalcule silver depuis bronze sans redemander les données aux systèmes sources.

---

## 3. Règles de passage bronze → silver

Démarche appliquée pour chaque anomalie (voir le notebook de profilage) : **lire → interpréter (erreur technique ou réalité métier) → décider → justifier**.
Trois décisions possibles :
- **CORRIGER** : on répare la donnée quand c'est sûr.
- **QUARANTAINE** : la ligne va dans `silver/_quarantaine/<entité>/` avec un `motif_rejet`.
- **GARDER ET SIGNALER** : la ligne est conservée et une colonne la marque.

### 3.1 Ventes (`silver/commerce/ventes/ventes.parquet`)

| # | Anomalie constatée | Volume | Interprétation | Décision | Justification |
|---|---|---|---|---|---|
| V1 | `date_vente` lue comme du texte | toutes les lignes | Technique | **Corriger** : typer en date-heure ; date illisible → quarantaine | Sans type date, pas de filtre par période ni de partitionnement |
| V2 | 1 500 lignes 100 % identiques (même `id_vente`) | 1 500 (0,5 %) | Technique : export envoyé deux fois | **Corriger** : une ligne par `id_vente`. Même id avec un contenu différent → quarantaine | Sophie : sans cela, le CA est gonflé de **≈ 250 724 €** |
| V3 | Quantités négatives (-1 à -5) | 2 924 (1 %) | Métier : ce sont des **retours** | **Garder et signaler** : `est_retour = True`, montant négatif. Quantité 0 → quarantaine | Sophie : CA net identique à la compta (sinon ≈ +500 000 € de trop) |
| V4 | Contrôle `montant = quantite × prix_unitaire` | 0 aujourd'hui | — | **Quarantaine** si l'écart dépasse 0,01 € ou si le prix est ≤ 0 | On ne sait pas quel champ est faux : on n'invente pas un CA |
| V5 | `id_magasin = WEB` absent de `magasins` | 60 409 (20 %) | Métier mal codé : c'est le site internet | **Garder** : WEB est un code valide. Produit, magasin ou client inconnu → quarantaine | Sinon 20 % du CA disparaît des jointures ; WEB devient un membre de `dim_magasin` en gold (TP 3) |
| V6 | Cohérence canal / magasin | 0 aujourd'hui | — | **Quarantaine** si `canal = WEB` et `id_magasin ≠ WEB` (ou l'inverse) | Une vente ne peut pas être à la fois web et magasin |
| V7 | `id_client` vide | 84 233 (28 %), **toutes en magasin** | Métier : client sans carte de fidélité | **Garder** (client anonyme). Vente **web** sans client → quarantaine | Sophie : les retirer ferait perdre ≈ 1/3 du CA magasin. Sur le web, un compte est obligatoire |
| V8 | Vente antérieure à l'inscription du client | 108 221 (50 % des ventes avec client) | **Incertain** : date d'inscription fausse, ou client qui achetait avant de créer sa carte | **Garder et signaler** : `avant_inscription = True` + question posée au métier. Vente dans le futur → quarantaine | Supprimer ferait perdre la moitié des ventes rattachées à un client |
| — | Colonne `annee_mois` (AAAA-MM) | — | — | Ajoutée | Contrat du TP 3 ; colonne prête pour un partitionnement futur (TP 2) |

### 3.2 Clients (`silver/crm/clients/clients.parquet`)

| # | Anomalie | Volume | Interprétation | Décision | Justification |
|---|---|---|---|---|---|
| C1 | Dates lues comme du texte | toutes | Technique | **Corriger** : typer `date_naissance` et `date_inscription` | Calcul d'âge, comparaison avec la date de vente |
| C2 | Unicité de `id_client` | 0 doublon | — | Doublon exact → supprimé ; même id avec deux fiches différentes → quarantaine | Marc : fusionner deux personnes est grave (effacer l'une effacerait l'autre) |
| C3 | Âge hors de 18-110 ans, inscription dans le futur | 0 aujourd'hui | — | **Quarantaine** (contrôle conservé) | « Les données d'aujourd'hui sont propres, celles de demain peut-être pas » |
| C4 | Email vide | 150 (3 %) | Métier : non obligatoire | **Garder** | Marc : on ne fabrique jamais une donnée personnelle. Aucun impact sur le CA |
| C5 | Email partagé par plusieurs clients | 95 clients / 47 emails | Incertain : email familial ou erreur de saisie ; les noms diffèrent | **Garder et signaler** : `email_partage`, **pas de fusion** | Même raison que C2 |
| C6 | Données personnelles (nom, prénom, email, naissance) | toutes | Pas une anomalie : c'est le RGPD | silver = accès restreint ; gold = ville + tranche d'âge seulement | Marc : les analystes travaillent sans l'identité (TP 4) |

### 3.3 Référentiels, stocks, logs

| # | Entité | Constat | Décision |
|---|---|---|---|
| R1 | Magasins | 20 magasins, 2 par ville, surfaces 498-2 496 m², aucune anomalie | Copié tel quel ; WEB ajouté en gold |
| R2 | Produits | 10 produits portent le même nom que d'autres, mais avec des identifiants différents | **Garder** : la clé est `id_produit`, pas le nom |
| R3 | Produits | Aucun prix ≤ 0, des écarts cohérents par catégorie | Contrôle « prix > 0 » conservé (V4) |
| S1 | Stocks | `date_stock` lue comme du texte | **Corriger** : typer |
| S2 | Stocks | 277 lignes (date × magasin × produit) à 0 | Métier : **rupture** → garder, `est_rupture = True`. C'est exactement ce que Léa veut prévoir. Stock négatif → quarantaine |
| S3 | Stocks | Clé (date, magasin, produit) unique, aucun null | Doublon ou référence inconnue → quarantaine |
| L1 | Logs | `id_client` vide pour 50 % des événements | Métier : **visiteur non connecté** → garder (utile pour les paniers abandonnés) |
| L2 | Logs | `event_time` lu comme du texte, 99 903 valeurs distinctes sur 100 000 | Typer ; seuls les doublons **exacts** sont supprimés (deux événements à la même seconde, ce n'est pas une erreur) |

### 3.4 Traçabilité

Chaque exécution écrit `silver/_rapports/bronze_vers_silver_dernier.json` : lignes lues, écrites, rejetées, et une note par règle. Résultat de référence :

| Entité | Lues | Écrites | Quarantaine |
|---|---:|---:|---:|
| magasins | 20 | 20 | 0 |
| produits | 200 | 200 | 0 |
| clients | 5 000 | 5 000 | 0 |
| ventes | 301 500 | 300 000 | 0 (1 500 doublons corrigés) |
| stocks | 84 000 | 84 000 | 0 |
| logs | 100 000 | 100 000 | 0 |

CA net silver de référence : **51 747 384,62 €** (à vérifier sur votre exécution : le script l'affiche à la fin).

### 3.5 Question ouverte au métier

> « 50 % des ventes rattachées à un client ont lieu **avant** sa date d'inscription. La date d'inscription correspond-elle à la création de la carte, ou à une migration du CRM ? »
> Selon la réponse, la règle V8 restera « garder et signaler », ou la date d'inscription sera corrigée en silver (ce sera alors recalculable depuis bronze).
