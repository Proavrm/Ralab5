"""Compteur permanent des interventions par année et laboratoire."""

NUMEROTATION_TABLE = """
CREATE TABLE IF NOT EXISTS core.numerotation_intervention (
    annee integer NOT NULL,
    labo_code text NOT NULL,
    dernier_numero integer NOT NULL DEFAULT 0,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (annee, labo_code),
    CONSTRAINT numerotation_intervention_numero_positif CHECK (dernier_numero >= 0),
    CONSTRAINT numerotation_intervention_labo CHECK (labo_code ~ '^[A-Z0-9]+$')
)
"""

NUMEROTATION_SEED = """
INSERT INTO core.numerotation_intervention (annee, labo_code, dernier_numero)
SELECT parsed.annee, parsed.labo_code, MAX(parsed.numero)
FROM (
    SELECT
        CAST(substring(reference from '^([0-9]{4})-') AS integer) AS annee,
        substring(reference from '^[0-9]{4}-([A-Z0-9]+)-INT') AS labo_code,
        CAST(substring(reference from 'INT([0-9]+)$') AS integer) AS numero
    FROM core.interventions
    WHERE reference ~ '^[0-9]{4}-[A-Z0-9]+-INT[0-9]+$'
    UNION ALL
    SELECT
        CAST(substring(reference from '^([0-9]{4})-') AS integer) AS annee,
        substring(reference from '^[0-9]{4}-([A-Z0-9]+)-INT') AS labo_code,
        CAST(substring(reference from 'INT([0-9]+)$') AS integer) AS numero
    FROM core.interventions_legacy
    WHERE reference ~ '^[0-9]{4}-[A-Z0-9]+-INT[0-9]+$'
) AS parsed
WHERE parsed.annee IS NOT NULL
  AND parsed.labo_code IS NOT NULL
  AND parsed.numero IS NOT NULL
GROUP BY parsed.annee, parsed.labo_code
ON CONFLICT (annee, labo_code)
DO UPDATE SET
    dernier_numero = GREATEST(
        core.numerotation_intervention.dernier_numero,
        EXCLUDED.dernier_numero
    ),
    updated_at = now()
"""

NUMEROTATION_STATEMENTS = (NUMEROTATION_TABLE, NUMEROTATION_SEED)
