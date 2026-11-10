import json
import os
import sqlite3
from pathlib import Path

import psycopg
import pytest
from sqlalchemy import text

from app.core.postgres_engine import PostgresAccessError, database_url, get_engine, postgres_transaction, selected_engine
from postgres.catalog import QSSE_RUNTIME_TABLES, annotate_foreign_keys, build_catalog, render_post_import_sql, render_structure_sql
from postgres.sql_audit import audit_tree
from tools.sqlite_to_postgres import assert_beta_source, backup_sqlite_readonly, build_plan, copy_table, dependency_order, ordered_rows

BACKEND = Path(__file__).resolve().parents[1]
INVENTORY = BACKEND / "postgres" / "inventory.json"


def test_selected_engine_defaults_to_sqlite(monkeypatch):
    monkeypatch.delenv("RALAB_DB_ENGINE", raising=False)
    assert selected_engine() == "sqlite"


def test_postgres_url_rejects_sqlite_and_original_tree(monkeypatch):
    monkeypatch.setenv("RALAB_DATABASE_URL", "sqlite:///tmp/ralab5.db")
    with pytest.raises(PostgresAccessError):
        database_url("development")
    monkeypatch.setenv("RALAB_DATABASE_URL", "postgresql://ralab5_beta@127.0.0.1/ralab5_beta")
    assert database_url("development").endswith("/ralab5_beta")
    monkeypatch.setenv("RALAB_DB_ENGINE", "oracle")
    with pytest.raises(PostgresAccessError):
        selected_engine()


def test_import_refuses_original_data_directory(tmp_path):
    original = tmp_path / "RaLab5" / "backend" / "current_fastapi" / "data"
    original.mkdir(parents=True)
    with pytest.raises(RuntimeError, match="original"):
        assert_beta_source(original)


def test_inventory_covers_every_populated_table():
    catalog = json.loads(INVENTORY.read_text(encoding="utf-8"))
    names = {database["database"] for database in catalog["databases"]}
    assert names == {
        "ralab5.db",
        "qsse.db",
        "security.db",
        "affaires.db",
        "etudes.db",
        "demandes.db",
        "dst.db",
        "reference_sync.db",
    }
    tables = [table for database in catalog["databases"] for table in database["tables"]]
    excluded = [table for database in catalog["databases"] for table in database["excluded_tables"]]
    assert catalog["sqlite_table_count"] == 222
    assert catalog["postgres_table_count"] == 159
    assert len(tables) == 159
    assert len(excluded) == 63
    assert sum(1 for table in tables if table["row_count"] > 0) == 128
    assert all(table["row_count"] == 0 for table in excluded)
    assert all(table["source_database"] == "qsse.db" for table in excluded)
    assert all(table["source_table"] not in QSSE_RUNTIME_TABLES for table in excluded)
    qsse = next(database for database in catalog["databases"] if database["database"] == "qsse.db")
    assert {table["source_table"] for table in qsse["tables"] if table["role"] == "runtime"} == set(QSSE_RUNTIME_TABLES)
    assert {table["source_table"] for table in qsse["tables"] if table["role"] == "historical_catalog"} == {
        "agences",
        "campaign_type_catalog",
        "intervention_type_catalog",
        "laboratoires",
        "org_regions",
    }
    assert sum(table["violation_count"] for table in tables) == 79
    assert catalog["collisions"] == []
    preserved = [
        table["source_table"]
        for table in tables
        if any(constraint.get("not_valid") for constraint in table["foreign_keys"])
    ]
    assert preserved == ["qualite_metrology_check_item", "qualite_norme_document_familles"]
    structure = (BACKEND / "postgres" / "structure.sql").read_text(encoding="utf-8")
    deferred = (BACKEND / "postgres" / "post_import_invalid_fks.sql").read_text(encoding="utf-8")
    assert "NOT VALID" not in structure
    assert "CREATE TABLE IF NOT EXISTS \"qsse\".\"demandes\"" not in structure
    assert "CREATE TABLE IF NOT EXISTS \"qsse\".\"qsse_records\"" in structure
    executable = [line.strip() for line in deferred.splitlines() if line.strip() and not line.strip().startswith("--")]
    assert sum("NOT VALID" in line for line in executable) == 2
    assert all("VALIDATE CONSTRAINT" not in line.upper() for line in executable)


