# TP 2 — Banc d'essai : formats et partitionnement

Binôme Olive & Alex · UrbanMarket

> Toutes les valeurs ci-dessous sont **nos mesures** (`data/banc/resultats_formats.csv`, `data/banc/resultats_partitions.csv` et les journaux `_delta_log`), sur nos données de 301 500 ventes. Chaque temps est le meilleur de 3 essais.

---

## 1. Expérience 1 : les formats

Deux requêtes :
- **complète** : CA par canal, qui lit toute la colonne `montant` ;
- **ciblée** : CA par magasin en mars 2026, avec un filtre sur la date.

| Format | Taille (Mo) | vs CSV | Requête complète (ms) | Requête ciblée (ms) |
|---|---:|---:|---:|---:|
| CSV | 20,7 | 1× | 218 | 234 |
| JSON lignes | 56,5 | **2,7× plus gros** | 253 | 233 |
| Parquet snappy | 5,8 | 3,6× plus petit | **6** | **9** |
| Parquet zstd | **4,7** | **4,4× plus petit** | **6** | 10 |
| Delta (Parquet snappy + journal) | 5,8 | 3,6× plus petit | 16 | 16 |

**Lecture :**
- **Parquet est environ 36 fois plus rapide** que le CSV sur la requête complète (6 ms contre 218 ms), et environ 25 fois sur la requête ciblée. DuckDB ne lit que les colonnes utiles (stockage en colonnes) et saute les blocs dont les statistiques min/max sont hors de mars 2026.
- Le **JSON** est le pire format : 2,7 fois plus gros que le CSV, parce que chaque ligne répète le nom de toutes les colonnes. C'est un format d'échange, pas de stockage.
- **zstd** gagne 19 % de place sur snappy (4,7 Mo contre 5,8 Mo) pour le même temps de lecture.
- **Delta** pèse la même taille que Parquet, puisque ce sont des fichiers Parquet. Il coûte environ 10 ms de plus par requête : c'est le temps de lire le journal `_delta_log`. Ce coût est fixe et ne grossit pas avec le volume.

**Conclusion :** sur un lake, on paie le stockage **et** les octets lus. Diviser la taille par 4 divise aussi la facture de lecture. Le format est d'abord un choix de **coût**, puis de vitesse.

## 2. Expérience 2 : le partitionnement

| Stratégie | Fichiers | Taille totale (Mo) | Taille moyenne (Ko) | Écriture (s) | Mars 2026 (ms) | Tout par canal (ms) |
|---|---:|---:|---:|---:|---:|---:|
| **aucune** | 1 | **6,7** | 6 822 | 0,3 | **13** | **9** |
| par mois | 21 | 7,1 | 345 | 0,1 | 40 | 36 |
| par jour | 638 | 13,1 | 21 | 2,8 | 890 | 772 |
| par magasin et jour | **13 422** | **90,8** | 6,9 | **111,7** | **20 733** | **22 310** |

**Lecture : un résultat contre-intuitif, et c'est lui qu'il faut retenir.**
- **À notre volume (6,7 Mo), ne pas partitionner est le plus rapide.** Le partitionnement par mois rend la requête « mars 2026 » 3 fois **plus lente** (40 ms contre 13 ms), alors qu'il ne lit qu'un dossier sur 21. Ouvrir 21 fichiers coûte plus que ce qu'on économise en ne lisant qu'un mois, qui ne pèse que 345 Ko. Sur un seul fichier, les statistiques min/max de Parquet permettent déjà à DuckDB de sauter les blocs hors de mars.
- **Plus on découpe finement, plus tout se dégrade :**
  - par jour : 638 fichiers de 21 Ko, requêtes 70 fois plus lentes, taille doublée ;
  - par magasin et jour : 13 422 fichiers de 7 Ko, **1 600 fois plus lent** (20,7 s contre 13 ms), **13,5 fois plus gros** (90,8 Mo contre 6,7 Mo : chaque fichier répète ses en-têtes et ses métadonnées) et 112 s d'écriture.

  C'est le piège du **sur-partitionnement**. Sur un stockage cloud, chaque fichier est aussi un appel réseau facturé.

**Règle retenue :** partitionner n'est rentable que si chaque partition reste **grosse**, de l'ordre de 100 Mo à 1 Go par fichier. Avec environ 14 000 ventes par mois (≈ 345 Ko en Parquet), aucune partition n'atteint ce seuil aujourd'hui. Il faudrait environ 300 fois plus de ventes pour que la partition mensuelle devienne intéressante.

## 3. Expérience 3 : les petits fichiers

600 chargements « au fil de l'eau », comme un flux horaire, puis compaction Delta (`OPTIMIZE`) et `VACUUM` :

