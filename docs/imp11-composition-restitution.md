# IMP11 — Moteur commun de composition

Socle validé par IMP11-B/C1. Aucune migration n'est appliquée par ce document.
Les têtes Alembic lues dans `ralab5_beta` sont `0027_ftp_numero` et `0029_impl_spatial`.
`0028_core_point_metier` n'est pas appliquée. Une migration future partirait uniquement de `0029_impl_spatial`.

Les contrats et les fonctions pures vivent dans `frontend/react/src/lib/implantation/` :

- `restitutionContract.js` : `ralab5.profil_graphique` et `ralab5.composition_restitution`, version 1.
- `pmtAnnexeProfiles.js` : famille `pmt.annexe`, dimensions mesurées.
- `restitutionProjection.js` : projection, inverse, centrage, ajustement, hors cadre, libellés coupés, pas de facteur.
- `restitutionGraphic.js` : résolution IMP09-D.
- `restitutionLegend.js` : regroupement et hauteur.
- `compositionReadiness.js` : le snapshot IMP10-05 est une condition d'atelier, pas une preuve serveur.

Les profils d'essai restent fictifs (`profil_id` `fictif-commun`). Les profils mesurés sont `pmt.annexe.portrait` et `pmt.annexe.paysage`, version 1, dans `pmtAnnexeProfiles.js`. Historique (`actuel`) et Concept 03 (`concept03`) lisent la même composition.

## Convention géométrique

X vers la droite, Y vers le bas, rotation positive horaire.
Ordre : translation vers le centre, rotation, facteur `mm_par_unite_referentiel`, translation au centre du cadre.
Le zoom de navigation IMP10-02, le zoom de consultation et le zoom du rapport ne sont pas des champs du contrat.
Le pas fin est une puissance entière de 1,01 à partir d'une base enregistrée, donc réversible.
Le pas important ajoute ou retire 10 pas. La saisie directe remplace le facteur sans toucher aux objets source.

Le repli historique, indépendant du navigateur, est `16 × 25,4 / 96` mm, `2 × 25,4 / 96` mm, `11 × 72 / 96` pt et `4 × 25,4 / 96` mm.
La mesure de texte de légende est `ralab5.mesure_texte` version 1 : largeur = nombre de caractères × 0,5 × corps en points × 25,4 / 72.
Elle est provisoire. La police cible de l'annexe PMT est Century Gothic, sans mesure réelle des glyphes pour l'instant.
Elle ne lit pas le navigateur. Le catalogue de symboles est celui de `symbolLibrary.js`.

## Composition commune

Le plan est le même dans Historique et dans Concept 03. `UNIQUE (feuille_id)` garde une seule composition ouverte par feuille, avec plusieurs vues. Aucune colonne de modèle de rapport. `profil_id` porte la famille `pmt.annexe`. Chaque vue porte `pmt.annexe.portrait` ou `pmt.annexe.paysage`. Changer de modèle de rapport ne relit pas et n'invalide pas la composition. Aucune duplication ni conversion entre modèles.

La zone nominale est celle du profil : 182,67 × 203,42 mm en portrait, 269,67 × 116,42 mm en paysage. La zone effective est fournie par le moteur de rapports et peut différer, notamment si le cartouche s'allonge. Implantation ne recalcule pas cette hauteur. Le cadre est la zone effective, après une seule déduction de la légende et de son espacement. Les réservations mesurées restent documentaires. Une composition enregistrée conserve sa zone effective, son centre, son facteur et son cadre. Une zone disponible différente déclenche `a_verifier` sans les modifier. La restitution officielle copie les dimensions effectivement utilisées.

La légende initiale, à confirmer en recette, est sous le plan, en Century Gothic 8 pt. La ligne vaut le maximum entre 3,67 mm, 4 mm, la taille réelle du symbole et la hauteur du texte. Une légende vide ne consomme ni hauteur ni espacement.

## Intégrité

La vue porte `affaire_rst_id`, `referentiel_id`, `representation_id` et `revision_id`. Les clés étrangères composites reprennent celles déjà posées sur `implantation.referentiel`, `implantation.representation` et `implantation.revision`. Un déclencheur vérifie que la feuille appartient à la même affaire, par sa demande ou par son intervention. Le figement refuse la validation si un calque visible n'a pas de ressource déposée, par un déclencheur différé.

