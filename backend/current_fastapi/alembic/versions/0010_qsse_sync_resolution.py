"""Décisions de rapprochement Excel : ignorer ou reporter une ligne.

Revision ID: 0010_qsse_sync_resolution
Revises: 0009_equipment_owner_correction
Create Date: 2026-11-26

N'ajoute aucune colonne. Une ligne ignorée ou reportée n'est pas une nouvelle FNC.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0010_qsse_sync_resolution"
down_revision: str | Sequence[str] | None = "0009_equipment_owner_correction"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE qsse.qsse_import_review_item DROP CONSTRAINT IF EXISTS qsse_import_review_resolution_chk"
    )
    op.execute(
        """
        ALTER TABLE qsse.qsse_import_review_item
        ADD CONSTRAINT qsse_import_review_resolution_chk CHECK (resolution IN (
            'pending', 'linked', 'created', 'ignored', 'postponed'
        ))
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    kept = bind.exec_driver_sql(
        """
        SELECT count(*)
        FROM qsse.qsse_import_review_item
        WHERE resolution IN ('ignored', 'postponed')
        """
    ).scalar()
    if int(kept or 0):
        raise RuntimeError("Retour arrière refusé : des décisions ignorées ou reportées existent.")
    op.execute(
        "ALTER TABLE qsse.qsse_import_review_item DROP CONSTRAINT IF EXISTS qsse_import_review_resolution_chk"
    )
    op.execute(
        """
        ALTER TABLE qsse.qsse_import_review_item
        ADD CONSTRAINT qsse_import_review_resolution_chk CHECK (resolution IN (
            'pending', 'linked', 'created'
        ))
        """
    )
