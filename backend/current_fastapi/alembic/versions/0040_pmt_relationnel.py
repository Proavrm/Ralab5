"""Persistance relationnelle de la méthodologie PMT.

Parent : 0039_numerotation_intervention.
core.feuilles_terrain reste l'identité de la feuille.
Les mesures PMT vivent dans core.pmt_fiche et core.pmt.

Le retour arrière est refusé : restaurer la sauvegarde locale.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0040_pmt_relationnel"
down_revision: str | Sequence[str] | None = "0039_numerotation_intervention"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    from app.services.pmt_relational_ddl import PMT_RELATIONAL_STATEMENTS

    for statement in PMT_RELATIONAL_STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise RuntimeError(
        "Pas de downgrade Alembic : il retirerait les tables PMT relationnelles. "
        "Restaurer la sauvegarde locale."
    )
