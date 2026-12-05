"""Informations générales d'un catalogue.

Révision additive. Elle part de 0034_ftp_dossier_documentaire.
La colonne naît vide. Aucune référence, FTP, organisation ou site
n'est réécrit. Les catalogues déjà importés ne reçoivent pas de FTP de base.

Le retour arrière est refusé : restaurer la sauvegarde locale.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0035_ftp_catalogue_informations"
down_revision: str | Sequence[str] | None = "0034_ftp_dossier_documentaire"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE referentiel.catalogue_production
            ADD COLUMN IF NOT EXISTS donnees_documentaires jsonb NOT NULL DEFAULT '{}'::jsonb
        """
    )


def downgrade() -> None:
    raise RuntimeError(
        "0035_ftp_catalogue_informations ne s'annule pas. Restaurer la sauvegarde locale vérifiée."
    )
