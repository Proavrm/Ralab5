"""Associe les interventions aux représentations publiées.

Révision additive. Elle part de 0021_implantation_points et reste une tête
distincte de 0018_signature_pin, 0020_ftp_catalogue_verification et
0022_ftp_organisations_sites. Elle ne crée pas implantation.restitution_cadre.

Le retour arrière est refusé : il supprimerait des associations déjà tracées.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0023_impl_intervention_repr"
down_revision: str | Sequence[str] | None = "0021_implantation_points"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    from app.services.implantation_ddl_raccord import RACCORD_STATEMENTS

    for statement in RACCORD_STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise RuntimeError(
        "Pas de downgrade Alembic : il supprimerait les associations "
        "intervention–représentation. Restaurer la sauvegarde locale si un retour est nécessaire."
    )
