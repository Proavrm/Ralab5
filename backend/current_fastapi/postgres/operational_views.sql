-- Vues opérationnelles PostgreSQL.
-- Le texte JSON invalide ou vide reste nul, comme un extracteur qui n'échoue pas
-- sur une observation libre. pg_input_is_valid est natif depuis PostgreSQL 16.
-- Ressource de la migration publiée 0003_install_objects : schéma historique,
-- avec interventions.date_intervention. Ne pas y substituer les colonnes ARCH-TEMPS.

CREATE OR REPLACE VIEW core.v_affaires_synthese AS
SELECT
    a.id,
    a.reference,
    a.client,
    a.titulaire,
    a.chantier,
    a.affaire_nge,
    a.statut,
    a.date_ouverture,
    a.date_cloture,
    a.responsable,
    (
        SELECT COUNT(d.id)
        FROM core.demandes AS d
        WHERE d.affaire_rst_id = a.id
    ) AS nb_demandes,
    (
        SELECT COUNT(d.id)
        FROM core.demandes AS d
        WHERE d.affaire_rst_id = a.id
          AND d.statut NOT IN ('Fini', 'Archivée', 'Envoyé - Perdu')
    ) AS nb_demandes_actives
FROM core.affaires_rst AS a;

CREATE OR REPLACE VIEW core.v_demandes_synthese AS
SELECT
    d.id,
    d.reference,
    d.affaire_rst_id,
    a.reference AS affaire_ref,
    a.client,
    a.chantier,
    a.affaire_nge,
    d.numero_dst,
    d.type_mission,
    d.nature,
    d.statut,
    d.priorite,
    d.demandeur,
    d.date_reception,
    d.date_echeance,
    d.labo_code,
    d.a_revoir,
    d.dossier_nom,
    (
        SELECT COUNT(DISTINCT e.id)
        FROM core.echantillons AS e
        WHERE e.demande_id = d.id
    ) AS nb_echantillons,
    (
        SELECT COUNT(DISTINCT i.id)
        FROM core.interventions AS i
        WHERE i.demande_id = d.id
    ) AS nb_interventions
FROM core.demandes AS d
JOIN core.affaires_rst AS a ON a.id = d.affaire_rst_id;

CREATE OR REPLACE VIEW core.vw_intervention_creation_candidates AS
SELECT
    'prelevement' AS candidate_type,
    p.id AS candidate_id,
    p.reference AS reference,
    p.demande_id AS demande_id,
    p.date_prelevement AS candidate_date,
    p.zone AS zone,
    p.technicien AS technicien,
    p.finalite AS finalite,
    p.notes AS notes,
    (
        SELECT COUNT(i.id)
        FROM core.interventions AS i
        WHERE i.prelevement_id = p.id
    ) AS source_count
FROM core.prelevements AS p
WHERE p.intervention_reelle_id IS NULL

UNION ALL

SELECT
    'raw_intervention' AS candidate_type,
    i.id AS candidate_id,
    i.reference AS reference,
    i.demande_id AS demande_id,
    i.date_intervention AS candidate_date,
    COALESCE(
        CASE
            WHEN i.observations IS NOT NULL
             AND btrim(i.observations) <> ''
             AND pg_input_is_valid(i.observations, 'jsonb')
            THEN i.observations::jsonb ->> 'zone_intervention'
            ELSE NULL
        END,
        ''
    ) AS zone,
    i.technicien AS technicien,
    COALESCE(
        CASE
            WHEN i.observations IS NOT NULL
             AND btrim(i.observations) <> ''
             AND pg_input_is_valid(i.observations, 'jsonb')
            THEN i.observations::jsonb ->> 'finalite_intervention'
            ELSE NULL
        END,
        ''
    ) AS finalite,
    i.tri_comment AS notes,
    1 AS source_count
FROM core.interventions AS i
WHERE i.nature_reelle IN ('Essai terrain', 'Sondage', 'Intervention')
  AND COALESCE(i.intervention_reelle_id, 0) = 0;