`delete_point` refuse seulement un point déjà associé. `implantation.restitution_point.point_id` n'a pas de clé étrangère. Les vues figées copient l'identification, l'identification métier et toutes les propriétés graphiques IMP09-D. `point_id` y reste une trace, sans clé étrangère. Dans le brouillon, `ON DELETE SET NULL` conserve la copie et la lecture suivante passe la composition à `a_verifier`. Les lignes figées refusent `UPDATE` et `DELETE`.

Une publication sans empreinte n'en reçoit pas une d'office et n'est pas réécrite. Après vérification explicite, l'empreinte du fichier alors disponible est conservée pour la nouvelle restitution, avec la portée `fichier_disponible`. Cette portée ne prétend pas que le fichier était celui d'origine. La portée `publication` est réservée à une empreinte déjà portée par le calque.

Les fichiers sont préparés avant la transaction. `validation_cle` est unique : le même appel retrouve la restitution, un contenu différent est un conflit. Les fichiers non référencés après échec restent à nettoyer. Le viewport React n'est pas une preuve.

La version du moteur et celle du catalogue sont copiées. Le SVG autonome et le stockage définitif des fichiers restent hors de cette étape. Les annotations et la légende restent des tables filles.

## DDL proposé, non appliqué

`implantation.restitution` et `implantation.restitution_point` ne sont pas modifiées.
Les colonnes graphiques recouvrent `implantation_ddl_graphic.py` : couleurs indépendantes, remplissage, rotation du symbole, visibilité, position, décalage et rotation du libellé, cotes d'écran et cotes d'impression nullables.

