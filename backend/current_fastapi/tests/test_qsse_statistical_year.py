"""Rattachement statistique sur une copie PostgreSQL. N'écrit pas dans ralab5_beta."""
from __future__ import annotations

import os

import pytest

from app.services.qsse_identity_service import initialize_existing_identities
from app.services.qsse_statistical_year_service import (
    KEPT_IN_SOURCE_YEAR_RECORD_IDS,
    VALIDATED_EXERCISE_2025_RECORD_IDS,
    apply_validated_exercise_2025,
    attach_statistical_year,
    hors_casses_snapshot,
)
from app.services.qsse_sync_service import QsseSyncService, _EXCEL_COLUMNS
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

TARGET_DATABASE = "ralab5_beta_tmp_qsse_year"


def _app_url(values: dict[str, str]) -> str:
    return (
        "postgresql+psycopg://"
        f'{values["POSTGRES_USER"]}:{values["POSTGRES_PASSWORD"]}'
        f'@{values["POSTGRES_HOST"]}:{values["POSTGRES_PORT"]}/{TARGET_DATABASE}'
    )


@pytest.fixture(scope="module")
def year_copy(tmp_path_factory):
    if not (BACKEND / ".env.postgres").exists():
        pytest.skip("PostgreSQL local non configuré")
    values = _env()
    before_version, before_count = _source_guard(values)
    _recreate_target(values, TARGET_DATABASE)
    dump_path = tmp_path_factory.mktemp("qsse-year") / "beta.dump"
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
            drafts = connection.execute("SELECT count(*) FROM qsse.qsse_rex_drafts").fetchone()[0]
            documents = connection.execute("SELECT count(*) FROM qsse.qsse_documents").fetchone()[0]
            cases = connection.execute("SELECT count(*) FROM qsse.qsse_rex_case").fetchone()[0]
        yield int(drafts), int(documents), int(cases)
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
            raise RuntimeError("La base de travail a changé pendant le test d'exercice.")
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


