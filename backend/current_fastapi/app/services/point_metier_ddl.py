"""Compteur permanent des points métier, par affaire et par méthodologie.

La table vit dans le schéma core. L'initialisation retient le plus grand
numéro encore présent sur les feuilles, pour chaque méthodologie. Elle ne
réécrit aucun libellé. Un doublon déjà enregistré reste en place. Un numéro
supprimé avant l'existence du compteur ne peut pas être retrouvé.
"""

NUMEROTATION_TABLE = """
CREATE TABLE IF NOT EXISTS core.numerotation_point_metier (
    affaire_id bigint NOT NULL,
    methode text NOT NULL,
    dernier_numero integer NOT NULL DEFAULT 0,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (affaire_id, methode),
    CONSTRAINT numerotation_point_metier_numero_positif CHECK (dernier_numero >= 0),
    CONSTRAINT numerotation_point_metier_methode CHECK (methode ~ '^[A-Z0-9]+$')
)
"""

NUMEROTATION_SEED = """
DO $$
DECLARE
    feuille record;
    payload jsonb;
    item jsonb;
    numero integer;
    affaire bigint;
    methode text;
    courant integer;
    libelle text;
BEGIN
    FOR feuille IN
        SELECT
            f.resultats_json,
            upper(f.code_feuille) AS methode,
            COALESCE(df.affaire_rst_id, di.affaire_rst_id) AS affaire_id
        FROM core.feuilles_terrain AS f
        LEFT JOIN core.demandes AS df ON df.id = f.demande_id
        LEFT JOIN core.interventions AS i ON i.id = f.intervention_id
        LEFT JOIN core.demandes AS di ON di.id = i.demande_id
    LOOP
        affaire := feuille.affaire_id;
        methode := feuille.methode;
        IF affaire IS NULL OR methode IS NULL OR methode !~ '^[A-Z0-9]+$' THEN
            CONTINUE;
        END IF;
        BEGIN
            payload := feuille.resultats_json::jsonb;
        EXCEPTION WHEN others THEN
            CONTINUE;
        END;
        FOR item IN
            SELECT value
            FROM jsonb_array_elements(
                CASE
                    WHEN jsonb_typeof(payload -> 'points_rows') = 'array' THEN payload -> 'points_rows'
                    ELSE '[]'::jsonb
                END
                ||
                CASE
                    WHEN jsonb_typeof(payload -> 'points') = 'array' THEN payload -> 'points'
                    ELSE '[]'::jsonb
                END
            )
        LOOP
            libelle := COALESCE(item ->> 'point', item ->> 'point_no', '');
            numero := CASE
                WHEN coalesce(item ->> 'numero_permanent', '') ~ '^[0-9]+$'
                    THEN (item ->> 'numero_permanent')::integer
                WHEN libelle ~* '^[A-Z]+-[A-Z]+[0-9]+-P[0-9]+$'
                    THEN substring(libelle from '([0-9]+)$')::integer
                WHEN libelle ~* '^[A-Z]*[0-9]+$'
                    THEN substring(libelle from '([0-9]+)$')::integer
                ELSE NULL
            END;
            IF numero IS NULL OR numero < 1 THEN
                CONTINUE;
            END IF;
            SELECT dernier_numero INTO courant
            FROM core.numerotation_point_metier
            WHERE affaire_id = affaire AND core.numerotation_point_metier.methode = feuille.methode;
            IF NOT FOUND THEN
                INSERT INTO core.numerotation_point_metier (affaire_id, methode, dernier_numero)
                VALUES (affaire, methode, numero);
            ELSIF numero > courant THEN
                UPDATE core.numerotation_point_metier
                SET dernier_numero = numero, updated_at = now()
                WHERE affaire_id = affaire AND core.numerotation_point_metier.methode = feuille.methode;
            END IF;
        END LOOP;
    END LOOP;
    IF to_regclass('core.points_terrain') IS NOT NULL THEN
        FOR feuille IN
            SELECT
                pt.point_code AS code_point,
                upper(f.code_feuille) AS methode,
                COALESCE(df.affaire_rst_id, di.affaire_rst_id) AS affaire_id
            FROM core.points_terrain AS pt
            JOIN core.feuilles_terrain AS f ON f.serie_id = pt.serie_id
            LEFT JOIN core.demandes AS df ON df.id = f.demande_id
            LEFT JOIN core.interventions AS i ON i.id = f.intervention_id
            LEFT JOIN core.demandes AS di ON di.id = i.demande_id
            WHERE pt.serie_id IS NOT NULL
              AND (
                SELECT count(DISTINCT upper(f2.code_feuille))
                FROM core.feuilles_terrain AS f2
                WHERE f2.serie_id = pt.serie_id
              ) = 1
            UNION ALL
            SELECT
                pt.point_code AS code_point,
                upper(f.code_feuille) AS methode,
                COALESCE(df.affaire_rst_id, di.affaire_rst_id) AS affaire_id
            FROM core.points_terrain AS pt
            JOIN core.feuilles_terrain AS f ON f.intervention_id = pt.intervention_id
            LEFT JOIN core.demandes AS df ON df.id = f.demande_id
            LEFT JOIN core.interventions AS i ON i.id = f.intervention_id
            LEFT JOIN core.demandes AS di ON di.id = i.demande_id
            WHERE pt.serie_id IS NULL
              AND pt.intervention_id IS NOT NULL
              AND (
                SELECT count(DISTINCT upper(f2.code_feuille))
                FROM core.feuilles_terrain AS f2
                WHERE f2.intervention_id = pt.intervention_id
              ) = 1
        LOOP
            affaire := feuille.affaire_id;
            methode := feuille.methode;
            libelle := COALESCE(feuille.code_point, '');
            IF affaire IS NULL OR methode IS NULL OR methode !~ '^[A-Z0-9]+$' THEN
                CONTINUE;
            END IF;
            numero := CASE
                WHEN libelle ~* '^[A-Z]+-[A-Z]+[0-9]+-P[0-9]+$'
                    THEN substring(libelle from '([0-9]+)$')::integer
                WHEN libelle ~* '^[A-Z]*[0-9]+$'
                    THEN substring(libelle from '([0-9]+)$')::integer
                ELSE NULL
            END;
            IF numero IS NULL OR numero < 1 THEN
                CONTINUE;
            END IF;
            SELECT dernier_numero INTO courant
            FROM core.numerotation_point_metier
            WHERE affaire_id = affaire AND core.numerotation_point_metier.methode = feuille.methode;
            IF NOT FOUND THEN
                INSERT INTO core.numerotation_point_metier (affaire_id, methode, dernier_numero)
                VALUES (affaire, methode, numero);
            ELSIF numero > courant THEN
                UPDATE core.numerotation_point_metier
                SET dernier_numero = numero, updated_at = now()
                WHERE affaire_id = affaire AND core.numerotation_point_metier.methode = feuille.methode;
            END IF;
        END LOOP;
    END IF;
END $$
"""

NUMEROTATION_STATEMENTS = (
    NUMEROTATION_TABLE,
    NUMEROTATION_SEED,
)


def install_point_metier_schema(conn) -> None:
    for statement in NUMEROTATION_STATEMENTS:
        conn.execute(statement)
