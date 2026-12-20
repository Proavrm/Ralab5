"""Bases PostgreSQL isoladas para a suite de testes.

ralab5_beta e ralab5_beta_test não recebem escritas desta suite.
SQLite não é copiado nem aberto.
"""
from __future__ import annotations

import os
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg import sql

BACKEND = Path(__file__).resolve().parents[1]
DATA_DIR = BACKEND / "data"
SUITE_DATABASE = "ralab5_beta_tmp_suite"
UPDATE_DATABASE = "ralab5_beta_tmp_14d"
UNIT_DATABASE = "ralab5_beta_tmp_unit"
SQLITE_NAMES = (
    "security.db",
    "etudes.db",
    "affaires.db",
    "reference_sync.db",
    "dst.db",
    "ralab5.db",
    "demandes.db",
    "qsse.db",
)
_SQLITE_DIR: Path | None = None


def _values() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in (BACKEND / ".env.postgres").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def preserved_test_url() -> str:
    url = _values()["RALAB_TEST_DATABASE_URL"]
    name = url.rsplit("/", 1)[-1].split("?")[0]
    if name != "ralab5_beta_test":
        raise RuntimeError("A URL preservada não é ralab5_beta_test.")
    return url


def _admin(database: str):
    values = _values()
    return psycopg.connect(
        host=values["POSTGRES_HOST"],
        port=int(values["POSTGRES_PORT"]),
        user=values["POSTGRES_SUPERUSER"],
        password=values["POSTGRES_SUPER_PASSWORD"],
        dbname=database,
        autocommit=True,
    )


def _create_from_template(connection, name: str) -> None:
    sessions = connection.execute(
        "SELECT COUNT(*) FROM pg_stat_activity WHERE datname = 'ralab5_beta_test'"
    ).fetchone()[0]
    if sessions:
        raise RuntimeError("ralab5_beta_test tem sessões; a cópia foi interrompida.")
    connection.execute(f'CREATE DATABASE "{name}" WITH TEMPLATE ralab5_beta_test OWNER ralab5_beta')


def recreate_database(name: str) -> None:
    if name in {"ralab5_beta", "ralab5_beta_test", "postgres"} or not name.startswith("ralab5_beta_tmp_"):
        raise RuntimeError(f"Nome de base recusado: {name}")
    with _admin("postgres") as connection:
        if connection.execute("SELECT current_database()").fetchone()[0] != "postgres":
            raise RuntimeError("Ligação de manutenção inesperada.")
        connection.execute(
            """
            SELECT pg_terminate_backend(pid)
            FROM pg_stat_activity
            WHERE datname = %s AND pid <> pg_backend_pid()
            """,
            (name,),
        )
        connection.execute(f'DROP DATABASE IF EXISTS "{name}"')
        _create_from_template(connection, name)


def ensure_database(name: str) -> None:
    if name in {"ralab5_beta", "ralab5_beta_test", "postgres"} or not name.startswith("ralab5_beta_tmp_"):
        raise RuntimeError(f"Nome de base recusado: {name}")
    with _admin("postgres") as connection:
        if connection.execute("SELECT current_database()").fetchone()[0] != "postgres":
            raise RuntimeError("Ligação de manutenção inesperada.")
        exists = connection.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s",
            (name,),
        ).fetchone()
        if exists:
            return
        _create_from_template(connection, name)


def upgrade_disposable_schema(name: str) -> None:
    if name in {"ralab5_beta", "ralab5_beta_test", "postgres"} or not name.startswith("ralab5_beta_tmp_"):
        raise RuntimeError(f"Nome de base recusado: {name}")
    url = preserved_test_url().replace("/ralab5_beta_test", f"/{name}", 1)
    env = os.environ.copy()
    env["RALAB_DATABASE_URL"] = url
    import subprocess
    import sys

    env["PYTHONIOENCODING"] = "utf-8"
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(BACKEND),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError((completed.stdout or "") + (completed.stderr or ""))


def disposable_sqlalchemy_url(name: str = SUITE_DATABASE) -> str:
    ensure_database(name)
    try:
        upgrade_disposable_schema(name)
    except RuntimeError:
        recreate_database(name)
        upgrade_disposable_schema(name)
    return preserved_test_url().replace("/ralab5_beta_test", f"/{name}", 1)


