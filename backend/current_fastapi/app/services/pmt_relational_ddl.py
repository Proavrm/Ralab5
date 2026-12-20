"""Tables relationnelles de la méthodologie PMT.

core.feuilles_terrain reste l'identité de la feuille.
core.pmt_fiche porte les données de fiche.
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

PMT_RELATIONAL_STATEMENTS = (PMT_FICHE_TABLE, PMT_TABLE, *PMT_INDEXES)
