"""Transformation spatiale de référence par document et référentiel.

Révision additive. Elle part de 0026_impl_rev_nom et laisse les autres
têtes intactes. Aucune publication existante n'est désignée comme
référence. Le retour arrière est refusé : restaurer la sauvegarde locale.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0029_impl_spatial"
down_revision: str | Sequence[str] | None = "0026_impl_rev_nom"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    from app.services.implantation_ddl_spatial import SPATIAL_STATEMENTS

    for statement in SPATIAL_STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise RuntimeError(
        "Pas de downgrade Alembic : il retirerait les transformations de référence. "
        "Restaurer la sauvegarde locale."
    )
