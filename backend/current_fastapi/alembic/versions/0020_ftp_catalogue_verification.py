"""Catalogue technique FTP et brouillon de vérification.

Révision additive. Elle part de 0017, déjà appliquée, et reste une tête
distincte de 0018_signature_pin et 0019_implantation_assemblages.
0015, 0016 et 0017 ne sont pas réécrites.

Le catalogue initial est une donnée de référence. Le chargement ignore
un code déjà présent et ne réécrit pas sa signification. Aucune
conversion n'est insérée. Aucun résultat publié n'est modifié.

Le retour arrière est refusé dès qu'une famille de référence existe.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0020_ftp_catalogue_verification"
down_revision: str | Sequence[str] | None = "0017_ftp_extraction_documentaire"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE = r"""
ALTER TABLE referentiel.parametre
    ADD COLUMN type_donnee text NOT NULL DEFAULT 'numerique',
    ADD COLUMN unite_reference text NOT NULL DEFAULT '',
    ADD COLUMN actif boolean NOT NULL DEFAULT true;
ALTER TABLE referentiel.parametre
    ADD CONSTRAINT parametre_type_donnee_check
    CHECK (type_donnee IN ('numerique', 'texte', 'classification', 'booleen', 'intervalle', 'serie'));

ALTER TABLE referentiel.produit
    ADD COLUMN origine_recyclee boolean NOT NULL DEFAULT false;

ALTER TABLE referentiel.parametre_synonyme
    ADD COLUMN famille_id bigint REFERENCES referentiel.famille (id) ON DELETE RESTRICT,
    ADD COLUMN categorie_id bigint REFERENCES referentiel.categorie (id) ON DELETE RESTRICT,
    ADD COLUMN unite_id bigint REFERENCES referentiel.unite (id) ON DELETE RESTRICT,
    ADD COLUMN methode text NOT NULL DEFAULT '';
ALTER TABLE referentiel.parametre_synonyme
    DROP CONSTRAINT parametre_synonyme_parametre_id_libelle_key;
CREATE UNIQUE INDEX parametre_synonyme_contexte_uq
    ON referentiel.parametre_synonyme (parametre_id, libelle, famille_id, categorie_id, methode)
    NULLS NOT DISTINCT;

CREATE TABLE referentiel.parametre_unite (
    parametre_id bigint NOT NULL REFERENCES referentiel.parametre (id) ON DELETE RESTRICT,
    unite_id bigint NOT NULL REFERENCES referentiel.unite (id) ON DELETE RESTRICT,
    est_reference boolean NOT NULL DEFAULT false,
    PRIMARY KEY (parametre_id, unite_id)
);

CREATE TABLE referentiel.parametre_categorie (
    parametre_id bigint NOT NULL REFERENCES referentiel.parametre (id) ON DELETE RESTRICT,
    categorie_id bigint NOT NULL REFERENCES referentiel.categorie (id) ON DELETE RESTRICT,
    PRIMARY KEY (parametre_id, categorie_id)
);

CREATE TABLE referentiel.verification_brouillon (
    extraction_id bigint PRIMARY KEY REFERENCES referentiel.extraction (id) ON DELETE RESTRICT,
    revision_id bigint NOT NULL REFERENCES referentiel.revision_documentaire (id) ON DELETE RESTRICT,
    auteur text NOT NULL,
    enregistre_le timestamptz NOT NULL DEFAULT now(),
    contenu jsonb NOT NULL,
    CHECK (btrim(auteur) <> '')
);
"""

DOWNGRADE = r"""
DO $$
DECLARE
    total bigint;
BEGIN
    SELECT count(*) INTO total FROM referentiel.famille;
    IF total > 0 THEN
        RAISE EXCEPTION '0020_ftp_catalogue_verification contient le catalogue. Restaurer la sauvegarde verifiee.';
    END IF;
END $$;
DROP TABLE referentiel.verification_brouillon;
DROP TABLE referentiel.parametre_categorie;
DROP TABLE referentiel.parametre_unite;
DROP INDEX referentiel.parametre_synonyme_contexte_uq;
ALTER TABLE referentiel.parametre_synonyme
    DROP COLUMN famille_id,
    DROP COLUMN categorie_id,
    DROP COLUMN unite_id,
    DROP COLUMN methode;
ALTER TABLE referentiel.parametre_synonyme
    ADD CONSTRAINT parametre_synonyme_parametre_id_libelle_key UNIQUE (parametre_id, libelle);
ALTER TABLE referentiel.produit DROP COLUMN origine_recyclee;
ALTER TABLE referentiel.parametre DROP CONSTRAINT parametre_type_donnee_check;
ALTER TABLE referentiel.parametre
    DROP COLUMN type_donnee,
    DROP COLUMN unite_reference,
    DROP COLUMN actif;
"""


def upgrade() -> None:
    op.execute(UPGRADE)
    from app.services.ftp_catalogue_store import seed_reference

    seed_reference(op.get_bind())


def downgrade() -> None:
    op.execute(DOWNGRADE)
