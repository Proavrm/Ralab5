"""Rattachement d'une implantation à une révision publiée et plan général.

Les lignes existantes restent sans révision. Aucune révision n'est déduite
de la date de création. Le retour arrière est refusé.
"""

POINT_REVISION = """
ALTER TABLE implantation.point
    ADD COLUMN IF NOT EXISTS revision_id bigint
"""

POINT_REVISION_INDEX = """
CREATE INDEX IF NOT EXISTS point_revision_id ON implantation.point (revision_id)
"""

POINT_REVISION_FK = """
ALTER TABLE implantation.point DROP CONSTRAINT IF EXISTS point_revision_fk
"""

POINT_REVISION_FK_CREATE = """
ALTER TABLE implantation.point
    ADD CONSTRAINT point_revision_fk
    FOREIGN KEY (revision_id) REFERENCES implantation.revision (id) ON DELETE RESTRICT
"""

REPRESENTATION_AFFAIRE = """
CREATE UNIQUE INDEX IF NOT EXISTS representation_id_affaire
    ON implantation.representation (id, affaire_rst_id)
"""

PLAN_GENERAL = """
CREATE TABLE IF NOT EXISTS implantation.plan_general (
    affaire_rst_id bigint PRIMARY KEY REFERENCES core.affaires_rst (id) ON DELETE RESTRICT,
    representation_id bigint NOT NULL,
    revision_id bigint NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    created_by text NOT NULL,
    updated_by text NOT NULL,
    FOREIGN KEY (revision_id, representation_id)
        REFERENCES implantation.revision (id, representation_id) ON DELETE RESTRICT,
    FOREIGN KEY (representation_id, affaire_rst_id)
        REFERENCES implantation.representation (id, affaire_rst_id) ON DELETE RESTRICT
)
"""

POINT_REVISION_FUNCTION = """
CREATE OR REPLACE FUNCTION implantation.point_revision_compatible()
RETURNS trigger LANGUAGE plpgsql AS $imp$
DECLARE
    rev_etat text;
    rev_referentiel bigint;
    rev_affaire bigint;
BEGIN
    IF NEW.revision_id IS NULL THEN
        RETURN NEW;
    END IF;
    SELECT revision.etat, representation.referentiel_id, representation.affaire_rst_id
      INTO rev_etat, rev_referentiel, rev_affaire
    FROM implantation.revision AS revision
    JOIN implantation.representation AS representation
      ON representation.id = revision.representation_id
    WHERE revision.id = NEW.revision_id;
    IF rev_etat IS DISTINCT FROM 'publiee'
       OR rev_referentiel IS DISTINCT FROM NEW.referentiel_id
       OR rev_affaire IS DISTINCT FROM NEW.affaire_rst_id THEN
        RAISE EXCEPTION 'revision incompatible' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$imp$
"""

POINT_REVISION_TRIGGER_DROP = """
DROP TRIGGER IF EXISTS point_revision_compatible ON implantation.point
"""

POINT_REVISION_TRIGGER = """
CREATE TRIGGER point_revision_compatible
    BEFORE INSERT OR UPDATE OF revision_id ON implantation.point
    FOR EACH ROW EXECUTE FUNCTION implantation.point_revision_compatible()
"""

REVISION_GUARD_FUNCTION = """
CREATE OR REPLACE FUNCTION implantation.revision_publiee_protegee()
RETURNS trigger LANGUAGE plpgsql AS $imp$
BEGIN
    IF OLD.etat = 'publiee' AND NEW.etat IS DISTINCT FROM 'publiee' THEN
        IF EXISTS (SELECT 1 FROM implantation.point WHERE revision_id = OLD.id)
           OR EXISTS (SELECT 1 FROM implantation.plan_general WHERE revision_id = OLD.id) THEN
            RAISE EXCEPTION 'revision publiee rattachee' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$imp$
"""

REVISION_GUARD_TRIGGER_DROP = """
DROP TRIGGER IF EXISTS revision_publiee_protegee ON implantation.revision
"""

REVISION_GUARD_TRIGGER = """
CREATE TRIGGER revision_publiee_protegee
    BEFORE UPDATE OF etat ON implantation.revision
    FOR EACH ROW EXECUTE FUNCTION implantation.revision_publiee_protegee()
"""

PLAN_FUNCTION = """
CREATE OR REPLACE FUNCTION implantation.plan_general_publie()
RETURNS trigger LANGUAGE plpgsql AS $imp$
DECLARE
    rev_etat text;
    rev_representation bigint;
    rep_affaire bigint;
BEGIN
    SELECT revision.etat, revision.representation_id, representation.affaire_rst_id
      INTO rev_etat, rev_representation, rep_affaire
    FROM implantation.revision AS revision
    JOIN implantation.representation AS representation
      ON representation.id = revision.representation_id
    WHERE revision.id = NEW.revision_id;
    IF rev_etat IS DISTINCT FROM 'publiee'
       OR rev_representation IS DISTINCT FROM NEW.representation_id
       OR rep_affaire IS DISTINCT FROM NEW.affaire_rst_id THEN
        RAISE EXCEPTION 'plan general incompatible' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$imp$
"""

PLAN_TRIGGER_DROP = """
DROP TRIGGER IF EXISTS plan_general_publie ON implantation.plan_general
"""

PLAN_TRIGGER = """
CREATE TRIGGER plan_general_publie
    BEFORE INSERT OR UPDATE OF representation_id, revision_id ON implantation.plan_general
    FOR EACH ROW EXECUTE FUNCTION implantation.plan_general_publie()
"""

REVISION_PLAN_STATEMENTS = (
    POINT_REVISION,
    POINT_REVISION_INDEX,
    POINT_REVISION_FK,
    POINT_REVISION_FK_CREATE,
    POINT_REVISION_FUNCTION,
    POINT_REVISION_TRIGGER_DROP,
    POINT_REVISION_TRIGGER,
    REVISION_GUARD_FUNCTION,
    REVISION_GUARD_TRIGGER_DROP,
    REVISION_GUARD_TRIGGER,
    REPRESENTATION_AFFAIRE,
    PLAN_GENERAL,
    PLAN_FUNCTION,
    PLAN_TRIGGER_DROP,
    PLAN_TRIGGER,
)