def test_schema_compiler_preserves_identity_boolean_and_invalid_fk(tmp_path):
    for name in (
        "ralab5.db",
        "qsse.db",
        "security.db",
        "affaires.db",
        "etudes.db",
        "demandes.db",
        "dst.db",
        "reference_sync.db",
    ):
        connection = sqlite3.connect(tmp_path / name)
        connection.execute("CREATE TABLE placeholder (id INTEGER PRIMARY KEY)")
        connection.commit()
        connection.close()
    main = sqlite3.connect(tmp_path / "ralab5.db")
    main.execute("CREATE TABLE parent (id INTEGER PRIMARY KEY AUTOINCREMENT, active BOOLEAN NOT NULL DEFAULT 1)")
    main.execute(
        """
        CREATE TABLE child (
            id INTEGER PRIMARY KEY,
            parent_id INTEGER,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (parent_id) REFERENCES parent(id)
        )
        """
    )
    main.execute("INSERT INTO child (parent_id) VALUES (99)")
    main.commit()
    main.close()
    catalog = build_catalog(tmp_path)
    parent = next(table for database in catalog["databases"] for table in database["tables"] if table["source_table"] == "parent")
    child = next(table for database in catalog["databases"] for table in database["tables"] if table["source_table"] == "child")
    assert parent["schema"] == "core"
    assert parent["columns"][1]["postgres_type"] == "BOOLEAN"
    assert child["foreign_keys"][0]["not_valid"] is True
    assert child["violation_count"] == 1
    assert "to_char" in child["columns"][2]["default"]
    annotate_foreign_keys(catalog)
    structure = render_structure_sql(catalog)
    deferred = render_post_import_sql(catalog)
    assert "NOT VALID" not in structure
    assert '"core"."child"' in structure
    assert deferred.count("NOT VALID") == 1
    assert '"core"."child"' in deferred
    assert '"core"."parent"' in deferred


def test_plan_reads_sqlite_without_changing_it(tmp_path):
    for name in (
        "ralab5.db",
        "qsse.db",
        "security.db",
        "affaires.db",
        "etudes.db",
        "demandes.db",
        "dst.db",
        "reference_sync.db",
    ):
        connection = sqlite3.connect(tmp_path / name)
        connection.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY, label TEXT)")
        if name == "ralab5.db":
            connection.execute("INSERT INTO sample (label) VALUES ('a')")
        connection.commit()
        connection.close()
    before = (tmp_path / "ralab5.db").stat().st_mtime_ns
    plan = build_plan(tmp_path)
    assert (tmp_path / "ralab5.db").stat().st_mtime_ns == before
    assert plan["writes_sqlite"] is False
    assert plan["writes_postgres"] is False
    assert plan["tables_with_rows"] == 1


def test_self_reference_is_ordered_without_blocking_its_parent():
    parent = {"source_table": "demandes", "foreign_keys": []}
    child = {
        "source_table": "calculations",
        "primary_key": ["id"],
        "columns": [{"name": "id"}, {"name": "parent_calculation_id"}],
        "foreign_keys": [
            {"target_table": "demandes", "postgres_enforced": True},
            {"target_table": "calculations", "columns": ["parent_calculation_id"], "postgres_enforced": True, "not_valid": False},
        ],
    }
    names = [table["source_table"] for table in dependency_order([child, parent])]
    assert names.index("demandes") < names.index("calculations")
    rows = [(2, 1), (1, None), (3, 2)]
    assert [row[0] for row in ordered_rows(rows, child)] == [1, 2, 3]


def test_readonly_backup_does_not_touch_the_source(tmp_path):
    for name in (
        "ralab5.db",
        "qsse.db",
        "security.db",
        "affaires.db",
        "etudes.db",
        "demandes.db",
        "dst.db",
        "reference_sync.db",
    ):
        connection = sqlite3.connect(tmp_path / name)
        connection.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY, label TEXT)")
        connection.execute("INSERT INTO sample (label) VALUES ('beta')")
        connection.commit()
        connection.close()
    before = (tmp_path / "ralab5.db").stat().st_mtime_ns
    manifest = backup_sqlite_readonly(tmp_path, tmp_path / "backup-leitura")
    assert (tmp_path / "ralab5.db").stat().st_mtime_ns == before
    assert manifest["writes_source"] is False
    with sqlite3.connect(tmp_path / "backup-leitura" / "ralab5.db") as backup:
        assert backup.execute("SELECT label FROM sample").fetchone()[0] == "beta"


