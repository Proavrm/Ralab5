"""Ajoute les points d'implantation et leur restitution figée.

Révision additive. Elle part de 0019, déjà appliquée, et reste une tête
distincte de 0018_signature_pin et 0020_ftp_catalogue_verification.
Aucune table historique n'est modifiée. core.points_terrain et
core.plan_implantation_points restent en place.

Le retour arrière est refusé : restaurer la sauvegarde locale.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0021_implantation_points"
down_revision: str | Sequence[str] | None = "0019_implantation_assemblages"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    from app.services.implantation_ddl_points import POINT_STATEMENTS

    for statement in POINT_STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise RuntimeError(
        "Pas de downgrade Alembic : il supprimerait les points d'implantation. "
        "Restaurer la sauvegarde locale si un retour est nécessaire."
    )
