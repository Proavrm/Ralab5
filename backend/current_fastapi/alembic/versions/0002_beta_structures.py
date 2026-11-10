"""Create the Beta PostgreSQL structures from the SQLite inventory.

No SQLite rows are copied. The two foreign keys with 79 historical orphans
are intentionally absent: NOT VALID still rejects new inserts, so they are
applied only after the data load.

Revision ID: 0002_beta_structures
Revises: 0001_beta_schemas
Create Date: 2026-11-10
"""
from collections.abc import Sequence
from pathlib import Path

from alembic import op

revision: str = "0002_beta_structures"
down_revision: str | Sequence[str] | None = "0001_beta_schemas"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    sql_path = Path(__file__).resolve().parents[2] / "postgres" / "structure.sql"
    script = sql_path.read_text(encoding="utf-8")
    for statement in script.split(";"):
        statement = statement.strip()
        if statement:
            op.execute(statement)


def downgrade() -> None:
    # Não remove tabelas: podem já conter dados históricos, incluindo as 79 relações inválidas.
    pass
