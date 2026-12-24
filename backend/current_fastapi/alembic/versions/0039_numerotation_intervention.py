"""Compteur permanent des interventions par année et laboratoire.

Le numéro tient compte des interventions encore présentes et de
l'historique. Un numéro attribué n'est pas réutilisé après suppression.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0039_numerotation_intervention"
down_revision: str | Sequence[str] | None = "0038_atelier_spatial_b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    from app.services.intervention_numerotation_ddl import NUMEROTATION_TABLE

    op.execute(NUMEROTATION_TABLE)


def downgrade() -> None:
    raise RuntimeError(
        "Pas de downgrade Alembic : il retirerait le compteur des interventions. "
        "Restaurer la sauvegarde locale."
    )
