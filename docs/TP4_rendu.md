# TP 4 — Sécuriser la plateforme (version locale)

Binôme Olive & Alex · UrbanMarket

Livrables :
1. La matrice rôles / droits / zones (§1) : `securite/acces.yaml`
2. La preuve par les scripts de test que les droits sont les bons (§2)
3. Les données clients pseudonymisées pour les analystes (§3) : `scripts/tp4_pseudonymiser.py`
4. Les sur-autorisations identifiées et corrigées (§4)
5. Défi : le droit à l'effacement (§5) : `scripts/tp4_droit_effacement.py`

> **Version locale.** Le lake est le dossier `lake/`. Pour reproduire la sécurité d'ADLS Gen2 sans Azure, `scripts/lake.py` contrôle chaque accès (lister, lire, écrire) selon `securite/acces.yaml`, avec la **même logique d'évaluation** qu'Azure :
> 1. **Clé du compte** : `LAKE_IDENTITE` vide = tous les droits, sauf si la clé est désactivée.
> 2. **RBAC** : un rôle par zone (`lecteur`, `contributeur`, `proprietaire`). S'il accorde l'accès, les ACL sont ignorées.
> 3. **ACL** POSIX par répertoire (`r`, `w`, `x`). Pour atteindre un fichier, il faut `x` sur **chaque répertoire parent**.
> 4. Sinon → refus `AuthorizationPermissionMismatch`.
>
> Chaque accès est journalisé dans `lake/_journal_acces.csv` (horodatage, identité, opération, chemin, résultat). Cela répond à la question de Marc : « qui a lu quoi ? ».

---

## 1. Matrice rôles / droits / zones

Principe : **moindre privilège**. Chaque identité a exactement les droits de sa mission.

| Identité | Qui | bronze | silver | gold | Mécanisme |
|---|---|---|---|---|---|
| `pipeline_ingestion` | script d'ingestion | **lecture + écriture** | — | — | RBAC `contributeur` sur bronze |
| `pipeline_transfo` | bronze → silver → gold, qualité, catalogue | lecture | lecture + écriture | lecture + écriture | RBAC |
| `data_engineer` | Olive, Alex | lecture + écriture | lecture + écriture | lecture + écriture | RBAC |
| `dpo` | Marc | lecture | lecture (dont `crm/`) + écriture sur `_rgpd/` | lecture | RBAC `lecteur` + ACL `rwx` sur `silver/_rgpd` |
| `karim` | analyste | — | **lecture de `analytique/`, `web/`, `referentiel/`, `supply/` seulement ; pas `crm/` ni `commerce/`** | lecture de `decisionnel/` | **ACL** (un RBAC sur silver ouvrirait `crm/`) |
| `lea` | data science | — | lecture de `supply/`, `referentiel/`, `analytique/` | lecture de `decisionnel/` | ACL |
| `powerbi` | chargement de l'entrepôt, Power BI | — | — | lecture de `decisionnel/` | ACL `r-x` |
| `fournisseur_alpha` | partenaire | — | — | **lecture de `partage/fournisseur_alpha/` uniquement** | ACL `--x` sur la racine et sur `partage`, `r-x` sur la cible |
| clé du compte | *personne* | ✗ | ✗ | ✗ | `cle_compte_active: false` |

---

## 2. Le déroulé, avec les preuves

Chaque test se lance sous une identité : `LAKE_IDENTITE=<nom> python scripts/…` (ou en modifiant `.env`).
Sous Windows PowerShell : `$env:LAKE_IDENTITE="etudiant"; python scripts/tp4_tester_acces.py`.

### Étape 1 — Une identité sans droit : tout est refusé

`securite/acces.yaml` : `etudiant: {}`

Sortie obtenue (`$env:LAKE_IDENTITE="etudiant"; python scripts/tp4_tester_acces.py`) :