| État | Version Delta | Fichiers actifs | Taille | Requête (ms) |
|---|---:|---:|---:|---:|
| Après 600 petits chargements | 599 | **600** (≈ 22,7 Ko chacun) | **13,6 Mo** | **2 057** |
| Après `OPTIMIZE` (compaction) | 600 | **1** | **5,1 Mo** | **19** |
| Après `VACUUM` | 602 | 1 | 600 anciens fichiers (13,6 Mo) supprimés du disque | — |

**Lecture :**
- **la compaction rend la requête 108 fois plus rapide** (2 057 ms → 19 ms) pour exactement les mêmes données : avec 600 fichiers, le moteur passe son temps à ouvrir des fichiers et à lire leurs métadonnées, pas à calculer ;
- les 600 petits fichiers prennent **2,7 fois plus de place** que le même contenu compacté (13,6 Mo contre 5,1 Mo), parce que chaque fichier a ses propres en-têtes et compresse mal un petit lot ;
- la compaction ramène la table à **un seul fichier** sans changer son contenu ;
- `VACUUM` libère ensuite le disque, mais il supprime aussi la possibilité de revenir aux versions d'avant la compaction. C'est ce qui permet d'effacer réellement un client (TP 4), et c'est pourquoi on garde une rétention (par exemple 7 jours) en production.

## 4. Expérience 4 : ce que Delta apporte

| Version | Opération | Mesures relevées dans `_delta_log` |
|---|---|---|
| 0 | `WRITE` | 300 000 lignes (doublons retirés), 1 fichier |
| 1 | `UPDATE` du prix de PRD0001 (+10 %) | **1 459 lignes modifiées**, mais 298 541 lignes recopiées : le fichier entier est réécrit (*copy-on-write*), ce qui reste invisible et atomique pour le lecteur |
| 2 | `MERGE` sur `id_vente` | 4 lignes reçues → **3 insérées + 1 mise à jour** (quantité 5 → 4) ; 300 003 lignes au total |
| — | Écriture avec une colonne inattendue | **refusée** : aucune version 3 dans le journal, le schéma est protégé |
| — | Time travel | `DeltaTable(…, version=0)` relit la vente corrigée avec sa quantité d'origine (5) |

**Conclusion :**
- les transactions ACID : un chargement interrompu ne laisse pas une table à moitié écrite ;
- `MERGE` : on peut intégrer les corrections des caisses et appliquer l'effacement RGPD ;
- l'historique : on peut auditer (« quel CA affichait-on le 3 mars ? ») et revenir en arrière ;
- le schéma est protégé contre une source qui change sans prévenir.

Le coût de tout cela : environ 10 ms de lecture du journal (expérience 1), et des réécritures de fichiers lors des `UPDATE`.

---

## 5. Tableau de décision par zone

| Zone | Format | Compression | Partitionnement | Justification (nos mesures + usages du TP 1) |
|---|---|---|---|---|
| **bronze** | **format d'origine** (CSV, JSON lignes) | aucune | `ingestion_date=AAAA-MM-JJ` (convention) | Règle « copie exacte » : le md5 du manifeste doit correspondre à la source. On n'y lit que pour recalculer silver, la vitesse compte peu. Le partitionnement par date d'ingestion sert à retrouver un lot, pas à accélérer les requêtes |
| **silver** | **Delta** | **zstd** | **aucun aujourd'hui** ; colonne `annee_mois` conservée pour basculer en partition par mois quand une partition mensuelle dépassera environ 100 Mo | Exp. 1 : 4,4× plus petit et 36× plus rapide que le CSV ; zstd est le plus compact pour un temps égal. Exp. 2 : la partition par mois est **3× plus lente** à notre volume. Exp. 4 : `MERGE` pour les corrections et le RGPD, historique pour Léa et l'audit |
| **gold** | **Delta** | **snappy** | **aucun** (faits et dimensions) | Lu tous les matins (Power BI, entrepôt) : snappy décompresse vite pour le même temps mesuré, et la place est négligeable (quelques Mo). Les dimensions font quelques Ko |
| **gold/partage** | **Parquet** simple | snappy | aucun | Le fournisseur n'a pas forcément de moteur Delta. Un seul petit fichier agrégé |

**Exploitation associée :**
- `OPTIMIZE` hebdomadaire sur silver et gold : l'exp. 3 montre qu'une table non compactée est 108 fois plus lente et prend 2,7 fois plus de place ;
- `VACUUM` avec 7 jours de rétention ;
- **jamais** de partition par magasin et jour (exp. 2 : ×1 600 en temps, ×13,5 en taille).

**Compromis assumé :** « Nous ne partitionnons pas les ventes aujourd'hui, parce que nos mesures montrent que c'est plus rapide à 6,7 Mo. Le prix à payer : il faudra repartitionner par mois quand le volume aura été multiplié par environ 300. La colonne `annee_mois` est déjà prête, et Delta permet de réécrire la table en une seule transaction. »