def sqlite_copy_dir() -> Path:
    global _SQLITE_DIR
    if _SQLITE_DIR is None:
        _SQLITE_DIR = Path(tempfile.mkdtemp(prefix="ralab5-beta-14d-sqlite-"))
        for filename in SQLITE_NAMES:
            shutil.copy2(DATA_DIR / filename, _SQLITE_DIR / filename)
    return _SQLITE_DIR


def activate_disposable_postgres(monkeypatch, *, auth: bool = False, database: str = SUITE_DATABASE) -> str:
    monkeypatch.setenv("RALAB_DB_ENGINE", "postgres")
    monkeypatch.setenv("RALAB_DB_PURPOSE", "test")
    monkeypatch.delenv("RALAB_ALLOW_DEV_DATABASE", raising=False)
    monkeypatch.delenv("RALAB_ALLOW_PERSISTENT_TEST_DATABASE", raising=False)
    if auth:
        monkeypatch.setenv("RALAB_AUTH_MODE", "passwordless")
        monkeypatch.setenv("RALAB_ALLOWED_HOSTS", "*")
    monkeypatch.delenv("RALAB_SQLITE_DATA_DIR", raising=False)
    url = disposable_sqlalchemy_url(database)
    monkeypatch.setenv("RALAB_TEST_DATABASE_URL", url)
    from app.core.postgres_engine import get_engine

    try:
        get_engine("test").dispose()
    except Exception:
        pass
    get_engine.cache_clear()
    return url


def _empty_unit_database() -> None:
    raw = os.environ["RALAB_TEST_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(raw) as connection:
        name = str(connection.execute("SELECT current_database()").fetchone()[0])
        if name != UNIT_DATABASE:
            raise RuntimeError(f"Esvaziar recusou a base {name}.")
        rows = connection.execute(
            """
            SELECT schemaname, tablename
            FROM pg_tables
            WHERE schemaname = ANY(%s)
            """,
            (["core", "security", "qsse", "reference"],),
        ).fetchall()
        if not rows:
            return
        connection.execute(
            sql.SQL("TRUNCATE {} RESTART IDENTITY CASCADE").format(
                sql.SQL(", ").join(sql.Identifier(schema, table) for schema, table in rows)
            )
        )
        connection.commit()


def activate_empty_postgres(monkeypatch) -> str:
    url = activate_disposable_postgres(monkeypatch, database=UNIT_DATABASE)
    _empty_unit_database()
    return url


def redirect_sqlite_path(monkeypatch, path: Path) -> None:
    """Não converte SQLite em PostgreSQL. Uma referência SQLite é recusada."""
    from app.core.db_engine import PostgresAccessError

    raise PostgresAccessError(
        "redirect_sqlite_path foi retirado. RaLab5-Beta recusa qualquer ligação SQLite."
    )


@contextmanager
def bound_empty_core(monkeypatch):
    import pytest
    from app.core.domain_connection import open_domain, use_bound_connection

    if not (BACKEND / ".env.postgres").exists():
        pytest.skip("base de testes PostgreSQL não configurada")
    activate_empty_postgres(monkeypatch)
    connection = open_domain("core", rollback=True)
    try:
        with use_bound_connection(connection):
            yield connection
    finally:
        connection.close()


def drop_campaign_databases() -> None:
    global _SQLITE_DIR
    if not (BACKEND / ".env.postgres").exists():
        return
    with _admin("postgres") as connection:
        for name in (SUITE_DATABASE, UPDATE_DATABASE, UNIT_DATABASE):
            connection.execute(
                """
                SELECT pg_terminate_backend(pid)
                FROM pg_stat_activity
                WHERE datname = %s AND pid <> pg_backend_pid()
                """,
                (name,),
            )
            connection.execute(f'DROP DATABASE IF EXISTS "{name}"')
    if _SQLITE_DIR is not None and _SQLITE_DIR.exists():
        shutil.rmtree(_SQLITE_DIR, ignore_errors=True)
        _SQLITE_DIR = None
