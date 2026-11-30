"""Crée le schéma implantation pour les brouillons d'assemblage.

Révision additive. Elle part de 0017, déjà appliquée sur la base locale,
et ne dépend pas de 0018_signature_pin : cette révision parallèle reste
une tête distincte et n'est pas appliquée ici.

Aucune table historique n'est modifiée. Le retour arrière prévu est
DROP SCHEMA implantation CASCADE, après une sauvegarde de ce schéma.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0019_implantation_assemblages"
down_revision: str | Sequence[str] | None = "0017_ftp_extraction_documentaire"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    from app.services.implantation_schema import IMPLANTATION_STATEMENTS

    for statement in IMPLANTATION_STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise RuntimeError(
        "Pas de downgrade Alembic : il supprimerait le schéma implantation. "
        "Restaurer la sauvegarde locale si un retour est nécessaire."
    )
