"""REX capitalisés sur une copie PostgreSQL. N'écrit pas dans ralab5_beta."""
from __future__ import annotations

import os
import threading

import pytest

from app.services.post_authorizations import module_http_allowed
from app.services.qsse_identity_service import initialize_existing_identities
from app.services.qsse_rex_case_service import (
    add_members,
    change_status,
    create_case,
    get_case,
    recurrence_proposals,
    remove_member,
    search_sources,
    update_case,
)
from tests.test_qsse_identity_migration import (
    _alembic,
    _connect,
    _env,
    _recreate_target,
    _restore_source,
    _source_guard,
    BACKEND,
    SOURCE_DATABASE,
)

TARGET_DATABASE = "ralab5_beta_tmp_qsse_rex"


def _app_url(values: dict[str, str]) -> str:
    return (
        "postgresql+psycopg://"
        f'{values["POSTGRES_USER"]}:{values["POSTGRES_PASSWORD"]}'
        f'@{values["POSTGRES_HOST"]}:{values["POSTGRES_PORT"]}/{TARGET_DATABASE}'
    )


def _drafts(connection):
    return [
        (str(row[0]), int(row[1]))
        for row in connection.execute(
            "SELECT status, count(*) FROM qsse.qsse_rex_drafts GROUP BY status ORDER BY status"
        ).fetchall()
    ]


@pytest.fixture(scope="module")
def rex_copy(tmp_path_factory):
    if not (BACKEND / ".env.postgres").exists():
        pytest.skip("PostgreSQL local non configuré")
    values = _env()
    before_version, before_count = _source_guard(values)
    _recreate_target(values, TARGET_DATABASE)
    dump_path = tmp_path_factory.mktemp("qsse-rex") / "beta.dump"
    previous = {
        key: os.environ.get(key)
        for key in (
            "RALAB_DB_ENGINE",
            "RALAB_DB_PURPOSE",
            "RALAB_TEST_DATABASE_URL",
            "RALAB_ALLOW_DEV_DATABASE",
            "RALAB_ALLOW_PERSISTENT_TEST_DATABASE",
        )
    }
    from app.core.database import connect_qsse_db
    from app.core.postgres_engine import get_engine

    try:
        _restore_source(values, dump_path, TARGET_DATABASE)
        _alembic(values, "downgrade", "0004_equipment_life", TARGET_DATABASE)
        _alembic(values, "upgrade", "0008_qsse_statistical_year", TARGET_DATABASE)
        os.environ["RALAB_DB_ENGINE"] = "postgres"
        os.environ["RALAB_DB_PURPOSE"] = "test"
        os.environ["RALAB_TEST_DATABASE_URL"] = _app_url(values)
        os.environ.pop("RALAB_ALLOW_DEV_DATABASE", None)
        os.environ.pop("RALAB_ALLOW_PERSISTENT_TEST_DATABASE", None)
        get_engine.cache_clear()
        with connect_qsse_db() as conn:
            opened = str(conn.execute("SELECT current_database()").fetchone()[0])
            if opened != TARGET_DATABASE:
                raise RuntimeError(f"La connexion applicative a ouvert {opened}.")
            initialize_existing_identities(conn)
        with _connect(values, TARGET_DATABASE) as connection:
            drafts = _drafts(connection)
            documents = connection.execute("SELECT count(*) FROM qsse.qsse_documents").fetchone()[0]
        yield drafts, documents
    finally:
        try:
            get_engine("test").dispose()
        except Exception:
            pass
        get_engine.cache_clear()
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        after_version, after_count = _source_guard(values)
        if after_version != before_version or after_count != before_count:
            raise RuntimeError("La base de travail a changé pendant le test REX.")
        with _connect(values, "postgres") as connection:
            connection.execute(
                """
                SELECT pg_terminate_backend(pid)
                FROM pg_stat_activity
                WHERE datname = %s AND pid <> pg_backend_pid()
                """,
                (TARGET_DATABASE,),
            )
            connection.execute(f'DROP DATABASE IF EXISTS "{TARGET_DATABASE}"')


def test_reader_cannot_write_a_rex_case():
    view_only = {
        "cells": [{"module_code": "qualite", "action_code": "view", "allowed": True}],
    }
    writer = {
        "cells": [{"module_code": "qualite", "action_code": "update", "allowed": True}],
    }
    assert module_http_allowed(view_only, "qualite", "GET")
    assert not module_http_allowed(view_only, "qualite", "POST")
    assert module_http_allowed(writer, "qualite", "POST")


