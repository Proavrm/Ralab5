"""Périmètre de synchronisation Excel, pour traiter un seul registre.

Revision ID: 0011_qsse_sync_scope
Revises: 0010_qsse_sync_resolution
Create Date: 2026-11-26

Le lot retient le registre choisi. L'application n'écrit pas hors de ce périmètre.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0011_qsse_sync_scope"
down_revision: str | Sequence[str] | None = "0010_qsse_sync_resolution"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE qsse.qsse_import_batch
        ADD COLUMN IF NOT EXISTS scope text NOT NULL DEFAULT 'workbook'
        """
    )
    op.execute(
        "ALTER TABLE qsse.qsse_import_batch DROP CONSTRAINT IF EXISTS qsse_import_batch_scope_chk"
    )
    op.execute(
        """
        ALTER TABLE qsse.qsse_import_batch
        ADD CONSTRAINT qsse_import_batch_scope_chk CHECK (scope IN (
            'workbook', 'fnc_register'
        ))
        """
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE qsse.qsse_import_batch DROP CONSTRAINT IF EXISTS qsse_import_batch_scope_chk"
    )
    op.execute("ALTER TABLE qsse.qsse_import_batch DROP COLUMN IF EXISTS scope")
