"""Validação da importação real para ralab5_beta_test.

Não substitui a comparação completa feita por tools.validate_postgres_import.
"""
from __future__ import annotations

import os
from pathlib import Path

import psycopg
import pytest

from tools.validate_postgres_import import validate_import

BACKEND = Path(__file__).resolve().parents[1]


def _url(name: str) -> str | None:
    if name == "RALAB_TEST_DATABASE_URL":
        from tests.postgres_isolation import preserved_test_url

        return preserved_test_url()
    if os.environ.get(name):
        return os.environ[name]
    env_file = BACKEND / ".env.postgres"
    if not env_file.exists():
        return None
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{name}="):
            return line.split("=", 1)[1].strip()
    return None


def _raw(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def test_imported_beta_matches_sqlite_and_preserves_orphans():
    test_url = _url("RALAB_TEST_DATABASE_URL")
    dev_url = _url("RALAB_DATABASE_URL")
    if not test_url or not dev_url:
        pytest.skip("bases PostgreSQL da Beta não configuradas")
    with psycopg.connect(_raw(test_url)) as connection:
        connection.execute("SET default_transaction_read_only = on")
        report = validate_import(BACKEND / "data", connection)
    assert report["tables_imported"] == 159
    assert report["by_schema"]["core"]["tables"] == 129
    assert report["by_schema"]["qsse"]["tables"] == 11
    assert report["by_schema"]["security"]["tables"] == 14
    assert report["by_schema"]["reference"]["tables"] == 5
    assert report["postgres_rows"] == report["sqlite_rows"]
    assert report["postgres_rows"] > 0
    assert report["tables_with_differences"] == 0
    assert report["populated_sources_preserved"] is True
    assert report["empty_source_tables_still_empty"] is True
    assert report["unexpected_tables"] == []
    assert report["relations"]["preserved_orphans"] == 79
    assert report["relations"]["not_valid_constraints"] == 2
    assert report["relations"]["mismatches"] == []
    with psycopg.connect(_raw(dev_url)) as development:
        development.execute("SET default_transaction_read_only = on")
        assert development.execute("SELECT current_database()").fetchone()[0] == "ralab5_beta"
        assert development.execute("SELECT version_num FROM public.alembic_version").fetchone()[0] == "0001_beta_schemas"
        tables = development.execute(
            """
            SELECT COUNT(*)
            FROM information_schema.tables
            WHERE table_schema = ANY(%s) AND table_type = 'BASE TABLE'
            """,
            (["core", "qsse", "security", "reference"],),
        ).fetchone()[0]
        assert tables == 0


def test_preserved_sequences_match_the_import():
    test_url = _url("RALAB_TEST_DATABASE_URL")
    if not test_url:
        pytest.skip("bases PostgreSQL da Beta não configuradas")
    with psycopg.connect(_raw(test_url)) as connection:
        connection.execute("SET default_transaction_read_only = on")
        if connection.execute("SELECT current_database()").fetchone()[0] != "ralab5_beta_test":
            raise AssertionError("a verificação de sequências saiu da base preservada")
        report = validate_import(BACKEND / "data", connection)
    assert report["sequences"]["mismatches"] == []
