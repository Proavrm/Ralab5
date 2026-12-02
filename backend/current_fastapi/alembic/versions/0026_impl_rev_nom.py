"""Ajoute le nom et la description d'une révision publiée.

Révision additive. Elle part de 0025_impl_rev_plan et laisse les autres
têtes intactes. Les publications existantes restent sans nom. Le retour
arrière est refusé : restaurer la sauvegarde locale.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0026_impl_rev_nom"
down_revision: str | Sequence[str] | None = "0025_impl_rev_plan"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    from app.services.implantation_ddl_publication import PUBLICATION_STATEMENTS

    for statement in PUBLICATION_STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise RuntimeError(
        "Pas de downgrade Alembic : il retirerait le nom des publications. "
        "Restaurer la sauvegarde locale."
    )