| zone | lister | lire | écrire |
|---|---|---|---|
| bronze | REFUSÉ (AuthorizationPermissionMismatch) | REFUSÉ (AuthorizationPermissionMismatch) | REFUSÉ (AuthorizationPermissionMismatch) |
| silver | REFUSÉ (AuthorizationPermissionMismatch) | REFUSÉ (AuthorizationPermissionMismatch) | REFUSÉ (AuthorizationPermissionMismatch) |
| gold | REFUSÉ (AuthorizationPermissionMismatch) | REFUSÉ (AuthorizationPermissionMismatch) | REFUSÉ (AuthorizationPermissionMismatch) |

**Explication :** une identité connue mais sans rôle sur les données n'a **aucun** droit. Sur Azure, c'est vrai même pour le propriétaire de l'abonnement : le plan de **gestion** (administrer la ressource) est séparé du plan de **données** (lire les fichiers).

### Étape 2 — RBAC sur une seule zone

`etudiant: {rbac: {silver: lecteur}}`

Sortie obtenue (`$env:LAKE_IDENTITE="etudiant"`) :

| zone | lister | lire | écrire |
|---|---|---|---|
| bronze | REFUSÉ (AuthorizationPermissionMismatch) | REFUSÉ (AuthorizationPermissionMismatch) | REFUSÉ (AuthorizationPermissionMismatch) |
| silver | **OK** | **OK** | REFUSÉ (AuthorizationPermissionMismatch) |
| gold | REFUSÉ (AuthorizationPermissionMismatch) | REFUSÉ (AuthorizationPermissionMismatch) | REFUSÉ (AuthorizationPermissionMismatch) |

→ Lecture seule, sur une seule zone. **Mais** le test lit `silver/crm/clients/clients.parquet` : un rôle posé sur **toute** la zone silver donne accès aux données personnelles (voir la sur-autorisation n° 2).

### Étape 3 — ACL pour le partenaire

```
$ python scripts/tp4_export_partenaire.py
$ $env:LAKE_IDENTITE="fournisseur_alpha"; python scripts/tp4_tester_acl.py
Identité testée sur : Dossier local · …\date731-lab\lake · identité fournisseur_alpha
  gold/partage/fournisseur_alpha/ : OK (1 fichier(s) lisible(s))
  gold/decisionnel/               : REFUSÉ (AuthorizationPermissionMismatch)
```

Les ACL : `"": "--x"` et `"partage": "--x"` (traverser sans pouvoir lister), puis `"partage/fournisseur_alpha": "r-x"` (lire la cible). Sans `x` sur la racine, l'accès au fichier serait refusé alors même que la cible a `r`. Sur la racine, on ne met jamais `r` : cela permettrait de lister tout gold.

**Le même mécanisme pour l'analyste** :

Sortie obtenue (`$env:LAKE_IDENTITE="karim"`) :

| zone | lister | lire | écrire |
|---|---|---|---|
| bronze | REFUSÉ (AuthorizationPermissionMismatch) | REFUSÉ (AuthorizationPermissionMismatch) | REFUSÉ (AuthorizationPermissionMismatch) |
| silver | REFUSÉ (AuthorizationPermissionMismatch) ← le test vise `crm/clients` : refusé, c'est voulu | REFUSÉ (AuthorizationPermissionMismatch) | REFUSÉ (AuthorizationPermissionMismatch) |
| gold | **OK** | **OK** | REFUSÉ (AuthorizationPermissionMismatch) |
Karim lit bien `silver/analytique/ventes_pseudo` (300 000 lignes), et l'accès à `silver/crm/clients/clients.parquet` lui est refusé.

### Étape 4 — Une identité dédiée par pipeline

Sortie obtenue (`$env:LAKE_IDENTITE="pipeline_ingestion"`) :