```sql
CREATE FUNCTION implantation.refuser_mutation_figee()
RETURNS trigger LANGUAGE plpgsql AS $imp$
BEGIN
    RAISE EXCEPTION 'restitution officielle immuable';
END;
$imp$;

CREATE FUNCTION implantation.composition_meme_affaire()
RETURNS trigger LANGUAGE plpgsql AS $imp$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM core.feuilles_terrain AS feuille
        LEFT JOIN core.demandes AS demande_feuille ON demande_feuille.id = feuille.demande_id
        LEFT JOIN core.interventions ON interventions.id = feuille.intervention_id
        LEFT JOIN core.demandes AS demande_intervention
            ON demande_intervention.id = interventions.demande_id
        WHERE feuille.id = NEW.feuille_id
          AND COALESCE(demande_feuille.affaire_rst_id, demande_intervention.affaire_rst_id) = NEW.affaire_rst_id
    ) THEN
        RAISE EXCEPTION 'feuille hors affaire';
    END IF;
    RETURN NEW;
END;
$imp$;

CREATE FUNCTION implantation.restitution_ressources_presentes()
RETURNS trigger LANGUAGE plpgsql AS $imp$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM implantation.restitution_vue AS vue
        JOIN implantation.calque AS calque
          ON calque.revision_id = vue.revision_id
         AND calque.kind IN ('image', 'pdf')
         AND calque.visible
        LEFT JOIN implantation.restitution_vue_ressource AS ressource
          ON ressource.vue_id = vue.id
         AND ressource.calque_client_key = calque.client_key
        WHERE vue.restitution_composition_id = NEW.id
          AND ressource.vue_id IS NULL
    ) THEN
        RAISE EXCEPTION 'ressource graphique indisponible';
    END IF;
    RETURN NEW;
END;
$imp$;

CREATE TABLE implantation.composition (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    sujet_kind text NOT NULL DEFAULT 'feuille',
    feuille_id bigint NOT NULL,
    affaire_rst_id bigint NOT NULL,
    etat text NOT NULL DEFAULT 'brouillon',
    write_version bigint NOT NULL DEFAULT 1,
    contrat_version smallint NOT NULL DEFAULT 1,
    profil_id text NOT NULL,
    profil_version text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    created_by text NOT NULL,
    updated_by text NOT NULL,
    CONSTRAINT composition_sujet CHECK (sujet_kind = 'feuille'),
    CONSTRAINT composition_etat CHECK (etat IN ('brouillon', 'enregistree', 'a_verifier')),
    CONSTRAINT composition_contrat CHECK (contrat_version = 1),
    UNIQUE (feuille_id),
    UNIQUE (id, affaire_rst_id, feuille_id),
    FOREIGN KEY (feuille_id) REFERENCES core.feuilles_terrain (id) ON DELETE RESTRICT,
    FOREIGN KEY (affaire_rst_id) REFERENCES core.affaires_rst (id) ON DELETE RESTRICT
);

CREATE TRIGGER composition_affaire
    BEFORE INSERT OR UPDATE ON implantation.composition
    FOR EACH ROW EXECUTE FUNCTION implantation.composition_meme_affaire();

CREATE TABLE implantation.composition_vue (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    composition_id bigint NOT NULL,
    feuille_id bigint NOT NULL,
    affaire_rst_id bigint NOT NULL,
    ordre integer NOT NULL,
    nom text NOT NULL,
    referentiel_id bigint NOT NULL,
    representation_id bigint NOT NULL,
    revision_id bigint NOT NULL,
    profil_id text NOT NULL,
    profil_version text NOT NULL,
    orientation text NOT NULL,
    page_largeur_mm numeric NOT NULL,
    page_hauteur_mm numeric NOT NULL,
    zone_nominale_largeur_mm numeric NOT NULL,
    zone_nominale_hauteur_mm numeric NOT NULL,
    zone_largeur_mm numeric NOT NULL,
    zone_hauteur_mm numeric NOT NULL,
    cadre_largeur_mm numeric NOT NULL,
    cadre_hauteur_mm numeric NOT NULL,
    legende_mode text NOT NULL,
    legende_espacement_mm numeric NOT NULL,
    legende_hauteur_mm numeric NOT NULL,
    legende_interligne_mm numeric NOT NULL DEFAULT 0,
    legende_gouttiere_mm numeric NOT NULL DEFAULT 0,
    legende_espacement_symbole_mm numeric NOT NULL DEFAULT 0,
    legende_hauteur_ligne_mm numeric NOT NULL,
    legende_hauteur_entree_min_mm numeric NOT NULL DEFAULT 0,
    legende_police text NOT NULL DEFAULT '',
    legende_corps_pt numeric,
    centre_x double precision NOT NULL,
    centre_y double precision NOT NULL,
    facteur_projection double precision NOT NULL,
    unite_facteur text NOT NULL DEFAULT 'mm_par_unite_referentiel',
    rotation_presentation_deg double precision NOT NULL DEFAULT 0,
    calibration_factor double precision,
    lisibilite text NOT NULL DEFAULT 'non_controlee',
    moteur_version text NOT NULL,
    catalogue_version text NOT NULL,
    UNIQUE (composition_id, ordre),
    UNIQUE (id, revision_id),
    FOREIGN KEY (composition_id, affaire_rst_id, feuille_id)
        REFERENCES implantation.composition (id, affaire_rst_id, feuille_id) ON DELETE CASCADE,
    FOREIGN KEY (representation_id, referentiel_id, affaire_rst_id)
        REFERENCES implantation.representation (id, referentiel_id, affaire_rst_id) ON DELETE RESTRICT,
    FOREIGN KEY (revision_id, representation_id)
        REFERENCES implantation.revision (id, representation_id) ON DELETE RESTRICT,
    CONSTRAINT vue_orientation CHECK (orientation IN ('portrait', 'paysage')),
    CONSTRAINT vue_mesures CHECK (
        page_largeur_mm > 0 AND page_hauteur_mm > 0
        AND zone_nominale_largeur_mm > 0 AND zone_nominale_hauteur_mm > 0
        AND zone_largeur_mm > 0 AND zone_hauteur_mm > 0
        AND cadre_largeur_mm > 0 AND cadre_hauteur_mm > 0
        AND cadre_largeur_mm <= zone_largeur_mm AND cadre_hauteur_mm <= zone_hauteur_mm
        AND legende_espacement_mm >= 0 AND legende_hauteur_mm >= 0
        AND legende_interligne_mm >= 0 AND legende_gouttiere_mm >= 0
        AND legende_espacement_symbole_mm >= 0 AND legende_hauteur_ligne_mm > 0
        AND legende_hauteur_entree_min_mm >= 0
        AND (legende_corps_pt IS NULL OR legende_corps_pt > 0)
        AND facteur_projection > 0 AND facteur_projection <= 1e6
        AND unite_facteur = 'mm_par_unite_referentiel'
        AND rotation_presentation_deg BETWEEN -180 AND 180
        AND centre_x <> 'NaN'::float8 AND centre_y <> 'NaN'::float8
        AND centre_x <> 'Infinity'::float8 AND centre_x <> '-Infinity'::float8
        AND centre_y <> 'Infinity'::float8 AND centre_y <> '-Infinity'::float8
        AND facteur_projection <> 'NaN'::float8 AND facteur_projection <> 'Infinity'::float8
        AND abs(centre_x) <= 1e12 AND abs(centre_y) <= 1e12
    ),
    CONSTRAINT vue_legende_mode CHECK (legende_mode IN ('reservee', 'calculee')),
    CONSTRAINT vue_lisibilite CHECK (
        lisibilite IN ('non_controlee', 'conforme', 'hors_cadre', 'libelle_coupe', 'legende_depassee')
    )
);

CREATE TABLE implantation.composition_vue_point (
    vue_id bigint NOT NULL,
    point_id bigint,
    identification text NOT NULL,
    identification_metier text NOT NULL DEFAULT '',
    x double precision NOT NULL,
    y double precision NOT NULL,
    symbole text NOT NULL,
    couleur text NOT NULL,
    couleur_contour text,
    couleur_remplissage text,
    couleur_texte text,
    remplissage boolean,
    etat text NOT NULL,
    taille numeric NOT NULL,
    epaisseur numeric NOT NULL,
    rotation numeric NOT NULL,
    libelle_visible boolean NOT NULL,
    taille_texte numeric NOT NULL,
    position_libelle text NOT NULL,
    decalage_libelle numeric NOT NULL,
    rotation_texte numeric NOT NULL,
    taille_rapport numeric,
    epaisseur_rapport numeric,
    taille_texte_rapport numeric,
    decalage_libelle_rapport numeric,
    PRIMARY KEY (vue_id, identification),
    FOREIGN KEY (vue_id) REFERENCES implantation.composition_vue (id) ON DELETE CASCADE,
    FOREIGN KEY (point_id) REFERENCES implantation.point (id) ON DELETE SET NULL,
    CONSTRAINT composition_point_graphique CHECK (
        couleur ~ '^#[0-9A-Fa-f]{6}$'
        AND (couleur_contour IS NULL OR couleur_contour ~ '^#[0-9A-Fa-f]{6}$')
        AND (couleur_remplissage IS NULL OR couleur_remplissage ~ '^#[0-9A-Fa-f]{6}$')
        AND (couleur_texte IS NULL OR couleur_texte ~ '^#[0-9A-Fa-f]{6}$')
        AND etat IN ('previsionnel', 'realise')
        AND taille BETWEEN 8 AND 48
        AND epaisseur BETWEEN 1 AND 4
        AND rotation BETWEEN -180 AND 180
        AND taille_texte BETWEEN 8 AND 24
        AND position_libelle IN ('nord', 'nord-est', 'est', 'sud-est', 'sud', 'sud-ouest', 'ouest', 'nord-ouest')
        AND decalage_libelle BETWEEN 0 AND 24
        AND rotation_texte BETWEEN -180 AND 180
        AND (taille_rapport IS NULL OR (taille_rapport > 0 AND taille_rapport <= 40))
        AND (epaisseur_rapport IS NULL OR (epaisseur_rapport > 0 AND epaisseur_rapport <= 2))
        AND (taille_texte_rapport IS NULL OR (taille_texte_rapport >= 4 AND taille_texte_rapport <= 24))
        AND (decalage_libelle_rapport IS NULL OR (decalage_libelle_rapport >= 0 AND decalage_libelle_rapport <= 20))
        AND x <> 'NaN'::float8 AND y <> 'NaN'::float8
        AND abs(x) <= 1e12 AND abs(y) <= 1e12
    )
);

CREATE INDEX composition_vue_point_point ON implantation.composition_vue_point (point_id);

CREATE TABLE implantation.composition_vue_annotation (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    vue_id bigint NOT NULL,
    ordre integer NOT NULL,
    kind text NOT NULL,
    contenu text NOT NULL,
    UNIQUE (vue_id, ordre),
    FOREIGN KEY (vue_id) REFERENCES implantation.composition_vue (id) ON DELETE CASCADE
);

CREATE TABLE implantation.composition_vue_legende (
    vue_id bigint NOT NULL,
    ordre integer NOT NULL,
    symbole text NOT NULL,
    couleur text NOT NULL,
    couleur_contour text,
    couleur_remplissage text,
    remplissage boolean,
    etat text NOT NULL,
    epaisseur numeric NOT NULL,
    signification text NOT NULL,
    PRIMARY KEY (vue_id, ordre),
    FOREIGN KEY (vue_id) REFERENCES implantation.composition_vue (id) ON DELETE CASCADE
);

CREATE TABLE implantation.ressource_verification (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    revision_id bigint NOT NULL,
    representation_id bigint NOT NULL,
    calque_client_key text NOT NULL,
    empreinte_sha256 text NOT NULL,
    empreinte_portee text NOT NULL,
    largeur_native integer NOT NULL,
    hauteur_native integer NOT NULL,
    verifie_at timestamptz NOT NULL DEFAULT now(),
    verifie_by text NOT NULL,
    origine text NOT NULL,
    FOREIGN KEY (revision_id, representation_id)
        REFERENCES implantation.revision (id, representation_id) ON DELETE RESTRICT,
    FOREIGN KEY (revision_id, calque_client_key)
        REFERENCES implantation.calque (revision_id, client_key) ON DELETE RESTRICT,
    CONSTRAINT verification_origine CHECK (origine = 'verification_explicite'),
    CONSTRAINT verification_portee CHECK (empreinte_portee = 'fichier_disponible'),
    CONSTRAINT verification_empreinte CHECK (empreinte_sha256 ~ '^[0-9a-f]{64}$'),
    CONSTRAINT verification_dimensions CHECK (largeur_native > 0 AND hauteur_native > 0),
    UNIQUE (revision_id, calque_client_key, empreinte_sha256)
);

CREATE TABLE implantation.restitution_composition (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    composition_id bigint NOT NULL,
    feuille_id bigint NOT NULL,
    affaire_rst_id bigint NOT NULL,
    sujet_kind text NOT NULL,
    contrat_version smallint NOT NULL,
    profil_id text NOT NULL,
    profil_version text NOT NULL,
    validation_cle text NOT NULL,
    etat text NOT NULL DEFAULT 'figee',
    figee_at timestamptz NOT NULL DEFAULT now(),
    figee_by text NOT NULL,
    UNIQUE (validation_cle),
    FOREIGN KEY (composition_id) REFERENCES implantation.composition (id) ON DELETE RESTRICT,
    FOREIGN KEY (feuille_id) REFERENCES core.feuilles_terrain (id) ON DELETE RESTRICT,
    FOREIGN KEY (affaire_rst_id) REFERENCES core.affaires_rst (id) ON DELETE RESTRICT,
    CONSTRAINT restitution_composition_figee CHECK (etat = 'figee' AND sujet_kind = 'feuille')
);

CREATE CONSTRAINT TRIGGER restitution_ressources
    AFTER INSERT ON implantation.restitution_composition
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION implantation.restitution_ressources_presentes();

CREATE TRIGGER restitution_composition_immuable
    BEFORE UPDATE OR DELETE ON implantation.restitution_composition
    FOR EACH ROW EXECUTE FUNCTION implantation.refuser_mutation_figee();

CREATE TABLE implantation.restitution_vue (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    restitution_composition_id bigint NOT NULL,
    vue_source_id bigint NOT NULL,
    feuille_id bigint NOT NULL,
    affaire_rst_id bigint NOT NULL,
    ordre integer NOT NULL,
    nom text NOT NULL,
    referentiel_id bigint NOT NULL,
    representation_id bigint NOT NULL,
    revision_id bigint NOT NULL,
    profil_id text NOT NULL,
    profil_version text NOT NULL,
    orientation text NOT NULL,
    page_largeur_mm numeric NOT NULL,
    page_hauteur_mm numeric NOT NULL,
    zone_nominale_largeur_mm numeric NOT NULL,
    zone_nominale_hauteur_mm numeric NOT NULL,
    zone_largeur_mm numeric NOT NULL,
    zone_hauteur_mm numeric NOT NULL,
    cadre_largeur_mm numeric NOT NULL,
    cadre_hauteur_mm numeric NOT NULL,
    legende_mode text NOT NULL,
    legende_espacement_mm numeric NOT NULL,
    legende_hauteur_mm numeric NOT NULL,
    legende_interligne_mm numeric NOT NULL DEFAULT 0,
    legende_gouttiere_mm numeric NOT NULL DEFAULT 0,
    legende_espacement_symbole_mm numeric NOT NULL DEFAULT 0,
    legende_hauteur_ligne_mm numeric NOT NULL,
    legende_hauteur_entree_min_mm numeric NOT NULL DEFAULT 0,
    legende_police text NOT NULL DEFAULT '',
    legende_corps_pt numeric,
    centre_x double precision NOT NULL,
    centre_y double precision NOT NULL,
    facteur_projection double precision NOT NULL,
    unite_facteur text NOT NULL,
    rotation_presentation_deg double precision NOT NULL,
    calibration_factor double precision,
    moteur_version text NOT NULL,
    catalogue_version text NOT NULL,
    UNIQUE (restitution_composition_id, ordre),
    UNIQUE (id, revision_id),
    FOREIGN KEY (restitution_composition_id)
        REFERENCES implantation.restitution_composition (id) ON DELETE RESTRICT,
    FOREIGN KEY (representation_id, referentiel_id, affaire_rst_id)
        REFERENCES implantation.representation (id, referentiel_id, affaire_rst_id) ON DELETE RESTRICT,
    FOREIGN KEY (revision_id, representation_id)
        REFERENCES implantation.revision (id, representation_id) ON DELETE RESTRICT,
    CONSTRAINT restitution_vue_mesures CHECK (
        page_largeur_mm > 0 AND page_hauteur_mm > 0
        AND zone_nominale_largeur_mm > 0 AND zone_nominale_hauteur_mm > 0
        AND zone_largeur_mm > 0 AND zone_hauteur_mm > 0
        AND cadre_largeur_mm > 0 AND cadre_hauteur_mm > 0
        AND cadre_largeur_mm <= zone_largeur_mm AND cadre_hauteur_mm <= zone_hauteur_mm
        AND legende_espacement_mm >= 0 AND legende_hauteur_mm >= 0
        AND legende_interligne_mm >= 0 AND legende_gouttiere_mm >= 0
        AND legende_espacement_symbole_mm >= 0 AND legende_hauteur_ligne_mm > 0
        AND legende_hauteur_entree_min_mm >= 0
        AND (legende_corps_pt IS NULL OR legende_corps_pt > 0)
        AND facteur_projection > 0 AND facteur_projection <= 1e6
        AND unite_facteur = 'mm_par_unite_referentiel'
        AND rotation_presentation_deg BETWEEN -180 AND 180
        AND orientation IN ('portrait', 'paysage')
        AND legende_mode IN ('reservee', 'calculee')
        AND centre_x <> 'NaN'::float8 AND centre_y <> 'NaN'::float8
        AND abs(centre_x) <= 1e12 AND abs(centre_y) <= 1e12
    )
);

CREATE TRIGGER restitution_vue_immuable
    BEFORE UPDATE OR DELETE ON implantation.restitution_vue
    FOR EACH ROW EXECUTE FUNCTION implantation.refuser_mutation_figee();

CREATE TABLE implantation.restitution_vue_point (
    vue_id bigint NOT NULL,
    point_id bigint,
    identification text NOT NULL,
    identification_metier text NOT NULL DEFAULT '',
    x double precision NOT NULL,
    y double precision NOT NULL,
    symbole text NOT NULL,
    couleur text NOT NULL,
    couleur_contour text,
    couleur_remplissage text,
    couleur_texte text,
    remplissage boolean,
    etat text NOT NULL,
    taille numeric NOT NULL,
    epaisseur numeric NOT NULL,
    rotation numeric NOT NULL,
    libelle_visible boolean NOT NULL,
    taille_texte numeric NOT NULL,
    position_libelle text NOT NULL,
    decalage_libelle numeric NOT NULL,
    rotation_texte numeric NOT NULL,
    taille_rapport numeric,
    epaisseur_rapport numeric,
    taille_texte_rapport numeric,
    decalage_libelle_rapport numeric,
    PRIMARY KEY (vue_id, identification),
    FOREIGN KEY (vue_id) REFERENCES implantation.restitution_vue (id) ON DELETE RESTRICT,
    CONSTRAINT restitution_point_graphique CHECK (
        couleur ~ '^#[0-9A-Fa-f]{6}$'
        AND (couleur_contour IS NULL OR couleur_contour ~ '^#[0-9A-Fa-f]{6}$')
        AND (couleur_remplissage IS NULL OR couleur_remplissage ~ '^#[0-9A-Fa-f]{6}$')
        AND (couleur_texte IS NULL OR couleur_texte ~ '^#[0-9A-Fa-f]{6}$')
        AND etat IN ('previsionnel', 'realise')
        AND taille BETWEEN 8 AND 48
        AND epaisseur BETWEEN 1 AND 4
        AND rotation BETWEEN -180 AND 180
        AND taille_texte BETWEEN 8 AND 24
        AND position_libelle IN ('nord', 'nord-est', 'est', 'sud-est', 'sud', 'sud-ouest', 'ouest', 'nord-ouest')
        AND decalage_libelle BETWEEN 0 AND 24
        AND rotation_texte BETWEEN -180 AND 180
        AND (taille_rapport IS NULL OR (taille_rapport > 0 AND taille_rapport <= 40))
        AND (epaisseur_rapport IS NULL OR (epaisseur_rapport > 0 AND epaisseur_rapport <= 2))
        AND (taille_texte_rapport IS NULL OR (taille_texte_rapport >= 4 AND taille_texte_rapport <= 24))
        AND (decalage_libelle_rapport IS NULL OR (decalage_libelle_rapport >= 0 AND decalage_libelle_rapport <= 20))
        AND x <> 'NaN'::float8 AND y <> 'NaN'::float8
        AND abs(x) <= 1e12 AND abs(y) <= 1e12
    )
);

CREATE TRIGGER restitution_vue_point_immuable
    BEFORE UPDATE OR DELETE ON implantation.restitution_vue_point
    FOR EACH ROW EXECUTE FUNCTION implantation.refuser_mutation_figee();

CREATE TABLE implantation.restitution_vue_annotation (
    vue_id bigint NOT NULL,
    ordre integer NOT NULL,
    kind text NOT NULL,
    contenu text NOT NULL,
    PRIMARY KEY (vue_id, ordre),
    FOREIGN KEY (vue_id) REFERENCES implantation.restitution_vue (id) ON DELETE RESTRICT
);

CREATE TABLE implantation.restitution_vue_legende (
    vue_id bigint NOT NULL,
    ordre integer NOT NULL,
    symbole text NOT NULL,
    couleur text NOT NULL,
    couleur_contour text,
    couleur_remplissage text,
    remplissage boolean,
    etat text NOT NULL,
    epaisseur numeric NOT NULL,
    signification text NOT NULL,
    PRIMARY KEY (vue_id, ordre),
    FOREIGN KEY (vue_id) REFERENCES implantation.restitution_vue (id) ON DELETE RESTRICT
);

CREATE TABLE implantation.restitution_vue_ressource (
    vue_id bigint NOT NULL,
    revision_id bigint NOT NULL,
    calque_client_key text NOT NULL,
    empreinte_sha256 text NOT NULL,
    empreinte_portee text NOT NULL,
    source_path text NOT NULL DEFAULT '',
    largeur_native integer NOT NULL,
    hauteur_native integer NOT NULL,
    PRIMARY KEY (vue_id, calque_client_key),
    FOREIGN KEY (vue_id, revision_id) REFERENCES implantation.restitution_vue (id, revision_id) ON DELETE RESTRICT,
    FOREIGN KEY (revision_id, calque_client_key)
        REFERENCES implantation.calque (revision_id, client_key) ON DELETE RESTRICT,
    CONSTRAINT restitution_ressource_empreinte CHECK (empreinte_sha256 ~ '^[0-9a-f]{64}$'),
    CONSTRAINT restitution_ressource_portee CHECK (empreinte_portee IN ('publication', 'fichier_disponible')),
    CONSTRAINT restitution_ressource_dimensions CHECK (largeur_native > 0 AND hauteur_native > 0)
);

CREATE TRIGGER restitution_vue_ressource_immuable
    BEFORE UPDATE OR DELETE ON implantation.restitution_vue_ressource
    FOR EACH ROW EXECUTE FUNCTION implantation.refuser_mutation_figee();
```

L'enregistrement d'un brouillon compare `write_version`. Un conflit de version n'écrit rien.
`validation_cle` empêche un second figement de la même révision documentaire.
La clé primaire d'un point copié est son identification, pas le point vivant.
Les implantations de travail peuvent changer ou disparaître du contexte courant. Les lignes `restitution_*` déjà écrites ne changent pas.

`zone_largeur_mm` et `zone_hauteur_mm` sont la zone effective enregistrée. `zone_nominale_*` conserve le profil et ne sert pas à recalculer le cadre. Les réservations ne sont pas des colonnes déduites.

PMT08 doit encore transmettre, à chaque préparation, la zone effective réellement disponible, puis confirmer en recette la légende Century Gothic. La transaction documentaire qui fige plusieurs vues reste à coordonner. La mesure provisoire des textes devra être remplacée par une mesure de la police utilisée.
