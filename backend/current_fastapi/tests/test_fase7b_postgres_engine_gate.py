"""Fase 7B — PostgreSQL é o único motor operacional."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.core.database import connect_db, connect_domain, ensure_ralab5_schema
from app.core.db_engine import PostgresAccessError, selected_engine
from app.core.domain_connection import open_domain
from app.core.postgres_engine import REQUIRED_SCHEMAS, assert_postgres_operational, get_engine

BACKEND = Path(__file__).resolve().parents[1]


def test_engine_defaults_to_postgres_and_rejects_anything_else(monkeypatch):
    monkeypatch.delenv("RALAB_DB_ENGINE", raising=False)
    assert selected_engine() == "postgres"
    monkeypatch.setenv("RALAB_DB_ENGINE", "")
    assert selected_engine() == "postgres"
    monkeypatch.setenv("RALAB_DB_ENGINE", "sqlite")
    with pytest.raises(PostgresAccessError, match="postgres"):
        selected_engine()
    monkeypatch.setenv("RALAB_DB_ENGINE", "oracle")
    with pytest.raises(PostgresAccessError, match="postgres"):
        selected_engine()


def test_connect_db_never_creates_or_opens_sqlite(tmp_path, monkeypatch):
    target = tmp_path / "ralab5.db"
    monkeypatch.setenv("RALAB_DB_ENGINE", "postgres")
    monkeypatch.delenv("RALAB_DB_PURPOSE", raising=False)
    monkeypatch.delenv("RALAB_TEST_DATABASE_URL", raising=False)
    get_engine.cache_clear()
    with pytest.raises(PostgresAccessError):
        connect_db(target)
    assert not target.exists()
    monkeypatch.setenv("RALAB_DB_ENGINE", "sqlite")
    with pytest.raises(PostgresAccessError, match="postgres"):
        connect_db(target)
    assert not target.exists()


def test_open_domain_requires_postgres_purpose(monkeypatch):
    monkeypatch.setenv("RALAB_DB_ENGINE", "postgres")
    monkeypatch.delenv("RALAB_DB_PURPOSE", raising=False)
    monkeypatch.delenv("RALAB_TEST_DATABASE_URL", raising=False)
    monkeypatch.delenv("RALAB_DATABASE_URL", raising=False)
    get_engine.cache_clear()
    with pytest.raises(PostgresAccessError, match="RALAB_DB_PURPOSE"):
        open_domain("core")
    monkeypatch.setenv("RALAB_DB_PURPOSE", "test")
    get_engine.cache_clear()
    with pytest.raises(PostgresAccessError, match="Falta a URL PostgreSQL"):
        open_domain("core")


def test_assert_postgres_operational_fails_without_database(monkeypatch):
    monkeypatch.setenv("RALAB_DB_ENGINE", "postgres")
    monkeypatch.setenv("RALAB_DB_PURPOSE", "test")
    monkeypatch.delenv("RALAB_TEST_DATABASE_URL", raising=False)
    get_engine.cache_clear()
    with pytest.raises(PostgresAccessError, match="Falta a URL PostgreSQL"):
        assert_postgres_operational("test")
    monkeypatch.setenv("RALAB_TEST_DATABASE_URL", "sqlite:///tmp/ralab5.db")
    get_engine.cache_clear()
    with pytest.raises(PostgresAccessError, match="SQLite"):
        assert_postgres_operational("test")


def test_disposable_postgres_has_required_schemas_and_no_sqlite_io(monkeypatch, tmp_path):
    if not (BACKEND / ".env.postgres").exists():
        pytest.skip("base de testes PostgreSQL não configurada")
    from tests.postgres_isolation import activate_disposable_postgres

    url = activate_disposable_postgres(monkeypatch)
    name = assert_postgres_operational("test")
    assert name.startswith("ralab5_beta_tmp_")
    marker = tmp_path / "created.db"
    with pytest.raises(PostgresAccessError, match="SQLite"):
        connect_db(marker)
    assert not marker.exists()
    with connect_db():
        pass
    assert not marker.exists()
    with connect_domain("core") as connection:
        found = {
            row[0]
            for row in connection.execute(
                "SELECT schema_name FROM information_schema.schemata "
                "WHERE schema_name = ANY(?)",
                (list(REQUIRED_SCHEMAS),),
            ).fetchall()
        }
        assert found == set(REQUIRED_SCHEMAS)
        for relation in (
            "core.affaires_rst",
            "core.demandes",
            "core.campagnes",
        ):
            assert connection.execute("SELECT to_regclass(?)", (relation,)).fetchone()[0]
    ensure_ralab5_schema()
    assert "ralab5_beta_tmp_" in url
    assert not (BACKEND / "data" / "ralab5-fase7b-accidental.db").exists()
