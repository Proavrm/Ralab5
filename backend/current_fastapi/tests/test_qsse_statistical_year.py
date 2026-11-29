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
    _build_forward_qsse_copy,
    _connect,
    _env,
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
def year_copy():
    if not (BACKEND / ".env.postgres").exists():
        pytest.skip("PostgreSQL local non configuré")
    values = _env()
    before_version, before_count = _source_guard(values)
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
        _build_forward_qsse_copy(values, TARGET_DATABASE, upgrade_to="0008_qsse_statistical_year")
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
        assert before["undetermined"] == 0
        assert before["total"] == sum(before["by_year"].values())
        assert before["total"] > 0
        assert before["by_year"].get("2026", 0) >= len(VALIDATED_EXERCISE_2025_RECORD_IDS)
        june_moved = int(
            conn.execute(
                """
                SELECT count(*)
                FROM qsse_records
                WHERE id = ANY(?)
                  AND (
                    (btrim(coalesce(date_event, '')) ~ '^[0-9]{4}-'
                     AND substring(btrim(date_event) from 6 for 5) <= '06-30')
                    OR
                    (btrim(coalesce(date_event, '')) ~ '^[0-9]{2}/[0-9]{2}/[0-9]{4}'
                     AND substring(btrim(date_event) from 4 for 2) || '-' || substring(btrim(date_event) from 1 for 2) <= '06-30')
                  )
                """,
                (list(VALIDATED_EXERCISE_2025_RECORD_IDS),),
            ).fetchone()[0]
        )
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
        moved = len(VALIDATED_EXERCISE_2025_RECORD_IDS)
        assert after["by_year"].get("2025") == before["by_year"].get("2025", 0) + moved
        assert after["by_year"].get("2026") == before["by_year"].get("2026", 0) - moved
        assert after["june_2026"] == before["june_2026"] - june_moved
        assert after["undetermined"] == moved
        assert after["total"] == before["total"]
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

        source = conn.execute("SELECT * FROM qsse_records WHERE id = ?", (6701,)).fetchone()
        identity = conn.execute(
            "SELECT id, content_fingerprint FROM qsse_fnc_identity WHERE id = ?",
            (int(source["identity_id"]),),
        ).fetchone()
        record = {column: source[column] for column in _EXCEL_COLUMNS}
        revised_title = "Titre revu par une synchronisation d'essai"
        record["title"] = revised_title
        QsseSyncService()._update_event(
            conn,
            {
                "record": record,
                "record_id": 6701,
                "identity_id": int(identity["id"]),
                "fingerprint": identity["content_fingerprint"],
                "field_changes": [{"field": "title", "value": revised_title}],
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
        assert synced["title"] == revised_title
        assert int(synced["identity_id"]) == originals[6701][3]
        assert int(synced["statistical_year"]) == 2025

        rows_2025 = _fnc_presentation_rows(conn, 2025)
        rows_2026 = _fnc_presentation_rows(conn, 2026)
        assert len(rows_2025) == after["by_year"].get("2025")
        assert len(rows_2026) == after["by_year"].get("2026")
        expected_stats = {
            "2025": after["by_year"].get("2025"),
            "2026": after["by_year"].get("2026"),
            "casses_2025": after["casses_by_year"].get("2025", 0),
            "casses_2026": after["casses_by_year"].get("2026", 0),
            "total": after["total"],
        }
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
    moved = len(VALIDATED_EXERCISE_2025_RECORD_IDS)
    assert stats_2025["fnc"]["total"] == expected_stats["2025"]
    assert stats_2025["fnc"]["undetermined_quarter"] == moved
    assert any(item["quarter"] == "undetermined" and item["total"] == moved for item in stats_2025["fnc"]["by_quarter"])
    assert stats_2026["fnc"]["total"] == expected_stats["2026"]
    assert stats_2026["fnc"]["undetermined_quarter"] == 0
    assert stats_2025["casses"]["total"] == expected_stats["casses_2025"]
    assert stats_2026["casses"]["total"] == expected_stats["casses_2026"]
    assert stats_2025["fnc"]["total"] + stats_2026["fnc"]["total"] == expected_stats["total"]

    with _connect(_env(), TARGET_DATABASE) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0008_qsse_statistical_year"
        assert connection.execute("SELECT current_database()").fetchone()[0] == TARGET_DATABASE
        assert SOURCE_DATABASE == "ralab5_beta"