| zone | lister | lire | écrire |
|---|---|---|---|
| bronze | **OK** | **OK** | **OK** |
| silver | REFUSÉ (AuthorizationPermissionMismatch) | REFUSÉ (AuthorizationPermissionMismatch) | REFUSÉ (AuthorizationPermissionMismatch) |
| gold | REFUSÉ (AuthorizationPermissionMismatch) | REFUSÉ (AuthorizationPermissionMismatch) | REFUSÉ (AuthorizationPermissionMismatch) |
L'ingestion ne peut écrire **que** dans bronze. Une erreur ou une compromission du script d'ingestion ne peut donc pas toucher silver ni gold. En production, ce serait une **identité managée** : le pipeline s'authentifie sans aucun secret stocké.

### Étape 5 — Couper la clé, puis pseudonymiser

`securite/acces.yaml` : `cle_compte_active: false`

Sortie obtenue (`Remove-Item Env:LAKE_IDENTITE; python scripts/tp4_tester_acces.py`, donc sous la « clé du compte ») :

| zone | lister | lire | écrire |
|---|---|---|---|
| bronze | REFUSÉ (KeyBasedAuthenticationNotPermitted) | REFUSÉ (KeyBasedAuthenticationNotPermitted) | REFUSÉ (KeyBasedAuthenticationNotPermitted) |
| silver | REFUSÉ (KeyBasedAuthenticationNotPermitted) | REFUSÉ (KeyBasedAuthenticationNotPermitted) | REFUSÉ (KeyBasedAuthenticationNotPermitted) |
| gold | REFUSÉ (KeyBasedAuthenticationNotPermitted) | REFUSÉ (KeyBasedAuthenticationNotPermitted) | REFUSÉ (KeyBasedAuthenticationNotPermitted) |
À partir de là, chaque script tourne sous une identité nominative :

| Script | Identité |
|---|---|
| `tp1_ingerer_bronze.py` | `pipeline_ingestion` |
| `tp1_bronze_vers_silver.py`, `tp3_modele_etoile.py`, `tp5_*.py` | `pipeline_transfo` |
| `tp3_charger_entrepot.py` | `powerbi` |
| `tp4_pseudonymiser.py`, `tp4_droit_effacement.py` | `data_engineer` |

Le journal `lake/_journal_acces.csv` garde la trace de chaque accès, refus compris.

---

## 3. Pseudonymisation des clients

`LAKE_IDENTITE=data_engineer python scripts/tp4_pseudonymiser.py` produit :

| Fichier | Lignes | Contenu |
|---|---:|---|
| `silver/analytique/clients_pseudo/clients_pseudo.parquet` | 5 000 (102 Ko) | `client_pseudo`, `ville`, `tranche_age`, `mois_inscription`, `consentement_marketing` |
| `silver/analytique/ventes_pseudo/ventes_pseudo.parquet` | 300 000 (5,9 Mo) | toutes les colonnes des ventes, `id_client` remplacé par `client_pseudo` |

**Méthode :** `HMAC-SHA256(PSEUDO_SECRET, id_client)`, tronqué à 16 caractères hexadécimaux.
- **Stable** : le même client a toujours le même pseudonyme, ce qui permet de suivre un client.
- **Non réversible sans le secret.**
- Le script vérifie l'absence de collision et de colonne identifiante, et la cohérence entre ventes et clients.

**Pourquoi un hachage SANS secret ne suffit pas :** les identifiants sont prévisibles (`CLI00001` à `CLI05000`). N'importe qui peut calculer le SHA-256 des 5 000 valeurs et retrouver chaque client (attaque par dictionnaire). Avec un HMAC, il faut le secret. Celui-ci est dans le `.env`, qui n'est jamais versionné (`.gitignore`) ; en production, il serait dans un coffre-fort de secrets.

**Minimisation :**

| Colonne | Traitement | Raison |
|---|---|---|
| prenom, nom, email | **supprimées** | directement identifiantes, inutiles pour l'analyse |
| date_naissance | → **tranche d'âge** | date exacte + ville ≈ une personne |
| date_inscription | → **mois** | même logique |
| id_client | → **pseudonyme** | jointures sans identité |
| ville, consentement_marketing | conservées | utiles, peu discriminantes |

