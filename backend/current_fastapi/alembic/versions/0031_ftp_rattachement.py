"""Rattache une référence à la fiche déjà publiée par son document.

Révision additive. Elle part de 0030_ftp_classification et reste une tête
distincte de 0018_signature_pin, 0028_core_point_metier et 0029_impl_spatial.

Aucune fiche, aucune version et aucun document ne sont créés ou supprimés.
Seule une référence dont le lien documentaire et une unique version publiée
désignent la même révision est mise à jour.

Le retour arrière est refusé : restaurer la sauvegarde locale.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0031_ftp_rattachement"
down_revision: str | Sequence[str] | None = "0030_ftp_classification"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    from app.services.ftp_verification import repair_established_associations

    repair_established_associations(op.get_bind())


def downgrade() -> None:
    raise RuntimeError(
        "0031_ftp_rattachement ne s'annule pas. Restaurer la sauvegarde locale."
    )