def test_sql_audit_finds_sqlite_specific_statements():
    report = audit_tree(BACKEND)
    patterns = {item["pattern"] for item in report["patterns"]}
    assert "PRAGMA " in patterns
    assert "datetime(" in patterns
    assert report["sqlite_modules"] > 0


def _test_database_url() -> str | None:
    if os.environ.get("RALAB_TEST_DATABASE_URL"):
        return os.environ["RALAB_TEST_DATABASE_URL"]
    env_file = BACKEND / ".env.postgres"
    if not env_file.exists():
        return None
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if line.startswith("RALAB_TEST_DATABASE_URL="):
            return line.split("=", 1)[1].strip()
    return None


def test_postgres_transaction_rolls_back_and_stays_invisible():
    url = _test_database_url()
    if not url:
        pytest.skip("base de testes PostgreSQL não configurada")
    raw_url = url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(raw_url) as setup:
        setup.execute("CREATE SCHEMA IF NOT EXISTS migration_fixture")
        setup.execute("DROP TABLE IF EXISTS migration_fixture.sample")
        setup.execute(
            """
            CREATE TABLE migration_fixture.sample (
                id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                active BOOLEAN NOT NULL,
                label TEXT
            )
            """
        )
        setup.commit()
    database = sqlite3.connect(":memory:")
    database.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY, active BOOLEAN, label TEXT)")
    database.execute("INSERT INTO sample (id, active, label) VALUES (7, 1, 'beta')")
    table = {
        "source_database": "ralab5.db",
        "source_table": "sample",
        "schema": "migration_fixture",
        "name": "sample",
        "primary_key": ["id"],
        "foreign_keys": [],
        "columns": [
            {"name": "id", "postgres_type": "BIGINT"},
            {"name": "active", "postgres_type": "BOOLEAN"},
            {"name": "label", "postgres_type": "TEXT"},
        ],
    }
    try:
        with psycopg.connect(raw_url) as writer:
            result = copy_table(database, writer, table)
            assert result["match"] is True
            visible = writer.execute("SELECT id, active FROM migration_fixture.sample").fetchone()
            assert visible == (7, True)
            with psycopg.connect(raw_url) as reader:
                concurrent = reader.execute("SELECT COUNT(*) FROM migration_fixture.sample").fetchone()[0]
            assert concurrent == 0
            writer.rollback()
        with psycopg.connect(raw_url) as checker:
            assert checker.execute("SELECT COUNT(*) FROM migration_fixture.sample").fetchone()[0] == 0
    finally:
        with psycopg.connect(raw_url) as cleanup:
            cleanup.execute("DROP TABLE IF EXISTS migration_fixture.sample")
            cleanup.commit()
        get_engine.cache_clear()


def test_postgres_transaction_helper_rolls_back(monkeypatch):
    url = _test_database_url()
    if not url:
        pytest.skip("base de testes PostgreSQL não configurada")
    monkeypatch.setenv("RALAB_TEST_DATABASE_URL", url)
    get_engine.cache_clear()
    with psycopg.connect(url.replace("postgresql+psycopg://", "postgresql://", 1)) as setup:
        setup.execute("CREATE SCHEMA IF NOT EXISTS migration_fixture")
        setup.execute("DROP TABLE IF EXISTS migration_fixture.marker")
        setup.execute("CREATE TABLE migration_fixture.marker (id INTEGER PRIMARY KEY)")
        setup.commit()
    try:
        with pytest.raises(RuntimeError, match="falha controlada"):
            with postgres_transaction("test") as connection:
                connection.execute(text("INSERT INTO migration_fixture.marker (id) VALUES (1)"))
                raise RuntimeError("falha controlada")
        with psycopg.connect(url.replace("postgresql+psycopg://", "postgresql://", 1)) as checker:
            assert checker.execute("SELECT COUNT(*) FROM migration_fixture.marker").fetchone()[0] == 0
    finally:
        with psycopg.connect(url.replace("postgresql+psycopg://", "postgresql://", 1)) as cleanup:
            cleanup.execute("DROP TABLE IF EXISTS migration_fixture.marker")
            cleanup.commit()
        get_engine.cache_clear()
