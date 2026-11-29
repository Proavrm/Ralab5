"""Complète les métadonnées du dépôt documentaire FTP.

Revision ID: 0016_ftp_depot_documentaire
Revises: 0015_referentiel_ftp
Create Date: 2026-11-29

Évolution structurelle additive. Aucune transformation de données.
Aucune donnée de référence et aucun fichier. La base locale ne remplace
pas la base de production. Le stockage des originaux est une configuration
du serveur, distincte de cette révision.
Le retour arrière retire ces colonnes tant que les tables documentaires
sont vides. Dès qu'une ligne existe, le retour arrière est la sauvegarde.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0016_ftp_depot_documentaire"
down_revision: str | Sequence[str] | None = "0015_referentiel_ftp"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE = r"""
ALTER TABLE referentiel.document DROP CONSTRAINT document_origine_check;
ALTER TABLE referentiel.document ADD CONSTRAINT document_origine_check
    CHECK (origine IN ('interne', 'externe', 'collaboration', 'inconnue'));
ALTER TABLE referentiel.document ADD COLUMN diffusion text NOT NULL DEFAULT '';
ALTER TABLE referentiel.document ADD COLUMN famille_id bigint
    REFERENCES referentiel.famille (id) ON DELETE RESTRICT;
ALTER TABLE referentiel.document ADD CONSTRAINT document_confidentialite_check
    CHECK (confidentialite IN ('interne', 'restreint', 'confidentiel'));

ALTER TABLE referentiel.revision_documentaire
    ADD COLUMN nom_original text NOT NULL DEFAULT '',
    ADD COLUMN type_mime text NOT NULL DEFAULT '',
    ADD COLUMN taille_octets bigint NOT NULL DEFAULT 0,
    ADD COLUMN depose_par text NOT NULL DEFAULT '',
    ADD COLUMN indice_texte text NOT NULL DEFAULT '';
ALTER TABLE referentiel.revision_documentaire
    ADD CONSTRAINT revision_documentaire_taille_octets_check CHECK (taille_octets >= 0);
"""

DOWNGRADE = r"""
DO $$
DECLARE
    total bigint;
BEGIN
    SELECT count(*) INTO total FROM referentiel.document;
    IF total > 0 THEN
        RAISE EXCEPTION '0016_ftp_depot_documentaire contient des donnees. Restaurer la sauvegarde verifiee.';
    END IF;
    SELECT count(*) INTO total FROM referentiel.revision_documentaire;
    IF total > 0 THEN
        RAISE EXCEPTION '0016_ftp_depot_documentaire contient des donnees. Restaurer la sauvegarde verifiee.';
    END IF;
END $$;

ALTER TABLE referentiel.revision_documentaire DROP CONSTRAINT revision_documentaire_taille_octets_check;
ALTER TABLE referentiel.revision_documentaire
    DROP COLUMN nom_original,
    DROP COLUMN type_mime,
    DROP COLUMN taille_octets,
    DROP COLUMN depose_par,
    DROP COLUMN indice_texte;
ALTER TABLE referentiel.document DROP CONSTRAINT document_confidentialite_check;
ALTER TABLE referentiel.document DROP COLUMN famille_id;
ALTER TABLE referentiel.document DROP COLUMN diffusion;
ALTER TABLE referentiel.document DROP CONSTRAINT document_origine_check;
ALTER TABLE referentiel.document ADD CONSTRAINT document_origine_check
    CHECK (origine IN ('interne', 'externe'));
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
