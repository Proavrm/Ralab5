import sqlite3
from pathlib import Path

from app.repositories.security_repository import SecurityRepository


def _prepare_db(path: Path) -> None:
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE roles (role_code TEXT PRIMARY KEY, label TEXT NOT NULL)")
    connection.execute("INSERT INTO roles (role_code, label) VALUES ('labo', 'Laboratoire')")
    connection.execute(
        """
        CREATE TABLE users (
            email TEXT PRIMARY KEY,
            display_name TEXT NOT NULL,
            role_code TEXT NOT NULL,
            service_code TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT,
            updated_at TEXT,
            FOREIGN KEY (role_code) REFERENCES roles(role_code)
        )
        """
    )
    connection.executemany(
        """
        INSERT INTO users (email, display_name, role_code, service_code, is_active)
        VALUES (?, ?, 'labo', ?, 1)
        """,
        [
            ("sylvain@guintoli.fr", "Sylvain LHOPITAL", "SP"),
            ("marco@example.fr", "Marco COSTA", "RST"),
        ],
    )
    connection.commit()
    connection.close()


def test_online_list_keeps_recent_people_and_marks_preparation(tmp_path):
    db_path = tmp_path / "security.db"
    _prepare_db(db_path)
    repository = SecurityRepository(db_path)

    with repository._connect() as connection:
        connection.execute(
            """
            UPDATE users
            SET employment_level_code = 'chef_section_laboratoire'
            WHERE email = 'sylvain@guintoli.fr'
            """
        )
        connection.commit()

    repository.touch_user_presence("sylvain@guintoli.fr")
    repository.touch_user_presence("marco@example.fr", "sylvain@guintoli.fr")

    online = {row["email"]: row for row in repository.list_online_users()}
    assert online["sylvain@guintoli.fr"]["employment_level_label"] == "Chef de section laboratoire"
    assert online["sylvain@guintoli.fr"]["service_code"] == "SP"
    assert online["sylvain@guintoli.fr"]["preparing_email"] is None
    assert online["marco@example.fr"]["preparing_email"] == "sylvain@guintoli.fr"
    assert online["marco@example.fr"]["preparing_display_name"] == "Sylvain LHOPITAL"

    repository.touch_user_presence("marco@example.fr")
    refreshed = {row["email"]: row for row in repository.list_online_users()}
    assert refreshed["marco@example.fr"]["preparing_email"] is None

    with repository._connect() as connection:
        connection.execute(
            """
            UPDATE user_presence
            SET last_seen_at = '2000-01-01T00:00:00+00:00'
            WHERE email = 'sylvain@guintoli.fr'
            """
        )
        connection.commit()

    still_online = {row["email"] for row in repository.list_online_users()}
    assert "sylvain@guintoli.fr" not in still_online
    assert "marco@example.fr" in still_online

    repository.clear_user_presence("Marco@example.fr")
    assert repository.list_online_users() == []
