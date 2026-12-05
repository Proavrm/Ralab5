"""Libellé documentaire d'une référence, distinct du type retenu.

Révision additive. Elle part de 0032_ftp_disponibilite et reste une tête
distincte de 0018_signature_pin, 0028_core_point_metier et 0029_impl_spatial.

La colonne naît vide. Les catalogues, les FTP, les organisations et les
sites déjà enregistrés ne sont pas réécrits.

Le retour arrière est refusé : restaurer la sauvegarde locale.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0033_ftp_libelle_documentaire"
down_revision: str | Sequence[str] | None = "0032_ftp_disponibilite"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE referentiel.reference_production
            ADD COLUMN IF NOT EXISTS libelle_documentaire text NOT NULL DEFAULT ''
        """
    )


def downgrade() -> None:
    raise RuntimeError(
        "0033_ftp_libelle_documentaire ne s'annule pas. Restaurer la sauvegarde locale."
    )
