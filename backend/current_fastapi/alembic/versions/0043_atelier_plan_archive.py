"""Archivage des plans spécifiques de l'atelier V18.7.

Parent : 0040_pmt_relationnel (tête officielle).
0041 est réservé par ARCH01 (0041_pmt_finalisation).
0042 est réservé par ARCH-TEMPS (0042_arch_temps, parent 0041).
IMP12 ne fusionne pas ces têtes d'autres chantiers.

Ne pas appliquer sur ralab5_beta depuis la session IMP12.
Le retour arrière est refusé : restaurer la sauvegarde locale.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0043_atelier_plan_archive"
down_revision: str | Sequence[str] | None = "0040_pmt_relationnel"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ARCHIVE_SQL = (
    """
    ALTER TABLE atelier.plan
        ADD COLUMN archive boolean NOT NULL DEFAULT false,
        ADD COLUMN archived_at timestamptz,
        ADD COLUMN archived_by text
    """,
    """
    ALTER TABLE atelier.plan
        ADD CONSTRAINT plan_archive_general
        CHECK (NOT (kind = 'general' AND archive))
    """,
    """
    ALTER TABLE atelier.plan
        ADD CONSTRAINT plan_archive_dates
        CHECK (
            (archive = false AND archived_at IS NULL AND archived_by IS NULL)
            OR (archive = true AND archived_at IS NOT NULL AND archived_by IS NOT NULL)
        )
    """,
    """
    CREATE INDEX plan_espace_archive
        ON atelier.plan (espace_id, archive)
    """,
)


def upgrade() -> None:
    for statement in ARCHIVE_SQL:
        op.execute(statement)


def downgrade() -> None:
    raise RuntimeError(
        "Pas de downgrade Alembic : restaurer la sauvegarde locale "
        "prise avant 0043_atelier_plan_archive."
    )