def test_rex_case_keeps_sources_drafts_and_dates(rex_copy):
    drafts_before, documents_before = rex_copy
    from app.core.database import connect_qsse_db

    with connect_qsse_db() as conn:
        opened = str(conn.execute("SELECT current_database()").fetchone()[0])
        assert opened == TARGET_DATABASE
        sources = conn.execute(
            """
            SELECT id, identity_id, date_event, cause, title
            FROM qsse_records
            WHERE record_kind = 'event'
              AND register_code = 'FNC'
              AND sheet_kind IN ('fnc_event', 'fnc_2025_event')
              AND identity_id IS NOT NULL
            ORDER BY id
            LIMIT 3
            """
        ).fetchall()
        assert len(sources) == 3
        first, second, third = sources
        dates_before = {
            int(row["id"]): (row["date_event"], row["cause"])
            for row in sources
        }
        proposals_before = recurrence_proposals(conn)
        cases_before = conn.execute("SELECT count(*) AS n FROM qsse_rex_case").fetchone()["n"]
        assert proposals_before["ready"] is True
        assert cases_before == int(cases_before)
        assert conn.execute("SELECT count(*) AS n FROM qsse_rex_case").fetchone()["n"] == cases_before

        single = create_case(conn, [int(first["id"])], title="REX unitaire", author="Essai REX")
        assert single["lessons"] == ""
        assert single["common_cause"] == ""
        assert single["members"][0]["cause"] == (first["cause"] or "")
        assert single["generated_text_is_analysis"] is False

        grouped = create_case(
            conn,
            [int(first["id"]), int(second["id"])],
            title="REX groupé",
            family="Réseaux",
            subfamily="Fourreaux",
            nature="Implantation",
            author="Essai REX",
        )
        assert grouped["member_count"] == 2
        with_third = add_members(conn, grouped["id"], [int(third["id"])], author="Essai REX")
        assert with_third["member_count"] == 3
        reduced = remove_member(conn, grouped["id"], int(third["identity_id"]), author="Essai REX")
        assert reduced["member_count"] == 2
        again = create_case(conn, [int(first["id"])], title="Second sujet", author="Essai REX")
        memberships = conn.execute(
            """
            SELECT count(*) AS n
            FROM qsse_rex_case_member
            WHERE identity_id = ?
            """,
            (int(first["identity_id"]),),
        ).fetchone()["n"]
        assert int(memberships) >= 2

        edited = update_case(
            conn,
            grouped["id"],
            {
                "lessons": "Vérifier l'implantation avant de refermer.",
                "common_cause": "Les plans de fourreaux n'ont pas été repris.",
                "preventive_action": "Contrôle croisé avant remblai.",
                "problem_description": "Plusieurs oublis de fourreaux sur des chantiers distincts.",
            },
            author="Essai REX",
        )
        assert edited["lessons"].startswith("Vérifier")
        reviewed = change_status(conn, grouped["id"], "review", author="Essai REX")
        assert reviewed["status"] == "review"
        with pytest.raises(ValueError):
            change_status(conn, single["id"], "diffuse", author="Essai REX")
        validated = change_status(conn, grouped["id"], "validate", author="Essai REX")
        assert validated["status"] == "validated"
        diffused = change_status(conn, grouped["id"], "diffuse", author="Essai REX")
        assert diffused["status"] == "diffused"
        reopened = update_case(
            conn,
            grouped["id"],
            {"lessons": "Enseignement modifié après diffusion."},
            author="Essai REX",
        )
        assert reopened["status"] == "review"
        assert reopened["validated_at"] == ""

        proposals_after = recurrence_proposals(conn)
        assert proposals_after["examined"] == proposals_before["examined"]
        assert proposals_before["statistical_year_applied"] is True
        labels = [item["label"] for item in proposals_before["proposals"]]
        assert "Nature non renseignée" not in labels
        assert all(len(item["events"]) == item["count"] for item in proposals_before["proposals"])
        assert all(item["events_truncated"] is False for item in proposals_before["proposals"])
        assert "Cause non renseignée" not in labels
        assert all(item["demonstrated_common_cause"] is False for item in proposals_before["proposals"])
        assert any(item["kind"] == "diffused" for item in diffused["history"])
        assert any(item["kind"] == "reopened" for item in reopened["history"])
        assert reopened["diffusion_sends_message"] is False
        assert conn.execute("SELECT count(*) AS n FROM qsse_rex_drafts").fetchone()["n"] == sum(
            count for _status, count in drafts_before
        )
        for row in sources:
            current = conn.execute(
                "SELECT date_event, cause FROM qsse_records WHERE id = ?",
                (int(row["id"]),),
            ).fetchone()
            assert (current["date_event"], current["cause"]) == dates_before[int(row["id"])]
        assert conn.execute("SELECT count(*) AS n FROM qsse_documents").fetchone()["n"] == documents_before

        conn.execute(
            "UPDATE qsse_records SET title = ? WHERE id = ?",
            ("Titre revu après synchronisation", int(first["id"])),
        )
        reloaded = get_case(conn, again["id"])
        assert reloaded["members"][0]["title"] == "Titre revu après synchronisation"
        assert reloaded["members"][0]["identity_id"] == int(first["identity_id"])
        restored = conn.execute(
            "SELECT date_event FROM qsse_records WHERE id = ?",
            (int(first["id"]),),
        ).fetchone()
        assert restored["date_event"] == dates_before[int(first["id"])][0]

    with _connect(_env(), TARGET_DATABASE) as connection:
        assert _drafts(connection) == drafts_before
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0008_qsse_statistical_year"


