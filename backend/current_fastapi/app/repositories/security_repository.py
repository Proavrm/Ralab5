from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import sqlite3


EMPLOYMENT_LEVELS = (
    ("directeur_ingenierie", "Directeur de l'ingénierie", 10),
    ("directeur_scientifique_technique", "Directeur scientifique et technique", 20),
    ("directeur_etudes_techniques", "Directeur études techniques", 30),
    ("responsable_scientifique_technique", "Responsable scientifique et technique", 40),
    ("referent_scientifique_technique", "Référent scientifique et technique", 50),
    ("chef_section_laboratoire_principal", "Chef de section laboratoire principal", 60),
    ("referent_scientifique_technique_adjoint", "Référent scientifique et technique adjoint", 60),
    ("chef_section_laboratoire", "Chef de section laboratoire", 70),
    ("technicien_laboratoire_principal", "Technicien laboratoire principal", 70),
    ("technicien_laboratoire_confirme", "Technicien laboratoire confirmé", 80),
    ("technicien_laboratoire", "Technicien laboratoire", 90),
    ("operateur_laboratoire", "Opérateur laboratoire", 100),
    ("aide_operateur_laboratoire", "Aide opérateur laboratoire", 110),
    ("chef_section_etudes_principal", "Chef de section études principal", 120),
    ("chef_section_etudes", "Chef de section études", 130),
    ("technicien_etudes_principal", "Technicien études principal", 140),
    ("technicien_etudes_confirme", "Technicien études confirmé", 150),
    ("technicien_etudes", "Technicien études", 160),
    ("operateur_etudes", "Opérateur études", 170),
    ("aide_operateur_etudes", "Aide opérateur études", 180),
    ("chef_section_exploitation_principal", "Chef de section exploitation principal", 190),
    ("chef_section_exploitation", "Chef de section exploitation", 200),
    ("technicien_exploitation_principal", "Technicien exploitation principal", 210),
    ("technicien_exploitation_confirme", "Technicien exploitation confirmé", 220),
    ("technicien_exploitation", "Technicien exploitation", 230),
    ("operateur_exploitation", "Opérateur exploitation", 240),
    ("aide_operateur_exploitation", "Aide opérateur exploitation", 250),
    ("responsable_agence_etudes", "Responsable Agence Etudes", 125),
    ("responsable_grand_travaux", "Responsable Grand travaux", 195),
)


APPROVED_EMAIL_DOMAINS = ("nge.fr", "guintoli.fr", "nge-routes.fr")
_EMAIL_LOCAL_PART = re.compile(r"^[a-z0-9](?:[a-z0-9._+-]{0,62}[a-z0-9])?$")


class InvalidUserEmail(ValueError):
    pass


class UserEmailAlreadyExists(ValueError):
    pass


def normalize_approved_user_email(email: str) -> str:
    normalized = str(email or "").strip().lower()
    if normalized.count("@") != 1 or any(character.isspace() for character in normalized):
        raise InvalidUserEmail("Email professionnel invalide.")
    local_part, domain = normalized.split("@")
    if domain not in APPROVED_EMAIL_DOMAINS:
        raise InvalidUserEmail("Seuls les emails @nge.fr, @guintoli.fr et @nge-routes.fr sont acceptés.")
    if ".." in local_part or not _EMAIL_LOCAL_PART.match(local_part):
        raise InvalidUserEmail("Email professionnel invalide.")
    return normalized


