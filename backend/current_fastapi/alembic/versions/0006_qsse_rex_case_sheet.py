"""Complete la fiche REX capitalisee sans toucher aux brouillons ni a Excel.

Revision ID: 0006_qsse_rex_case_sheet
Revises: 0005_qsse_fnc_identity
Create Date: 2026-11-24

Les tables qsse_rex_case et qsse_rex_case_member existent depuis 0005.
Cette revision ajoute les textes de la fiche, ecrits par l'utilisateur.
Elle ne convertit pas qsse_rex_drafts et n'ecrit aucune date de classeur.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0006_qsse_rex_case_sheet"
down_revision: str | Sequence[str] | None = "0005_qsse_fnc_identity"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE_STATEMENTS = (
    """
    ALTER TABLE qsse.qsse_rex_case
        ADD COLUMN IF NOT EXISTS nature text NOT NULL DEFAULT '',
        ADD COLUMN IF NOT EXISTS problem_description text NOT NULL DEFAULT '',
        ADD COLUMN IF NOT EXISTS recurrence_notes text NOT NULL DEFAULT '',
        ADD COLUMN IF NOT EXISTS technical_consequences text NOT NULL DEFAULT '',
        ADD COLUMN IF NOT EXISTS financial_consequences text NOT NULL DEFAULT '',
        ADD COLUMN IF NOT EXISTS lessons text NOT NULL DEFAULT '',
        ADD COLUMN IF NOT EXISTS prepared_by text NOT NULL DEFAULT ''
    """,
    """
    COMMENT ON COLUMN qsse.qsse_rex_case.common_cause IS
    'Analyse des causes redigee pour le REX. Ce n''est pas une copie de la cause Excel.'
    """,
    """
    COMMENT ON COLUMN qsse.qsse_rex_case.lessons IS
    'Enseignement redige par l''utilisateur. Un brouillon automatique ne remplit pas cette colonne.'
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_qsse_rex_case_status
        ON qsse.qsse_rex_case (status, updated_at DESC)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_qsse_rex_case_member_identity
        ON qsse.qsse_rex_case_member (identity_id)
    """,
)

DOWNGRADE_STATEMENTS = (
    "DROP INDEX IF EXISTS qsse.idx_qsse_rex_case_member_identity",
    "DROP INDEX IF EXISTS qsse.idx_qsse_rex_case_status",
    "ALTER TABLE qsse.qsse_rex_case DROP COLUMN IF EXISTS prepared_by",
    "ALTER TABLE qsse.qsse_rex_case DROP COLUMN IF EXISTS lessons",
    "ALTER TABLE qsse.qsse_rex_case DROP COLUMN IF EXISTS financial_consequences",
    "ALTER TABLE qsse.qsse_rex_case DROP COLUMN IF EXISTS technical_consequences",
    "ALTER TABLE qsse.qsse_rex_case DROP COLUMN IF EXISTS recurrence_notes",
    "ALTER TABLE qsse.qsse_rex_case DROP COLUMN IF EXISTS problem_description",
    "ALTER TABLE qsse.qsse_rex_case DROP COLUMN IF EXISTS nature",
)


def upgrade() -> None:
    for statement in UPGRADE_STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE_STATEMENTS:
        op.execute(statement)