def test_rex_revisions_follow_the_identity_revision():
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    config = Config(str(BACKEND / "alembic.ini"))
    script = ScriptDirectory.from_config(config)
    sheet = script.get_revision("0006_qsse_rex_case_sheet")
    event = script.get_revision("0007_qsse_rex_case_event")
    year = script.get_revision("0008_qsse_statistical_year")
    assert sheet.down_revision == "0005_qsse_fnc_identity"
    assert event.down_revision == "0006_qsse_rex_case_sheet"
    assert year.down_revision == "0007_qsse_rex_case_event"
    owner = script.get_revision("0009_equipment_owner_correction")
    assert owner.down_revision == "0008_qsse_statistical_year"
    chain = []
    current = "0008_qsse_statistical_year"
    while current:
        chain.append(current)
        current = script.get_revision(current).down_revision
    assert chain == [
        "0008_qsse_statistical_year",
        "0007_qsse_rex_case_event",
        "0006_qsse_rex_case_sheet",
        "0005_qsse_fnc_identity",
        "0004_equipment_life",
        "0003_install_objects",
        "0002_beta_structures",
        "0001_beta_schemas",
    ]


def test_repeated_creation_reuses_the_same_preparation(rex_copy):
    from app.core.database import connect_qsse_db

    with connect_qsse_db() as conn:
        source = conn.execute(
            """
            SELECT id FROM qsse_records
            WHERE record_kind = 'event' AND register_code = 'FNC'
              AND sheet_kind = 'fnc_event' AND identity_id IS NOT NULL
            ORDER BY id LIMIT 1
            """
        ).fetchone()
        created = create_case(conn, [int(source["id"])], title="Doublon évité", author="Essai REX")
        repeated = create_case(conn, [int(source["id"])], title="Doublon évité", author="Essai REX")
        stored = conn.execute(
            "SELECT count(*) AS n FROM qsse_rex_case WHERE lower(title) = 'doublon évité'"
        ).fetchone()["n"]
    assert repeated["id"] == created["id"]
    assert repeated["reused"] is True
    assert int(stored) == 1


def test_interrupted_creation_rolls_back(rex_copy):
    from app.core.database import connect_qsse_db

    with connect_qsse_db() as conn:
        source = conn.execute(
            """
            SELECT id FROM qsse_records
            WHERE record_kind = 'event' AND register_code = 'FNC'
              AND sheet_kind = 'fnc_event' AND identity_id IS NOT NULL
            ORDER BY id LIMIT 1
            """
        ).fetchone()
        before = conn.execute("SELECT count(*) AS n FROM qsse_rex_case").fetchone()["n"]
        record_id = int(source["id"])
    with pytest.raises(RuntimeError):
        with connect_qsse_db() as conn:
            create_case(conn, [record_id], title="Transaction interrompue", author="Essai REX")
            raise RuntimeError("arrêt")
    with connect_qsse_db() as conn:
        after = conn.execute("SELECT count(*) AS n FROM qsse_rex_case").fetchone()["n"]
        leftover = conn.execute(
            "SELECT count(*) AS n FROM qsse_rex_case WHERE title = 'Transaction interrompue'"
        ).fetchone()["n"]
    assert int(after) == int(before)
    assert int(leftover) == 0