class SecurityRepository:
    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or self._default_db_path()

    def _default_db_path(self) -> Path:
        return Path(__file__).resolve().parents[2] / "data" / "security.db"

    def _connect(self) -> sqlite3.Connection:
        from app.core.db_engine import selected_engine
        from app.core.domain_connection import bound_connection, open_domain

        bound = bound_connection()
        if bound is not None and getattr(bound, "domain", None) == "security":
            self._ensure_schema_updates(bound)
            return bound
        if selected_engine() == "sqlite" and not self.db_path.exists():
            raise FileNotFoundError(
                f"Base de sécurité introuvable : {self.db_path}\n"
                "Lance d'abord le script tools/init_security_db.py"
            )
        connection = open_domain("security")
        self._ensure_schema_updates(connection)
        return connection

    def _ensure_schema_updates(self, connection: sqlite3.Connection) -> None:
        from app.core.db_engine import selected_engine

        if selected_engine() == "postgres":
            for column, declaration in (
                ("signature_pin_hash", "TEXT"),
                ("signature_pin_salt", "TEXT"),
                ("signature_pin_failed_count", "INTEGER NOT NULL DEFAULT 0"),
                ("signature_pin_locked_until", "TEXT"),
                ("signature_pin_set_at", "TEXT"),
            ):
                connection.execute(
                    f"ALTER TABLE user_profile_details ADD COLUMN IF NOT EXISTS {column} {declaration}"
                )
            connection.executemany(
                """
                INSERT OR IGNORE INTO employment_levels (employment_level_code, label, sort_order)
                VALUES (?, ?, ?)
                """,
                EMPLOYMENT_LEVELS,
            )
            connection.commit()
            return
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS employment_levels (
                employment_level_code TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                sort_order INTEGER NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS user_profile_details (
                user_email TEXT PRIMARY KEY,
                phone TEXT,
                agency_name TEXT,
                location_name TEXT,
                manager_name TEXT,
                professional_title TEXT,
                employee_reference TEXT,
                employment_start_date TEXT,
                last_reviewed_at TEXT,
                next_review_due_date TEXT,
                certifications_notes TEXT,
                authorizations_notes TEXT,
                training_notes TEXT,
                documents_notes TEXT,
                profile_notes TEXT,
                signature_display_name TEXT,
                signature_role_title TEXT,
                signature_image_data TEXT,
                signature_notes TEXT,
                signature_scale_percent INTEGER NOT NULL DEFAULT 100,
                signature_offset_x INTEGER NOT NULL DEFAULT 0,
                signature_offset_y INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_email) REFERENCES users(email) ON DELETE CASCADE
            )
            """
        )
        connection.executemany(
            """
            INSERT OR IGNORE INTO employment_levels (employment_level_code, label, sort_order)
            VALUES (?, ?, ?)
            """,
            EMPLOYMENT_LEVELS,
        )

        user_columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(users)").fetchall()
        }
        profile_columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(user_profile_details)").fetchall()
        }
        if "employment_level_code" not in user_columns:
            connection.execute("ALTER TABLE users ADD COLUMN employment_level_code TEXT")
        for column_name in (
            "signature_display_name",
            "signature_role_title",
            "signature_image_data",
            "signature_notes",
            "signature_pin_hash",
            "signature_pin_salt",
            "signature_pin_locked_until",
            "signature_pin_set_at",
        ):
            if column_name not in profile_columns:
                connection.execute(f"ALTER TABLE user_profile_details ADD COLUMN {column_name} TEXT")
        numeric_profile_columns = {
            "signature_scale_percent": "INTEGER NOT NULL DEFAULT 100",
            "signature_offset_x": "INTEGER NOT NULL DEFAULT 0",
            "signature_offset_y": "INTEGER NOT NULL DEFAULT 0",
            "signature_pin_failed_count": "INTEGER NOT NULL DEFAULT 0",
        }
        for column_name, ddl_tail in numeric_profile_columns.items():
            if column_name not in profile_columns:
                connection.execute(f"ALTER TABLE user_profile_details ADD COLUMN {column_name} {ddl_tail}")

        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_users_employment_level_code ON users(employment_level_code)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_user_profile_details_agency_name ON user_profile_details(agency_name)"
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS user_authorization_overrides (
                user_email TEXT NOT NULL,
                module_code TEXT NOT NULL,
                action_code TEXT NOT NULL,
                allowed INTEGER NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_email, module_code, action_code)
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS post_authorization_scopes (
                employment_level_code TEXT PRIMARY KEY,
                scope_code TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS post_authorization_grants (
                employment_level_code TEXT NOT NULL,
                module_code TEXT NOT NULL,
                action_code TEXT NOT NULL,
                PRIMARY KEY (employment_level_code, module_code, action_code)
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS user_presence (
                email TEXT PRIMARY KEY,
                preparing_email TEXT,
                last_seen_at TEXT NOT NULL
            )
            """
        )
        connection.commit()

    def list_active_users(self) -> list[sqlite3.Row]:
        query = """
            SELECT
                users.email,
                users.display_name,
                users.role_code,
                users.service_code,
                users.is_active,
                users.employment_level_code,
                employment_levels.label AS employment_level_label,
                employment_levels.sort_order AS employment_level_sort_order,
                profile.phone,
                profile.signature_display_name
            FROM users
            LEFT JOIN employment_levels
                ON employment_levels.employment_level_code = users.employment_level_code
            LEFT JOIN user_profile_details profile
                ON lower(profile.user_email) = lower(users.email)
            WHERE users.is_active = 1
            ORDER BY COALESCE(employment_levels.sort_order, 9999), users.display_name COLLATE NOCASE
        """

        with self._connect() as connection:
            return connection.execute(query).fetchall()

    def list_all_users(self) -> list[sqlite3.Row]:
        query = """
            SELECT
                users.email,
                users.display_name,
                users.role_code,
                users.service_code,
                users.is_active,
                users.employment_level_code,
                employment_levels.label AS employment_level_label,
                employment_levels.sort_order AS employment_level_sort_order
            FROM users
            LEFT JOIN employment_levels
                ON employment_levels.employment_level_code = users.employment_level_code
            ORDER BY COALESCE(employment_levels.sort_order, 9999), users.display_name COLLATE NOCASE
        """

        with self._connect() as connection:
            return connection.execute(query).fetchall()

    def list_roles(self) -> list[sqlite3.Row]:
        query = """
            SELECT
                role_code,
                label
            FROM roles
            ORDER BY role_code
        """

        with self._connect() as connection:
            return connection.execute(query).fetchall()

    def list_employment_levels(self) -> list[sqlite3.Row]:
        query = """
            SELECT
                employment_level_code,
                label,
                sort_order
            FROM employment_levels
            ORDER BY sort_order, label COLLATE NOCASE
        """

        with self._connect() as connection:
            return connection.execute(query).fetchall()

    def list_permissions(self) -> list[sqlite3.Row]:
        query = """
            SELECT
                permission_code,
                label
            FROM permissions
            ORDER BY permission_code
        """

        with self._connect() as connection:
            return connection.execute(query).fetchall()

    def list_service_codes(self) -> list[str]:
        query = """
            SELECT service_code
            FROM sharepoint_contexts
            WHERE is_active = 1
            ORDER BY service_code
        """

        with self._connect() as connection:
            rows = connection.execute(query).fetchall()

        return [row["service_code"] for row in rows]

    def list_sharepoint_contexts(self) -> list[sqlite3.Row]:
        query = """
            SELECT
                service_code,
                site_name,
                library_name,
                base_path,
                is_active
            FROM sharepoint_contexts
            ORDER BY service_code
        """

        with self._connect() as connection:
            return connection.execute(query).fetchall()

    def get_user_by_email(self, email: str) -> sqlite3.Row | None:
        query = """
            SELECT
                users.email,
                users.display_name,
                users.role_code,
                users.service_code,
                users.is_active,
                users.employment_level_code,
                employment_levels.label AS employment_level_label,
                employment_levels.sort_order AS employment_level_sort_order
            FROM users
            LEFT JOIN employment_levels
                ON employment_levels.employment_level_code = users.employment_level_code
            WHERE lower(users.email) = lower(?)
            LIMIT 1
        """

        with self._connect() as connection:
            return connection.execute(query, (email,)).fetchone()

    def touch_user_presence(self, email: str, preparing_email: str | None = None) -> None:
        seen_at = datetime.now(timezone.utc).isoformat()
        actor = email.strip().lower()
        preparing = (preparing_email or "").strip().lower() or None
        if preparing == actor:
            preparing = None
        stale_before = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO user_presence (email, preparing_email, last_seen_at)
                VALUES (?, ?, ?)
                ON CONFLICT(email) DO UPDATE SET
                    preparing_email = excluded.preparing_email,
                    last_seen_at = excluded.last_seen_at
                """,
                (actor, preparing, seen_at),
            )
            connection.execute(
                "DELETE FROM user_presence WHERE last_seen_at < ?",
                (stale_before,),
            )

    def clear_user_presence(self, email: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "DELETE FROM user_presence WHERE lower(email) = lower(?)",
                (email.strip().lower(),),
            )

    def list_online_users(self, within_seconds: int = 120) -> list[sqlite3.Row]:
        cutoff = (datetime.now(timezone.utc) - timedelta(seconds=within_seconds)).isoformat()
        query = """
            SELECT
                presence.email,
                presence.preparing_email,
                presence.last_seen_at,
                users.display_name,
                users.service_code,
                employment_levels.label AS employment_level_label,
                prepared.display_name AS preparing_display_name
            FROM user_presence AS presence
            JOIN users
                ON lower(users.email) = lower(presence.email)
            LEFT JOIN employment_levels
                ON employment_levels.employment_level_code = users.employment_level_code
            LEFT JOIN users AS prepared
                ON lower(prepared.email) = lower(presence.preparing_email)
            WHERE presence.last_seen_at >= ?
              AND users.is_active = 1
            ORDER BY users.display_name COLLATE NOCASE
        """
        with self._connect() as connection:
            return connection.execute(query, (cutoff,)).fetchall()

    def _table_exists(self, connection, table_name: str) -> bool:
        from app.core.db_engine import selected_engine

        if selected_engine() == "postgres":
            row = connection.execute(
                """
                SELECT 1
                FROM information_schema.tables
                WHERE table_schema = 'security' AND table_name = ?
                LIMIT 1
                """,
                (table_name,),
            ).fetchone()
            return row is not None
        row = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            (table_name,),
        ).fetchone()
        return row is not None

    def saved_post_authorizations(self) -> dict[str, dict] | None:
        with self._connect() as connection:
            scopes = connection.execute(
                "SELECT employment_level_code, scope_code FROM post_authorization_scopes"
            ).fetchall()
            if not scopes:
                return None
            grants = connection.execute(
                """
                SELECT employment_level_code, module_code, action_code
                FROM post_authorization_grants
                """
            ).fetchall()
            action_scopes = []
            lab_rows = []
            if self._table_exists(connection, "post_authorization_action_scopes"):
                action_scopes = connection.execute(
                    """
                    SELECT employment_level_code, module_code, action_code, lab_scope_code
                    FROM post_authorization_action_scopes
                    """
                ).fetchall()
            if self._table_exists(connection, "post_authorization_labs"):
                lab_rows = connection.execute(
                    """
                    SELECT employment_level_code, labo_code
                    FROM post_authorization_labs
                    """
                ).fetchall()

        saved: dict[str, dict] = {}
        for row in scopes:
            saved[row["employment_level_code"]] = {
                "scope": row["scope_code"],
                "grants": {},
                "lab_scope": "",
                "lab_codes": [],
                "action_scopes": {},
            }
        for row in grants:
            post = saved.get(row["employment_level_code"])
            if post is None:
                continue
            post["grants"].setdefault(row["module_code"], set()).add(row["action_code"])
        for row in action_scopes:
            post = saved.get(row["employment_level_code"])
            if post is None:
                continue
            post["action_scopes"][f"{row['module_code']}.{row['action_code']}"] = row["lab_scope_code"]
        for row in lab_rows:
            post = saved.get(row["employment_level_code"])
            if post is None:
                continue
            post["lab_codes"].append(str(row["labo_code"] or "").strip().upper())
            post["lab_scope"] = post["lab_scope"] or "selected_labs"
        return saved

    def replace_post_authorizations(self, posts: list[dict]) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM post_authorization_grants")
            connection.execute("DELETE FROM post_authorization_scopes")
            if self._table_exists(connection, "post_authorization_action_scopes"):
                connection.execute("DELETE FROM post_authorization_action_scopes")
            if self._table_exists(connection, "post_authorization_labs"):
                connection.execute("DELETE FROM post_authorization_labs")
            for post in posts:
                connection.execute(
                    """
                    INSERT INTO post_authorization_scopes (employment_level_code, scope_code)
                    VALUES (?, ?)
                    """,
                    (post["code"], post["scope_code"]),
                )
                for module_code, actions in post["grants"].items():
                    for action_code in actions:
                        connection.execute(
                            """
                            INSERT INTO post_authorization_grants (
                                employment_level_code, module_code, action_code
                            )
                            VALUES (?, ?, ?)
                            """,
                            (post["code"], module_code, action_code),
                        )
                if self._table_exists(connection, "post_authorization_action_scopes"):
                    for key, lab_scope in (post.get("action_scopes") or {}).items():
                        module_code, _, action_code = str(key).partition(".")
                        if not module_code or not action_code:
                            continue
                        connection.execute(
                            """
                            INSERT INTO post_authorization_action_scopes (
                                employment_level_code, module_code, action_code, lab_scope_code
                            )
                            VALUES (?, ?, ?, ?)
                            """,
                            (post["code"], module_code, action_code, lab_scope),
                        )
                if self._table_exists(connection, "post_authorization_labs"):
                    for labo_code in post.get("lab_codes") or []:
                        connection.execute(
                            """
                            INSERT INTO post_authorization_labs (employment_level_code, labo_code)
                            VALUES (?, ?)
                            """,
                            (post["code"], str(labo_code).strip().upper()),
                        )
            connection.commit()

    def clear_post_authorizations(self) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM post_authorization_grants")
            connection.execute("DELETE FROM post_authorization_scopes")
            if self._table_exists(connection, "post_authorization_action_scopes"):
                connection.execute("DELETE FROM post_authorization_action_scopes")
            if self._table_exists(connection, "post_authorization_labs"):
                connection.execute("DELETE FROM post_authorization_labs")
            connection.commit()

    def list_user_authorization_overrides(self, email: str) -> list[sqlite3.Row]:
        query = """
            SELECT user_email, module_code, action_code, allowed
            FROM user_authorization_overrides
            WHERE lower(user_email) = lower(?)
            ORDER BY module_code, action_code
        """
        with self._connect() as connection:
            return connection.execute(query, (email.strip(),)).fetchall()

    def replace_user_authorization_overrides(self, email: str, grants: list[tuple[str, str, bool]]) -> None:
        normalized_email = email.strip().lower()
        with self._connect() as connection:
            connection.execute(
                "DELETE FROM user_authorization_overrides WHERE lower(user_email) = lower(?)",
                (normalized_email,),
            )
            connection.executemany(
                """
                INSERT INTO user_authorization_overrides (user_email, module_code, action_code, allowed)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (normalized_email, module_code, action_code, 1 if allowed else 0)
                    for module_code, action_code, allowed in grants
                ],
            )
            connection.commit()

    def list_superadministrator_emails(self) -> set[str] | None:
        with self._connect() as connection:
            if not self._table_exists(connection, "superadministrators"):
                return None
            rows = connection.execute(
                "SELECT user_email FROM superadministrators"
            ).fetchall()
        emails = {str(row["user_email"] or "").strip().lower() for row in rows if row["user_email"]}
        return emails or None

    def user_authorization_perimeter(self, email: str) -> dict:
        normalized = email.strip().lower()
        payload = {"lab_scope_code": "", "lab_codes": None, "action_scopes": {}}
        with self._connect() as connection:
            if self._table_exists(connection, "user_authorization_lab_scopes"):
                row = connection.execute(
                    """
                    SELECT lab_scope_code
                    FROM user_authorization_lab_scopes
                    WHERE lower(user_email) = lower(?)
                    """,
                    (normalized,),
                ).fetchone()
                if row:
                    payload["lab_scope_code"] = str(row["lab_scope_code"] or "")
            if self._table_exists(connection, "user_authorization_labs"):
                rows = connection.execute(
                    """
                    SELECT labo_code
                    FROM user_authorization_labs
                    WHERE lower(user_email) = lower(?)
                    """,
                    (normalized,),
                ).fetchall()
                if rows or payload["lab_scope_code"]:
                    payload["lab_codes"] = [
                        str(row["labo_code"] or "").strip().upper() for row in rows
                    ]
            if self._table_exists(connection, "user_authorization_action_scopes"):
                rows = connection.execute(
                    """
                    SELECT module_code, action_code, lab_scope_code
                    FROM user_authorization_action_scopes
                    WHERE lower(user_email) = lower(?)
                    """,
                    (normalized,),
                ).fetchall()
                payload["action_scopes"] = {
                    f"{row['module_code']}.{row['action_code']}": row["lab_scope_code"]
                    for row in rows
                }
        return payload

    def replace_user_authorization_perimeter(
        self,
        email: str,
        *,
        lab_scope_code: str | None = None,
        lab_codes: list[str] | None = None,
        action_scopes: dict | None = None,
        restore_lab_scope: bool = False,
    ) -> None:
        normalized = email.strip().lower()
        with self._connect() as connection:
            if restore_lab_scope:
                if self._table_exists(connection, "user_authorization_lab_scopes"):
                    connection.execute(
                        "DELETE FROM user_authorization_lab_scopes WHERE lower(user_email) = lower(?)",
                        (normalized,),
                    )
                if self._table_exists(connection, "user_authorization_labs"):
                    connection.execute(
                        "DELETE FROM user_authorization_labs WHERE lower(user_email) = lower(?)",
                        (normalized,),
                    )
                if self._table_exists(connection, "user_authorization_action_scopes"):
                    connection.execute(
                        "DELETE FROM user_authorization_action_scopes WHERE lower(user_email) = lower(?)",
                        (normalized,),
                    )
                connection.commit()
                return
            if lab_scope_code and self._table_exists(connection, "user_authorization_lab_scopes"):
                connection.execute(
                    "DELETE FROM user_authorization_lab_scopes WHERE lower(user_email) = lower(?)",
                    (normalized,),
                )
                connection.execute(
                    """
                    INSERT INTO user_authorization_lab_scopes (user_email, lab_scope_code)
                    VALUES (?, ?)
                    """,
                    (normalized, lab_scope_code),
                )
            if lab_codes is not None and self._table_exists(connection, "user_authorization_labs"):
                connection.execute(
                    "DELETE FROM user_authorization_labs WHERE lower(user_email) = lower(?)",
                    (normalized,),
                )
                for labo_code in lab_codes:
                    connection.execute(
                        """
                        INSERT INTO user_authorization_labs (user_email, labo_code)
                        VALUES (?, ?)
                        """,
                        (normalized, str(labo_code).strip().upper()),
                    )
            if action_scopes is not None and self._table_exists(connection, "user_authorization_action_scopes"):
                connection.execute(
                    "DELETE FROM user_authorization_action_scopes WHERE lower(user_email) = lower(?)",
                    (normalized,),
                )
                for key, lab_scope in action_scopes.items():
                    module_code, _, action_code = str(key).partition(".")
                    if not module_code or not action_code:
                        continue
                    connection.execute(
                        """
                        INSERT INTO user_authorization_action_scopes (
                            user_email, module_code, action_code, lab_scope_code
                        )
                        VALUES (?, ?, ?, ?)
                        """,
                        (normalized, module_code, action_code, lab_scope),
                    )
            connection.commit()

    def count_active_superadministrators(self) -> int:
        with self._connect() as connection:
            if not self._table_exists(connection, "superadministrators"):
                return 0
            row = connection.execute(
                """
                SELECT COUNT(*) AS total
                FROM superadministrators s
                JOIN users u ON lower(u.email) = lower(s.user_email)
                WHERE COALESCE(u.is_active, 0) = 1
                """
            ).fetchone()
        return int(row["total"] if row else 0)

    def lock_superadministrators(self) -> None:
        with self._connect() as connection:
            if not self._table_exists(connection, "superadministrators"):
                return
            connection.execute("SELECT user_email FROM superadministrators FOR UPDATE")
            connection.commit()

    def record_authorization_audit(
        self,
        actor_email: str,
        target_kind: str,
        target_ref: str,
        action: str,
        detail: str = "",
    ) -> None:
        with self._connect() as connection:
            if not self._table_exists(connection, "authorization_audit"):
                return
            connection.execute(
                """
                INSERT INTO authorization_audit (
                    actor_email, target_kind, target_ref, action, detail
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (actor_email, target_kind, target_ref, action, detail),
            )
            connection.commit()

    def get_employment_level(self, employment_level_code: str) -> sqlite3.Row | None:
        query = """
            SELECT employment_level_code, label, sort_order
            FROM employment_levels
            WHERE employment_level_code = ?
            LIMIT 1
        """

        with self._connect() as connection:
            return connection.execute(query, (employment_level_code.strip(),)).fetchone()

    def get_user_profile(self, email: str) -> sqlite3.Row | None:
        query = """
            SELECT
                user_email,
                phone,
                agency_name,
                location_name,
                manager_name,
                professional_title,
                employee_reference,
                employment_start_date,
                last_reviewed_at,
                next_review_due_date,
                certifications_notes,
                authorizations_notes,
                training_notes,
                documents_notes,
                profile_notes,
                signature_display_name,
                signature_role_title,
                signature_image_data,
                signature_notes,
                signature_scale_percent,
                signature_offset_x,
                signature_offset_y,
                created_at,
                updated_at
            FROM user_profile_details
            WHERE lower(user_email) = lower(?)
            LIMIT 1
        """

        with self._connect() as connection:
            return connection.execute(query, (email.strip().lower(),)).fetchone()

    def upsert_user_profile(
        self,
        *,
        user_email: str,
        phone: str | None = None,
        agency_name: str | None = None,
        location_name: str | None = None,
        manager_name: str | None = None,
        professional_title: str | None = None,
        employee_reference: str | None = None,
        employment_start_date: str | None = None,
        last_reviewed_at: str | None = None,
        next_review_due_date: str | None = None,
        certifications_notes: str | None = None,
        authorizations_notes: str | None = None,
        training_notes: str | None = None,
        documents_notes: str | None = None,
        profile_notes: str | None = None,
        signature_display_name: str | None = None,
        signature_role_title: str | None = None,
        signature_image_data: str | None = None,
        signature_notes: str | None = None,
        signature_scale_percent: int | None = None,
        signature_offset_x: int | None = None,
        signature_offset_y: int | None = None,
    ) -> None:
        def normalized(value: str | None) -> str | None:
            if value is None:
                return None
            cleaned = value.strip()
            return cleaned or None

        def normalized_integer(value: int | str | None, fallback: int) -> int:
            if value is None:
                return fallback
            try:
                return int(value)
            except (TypeError, ValueError):
                return fallback

        query = """
            INSERT INTO user_profile_details (
                user_email,
                phone,
                agency_name,
                location_name,
                manager_name,
                professional_title,
                employee_reference,
                employment_start_date,
                last_reviewed_at,
                next_review_due_date,
                certifications_notes,
                authorizations_notes,
                training_notes,
                documents_notes,
                profile_notes,
                signature_display_name,
                signature_role_title,
                signature_image_data,
                signature_notes,
                signature_scale_percent,
                signature_offset_x,
                signature_offset_y,
                created_at,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            ON CONFLICT(user_email) DO UPDATE SET
                phone = excluded.phone,
                agency_name = excluded.agency_name,
                location_name = excluded.location_name,
                manager_name = excluded.manager_name,
                professional_title = excluded.professional_title,
                employee_reference = excluded.employee_reference,
                employment_start_date = excluded.employment_start_date,
                last_reviewed_at = excluded.last_reviewed_at,
                next_review_due_date = excluded.next_review_due_date,
                certifications_notes = excluded.certifications_notes,
                authorizations_notes = excluded.authorizations_notes,
                training_notes = excluded.training_notes,
                documents_notes = excluded.documents_notes,
                profile_notes = excluded.profile_notes,
                signature_display_name = excluded.signature_display_name,
                signature_role_title = excluded.signature_role_title,
                signature_image_data = excluded.signature_image_data,
                signature_notes = excluded.signature_notes,
                signature_scale_percent = excluded.signature_scale_percent,
                signature_offset_x = excluded.signature_offset_x,
                signature_offset_y = excluded.signature_offset_y,
                updated_at = CURRENT_TIMESTAMP
        """

        with self._connect() as connection:
            connection.execute(
                query,
                (
                    user_email.strip().lower(),
                    normalized(phone),
                    normalized(agency_name),
                    normalized(location_name),
                    normalized(manager_name),
                    normalized(professional_title),
                    normalized(employee_reference),
                    normalized(employment_start_date),
                    normalized(last_reviewed_at),
                    normalized(next_review_due_date),
                    normalized(certifications_notes),
                    normalized(authorizations_notes),
                    normalized(training_notes),
                    normalized(documents_notes),
                    normalized(profile_notes),
                    normalized(signature_display_name),
                    normalized(signature_role_title),
                    normalized(signature_image_data),
                    normalized(signature_notes),
                    normalized_integer(signature_scale_percent, 100),
                    normalized_integer(signature_offset_x, 0),
                    normalized_integer(signature_offset_y, 0),
                ),
            )
            connection.commit()

    def get_role_by_code(self, role_code: str) -> sqlite3.Row | None:
        query = """
            SELECT role_code, label
            FROM roles
            WHERE role_code = ?
            LIMIT 1
        """

        with self._connect() as connection:
            return connection.execute(query, (role_code,)).fetchone()

    def get_permissions_for_role(self, role_code: str) -> list[str]:
        query = """
            SELECT rp.permission_code
            FROM role_permissions rp
            WHERE rp.role_code = ?
            ORDER BY rp.permission_code
        """

        with self._connect() as connection:
            rows = connection.execute(query, (role_code,)).fetchall()

        return [row["permission_code"] for row in rows]

    def get_sharepoint_context(self, service_code: str) -> dict[str, str]:
        query = """
            SELECT
                service_code,
                site_name,
                library_name,
                base_path
            FROM sharepoint_contexts
            WHERE service_code = ?
              AND is_active = 1
            LIMIT 1
        """

        with self._connect() as connection:
            row = connection.execute(query, (service_code,)).fetchone()

        if row is None:
            return {
                "service_code": service_code,
                "site_name": "NGE-RaLab",
                "library_name": "RaLab",
                "base_path": "/Documents",
            }

        return {
            "service_code": row["service_code"],
            "site_name": row["site_name"],
            "library_name": row["library_name"],
            "base_path": row["base_path"],
        }

    def upsert_user(
        self,
        email: str,
        display_name: str,
        role_code: str,
        service_code: str,
        is_active: bool,
        employment_level_code: str | None = None,
    ) -> None:
        normalized_email = email.strip().lower()
        normalized_employment_level_code = employment_level_code.strip() if employment_level_code else None

        query = """
            INSERT INTO users (
                email,
                display_name,
                role_code,
                service_code,
                is_active,
                employment_level_code,
                created_at,
                updated_at
            )
            VALUES (
                ?,
                ?,
                ?,
                ?,
                ?,
                ?,
                CURRENT_TIMESTAMP,
                CURRENT_TIMESTAMP
            )
            ON CONFLICT(email) DO UPDATE SET
                display_name = excluded.display_name,
                role_code = excluded.role_code,
                service_code = excluded.service_code,
                is_active = excluded.is_active,
                employment_level_code = excluded.employment_level_code,
                updated_at = CURRENT_TIMESTAMP
        """

        with self._connect() as connection:
            connection.execute(
                query,
                (
                    normalized_email,
                    display_name.strip(),
                    role_code.strip(),
                    service_code.strip(),
                    1 if is_active else 0,
                    normalized_employment_level_code,
                ),
            )
            connection.commit()

    def rename_user_email(self, current_email: str, new_email: str) -> str:
        old = current_email.strip().lower()
        new = normalize_approved_user_email(new_email)
        if not old:
            raise InvalidUserEmail("Email professionnel invalide.")
        if old == new:
            return old

        with self._connect() as connection:
            current = connection.execute(
                "SELECT email FROM users WHERE lower(email) = lower(?)",
                (old,),
            ).fetchone()
            if current is None:
                raise InvalidUserEmail("Utilisateur introuvable.")
            taken = connection.execute(
                "SELECT email FROM users WHERE lower(email) = lower(?)",
                (new,),
            ).fetchone()
            if taken is not None:
                raise UserEmailAlreadyExists("Cet email est déjà utilisé.")

            linked_tables = []
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall():
                table_name = row["name"]
                if table_name.startswith("sqlite_"):
                    continue
                columns = connection.execute(f'PRAGMA table_info("{table_name}")').fetchall()
                if any(column["name"] == "user_email" for column in columns):
                    linked_tables.append(table_name)

            connection.execute("PRAGMA foreign_keys = OFF")
            try:
                connection.execute("BEGIN")
                for table_name in linked_tables:
                    connection.execute(
                        f'UPDATE "{table_name}" SET user_email = ? WHERE lower(user_email) = lower(?)',
                        (new, old),
                    )
                connection.execute(
                    """
                    UPDATE users
                    SET email = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE lower(email) = lower(?)
                    """,
                    (new, old),
                )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                connection.execute("PRAGMA foreign_keys = ON")

        return new

    def set_user_active(self, email: str, is_active: bool) -> None:
        query = """
            UPDATE users
            SET
                is_active = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE lower(email) = lower(?)
        """

        with self._connect() as connection:
            connection.execute(query, (1 if is_active else 0, email.strip().lower()))
            connection.commit()

    def upsert_role(self, role_code: str, label: str) -> None:
        query = """
            INSERT INTO roles (role_code, label)
            VALUES (?, ?)
            ON CONFLICT(role_code) DO UPDATE SET
                label = excluded.label
        """

        with self._connect() as connection:
            connection.execute(query, (role_code.strip(), label.strip()))
            connection.commit()

    def replace_role_permissions(self, role_code: str, permission_codes: list[str]) -> None:
        with self._connect() as connection:
            connection.execute(
                "DELETE FROM role_permissions WHERE role_code = ?",
                (role_code.strip(),),
            )

            rows = [(role_code.strip(), permission_code.strip()) for permission_code in permission_codes]
            connection.executemany(
                """
                INSERT INTO role_permissions (role_code, permission_code)
                VALUES (?, ?)
                """,
                rows,
            )
            connection.commit()

    def upsert_permission(self, permission_code: str, label: str) -> None:
        query = """
            INSERT INTO permissions (permission_code, label)
            VALUES (?, ?)
            ON CONFLICT(permission_code) DO UPDATE SET
                label = excluded.label
        """

        with self._connect() as connection:
            connection.execute(query, (permission_code.strip(), label.strip()))
            connection.commit()

    def upsert_sharepoint_context(
        self,
        service_code: str,
        site_name: str,
        library_name: str,
        base_path: str,
        is_active: bool,
    ) -> None:
        query = """
            INSERT INTO sharepoint_contexts (
                service_code,
                site_name,
                library_name,
                base_path,
                is_active
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(service_code) DO UPDATE SET
                site_name = excluded.site_name,
                library_name = excluded.library_name,
                base_path = excluded.base_path,
                is_active = excluded.is_active
        """

        with self._connect() as connection:
            connection.execute(
                query,
                (
                    service_code.strip(),
                    site_name.strip(),
                    library_name.strip(),
                    base_path.strip(),
                    1 if is_active else 0,
                ),
            )
            connection.commit()

    def set_sharepoint_context_active(self, service_code: str, is_active: bool) -> None:
        query = """
            UPDATE sharepoint_contexts
            SET is_active = ?
            WHERE service_code = ?
        """

        with self._connect() as connection:
            connection.execute(
                query,
                (1 if is_active else 0, service_code.strip()),
            )
            connection.commit()

    def read_signature_pin(self, email: str) -> sqlite3.Row | None:
        query = """
            SELECT signature_pin_hash, signature_pin_salt, signature_pin_failed_count,
                   signature_pin_locked_until, signature_pin_set_at
            FROM user_profile_details
            WHERE lower(user_email) = lower(?)
            LIMIT 1
        """
        with self._connect() as connection:
            return connection.execute(query, (email.strip().lower(),)).fetchone()

    def store_signature_pin(self, email: str, salt_hex: str, digest_hex: str, set_at: str) -> None:
        normalized = email.strip().lower()
        query = """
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
        """
        with self._connect() as connection:
            connection.execute(query, (normalized, digest_hex, salt_hex, set_at))
            connection.commit()

    def register_signature_pin_failure(self, email: str, failures: int, locked_until: str | None) -> None:
        query = """
            UPDATE user_profile_details
            SET signature_pin_failed_count = ?, signature_pin_locked_until = ?, updated_at = CURRENT_TIMESTAMP
            WHERE lower(user_email) = lower(?)
        """
        with self._connect() as connection:
            connection.execute(query, (int(failures), locked_until, email.strip().lower()))
            connection.commit()

    def pin_security_schema_ready(self) -> bool:
        query = """
            SELECT COUNT(*)
            FROM information_schema.tables
            WHERE table_schema = 'security'
              AND table_name IN ('pin_reset_authorizations', 'pin_activation_codes')
        """
        try:
            with self._connect() as connection:
                row = connection.execute(query).fetchone()
                return row is not None and int(row[0]) == 2
        except Exception:
            return False

    def session_generation_ready(self) -> bool:
        query = """
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = 'security' AND table_name = 'users' AND column_name = 'session_generation'
            LIMIT 1
        """
        try:
            with self._connect() as connection:
                return connection.execute(query).fetchone() is not None
        except Exception:
            return False

    def read_session_generation(self, email: str) -> int | None:
        if not self.session_generation_ready():
            return None
        query = """
            SELECT session_generation
            FROM users
            WHERE lower(email) = lower(?)
            LIMIT 1
        """
        with self._connect() as connection:
            row = connection.execute(query, (email.strip().lower(),)).fetchone()
        if row is None:
            return None
        return int(row["session_generation"] or 0)

    def bump_session_generation(self, email: str) -> int | None:
        if not self.session_generation_ready():
            return None
        query = """
            UPDATE users
            SET session_generation = COALESCE(session_generation, 0) + 1
            WHERE lower(email) = lower(?)
            RETURNING session_generation
        """
        with self._connect() as connection:
            row = connection.execute(query, (email.strip().lower(),)).fetchone()
            connection.commit()
        if row is None:
            return None
        return int(row["session_generation"])

    def clear_signature_pin(self, email: str) -> None:
        query = """
            UPDATE user_profile_details
            SET signature_pin_hash = NULL,
                signature_pin_salt = NULL,
                signature_pin_failed_count = 0,
                signature_pin_locked_until = NULL,
                updated_at = CURRENT_TIMESTAMP
            WHERE lower(user_email) = lower(?)
        """
        with self._connect() as connection:
            connection.execute(query, (email.strip().lower(),))
            connection.commit()