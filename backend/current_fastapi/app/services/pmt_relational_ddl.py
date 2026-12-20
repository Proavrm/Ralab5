"""Tables relationnelles de la méthodologie PMT.

core.feuilles_terrain reste l'identité de la feuille.
core.pmt_fiche porte les données de fiche, une surface par feuille.
core.pmt porte une ligne par point de mesure.
"""

PMT_FICHE_TABLE = """
CREATE TABLE IF NOT EXISTS core.pmt_fiche (
    feuille_id bigint PRIMARY KEY REFERENCES core.feuilles_terrain(id) ON DELETE CASCADE,
    section_controlee text NOT NULL DEFAULT '',
    partie_ouvrage text NOT NULL DEFAULT '',
    description_visuelle text NOT NULL DEFAULT '',
    conditions_meteo text NOT NULL DEFAULT '',
    ftp_stored_path text NOT NULL DEFAULT '',
    ftp_identifiant text NOT NULL DEFAULT '',
    ftp_version text NOT NULL DEFAULT '',
    ftp_designation text NOT NULL DEFAULT '',
    ftp_produit_id bigint,
    produit_controle text NOT NULL DEFAULT '',
    fabricant text NOT NULL DEFAULT '',
    lieu_fabrication text NOT NULL DEFAULT '',
    numero_formule text NOT NULL DEFAULT '',
    couche text NOT NULL DEFAULT '',
    epaisseur_couche_cm numeric,
    date_mise_en_oeuvre text NOT NULL DEFAULT '',
    atelier_mise_en_oeuvre text NOT NULL DEFAULT '',
    volume_commun_mm3 numeric,
    mode_acquisition text NOT NULL DEFAULT '',
    criteres jsonb NOT NULL DEFAULT '{}'::jsonb,
    criteria_pmt_min text NOT NULL DEFAULT '',
    conclusion text NOT NULL DEFAULT '',
    commentaires text NOT NULL DEFAULT '',
    date_prevue text NOT NULL DEFAULT '',
    date_fin_prevue text NOT NULL DEFAULT '',
    heure_debut text NOT NULL DEFAULT '',
    heure_fin text NOT NULL DEFAULT '',
    nb_points_prevus text NOT NULL DEFAULT '',
    instructions text NOT NULL DEFAULT '',
    profils_prevus text NOT NULL DEFAULT '',
    positions_prevues jsonb NOT NULL DEFAULT '[]'::jsonb,
    plan_uid text NOT NULL DEFAULT '',
    plan_reference text NOT NULL DEFAULT '',
    representation_id bigint,
    revision_id bigint,
    designation_enrobe text NOT NULL DEFAULT '',
    nature_revetement text NOT NULL DEFAULT '',
    type_enrobe text NOT NULL DEFAULT '',
    statistiques_historiques jsonb,
    ftp_lien jsonb,
    ftp_caracteristiques jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
)
"""

PMT_TABLE = """
CREATE TABLE IF NOT EXISTS core.pmt (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    feuille_id bigint NOT NULL REFERENCES core.pmt_fiche(feuille_id) ON DELETE CASCADE,
    numero_point integer NOT NULL,
    ordre integer NOT NULL,
    profil text NOT NULL DEFAULT '',
    position_g boolean NOT NULL DEFAULT false,
    position_a boolean NOT NULL DEFAULT false,
    position_d boolean NOT NULL DEFAULT false,
    observation text NOT NULL DEFAULT '',
    acquisition text NOT NULL DEFAULT '',
    d1_mm numeric,
    d2_mm numeric,
    d3_mm numeric,
    d4_mm numeric,
    d5_mm numeric,
    d6_mm numeric,
    d7_mm numeric,
    d8_mm numeric,
    d9_mm numeric,
    d10_mm numeric,
    diametre_moyen_saisi_mm numeric,
    diametre_moyen_mm numeric,
    volume_specifique_mm3 numeric,
    volume_utilise_mm3 numeric,
    pmt_saisie_mm numeric,
    pmt_mm numeric,
    provenance text NOT NULL DEFAULT '',
    moteur_version text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pmt_numero_positif CHECK (numero_point >= 1),
    CONSTRAINT pmt_feuille_numero UNIQUE (feuille_id, numero_point),
    CONSTRAINT pmt_feuille_ordre UNIQUE (feuille_id, ordre)
)
"""

PMT_INDEXES = (
    "CREATE INDEX IF NOT EXISTS pmt_feuille_ordre_idx ON core.pmt (feuille_id, ordre)",
    "CREATE INDEX IF NOT EXISTS pmt_numero_idx ON core.pmt (numero_point)",
)

