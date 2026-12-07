"""Journal et autorisations de réinitialisation du PIN. Les secrets n'y entrent pas."""
from __future__ import annotations

from app.repositories.security_repository import SecurityRepository
from app.services.pin_security import now_text


class PinSecurityRepository:
    def __init__(self) -> None:
        self._security = SecurityRepository()

    def ready(self) -> bool:
        return self._security.pin_security_schema_ready()

    def _connect(self):
        return self._security._connect()

    def recovery_mode(self) -> str:
        if not self.ready():
            return "admin"
        query = "SELECT recovery_mode FROM pin_security_settings WHERE id = 1"
        with self._connect() as connection:
            row = connection.execute(query).fetchone()
        if row is None:
            return "admin"
        return str(row["recovery_mode"] or "admin")

    def replace_recovery_mode(self, actor_email: str, new_mode: str, old_mode: str) -> None:
        moment = now_text()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO pin_security_settings (id, recovery_mode, updated_at, updated_by)
                VALUES (1, ?, ?, ?)
                ON CONFLICT (id) DO UPDATE SET
                    recovery_mode = excluded.recovery_mode,
                    updated_at = excluded.updated_at,
                    updated_by = excluded.updated_by
                """,
                (new_mode, moment, actor_email),
            )
            connection.execute(
                """
                INSERT INTO pin_security_setting_events (changed_at, actor_email, old_mode, new_mode)
                VALUES (?, ?, ?, ?)
                """,
                (moment, actor_email, old_mode, new_mode),
            )
            connection.commit()

    def setting_events(self) -> list[dict]:
        if not self.ready():
            return []
        query = """
            SELECT changed_at, actor_email, old_mode, new_mode
            FROM pin_security_setting_events
            ORDER BY id DESC
            LIMIT 50
        """
        with self._connect() as connection:
            rows = connection.execute(query).fetchall()
        return [
            {
                "changed_at": row["changed_at"],
                "actor_email": row["actor_email"],
                "old_mode": row["old_mode"],
                "new_mode": row["new_mode"],
            }
            for row in rows
        ]

    def open_authorization(self, email: str) -> dict | None:
        if not self.ready():
            return None
        query = """
            SELECT id, user_email, authorized_by, reason, channel, created_at, expires_at,
                   revoked_at, consumed_at
            FROM pin_reset_authorizations
            WHERE lower(user_email) = lower(?)
              AND consumed_at IS NULL
              AND revoked_at IS NULL
            ORDER BY id DESC
            LIMIT 1
        """
        with self._connect() as connection:
            row = connection.execute(query, (email.strip().lower(),)).fetchone()
        if row is None:
            return None
        return {key: row[key] for key in row.keys()}

    def latest_authorization(self, email: str) -> dict | None:
        if not self.ready():
            return None
        query = """
            SELECT id, channel, created_at, expires_at, revoked_at, consumed_at
            FROM pin_reset_authorizations
            WHERE lower(user_email) = lower(?)
            ORDER BY id DESC
            LIMIT 1
        """
        with self._connect() as connection:
            row = connection.execute(query, (email.strip().lower(),)).fetchone()
        if row is None:
            return None
        return {key: row[key] for key in row.keys()}

    def events_for(self, email: str) -> list[dict]:
        if not self.ready():
            return []
        query = """
            SELECT occurred_at, event_type, actor_email, subject_email, result, reason
            FROM pin_security_events
            WHERE lower(subject_email) = lower(?)
            ORDER BY id DESC
            LIMIT 50
        """
        with self._connect() as connection:
            rows = connection.execute(query, (email.strip().lower(),)).fetchall()
        return [
            {
                "occurred_at": row["occurred_at"],
                "event_type": row["event_type"],
                "actor_email": row["actor_email"],
                "subject_email": row["subject_email"],
                "result": row["result"],
                "reason": row["reason"] or "",
            }
            for row in rows
        ]

    def append_event(
        self,
        connection,
        event_type: str,
        actor_email: str,
        subject_email: str,
        result: str,
        reason: str = "",
    ) -> None:
        connection.execute(
            """
            INSERT INTO pin_security_events (
                occurred_at, event_type, actor_email, subject_email, result, reason
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (now_text(), event_type, actor_email, subject_email, result, reason or None),
        )

    def record_event(
        self,
        event_type: str,
        actor_email: str,
        subject_email: str,
        result: str,
        reason: str = "",
    ) -> None:
        if not self.ready():
            return
        with self._connect() as connection:
            self.append_event(connection, event_type, actor_email, subject_email, result, reason)
            connection.commit()

    def authorize(
        self,
        actor_email: str,
        subject_email: str,
        reason: str,
        expires_at: str,
        channel: str,
        activation_salt: str = "",
        activation_digest: str = "",
        activation_expires_at: str = "",
        event_type: str = "reset_authorized",
    ) -> dict:
        subject = subject_email.strip().lower()
        moment = now_text()
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE pin_reset_authorizations
                SET revoked_at = ?, revoked_by = ?, revoke_reason = ?
                WHERE lower(user_email) = lower(?)
                  AND consumed_at IS NULL
                  AND revoked_at IS NULL
                """,
                (moment, actor_email, "Remplacée par une nouvelle autorisation.", subject),
            )
            connection.execute(
                """
                UPDATE user_profile_details
                SET signature_pin_hash = NULL,
                    signature_pin_salt = NULL,
                    signature_pin_failed_count = 0,
                    signature_pin_locked_until = NULL,
                    updated_at = CURRENT_TIMESTAMP
                WHERE lower(user_email) = lower(?)
                """,
                (subject,),
            )
            row = connection.execute(
                """
                INSERT INTO pin_reset_authorizations (
                    user_email, authorized_by, reason, channel, created_at, expires_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                RETURNING id, expires_at
                """,
                (subject, actor_email, reason.strip(), channel, moment, expires_at),
            ).fetchone()
            if activation_digest:
                connection.execute(
                    """
                    INSERT INTO pin_activation_codes (
                        authorization_id, code_hash, code_salt, created_at, expires_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (int(row["id"]), activation_digest, activation_salt, moment, activation_expires_at),
                )
            self.append_event(
                connection,
                event_type,
                actor_email,
                subject,
                "autorise",
                reason.strip(),
            )
            connection.commit()
        return {
            "id": int(row["id"]),
            "expires_at": row["expires_at"],
            "channel": channel,
            "activation_expires_at": activation_expires_at,
        }

    def revoke(self, actor_email: str, subject_email: str, reason: str) -> bool:
        subject = subject_email.strip().lower()
        moment = now_text()
        with self._connect() as connection:
            row = connection.execute(
                """
                UPDATE pin_reset_authorizations
                SET revoked_at = ?, revoked_by = ?, revoke_reason = ?
                WHERE lower(user_email) = lower(?)
                  AND consumed_at IS NULL
                  AND revoked_at IS NULL
                RETURNING id
                """,
                (moment, actor_email, reason.strip(), subject),
            ).fetchone()
            if row is not None:
                self.append_event(connection, "reset_revoked", actor_email, subject, "revoque", reason.strip())
            connection.commit()
        return row is not None

    def consume(self, subject_email: str, salt_hex: str, digest_hex: str, set_at: str, activation_code: str = "") -> str:
        from datetime import datetime, timezone

        from app.services.pin_security import CODE_MAX_ATTEMPTS, authorization_block_reason, parse_moment
        from app.services.signature_pin import pin_matches

        subject = subject_email.strip().lower()
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, channel, expires_at, consumed_at, revoked_at
                FROM pin_reset_authorizations
                WHERE lower(user_email) = lower(?)
                  AND consumed_at IS NULL
                  AND revoked_at IS NULL
                ORDER BY id DESC
                LIMIT 1
                FOR UPDATE
                """,
                (subject,),
            ).fetchone()
            if row is None:
                return "missing"
            reason = authorization_block_reason(dict(row))
            if reason:
                return reason
            if str(row["channel"]) == "admin":
                code_row = connection.execute(
                    """
                    SELECT id, code_hash, code_salt, expires_at, attempts, consumed_at
                    FROM pin_activation_codes
                    WHERE authorization_id = ?
                      AND consumed_at IS NULL
                    ORDER BY id DESC
                    LIMIT 1
                    FOR UPDATE
                    """,
                    (int(row["id"]),),
                ).fetchone()
                if code_row is None:
                    return "bad_code"
                expires = parse_moment(code_row["expires_at"])
                if expires is None or datetime.now(timezone.utc) >= expires:
                    return "bad_code"
                attempts = int(code_row["attempts"] or 0)
                if attempts >= CODE_MAX_ATTEMPTS:
                    return "locked"
                if not pin_matches(activation_code, str(code_row["code_salt"] or ""), str(code_row["code_hash"] or "")):
                    attempts += 1
                    connection.execute(
                        "UPDATE pin_activation_codes SET attempts = ? WHERE id = ?",
                        (attempts, int(code_row["id"])),
                    )
                    self.append_event(connection, "activation_refused", subject, subject, "refuse", "")
                    connection.commit()
                    return "locked" if attempts >= CODE_MAX_ATTEMPTS else "bad_code"
                connection.execute(
                    "UPDATE pin_activation_codes SET consumed_at = ? WHERE id = ?",
                    (set_at, int(code_row["id"])),
                )
            connection.execute(
                """
                INSERT INTO user_profile_details (
                    user_email, signature_pin_hash, signature_pin_salt,
                    signature_pin_failed_count, signature_pin_locked_until, signature_pin_set_at,
                    created_at, updated_at
                ) VALUES (?, ?, ?, 0, NULL, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                ON CONFLICT(user_email) DO UPDATE SET
                    signature_pin_hash = excluded.signature_pin_hash,
                    signature_pin_salt = excluded.signature_pin_salt,
                    signature_pin_failed_count = 0,
                    signature_pin_locked_until = NULL,
                    signature_pin_set_at = excluded.signature_pin_set_at,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (subject, digest_hex, salt_hex, set_at),
            )
            connection.execute(
                """
                UPDATE pin_reset_authorizations
                SET consumed_at = ?
                WHERE id = ?
                """,
                (set_at, int(row["id"])),
            )
            self.append_event(connection, "reset_completed", subject, subject, "effectue", "")
            connection.commit()
        return "ok"

    def record_pin_defined(self, email: str, created: bool) -> None:
        self.record_event("pin_created" if created else "pin_changed", email, email, "enregistre", "")

    def save_challenge(self, email: str, salt_hex: str, digest_hex: str, expires_at: str) -> None:
        moment = now_text()
        subject = email.strip().lower()
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE pin_recovery_challenges
                SET consumed_at = ?
                WHERE lower(user_email) = lower(?) AND consumed_at IS NULL
                """,
                (moment, subject),
            )
            connection.execute(
                """
                INSERT INTO pin_recovery_challenges (
                    user_email, code_hash, code_salt, created_at, expires_at, attempts
                ) VALUES (?, ?, ?, ?, ?, 0)
                """,
                (subject, digest_hex, salt_hex, moment, expires_at),
            )
            self.append_event(connection, "recovery_code_requested", subject, subject, "demande", "")
            connection.commit()

    def open_challenge(self, email: str) -> dict | None:
        if not self.ready():
            return None
        query = """
            SELECT id, code_hash, code_salt, created_at, expires_at, attempts, consumed_at
            FROM pin_recovery_challenges
            WHERE lower(user_email) = lower(?) AND consumed_at IS NULL
            ORDER BY id DESC
            LIMIT 1
        """
        with self._connect() as connection:
            row = connection.execute(query, (email.strip().lower(),)).fetchone()
        if row is None:
            return None
        return {key: row[key] for key in row.keys()}

    def add_challenge_failure(self, challenge_id: int, email: str) -> int:
        with self._connect() as connection:
            row = connection.execute(
                """
                UPDATE pin_recovery_challenges
                SET attempts = attempts + 1
                WHERE id = ?
                RETURNING attempts
                """,
                (int(challenge_id),),
            ).fetchone()
            attempts = int(row["attempts"]) if row is not None else 0
            if attempts >= 5:
                connection.execute(
                    "UPDATE pin_recovery_challenges SET consumed_at = ? WHERE id = ?",
                    (now_text(), int(challenge_id)),
                )
            self.append_event(connection, "recovery_code_rejected", email, email, "refuse", "")
            connection.commit()
        return attempts

    def consume_challenge(self, challenge_id: int, email: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "UPDATE pin_recovery_challenges SET consumed_at = ? WHERE id = ?",
                (now_text(), int(challenge_id)),
            )
            self.append_event(connection, "recovery_code_confirmed", email, email, "confirme", "")
            connection.commit()
