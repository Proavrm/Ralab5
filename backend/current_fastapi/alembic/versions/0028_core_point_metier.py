"""Compteur permanent des points métier par affaire et méthodologie.

Révision rattachée aux têtes actuelles 0035, 0036 et 0037. Le numéro vit
dans core.numerotation_point_metier. Aucun libellé historique n'est réécrit.
Le compteur est placé au plus grand numéro encore présent, pour que la
prochaine création ne le réutilise pas.

Le retour arrière est refusé : restaurer la sauvegarde locale.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0028_core_point_metier"
down_revision: str | Sequence[str] | None = (
    "0035_ftp_catalogue_informations",
    "0036_pin_security",
    "0037_atelier_plans_b1",
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    from app.services.point_metier_ddl import NUMEROTATION_STATEMENTS

    for statement in NUMEROTATION_STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise RuntimeError(
        "Pas de downgrade Alembic : il retirerait le compteur des points métier. "
        "Restaurer la sauvegarde locale."
    )