PMT_FINALISATION_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS core.feuille_operateurs (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        feuille_id bigint NOT NULL REFERENCES core.feuilles_terrain(id) ON DELETE CASCADE,
        operateur_id text NOT NULL REFERENCES security.users(email),
        role text NOT NULL,
        ordre integer NOT NULL DEFAULT 1,
        CONSTRAINT feuille_operateurs_role CHECK (role IN ('realisation', 'prevu')),
        CONSTRAINT feuille_operateurs_unique UNIQUE (feuille_id, role, ordre),
        CONSTRAINT feuille_operateurs_identite UNIQUE (feuille_id, role, operateur_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS core.feuille_equipements (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        feuille_id bigint NOT NULL REFERENCES core.feuilles_terrain(id) ON DELETE CASCADE,
        equipment_id bigint REFERENCES core.qualite_equipment(id),
        role text NOT NULL,
        ordre integer NOT NULL DEFAULT 1,
        exterieur text NOT NULL DEFAULT '',
        CONSTRAINT feuille_equipements_role CHECK (role IN ('utilise', 'prevu')),
        CONSTRAINT feuille_equipements_unique UNIQUE (feuille_id, role, ordre),
        CONSTRAINT feuille_equipements_parc CHECK (equipment_id IS NOT NULL OR exterieur <> '')
    )
    """,
    "ALTER TABLE core.feuilles_terrain ADD COLUMN IF NOT EXISTS redacteur_email text NOT NULL DEFAULT ''",
    "ALTER TABLE core.feuilles_terrain ADD COLUMN IF NOT EXISTS redacteur_display_name text NOT NULL DEFAULT ''",
    "ALTER TABLE core.feuilles_terrain ADD COLUMN IF NOT EXISTS redacteur_designated_by text NOT NULL DEFAULT ''",
    "ALTER TABLE core.feuilles_terrain ADD COLUMN IF NOT EXISTS redacteur_designated_at text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS emplacement text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS criteria_source text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS criteria_definition text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS criteria_conformity_min_pct numeric",
    """
    ALTER TABLE core.pmt_fiche
        ALTER COLUMN criteria_conformity_min_pct DROP DEFAULT,
        ALTER COLUMN criteria_conformity_min_pct TYPE numeric
            USING NULLIF(replace(btrim(criteria_conformity_min_pct::text), ',', '.'), '')::numeric,
        ALTER COLUMN criteria_conformity_min_pct DROP NOT NULL
    """,
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS individuel_actif boolean NOT NULL DEFAULT false",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS individuel_pmt_min_mm numeric",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS individuel_source text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS individuel_reference text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS moyenne_actif boolean NOT NULL DEFAULT false",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS moyenne_pmt_moyenne_min_mm numeric",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS moyenne_source text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS moyenne_reference text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS statistique_actif boolean NOT NULL DEFAULT false",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS statistique_seuil_pmt_mm numeric",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS statistique_proportion_min_pct numeric",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS statistique_source text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS statistique_reference text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS position_prevue_g boolean NOT NULL DEFAULT false",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS position_prevue_a boolean NOT NULL DEFAULT false",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS position_prevue_d boolean NOT NULL DEFAULT false",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS ftp_version_id bigint",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS hist_nombre_mesures text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS hist_pourcentage_conformes text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS hist_profondeur_moyenne_mm text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS hist_interpretation text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS constat_etat_apparent text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS constat_description text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS constat_anomalies text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS nature_materiau text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS volume_materiau_texte text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS preparation_applied boolean NOT NULL DEFAULT false",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS evaluation text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS famille text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS indice text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS titre text NOT NULL DEFAULT ''",
    "ALTER TABLE core.pmt_fiche ADD COLUMN IF NOT EXISTS nature_donnees text NOT NULL DEFAULT ''",
    """
    ALTER TABLE core.pmt_fiche
        ALTER COLUMN nb_points_prevus DROP DEFAULT,
        ALTER COLUMN nb_points_prevus TYPE integer
            USING NULLIF(btrim(nb_points_prevus), '')::integer,
        ALTER COLUMN nb_points_prevus DROP NOT NULL
    """,
    "CREATE INDEX IF NOT EXISTS feuille_operateurs_feuille_idx ON core.feuille_operateurs (feuille_id, role)",
    "CREATE INDEX IF NOT EXISTS feuille_equipements_feuille_idx ON core.feuille_equipements (feuille_id, role)",
)

PMT_FK_STATEMENTS = (
    """
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'pmt_fiche_ftp_produit_id_fkey') THEN
            ALTER TABLE core.pmt_fiche
                ADD CONSTRAINT pmt_fiche_ftp_produit_id_fkey
                FOREIGN KEY (ftp_produit_id) REFERENCES referentiel.produit(id);
        END IF;
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'pmt_fiche_ftp_version_id_fkey') THEN
            ALTER TABLE core.pmt_fiche
                ADD CONSTRAINT pmt_fiche_ftp_version_id_fkey
                FOREIGN KEY (ftp_version_id) REFERENCES referentiel.version_technique(id);
        END IF;
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'pmt_fiche_representation_id_fkey') THEN
            ALTER TABLE core.pmt_fiche
                ADD CONSTRAINT pmt_fiche_representation_id_fkey
                FOREIGN KEY (representation_id) REFERENCES implantation.representation(id);
        END IF;
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'pmt_fiche_revision_id_fkey') THEN
            ALTER TABLE core.pmt_fiche
                ADD CONSTRAINT pmt_fiche_revision_id_fkey
                FOREIGN KEY (revision_id) REFERENCES implantation.revision(id);
        END IF;
    END $$;
    """,
)

PMT_JSONB_DROP_STATEMENTS = (
    "ALTER TABLE core.pmt_fiche DROP COLUMN IF EXISTS criteres",
    "ALTER TABLE core.pmt_fiche DROP COLUMN IF EXISTS positions_prevues",
    "ALTER TABLE core.pmt_fiche DROP COLUMN IF EXISTS statistiques_historiques",
    "ALTER TABLE core.pmt_fiche DROP COLUMN IF EXISTS ftp_lien",
    "ALTER TABLE core.pmt_fiche DROP COLUMN IF EXISTS ftp_caracteristiques",
)

PMT_RELATIONAL_STATEMENTS = (PMT_FICHE_TABLE, PMT_TABLE, *PMT_INDEXES)
