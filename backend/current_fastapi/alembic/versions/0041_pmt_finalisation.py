"""Finalisation relationnelle de la méthodologie PMT.

Parent : 0040_pmt_relationnel.
Les informations générales communes et les critères PMT quittent le JSON
opérationnel. Les révisions documentaires figées ne sont pas réécrites.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0041_pmt_finalisation"
down_revision: str | Sequence[str] | None = "0040_pmt_relationnel"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    from app.services.pmt_relational_ddl import PMT_FINALISATION_STATEMENTS

    for statement in PMT_FINALISATION_STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise RuntimeError(
        "Pas de downgrade Alembic : il retirerait la persistance PMT finalisée. "
        "Restaurer la sauvegarde locale."
    )
