import sqlite3
from pathlib import Path

import pytest

from app.repositories.security_repository import (
    InvalidUserEmail,
    SecurityRepository,
    UserEmailAlreadyExists,
)


def _prepare_db(path: Path) -> None:
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE roles (role_code TEXT PRIMARY KEY, label TEXT NOT NULL)")
    connection.execute("INSERT INTO roles (role_code, label) VALUES ('etudes', 'Études')")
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
    connection.execute(
        """
        INSERT INTO users (email, display_name, role_code, service_code, is_active)
        VALUES ('fxxxxxx@nge.fe', 'Fabien XXXXXX', 'etudes', 'PDC', 1)
        """
    )
    connection.execute(
        """
        INSERT INTO users (email, display_name, role_code, service_code, is_active)
        VALUES ('bhulstein@nge.fr', 'Blandine HULSTEIN', 'etudes', 'SP', 1)
        """
    )
    connection.commit()
    connection.close()


def test_rename_moves_profile_authorizations_and_competencies(tmp_path):
    db_path = tmp_path / "security.db"
    _prepare_db(db_path)
    repository = SecurityRepository(db_path)

    with repository._connect() as connection:
        connection.execute(
            """
            INSERT INTO user_profile_details (user_email, phone)
            VALUES ('fxxxxxx@nge.fe', '0600000000')
            """
        )
        connection.execute(
            """
            INSERT INTO user_authorization_overrides (user_email, module_code, action_code, allowed)
            VALUES ('fxxxxxx@nge.fe', 'qualite', 'view', 1)
            """
        )
        connection.execute(
            """
            CREATE TABLE user_competency_assessments (
                assessment_id INTEGER PRIMARY KEY,
                user_email TEXT NOT NULL,
                competency_id INTEGER NOT NULL,
                level_code TEXT NOT NULL,
                assessed_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            INSERT INTO user_competency_assessments (user_email, competency_id, level_code, assessed_at)
            VALUES ('fxxxxxx@nge.fe', 1, 'autonome', '2026-01-01')
            """
        )
        connection.commit()

    renamed = repository.rename_user_email("Fxxxxxx@nge.fe", " Fabien.Dupont@nge.fr ")

    assert renamed == "fabien.dupont@nge.fr"
    assert repository.get_user_by_email("fxxxxxx@nge.fe") is None
    assert repository.get_user_by_email("fabien.dupont@nge.fr")["display_name"] == "Fabien XXXXXX"
    assert repository.get_user_profile("fabien.dupont@nge.fr")["phone"] == "0600000000"
    assert repository.list_user_authorization_overrides("fabien.dupont@nge.fr")[0]["module_code"] == "qualite"

    with repository._connect() as connection:
        assessment = connection.execute(
            "SELECT user_email FROM user_competency_assessments"
        ).fetchone()
    assert assessment["user_email"] == "fabien.dupont@nge.fr"


def test_rename_rejects_an_email_already_used(tmp_path):
    db_path = tmp_path / "security.db"
    _prepare_db(db_path)
    repository = SecurityRepository(db_path)

    with pytest.raises(UserEmailAlreadyExists):
        repository.rename_user_email("fxxxxxx@nge.fe", "bhulstein@nge.fr")
    assert repository.get_user_by_email("fxxxxxx@nge.fe") is not None


def test_rename_rejects_an_invalid_email(tmp_path):
    db_path = tmp_path / "security.db"
    _prepare_db(db_path)
    repository = SecurityRepository(db_path)

    with pytest.raises(InvalidUserEmail):
        repository.rename_user_email("fxxxxxx@nge.fe", "pas-un-email")


def test_rename_rejects_a_domain_outside_the_approved_list(tmp_path):
    db_path = tmp_path / "security.db"
    _prepare_db(db_path)
    repository = SecurityRepository(db_path)

    with pytest.raises(InvalidUserEmail, match="nge.fr"):
        repository.rename_user_email("fxxxxxx@nge.fe", "fabien@nge.fe")
    with pytest.raises(InvalidUserEmail, match="guintoli.fr"):
        repository.rename_user_email("fxxxxxx@nge.fe", "fabien@gmail.com")
    assert repository.get_user_by_email("fxxxxxx@nge.fe") is not None


def test_rename_accepts_guintoli_fr(tmp_path):
    db_path = tmp_path / "security.db"
    _prepare_db(db_path)
    repository = SecurityRepository(db_path)

    renamed = repository.rename_user_email("fxxxxxx@nge.fe", "Fabien.Dupont@Guintoli.FR")

    assert renamed == "fabien.dupont@guintoli.fr"


def test_rename_accepts_nge_routes_fr(tmp_path):
    db_path = tmp_path / "security.db"
    _prepare_db(db_path)
    repository = SecurityRepository(db_path)

    renamed = repository.rename_user_email("fxxxxxx@nge.fe", "Fabien.Dupont@NGE-Routes.FR")

    assert renamed == "fabien.dupont@nge-routes.fr"