def test_validated_attachment_moves_only_the_known_fiches(year_copy):
    from api.qualite import _fnc_presentation_rows, qsse_analysis_stats
    from app.core.database import connect_qsse_db

    drafts_before, documents_before, cases_before = year_copy
    with connect_qsse_db() as conn:
        before = hors_casses_snapshot(conn)
        assert before["by_year"].get("2025") == 240
        assert before["by_year"].get("2026") == 254
        assert before["june_2026"] == 197
        assert before["undetermined"] == 0
        assert before["total"] == 494
        assert before["casses_by_year"].get("2025") == 1
        assert before["casses_by_year"].get("2026") == 19
        originals = {
            int(row["id"]): (row["date_event"], row["date_saisie"], row["date_closed"], int(row["identity_id"]))
            for row in conn.execute(
                """
                SELECT id, date_event, date_saisie, date_closed, identity_id
                FROM qsse_records
                WHERE id = ANY(?)
                """,
                (list(VALIDATED_EXERCISE_2025_RECORD_IDS),),
            ).fetchall()
        }
        assert len(originals) == 61
        casse = conn.execute(
            """
            SELECT id FROM qsse_records
            WHERE btrim(sheet_name) = 'Casses réseaux'
            ORDER BY id
            LIMIT 1
            """
        ).fetchone()
        with pytest.raises(ValueError):
            attach_statistical_year(conn, [int(casse["id"])], 2025, author="Essai", justification="Hors périmètre")
        with pytest.raises(ValueError):
            attach_statistical_year(conn, [6701], 2025, author="Essai", justification="  ")

    with connect_qsse_db() as conn:
        applied = apply_validated_exercise_2025(conn, author="Essai exercice")
        assert applied["count"] == 61
        assert applied["statistical_year"] == 2025
        single = attach_statistical_year(
            conn,
            [6701],
            2025,
            author="Essai exercice",
            justification="Confirmation individuelle du rattachement déjà validé.",
        )
        assert single["count"] == 1

    with connect_qsse_db() as conn:
        after = hors_casses_snapshot(conn)
        assert after["by_year"].get("2025") == 301
        assert after["by_year"].get("2026") == 193
        assert after["june_2026"] == 136
        assert after["undetermined"] == 61
        assert after["total"] == 494
        assert after["casses_by_year"] == before["casses_by_year"]
        for record_id, (event, saisie, closed, identity_id) in originals.items():
            current = conn.execute(
                """
                SELECT r.date_event, r.date_saisie, r.date_closed, r.identity_id, i.statistical_year
                FROM qsse_records r
                JOIN qsse_fnc_identity i ON i.id = r.identity_id
                WHERE r.id = ?
                """,
                (record_id,),
            ).fetchone()
            assert (current["date_event"], current["date_saisie"], current["date_closed"]) == (event, saisie, closed)
            assert int(current["identity_id"]) == identity_id
            assert int(current["statistical_year"]) == 2025
        kept = conn.execute(
            """
            SELECT r.id, i.statistical_year
            FROM qsse_records r
            JOIN qsse_fnc_identity i ON i.id = r.identity_id
            WHERE r.id = ANY(?)
            """,
            (list(KEPT_IN_SOURCE_YEAR_RECORD_IDS),),
        ).fetchall()
        assert len(kept) == len(KEPT_IN_SOURCE_YEAR_RECORD_IDS)
        assert all(row["statistical_year"] is None for row in kept)
        traces = conn.execute("SELECT count(*) AS n FROM qsse_statistical_attachment").fetchone()["n"]
        assert int(traces) == 62
        assert conn.execute("SELECT count(*) AS n FROM qsse_rex_drafts").fetchone()["n"] == drafts_before
        assert conn.execute("SELECT count(*) AS n FROM qsse_documents").fetchone()["n"] == documents_before
        assert conn.execute("SELECT count(*) AS n FROM qsse_rex_case").fetchone()["n"] == cases_before
        assert drafts_before == 168

        source = conn.execute("SELECT * FROM qsse_records WHERE id = ?", (6701,)).fetchone()
        identity = conn.execute(
            "SELECT id, content_fingerprint FROM qsse_fnc_identity WHERE id = ?",
            (int(source["identity_id"]),),
        ).fetchone()
        record = {column: source[column] for column in _EXCEL_COLUMNS}
        record["title"] = "Titre revu par une synchronisation d'essai"
        QsseSyncService()._update_event(
            conn,
            {
                "record": record,
                "record_id": 6701,
                "identity_id": int(identity["id"]),
                "fingerprint": identity["content_fingerprint"],
                "conflicts": [],
            },
        )
        synced = conn.execute(
            """
            SELECT r.date_event, r.title, r.identity_id, i.statistical_year
            FROM qsse_records r
            JOIN qsse_fnc_identity i ON i.id = r.identity_id
            WHERE r.id = 6701
            """
        ).fetchone()
        assert synced["date_event"] == originals[6701][0]
        assert synced["title"] == "Titre revu par une synchronisation d'essai"
        assert int(synced["identity_id"]) == originals[6701][3]
        assert int(synced["statistical_year"]) == 2025

        rows_2025 = _fnc_presentation_rows(conn, 2025)
        rows_2026 = _fnc_presentation_rows(conn, 2026)
        assert len(rows_2025) == 301
        assert len(rows_2026) == 193
        assert 6701 in {int(row["id"]) for row in rows_2025}
        assert 6701 not in {int(row["id"]) for row in rows_2026}
        on_registre_sheet = conn.execute(
            """
            SELECT count(*) AS n
            FROM qsse_records
            WHERE id = ANY(?)
              AND btrim(coalesce(sheet_name, '')) = 'Registre FNC'
            """,
            ([int(row["id"]) for row in rows_2025],),
        ).fetchone()["n"]
        assert int(on_registre_sheet) == 61

    stats_2025 = qsse_analysis_stats(year=2025)
    stats_2026 = qsse_analysis_stats(year=2026)
    assert stats_2025["fnc"]["total"] == 301
    assert stats_2025["fnc"]["undetermined_quarter"] == 61
    assert any(item["quarter"] == "undetermined" and item["total"] == 61 for item in stats_2025["fnc"]["by_quarter"])
    assert stats_2026["fnc"]["total"] == 193
    assert stats_2026["fnc"]["undetermined_quarter"] == 0
    assert stats_2025["casses"]["total"] == 1
    assert stats_2026["casses"]["total"] == 19
    assert stats_2025["fnc"]["total"] + stats_2026["fnc"]["total"] == 494

    with _connect(_env(), TARGET_DATABASE) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0008_qsse_statistical_year"
        assert connection.execute("SELECT current_database()").fetchone()[0] == TARGET_DATABASE
        assert SOURCE_DATABASE == "ralab5_beta"
