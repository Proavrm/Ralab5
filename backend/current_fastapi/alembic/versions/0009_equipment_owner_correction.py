"""Autorise l'événement de correction administrative du laboratoire propriétaire.

Revision ID: 0009_equipment_owner_correction
Revises: 0008_qsse_statistical_year
Create Date: 2026-11-25

Ne recopie aucun laboratoire, aucun état, aucun code et aucune date.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0009_equipment_owner_correction"
down_revision: str | Sequence[str] | None = "0008_qsse_statistical_year"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TYPES = (
    "'mise_en_service', 'pret', 'transfert', 'changement_etat', "
    "'sav', 'maintenance', 'reparation', 'fin_de_vie', 'correction_laboratoire'"
)
_PREVIOUS_TYPES = (
    "'mise_en_service', 'pret', 'transfert', 'changement_etat', "
    "'sav', 'maintenance', 'reparation', 'fin_de_vie'"
)


def upgrade() -> None:
    op.execute("ALTER TABLE core.qualite_equipment_life_event DROP CONSTRAINT IF EXISTS life_event_type_chk")
    op.execute(
        f"""
        ALTER TABLE core.qualite_equipment_life_event
        ADD CONSTRAINT life_event_type_chk CHECK (event_type IN ({_TYPES}))
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    count = bind.exec_driver_sql(
        """
        SELECT count(*)
        FROM core.qualite_equipment_life_event
        WHERE event_type = 'correction_laboratoire'
        """
    ).scalar()
    if int(count or 0) > 0:
        raise RuntimeError("Des corrections de laboratoire existent. Retour arrière refusé.")
    op.execute("ALTER TABLE core.qualite_equipment_life_event DROP CONSTRAINT IF EXISTS life_event_type_chk")
    op.execute(
        f"""
        ALTER TABLE core.qualite_equipment_life_event
        ADD CONSTRAINT life_event_type_chk CHECK (event_type IN ({_PREVIOUS_TYPES}))
        """
    )
