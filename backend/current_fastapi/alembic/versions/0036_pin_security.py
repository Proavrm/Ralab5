"""Journal de sécurité du PIN et autorisation de réinitialisation.

Révision non appliquée tant qu'elle n'a pas été lancée explicitement.
Elle prolonge uniquement 0018_signature_pin et ne rejoint pas les têtes FTP
ni Implantation. Les empreintes et les sels restent dans user_profile_details.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0036_pin_security"
down_revision: str | Sequence[str] | None = "0018_signature_pin"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE security.users ADD COLUMN IF NOT EXISTS session_generation INTEGER NOT NULL DEFAULT 0")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS security.pin_security_settings (
            id SMALLINT PRIMARY KEY CHECK (id = 1),
            recovery_mode TEXT NOT NULL DEFAULT 'admin' CHECK (recovery_mode IN ('admin', 'email', 'both')),
            updated_at TEXT NOT NULL,
            updated_by TEXT NOT NULL
        )
        """
    )
    op.execute(
        """
        INSERT INTO security.pin_security_settings (id, recovery_mode, updated_at, updated_by)
        VALUES (1, 'admin', to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS'), 'migration')
        ON CONFLICT (id) DO NOTHING
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS security.pin_security_setting_events (
            id BIGSERIAL PRIMARY KEY,
            changed_at TEXT NOT NULL,
            actor_email TEXT NOT NULL,
            old_mode TEXT NOT NULL,
            new_mode TEXT NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS security.pin_reset_authorizations (
            id BIGSERIAL PRIMARY KEY,
            user_email TEXT NOT NULL,
            authorized_by TEXT NOT NULL,
            reason TEXT NOT NULL CHECK (length(btrim(reason)) > 0),
            channel TEXT NOT NULL CHECK (channel IN ('admin', 'email')),
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            revoked_at TEXT,
            revoked_by TEXT,
            revoke_reason TEXT,
            consumed_at TEXT
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS pin_reset_one_open
        ON security.pin_reset_authorizations (lower(user_email))
        WHERE consumed_at IS NULL AND revoked_at IS NULL
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS security.pin_activation_codes (
            id BIGSERIAL PRIMARY KEY,
            authorization_id BIGINT NOT NULL,
            code_hash TEXT NOT NULL,
            code_salt TEXT NOT NULL,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            consumed_at TEXT
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS pin_activation_one_open
        ON security.pin_activation_codes (authorization_id)
        WHERE consumed_at IS NULL
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS security.pin_recovery_challenges (
            id BIGSERIAL PRIMARY KEY,
            user_email TEXT NOT NULL,
            code_hash TEXT NOT NULL,
            code_salt TEXT NOT NULL,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            consumed_at TEXT
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS security.pin_security_events (
            id BIGSERIAL PRIMARY KEY,
            occurred_at TEXT NOT NULL,
            event_type TEXT NOT NULL,
            actor_email TEXT NOT NULL,
            subject_email TEXT NOT NULL,
            result TEXT NOT NULL,
            reason TEXT
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS pin_security_events_subject
        ON security.pin_security_events (lower(subject_email), id DESC)
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS security.pin_activation_codes")
    op.execute("DROP TABLE IF EXISTS security.pin_security_events")
    op.execute("DROP TABLE IF EXISTS security.pin_recovery_challenges")
    op.execute("DROP TABLE IF EXISTS security.pin_reset_authorizations")
    op.execute("DROP TABLE IF EXISTS security.pin_security_setting_events")
    op.execute("DROP TABLE IF EXISTS security.pin_security_settings")
    op.execute("ALTER TABLE security.users DROP COLUMN IF EXISTS session_generation")
