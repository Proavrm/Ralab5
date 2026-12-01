"""Complète les références de production importées.

Révision additive. Elle part de 0022_ftp_organisations_sites et reste une
tête distincte de 0018_signature_pin et 0024_impl_graphic_props.
Les colonnes nouvelles sont vides : aucune caractéristique n'est déduite
et aucune FTP n'est créée.

Le retour arrière est refusé : restaurer la sauvegarde locale.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0025_ftp_catalogue_import"
down_revision: str | Sequence[str] | None = "0022_ftp_organisations_sites"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE referentiel.reference_production
            ADD COLUMN IF NOT EXISTS famille text NOT NULL DEFAULT '',
            ADD COLUMN IF NOT EXISTS categorie text NOT NULL DEFAULT '',
            ADD COLUMN IF NOT EXISTS taux_recyclage text NOT NULL DEFAULT '',
            ADD COLUMN IF NOT EXISTS complement text NOT NULL DEFAULT ''
        """
    )


def downgrade() -> None:
    raise RuntimeError(
        "Pas de downgrade Alembic : restaurer la sauvegarde locale "
        "si les colonnes de référence de production doivent disparaître."
    )
