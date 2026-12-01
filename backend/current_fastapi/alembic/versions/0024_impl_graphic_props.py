"""Ajoute les propriétés graphiques des points d'implantation.

Révision additive. Elle part de 0023_impl_intervention_repr et reste une
tête distincte de 0018_signature_pin et 0022_ftp_organisations_sites.
Les lignes existantes conservent leurs coordonnées, identifiants, états
et associations. Les défauts reproduisent le rendu historique.

Le retour arrière est refusé : restaurer la sauvegarde locale.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0024_impl_graphic_props"
down_revision: str | Sequence[str] | None = "0023_impl_intervention_repr"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    from app.services.implantation_ddl_graphic import GRAPHIC_STATEMENTS

    for statement in GRAPHIC_STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise RuntimeError(
        "Pas de downgrade Alembic : il retirerait les propriétés graphiques "
        "déjà enregistrées. Restaurer la sauvegarde locale si un retour est nécessaire."
    )
