"""Ajoute le hash du PIN de signature sur la fiche utilisateur.

Révision additive. Le PIN en clair n'est jamais stocké.
Les colonnes peuvent déjà exister : le démarrage de l'application les a
créées avant cette révision. L'ajout conditionnel conserve les hash,
les sels et les compteurs déjà enregistrés.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0018_signature_pin"
down_revision: str | Sequence[str] | None = "0017_ftp_extraction_documentaire"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE security.user_profile_details ADD COLUMN IF NOT EXISTS signature_pin_hash TEXT")
    op.execute("ALTER TABLE security.user_profile_details ADD COLUMN IF NOT EXISTS signature_pin_salt TEXT")
    op.execute(
        "ALTER TABLE security.user_profile_details ADD COLUMN IF NOT EXISTS signature_pin_failed_count INTEGER NOT NULL DEFAULT 0"
    )
    op.execute("ALTER TABLE security.user_profile_details ADD COLUMN IF NOT EXISTS signature_pin_locked_until TEXT")
    op.execute("ALTER TABLE security.user_profile_details ADD COLUMN IF NOT EXISTS signature_pin_set_at TEXT")


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM security.user_profile_details
                WHERE signature_pin_hash IS NOT NULL
            ) THEN
                RAISE EXCEPTION 'retour arrière refusé : des hash de PIN sont déjà enregistrés';
            END IF;
        END $$;
        """
    )
    op.execute("ALTER TABLE security.user_profile_details DROP COLUMN IF EXISTS signature_pin_set_at")
    op.execute("ALTER TABLE security.user_profile_details DROP COLUMN IF EXISTS signature_pin_locked_until")
    op.execute("ALTER TABLE security.user_profile_details DROP COLUMN IF EXISTS signature_pin_failed_count")
    op.execute("ALTER TABLE security.user_profile_details DROP COLUMN IF EXISTS signature_pin_salt")
    op.execute("ALTER TABLE security.user_profile_details DROP COLUMN IF EXISTS signature_pin_hash")
