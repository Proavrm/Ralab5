"""Módulos transversais em PostgreSQL, sem gravar a importação de referência."""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import psycopg
import pytest

from app.core.database import connect_db
from app.core.db_engine import PostgresAccessError
from app.core.domain_connection import named_placeholders, open_domain, translate_sql, use_bound_connection
from app.core.postgres_engine import get_engine, selected_engine
from app.repositories.campaign_type_catalog_repository import CampaignTypeCatalogRepository
from app.repositories.dst_repository import DstRepository
from app.repositories.intervention_type_catalog_repository import InterventionTypeCatalogRepository
from app.repositories.laboratoires_repository import LaboratoiresRepository
from app.repositories.org_repository import OrgRepository
from app.repositories.reference_affaires_repository import ReferenceAffairesRepository
from app.repositories.reference_etudes_repository import ReferenceEtudesRepository
from app.repositories.security_repository import SecurityRepository
from app.services.session_service import SessionService

BACKEND = Path(__file__).resolve().parents[1]


def _postgres(monkeypatch):
    from tests.postgres_isolation import activate_disposable_postgres

    activate_disposable_postgres(monkeypatch)


def _counts() -> dict[str, int]:
    url = os.environ["RALAB_TEST_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)
    queries = {
        "users": "SELECT COUNT(*) FROM security.users",
        "regions": "SELECT COUNT(*) FROM core.org_regions",
        "labs": "SELECT COUNT(*) FROM core.laboratoires",
        "campaigns": "SELECT COUNT(*) FROM core.campaign_type_catalog",
        "presence": "SELECT COUNT(*) FROM security.user_presence",
    }
    with psycopg.connect(url) as connection:
        connection.execute("SET default_transaction_read_only = on")
        return {name: int(connection.execute(sql).fetchone()[0]) for name, sql in queries.items()}


def test_translate_sqlite_phrases_used_by_transversal_modules():
    pragma, params = translate_sql("PRAGMA foreign_keys = ON")
    assert pragma == "SELECT 1"
    assert params == ()
    info, info_params = translate_sql('PRAGMA table_info("users")')
    assert "information_schema.columns" in info
    assert info_params == ("users", "users")
    inserted, _ = translate_sql("INSERT OR IGNORE INTO employment_levels (employment_level_code) VALUES (?)")
    assert inserted.startswith("INSERT INTO employment_levels")
    assert inserted.endswith("ON CONFLICT DO NOTHING")
    assert "%s" in inserted
    ordered, _ = translate_sql("SELECT email FROM users ORDER BY users.display_name COLLATE NOCASE")
    assert "LOWER(users.display_name)" in ordered
    assert "NOCASE" not in ordered
    wide = "SELECT " + ", ".join(f'"col{i}"' for i in range(80)) + ' FROM dst ORDER BY "id" DESC'
    assert translate_sql(wide)[0] == wide
    exists, exists_params = translate_sql(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'qualite_normes'"
    )
    assert exists == (
        "SELECT 1 FROM information_schema.tables "
        "WHERE table_schema = current_schema() AND table_type = 'BASE TABLE' AND table_name = %s"
    )
    assert exists_params == ("qualite_normes",)
    local_now, _ = translate_sql("SELECT datetime('now', 'localtime')")
    assert "LOCALTIMESTAMP" in local_now
    like_sql, _ = translate_sql("SELECT id FROM interventions WHERE type_intervention LIKE '%note%'")
    assert "LIKE '%%note%%'" in like_sql
    inserted_id, _ = translate_sql("SELECT last_insert_rowid()")
    assert inserted_id == "SELECT lastval()"
    named = named_placeholders(translate_sql("INSERT INTO qsse_records (run_id, title) VALUES (:run_id, :title)")[0])
    assert named == "INSERT INTO qsse_records (run_id, title) VALUES (%(run_id)s, %(title)s)"
    assert named_placeholders("SELECT ' :title '") == "SELECT ' :title '"
    created, _ = translate_sql(
        "CREATE TABLE IF NOT EXISTS sample (id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE COLLATE NOCASE, created_at TEXT DEFAULT (datetime('now')))"
    )
    assert "AUTOINCREMENT" not in created
    assert "NOCASE" not in created
    assert "to_char" in created


def test_postgres_mode_refuses_sqlite_and_requires_a_purpose(monkeypatch):
    monkeypatch.setenv("RALAB_DB_ENGINE", "postgres")
    monkeypatch.delenv("RALAB_DB_PURPOSE", raising=False)
    with pytest.raises(PostgresAccessError, match="RALAB_DB_PURPOSE"):
        open_domain("security")
    with pytest.raises(PostgresAccessError, match="RALAB_DB_PURPOSE"):
        connect_db()
    monkeypatch.setenv("RALAB_DB_ENGINE", "sqlite")
    with pytest.raises(PostgresAccessError, match="postgres"):
        selected_engine()


def test_transversal_reads_match_sqlite_and_leave_the_reference_import(monkeypatch):
    if not (BACKEND / ".env.postgres").exists():
        pytest.skip("base de testes PostgreSQL não configurada")
    _postgres(monkeypatch)
    before = _counts()
    security = SecurityRepository()
    emails = [row["email"] for row in security.list_active_users()]
    roles = {row["role_code"] for row in security.list_roles()}
    session = SessionService().create_dev_session(emails[0])
    regions = {row.code for row in OrgRepository().list_regions()}
    agences = {row.code for row in OrgRepository().list_agences()}
    labs = {row.code for row in LaboratoiresRepository().list_all()}
    campaigns = {row["code"] for row in CampaignTypeCatalogRepository().list_active()}
    interventions = {row["code"] for row in InterventionTypeCatalogRepository().list_active()}
    affaires = {row["id"] for row in ReferenceAffairesRepository().all(limit=2000)}
    etudes = {row["row_id"] for row in ReferenceEtudesRepository().list_rows(limit=5000)}
    dst_count = DstRepository().count()
    with open_domain("security") as connection:
        search_path = connection.execute("SHOW search_path").fetchone()[0]
    assert str(search_path).startswith("security")
    assert session.user.email == emails[0]
    assert session.auth_mode == "dev"
    assert session.user.permissions

    from tests.postgres_isolation import sqlite_copy_dir

    copy = sqlite_copy_dir()

    def _sqlite_values(name: str, sql: str):
        connection = sqlite3.connect(f"file:{(copy / name).as_posix()}?mode=ro", uri=True)
        try:
            return {row[0] for row in connection.execute(sql)}
        finally:
            connection.close()

    def _sqlite_count(name: str, sql: str) -> int:
        connection = sqlite3.connect(f"file:{(copy / name).as_posix()}?mode=ro", uri=True)
        try:
            return int(connection.execute(sql).fetchone()[0])
        finally:
            connection.close()

    assert set(emails) == _sqlite_values("security.db", "SELECT email FROM users WHERE is_active = 1")
    assert roles == _sqlite_values("security.db", "SELECT role_code FROM roles")
    assert regions == _sqlite_values("ralab5.db", "SELECT code FROM org_regions")
    assert agences == _sqlite_values("ralab5.db", "SELECT code FROM agences")
    assert labs == _sqlite_values("ralab5.db", "SELECT code FROM laboratoires")
    assert campaigns == _sqlite_values("ralab5.db", "SELECT code FROM campaign_type_catalog WHERE is_active = 1")
    assert interventions == _sqlite_values("ralab5.db", "SELECT code FROM intervention_type_catalog WHERE is_active = 1")
    assert affaires == _sqlite_values("affaires.db", "SELECT id FROM affaires")
    assert etudes == _sqlite_values("etudes.db", "SELECT id FROM etudes")
    assert dst_count == _sqlite_count("dst.db", "SELECT COUNT(*) FROM dst")
    assert before == _counts()


def test_postgres_writes_are_visible_and_then_rolled_back(monkeypatch):
    if not (BACKEND / ".env.postgres").exists():
        pytest.skip("base de testes PostgreSQL não configurada")
    _postgres(monkeypatch)
    before = _counts()
    email = SecurityRepository().list_active_users()[0]["email"]
    lab = LaboratoiresRepository().list_all()[0]
    with open_domain("security", rollback=True) as connection:
        with use_bound_connection(connection):
            SecurityRepository().touch_user_presence(email)
            online = [row["email"] for row in SecurityRepository().list_online_users()]
            assert email in online
    with open_domain("core", rollback=True) as connection:
        with use_bound_connection(connection):
            created = OrgRepository().upsert_region("ZZTEST", "Temporaire", True)
            assert created.code == "ZZTEST"
            assert OrgRepository().get_region("ZZTEST") is not None
            updated = LaboratoiresRepository().update_geo(lab.code, {"notes": "beta-pg-test"})
            assert updated.notes == "beta-pg-test"
            catalog = CampaignTypeCatalogRepository().create(code="ZZTST", label="Type temporaire")
            assert catalog["uid"] > 0
            assert catalog["code"] == "ZZTST"
    assert OrgRepository().get_region("ZZTEST") is None
    assert LaboratoiresRepository().get_by_code(lab.code).notes == lab.notes
    assert CampaignTypeCatalogRepository().get_by_code("ZZTST") is None
    assert before == _counts()
    url = os.environ["RALAB_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1) if os.environ.get("RALAB_DATABASE_URL") else None
    if url is None:
        for line in (BACKEND / ".env.postgres").read_text(encoding="utf-8").splitlines():
            if line.startswith("RALAB_DATABASE_URL="):
                url = line.split("=", 1)[1].strip().replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(url) as development:
        development.execute("SET default_transaction_read_only = on")
        assert development.execute("SELECT current_database()").fetchone()[0] == "ralab5_beta"
        leaked_region = development.execute(
            "SELECT COUNT(*) FROM core.org_regions WHERE code = %s",
            ("ZZTEST",),
        ).fetchone()[0]
        leaked_campaign = development.execute(
            "SELECT COUNT(*) FROM core.campaign_type_catalog WHERE code = %s",
            ("ZZTST",),
        ).fetchone()[0]
        assert leaked_region == 0
        assert leaked_campaign == 0
