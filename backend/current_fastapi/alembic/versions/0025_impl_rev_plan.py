"""Rattache les implantations à une révision et désigne le plan général.

Révision additive. Elle part de 0024_impl_graphic_props et laisse la tête
0022_ftp_organisations_sites intacte. Les implantations existantes restent
sans révision. Le retour arrière est refusé : restaurer la sauvegarde locale.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0025_impl_rev_plan"
down_revision: str | Sequence[str] | None = "0024_impl_graphic_props"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    from app.services.implantation_ddl_revision import REVISION_PLAN_STATEMENTS

    for statement in REVISION_PLAN_STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise RuntimeError(
        "Pas de downgrade Alembic : il retirerait le rattachement des "
        "implantations et le plan général. Restaurer la sauvegarde locale."
    )