def test_rex_routes_use_the_qualite_permission(rex_copy, monkeypatch):
    os.environ["RALAB_ALLOWED_HOSTS"] = "*"
    from fastapi.testclient import TestClient

    import api.auth as auth_api
    from api.auth import _create_token
    from api_main import app
    from app.core.postgres_engine import database_url, get_engine

    get_engine.cache_clear()
    assert database_url("test").rsplit("/", 1)[-1].split("?")[0] == TARGET_DATABASE
    token = _create_token("lecteur@example.test", "user", [])
    headers = {"Authorization": f"Bearer {token}"}
    client = TestClient(app)
    monkeypatch.setattr(
        auth_api,
        "_authorizations_for_current",
        lambda current: {
            "full_control": False,
            "cells": [{"module_code": "qualite", "action_code": "view", "allowed": True}],
        },
    )
    denied = client.post(
        "/api/qualite/qsse/rex/cases",
        json={"record_ids": [1], "title": "Interdit"},
        headers=headers,
    )
    assert denied.status_code == 403, denied.text
    visible = client.get("/api/qualite/qsse/rex/cases", headers=headers)
    assert visible.status_code == 200
    anonymous = client.post("/api/qualite/qsse/rex/cases", json={"record_ids": [1], "title": "Interdit"})
    assert anonymous.status_code == 401

    monkeypatch.setattr(
        auth_api,
        "_authorizations_for_current",
        lambda current: {
            "full_control": False,
            "cells": [{"module_code": "qualite", "action_code": "update", "allowed": True}],
        },
    )
    rejected = client.post(
        "/api/qualite/qsse/rex/cases",
        json={"record_ids": [], "title": "Vide"},
        headers=headers,
    )
    assert rejected.status_code == 400


def test_source_pages_cover_every_fnc(rex_copy):
    from app.core.database import connect_qsse_db

    with connect_qsse_db() as conn:
        first = search_sources(conn, "", limit=2, offset=0)
        second = search_sources(conn, "", limit=2, offset=2)
        total = int(conn.execute(
            """
            SELECT count(*) AS n FROM qsse_records
            WHERE record_kind = 'event' AND register_code = 'FNC'
              AND sheet_kind IN ('fnc_event', 'fnc_2025_event')
              AND identity_id IS NOT NULL
            """
        ).fetchone()["n"])
    assert first["total"] == total
    assert second["total"] == total
    assert len(first["items"]) == 2
    assert first["offset"] == 0
    assert second["offset"] == 2
    seen = {item["record_id"] for item in first["items"]}
    assert seen.isdisjoint({item["record_id"] for item in second["items"]})
    assert total > len(first["items"])


def test_concurrent_creation_keeps_a_single_preparation(rex_copy):
    from app.core.database import connect_qsse_db

    with connect_qsse_db() as conn:
        source = conn.execute(
            """
            SELECT id FROM qsse_records
            WHERE record_kind = 'event' AND register_code = 'FNC'
              AND sheet_kind = 'fnc_event' AND identity_id IS NOT NULL
            ORDER BY id LIMIT 1
            """
        ).fetchone()
        record_id = int(source["id"])
    barrier = threading.Barrier(2)
    found = []
    errors = []

    def worker():
        try:
            barrier.wait(timeout=15)
            with connect_qsse_db() as conn:
                created = create_case(conn, [record_id], title="Course simultanée", author="Essai REX")
                found.append((int(created["id"]), bool(created.get("reused"))))
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert errors == []
    assert len(found) == 2
    assert len({item[0] for item in found}) == 1
    assert sorted(item[1] for item in found) == [False, True]
    with connect_qsse_db() as conn:
        stored = conn.execute(
            "SELECT count(*) AS n FROM qsse_rex_case WHERE lower(title) = 'course simultanée'"
        ).fetchone()["n"]
    assert int(stored) == 1
