"""Create the four empty PostgreSQL schemas.

No SQLite data is copied by this revision.

Revision ID: 0001_beta_schemas
Revises:
Create Date: 2026-11-10
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0001_beta_schemas"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMAS = ("core", "qsse", "security", "reference")


def upgrade() -> None:
    for schema in SCHEMAS:
        op.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')


def downgrade() -> None:
    # Later revisions may store data in these schemas. Do not drop them here.
    pass