> Pseudonymiser n'est pas anonymiser : avec le secret, on peut ré-identifier. Ces données restent personnelles au sens du RGPD, et restent donc sous contrôle d'accès. Pour un partenaire, on **anonymise** (agrégats, comme l'export fournisseur).

---

## 4. Sur-autorisations identifiées et corrigées

| # | Sur-autorisation constatée | Risque | Correction |
|---|---|---|---|
| 1 | **Tout le monde utilise la clé du compte** | tous les droits sur tout, non nominatif, aucune trace de qui a fait quoi | `cle_compte_active: false` ; une identité par personne ou par pipeline, journal des accès |
| 2 | Le rôle `lecteur` sur **toute** la zone silver (étape 2) ouvre `crm/clients` (noms, emails, naissances) | un analyste voit les données personnelles | analystes en **ACL** sur `analytique/`, `web/`, `referentiel/`, `supply/` ; `crm/` et `commerce/` réservés à `data_engineer` et `dpo` |
| 3 | Un seul compte pour tous les scripts | le script d'ingestion pourrait écraser gold | `pipeline_ingestion` = bronze seulement ; `pipeline_transfo` = lecture seule sur bronze |
| 4 | Le partenaire recevrait l'accès complet au lake | fuite de toutes les données | ACL sur `gold/partage/fournisseur_alpha/` uniquement, données agrégées sans client ni magasin |
| 5 | `powerbi` n'a besoin que du modèle en étoile | — | ACL `r-x` sur `gold/decisionnel/` seulement (pas `partage/`, pas silver) |
| 6 | Le DPO pourrait modifier les données | altération involontaire | `lecteur` partout, écriture seulement dans `silver/_rgpd/` |
| 7 | `silver/web/evenements` contient `id_client` en clair et reste lisible par Karim | ré-identification par jointure | à pseudonymiser comme les ventes (roadmap) ; la jointure avec `crm/` lui est impossible (correction n° 2) |

**Limite assumée de la version locale :** le contrôle est fait par `lake.py`. Quelqu'un qui ouvre directement le dossier `lake/` avec l'explorateur de fichiers le contourne. En production, c'est le service de stockage qui applique les droits côté serveur. Localement, on pourrait s'en approcher avec les droits du système de fichiers (un utilisateur système par identité, `chmod` / `setfacl`).

---

## 5. Défi : le droit à l'effacement

`LAKE_IDENTITE=data_engineer python scripts/tp4_droit_effacement.py CLI00042`. Résultat sur le jeu de test :

| Zone | Jeu | Action | Lignes |
|---|---|---|---:|
| silver | crm/clients | fiche **supprimée** | 1 |
| silver | commerce/ventes | ventes **détachées** (`id_client` vidé) | 40 |
| silver | analytique/clients_pseudo / ventes_pseudo | supprimé / détachées | 1 / 40 |
| gold | dim_client / fait_ventes | supprimé / `id_client` → `ANONYME` | 1 / 40 |
| bronze | crm/clients/…csv | supprimé (exception tracée, md5 avant/après) | 1 |
| bronze | caisse/ventes/…csv | détaché | 41 (dont le doublon technique) |

**Choix justifiés :**
- **On détache les ventes au lieu de les supprimer** : une vente est une pièce comptable, à conserver 10 ans (Code de commerce, art. L123-22). On efface le lien avec la personne, et le CA est inchangé.
- **Bronze** : c'est la seule exception à « on ne modifie jamais ». Elle est tracée (md5 avant/après).
- **Le journal** `silver/_rgpd/…json` contient le **pseudonyme**, jamais l'identifiant en clair. Sinon le journal contiendrait lui-même la donnée effacée.
- **Anciennes versions Delta** (TP 2) : la personne y figure encore → `VACUUM` après 7 jours. **Sauvegardes** : on documente leur durée de vie et on rejoue les effacements listés dans `silver/_rgpd/` après toute restauration.
