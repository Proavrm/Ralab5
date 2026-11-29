"""Périmètres de synchronisation par registre QSSE.

Revision ID: 0012_qsse_sync_registers
Revises: 0011_qsse_sync_scope
Create Date: 2026-11-26

Chaque lot ne peut viser qu'un registre nommé. Le classeur entier et le
Registre FNC restent disponibles.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0012_qsse_sync_registers"
down_revision: str | Sequence[str] | None = "0011_qsse_sync_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE qsse.qsse_import_batch DROP CONSTRAINT IF EXISTS qsse_import_batch_scope_chk"
    )
    op.execute(
        """
        ALTER TABLE qsse.qsse_import_batch
        ADD CONSTRAINT qsse_import_batch_scope_chk CHECK (scope IN (
            'workbook', 'fnc_register',
            'casse_register', 'pasd_register', 'at_register', 'bp_register',
            'fae_register', 'suggestion_register', 'tests_register'
        ))
        """
    )


def downgrade() -> None:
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
