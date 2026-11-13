"""Vistas, índices e restrições que a Beta já tem e a estrutura inicial não criava.

Não copia linhas. As duas restrições históricas ficam NOT VALID, como na Beta.
"""
from collections.abc import Sequence
from pathlib import Path

from alembic import op

revision: str = "0003_install_objects"
down_revision: str | Sequence[str] | None = "0002_beta_structures"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POSTGRES = Path(__file__).resolve().parents[2] / "postgres"

INDEXES = (
    """
    CREATE UNIQUE INDEX IF NOT EXISTS idx_qualite_norme_editions_legacy
        ON core.qualite_norme_editions (legacy_standard_id)
        WHERE legacy_standard_id IS NOT NULL
    """,
    "CREATE INDEX IF NOT EXISTS idx_qualite_normes_code ON core.qualite_normes (canonical_code)",
    "CREATE INDEX IF NOT EXISTS idx_qualite_normes_family ON core.qualite_normes (technical_family)",
    "CREATE INDEX IF NOT EXISTS idx_qualite_norme_aliases_norme ON core.qualite_norme_aliases (norme_id)",
    "CREATE INDEX IF NOT EXISTS idx_qualite_norme_editions_norme ON core.qualite_norme_editions (norme_id)",
    "CREATE INDEX IF NOT EXISTS idx_qualite_norme_editions_lifecycle ON core.qualite_norme_editions (lifecycle)",
    "CREATE INDEX IF NOT EXISTS idx_qualite_norme_documents_norme ON core.qualite_norme_documents (norme_id)",
    "CREATE INDEX IF NOT EXISTS idx_qualite_norme_documents_edition ON core.qualite_norme_documents (edition_id)",
    "CREATE INDEX IF NOT EXISTS idx_qualite_norme_famille_liens_norme ON core.qualite_norme_famille_liens (norme_id)",
    """
    CREATE UNIQUE INDEX IF NOT EXISTS idx_qualite_norme_revues_source
        ON core.qualite_norme_revues (source_file, source_sheet, source_row, kind)
    """,
    "CREATE INDEX IF NOT EXISTS idx_qualite_norme_applications_norme ON core.qualite_norme_applications (norme_id)",
    """
    CREATE UNIQUE INDEX IF NOT EXISTS idx_qualite_norme_verifications_source
        ON core.qualite_norme_verifications (reference_texte, edition_label, source_url)
    """,
    """
    CREATE UNIQUE INDEX IF NOT EXISTS idx_qualite_norme_editions_source
        ON core.qualite_norme_editions (source_file, source_sheet, source_row)
        WHERE source_row IS NOT NULL
    """,
    """
    CREATE UNIQUE INDEX IF NOT EXISTS idx_qualite_norme_documents_path
        ON core.qualite_norme_documents (relative_path)
        WHERE relative_path IS NOT NULL AND relative_path <> ''
    """,
)


def _split_sql(script: str) -> list[str]:
    statements: list[str] = []
    current: list[str] = []
    inside_dollar = False
    for line in script.splitlines(keepends=True):
        stripped = line.strip()
        if not inside_dollar and (not stripped or stripped.startswith("--")):
            continue
        current.append(line)
        if "$$" in line:
            inside_dollar = (int(inside_dollar) + line.count("$$")) % 2 == 1
        if not inside_dollar and stripped.endswith(";"):
            statements.append("".join(current).strip())
            current = []
    tail = "".join(current).strip()
    if tail:
        statements.append(tail)
    return statements


def upgrade() -> None:
    for statement in _split_sql((POSTGRES / "operational_views.sql").read_text(encoding="utf-8")):
        op.execute(statement)
    for statement in INDEXES:
        op.execute(statement)
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'fk_qualite_metrology_check_item_0'
            ) THEN
                ALTER TABLE core.qualite_metrology_check_item
                    ADD CONSTRAINT fk_qualite_metrology_check_item_0
                    FOREIGN KEY (template_id)
                    REFERENCES core.qualite_metrology_check_template (id)
                    ON DELETE CASCADE NOT VALID;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'fk_qualite_norme_document_familles_0'
            ) THEN
                ALTER TABLE core.qualite_norme_document_familles
                    ADD CONSTRAINT fk_qualite_norme_document_familles_0
                    FOREIGN KEY (document_id)
                    REFERENCES core.qualite_norme_documents (id)
                    ON DELETE CASCADE NOT VALID;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    pass
