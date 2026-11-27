-- Data marts UrbanMarket : des vues prêtes à l'emploi pour la BI
CREATE SCHEMA IF NOT EXISTS mart;

-- 1. Pour Sophie : CA mensuel par magasin, comparé au même mois de l'année précédente (fourni)
CREATE OR REPLACE VIEW mart.v_ca_mensuel_magasin AS
WITH ca AS (
    SELECT d.annee, d.mois, d.nom_mois, m.id_magasin, m.nom AS magasin, m.region, m.canal,
           SUM(f.montant) AS ca, COUNT(*) AS nb_ventes
    FROM dwh.fait_ventes f
    JOIN dwh.dim_date d    ON d.cle_date = f.cle_date
    JOIN dwh.dim_magasin m ON m.id_magasin = f.id_magasin
    GROUP BY d.annee, d.mois, d.nom_mois, m.id_magasin, m.nom, m.region, m.canal
)
SELECT c.*, p.ca AS ca_annee_precedente,
       ROUND(((c.ca - p.ca) / NULLIF(p.ca, 0) * 100)::numeric, 1) AS evolution_pct
FROM ca c
LEFT JOIN ca p ON p.id_magasin = c.id_magasin AND p.mois = c.mois AND p.annee = c.annee - 1;

-- 2. Pour le marketing et Léa : top produits du mois (quantité nette, CA, rang dans le mois)
CREATE OR REPLACE VIEW mart.v_top_produits_mois AS
WITH ventes_produit AS (
    SELECT d.annee, d.mois, d.nom_mois, p.id_produit, p.nom AS produit, p.categorie,
           SUM(f.quantite) AS quantite_nette,
           SUM(f.montant)  AS ca,
           SUM(CASE WHEN f.est_retour THEN -f.quantite ELSE 0 END) AS quantite_retournee
    FROM dwh.fait_ventes f
    JOIN dwh.dim_date d    ON d.cle_date = f.cle_date
    JOIN dwh.dim_produit p ON p.id_produit = f.id_produit
    GROUP BY d.annee, d.mois, d.nom_mois, p.id_produit, p.nom, p.categorie
)
SELECT v.*,
       RANK() OVER (PARTITION BY v.nom_mois ORDER BY v.ca DESC)                      AS rang_ca,
       RANK() OVER (PARTITION BY v.nom_mois, v.categorie ORDER BY v.ca DESC)         AS rang_dans_categorie
FROM ventes_produit v;

-- 3. Pour Sophie et Karim : parts du web et des magasins dans le CA de chaque mois
CREATE OR REPLACE VIEW mart.v_parts_canal AS
WITH ca AS (
    SELECT d.nom_mois,
           SUM(CASE WHEN m.canal = 'WEB'     THEN f.montant ELSE 0 END) AS ca_web,
           SUM(CASE WHEN m.canal = 'MAGASIN' THEN f.montant ELSE 0 END) AS ca_magasins,
           SUM(f.montant) AS ca_total
    FROM dwh.fait_ventes f
    JOIN dwh.dim_date d    ON d.cle_date = f.cle_date
    JOIN dwh.dim_magasin m ON m.id_magasin = f.id_magasin
    GROUP BY d.nom_mois
)
SELECT nom_mois,
       ROUND(ca_web::numeric, 2) AS ca_web, ROUND(ca_magasins::numeric, 2) AS ca_magasins,
       ROUND(ca_total::numeric, 2) AS ca_total,
       ROUND((ca_web      / NULLIF(ca_total, 0) * 100)::numeric, 1) AS part_web_pct,
       ROUND((ca_magasins / NULLIF(ca_total, 0) * 100)::numeric, 1) AS part_magasins_pct
FROM ca;
