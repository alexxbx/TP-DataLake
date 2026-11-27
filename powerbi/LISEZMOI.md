# Tableau de bord de Sophie — projet Power BI (PBIP)

`UrbanMarket_Sophie.pbip` est un projet Power BI en fichiers texte : le modèle se trouve dans `*.SemanticModel/model.bim` et la page dans `*.Report/report.json`. Il contient :

- **Le modèle en étoile** connecté à PostgreSQL (`dwh`), en mode **Importer**.
  - Paramètres `Serveur` = `localhost:5432` et `Base` = `urbanmarket`.
  - 4 relations plusieurs-à-un, du fait vers les dimensions.
  - `dim_date` est marquée comme **table de dates** (colonne `date`), ce qui fait fonctionner `SAMEPERIODLASTYEAR`.
  - Les clés techniques du fait sont masquées.
- **10 mesures DAX**, dans le dossier *Indicateurs* de `fait_ventes` :
  - CA, CA N-1, Évolution %, Panier moyen ;
  - Nb ventes, CA retours, Taux de retour %, Part web % ;
  - CA même semaine N-1 et Évolution semaine %, pour le besoin hebdomadaire de Sophie.
- **La page « Lundi matin »** :
  - 3 segments : année, canal, semaine ISO ;
  - 3 cartes : CA, Évolution vs N-1, Panier moyen ;
  - une courbe CA et CA N-1 par mois ;
  - un histogramme du CA par région ;
  - une matrice magasins × mois ;
  - une **disposition mobile** (segments, cartes, courbe, régions ; la matrice est réservée au bureau).

## Ouvrir le projet

1. Démarrer l'entrepôt et le charger :
   ```bash
   cd docker && docker compose up -d && cd ..
   python scripts/tp3_charger_entrepot.py      # (LAKE_IDENTITE=powerbi si la clé du compte est coupée)
   ```
2. Dans Power BI Desktop (à jour) : *Fichier → Options et paramètres → Options → Fonctionnalités en préversion* → cocher **« Option d'enregistrement de projet Power BI (.pbip) »** si elle apparaît. Ensuite, redémarrer Power BI Desktop.
3. *Fichier → Ouvrir* → `powerbi/UrbanMarket_Sophie.pbip`.
4. Au premier rafraîchissement (*Accueil → Actualiser*), Power BI demande les identifiants :
   - choisir **Base de données**, utilisateur `urban`, mot de passe `urban2026` ;
   - si un message parle de **connexion chiffrée**, cliquer sur **OK** pour se connecter sans chiffrement (PostgreSQL local, sans certificat).
5. Dans le segment **Année**, choisir **2026**. Sans filtre, « CA N-1 » porte sur une autre période que le CA et l'évolution n'a pas de sens.
6. Pour garder une copie classique : *Fichier → Enregistrer sous* → `UrbanMarket_Sophie.pbix`.

## Valeurs attendues (pour vérifier)

| Contrôle | Valeur |
|---|---|
| CA total, sans filtre | ≈ 51 747 385 € |
| Année 2026 : CA | ≈ 22 303 545 € |
| Année 2026 : CA N-1 (janvier à septembre 2025) | ≈ 21 919 802 € |
| Année 2026 : Évolution vs N-1 | ≈ +1,8 % |
| Année 2026 : Panier moyen | ≈ 173,30 € |
| Région n° 1 | Web (≈ 10,3 M€), puis PACA (≈ 8,5 M€) |
| Mars 2026 | web ≈ 20,4 % du CA, Nice 1 ≈ +14,3 % sur un an |

## Si l'ouverture échoue

Je n'ai pas pu ouvrir le projet dans Power BI Desktop pour le tester. Selon le message d'erreur :

- **« projet non pris en charge »** : activer la préversion .pbip (étape 2) ou mettre Power BI Desktop à jour.
- **Erreur sur le rapport (`report.json`)** : le modèle reste valable. Supprimer le dossier `UrbanMarket_Sophie.Report`, créer un rapport vide relié au modèle, puis refaire la page avec le guide de `docs/TP3_rendu.md` §3. Les mesures et les relations sont déjà prêtes.
- **Disposition mobile vide** : *Affichage → Disposition mobile*, puis glisser les visuels dans l'ordre segments → cartes → courbe → régions.
- **Erreur de connexion PostgreSQL** : vérifier que `docker ps` montre `urban-postgres` et que le port est bien `5432`. Les paramètres se modifient dans *Transformer les données → Paramètres*.

Pour régénérer le projet après une modification : `python powerbi/generer_pbip.py` .

## Mise en forme conseillée (2 minutes, à faire à la main)

- Matrice : *Mise en forme conditionnelle → Couleur d'arrière-plan* sur CA (échelle de couleurs).
- Cartes : réduire l'affichage à « Aucun » pour le CA en € (sinon Power BI affiche « 22 M »), selon la préférence de Sophie.
- Thème : *Affichage → Thèmes*, à choisir pour la lisibilité sur téléphone (fort contraste).
