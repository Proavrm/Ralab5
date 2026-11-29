"""Synchronisation Excel sur une copie. N'écrit pas dans ralab5_beta."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest
from openpyxl import Workbook

from app.services.qsse_identity_service import initialize_existing_identities
from app.services.qsse_identity_service import (
    display_expr,
    effective_view_ready,
    event_from_clause,
    fact_year_expr,
)
from app.services.qsse_sync_service import FNC_REGISTER_SCOPE, REGISTER_SCOPE_SHEETS, QsseSyncService
from tests.test_qsse_identity_migration import (
    _alembic,
    _connect,
    _env,
    _recreate_target,
    _restore_source,
    _snapshot,
    _source_guard,
    BACKEND,
)

TARGET_DATABASE = "ralab5_beta_tmp_qsse_sync"
FNC_TARGET_DATABASE = "ralab5_beta_tmp_qsse_fnc"
MANUAL_TARGET_DATABASE = "ralab5_beta_tmp_qsse_manual"
REGISTER_TARGET_DATABASE = "ralab5_beta_tmp_qsse_registers"
PASD_TARGET_DATABASE = "ralab5_beta_tmp_qsse_pasd"
REAL_FNC_WORKBOOK = Path(r"C:\Users\marco\Downloads\Suivi des indicateurs 2026 (1).xlsx")
REAL_FNC_SHA256 = "786aaeecb70a5c36ac9965362d093e8fcf07d94de53e867bea81c8793e342364"
HEADERS = [
    "Date de l'évènement",
    "Date de saisie",
    "Date de clôture",
    "Agence",
    "Chantier ou site concerné",
    "Récit de l'événement",
    "Cause",
    "Traitement",
    "Statut",
    "Document de référence",
    "Nom / prénom",
]


def _statuses(connection) -> list[tuple[str, int]]:
    return [
        (str(row[0]), int(row[1]))
        for row in connection.execute(
            "SELECT status, count(*) FROM qsse.qsse_rex_drafts GROUP BY status ORDER BY status"
        ).fetchall()
    ]


def _app_url(values: dict[str, str]) -> str:
    return (
        "postgresql+psycopg://"
        f'{values["POSTGRES_USER"]}:{values["POSTGRES_PASSWORD"]}'
        f'@{values["POSTGRES_HOST"]}:{values["POSTGRES_PORT"]}/{TARGET_DATABASE}'
    )


def _workbook(path: Path, events: list[dict], indicators: list[dict] | None = None) -> None:
    book = Workbook()
    sheet = book.active
    sheet.title = "Registre FNC"
    for column, header in enumerate(HEADERS, start=1):
        sheet.cell(2, column, header)
    for offset, event in enumerate(events):
        values = [
            event.get("date_event", ""),
            event.get("date_saisie", ""),
            event.get("date_closed", ""),
            event.get("agency", "ZZ"),
            event.get("site", "Chantier sync"),
            event.get("title", ""),
            event.get("cause", "Cause sync"),
            event.get("treatment", "Traitement sync"),
            event.get("status", "Ouvert"),
            event.get("reference", ""),
            event.get("person", "Equipe sync"),
        ]
        for column, value in enumerate(values, start=1):
            sheet.cell(3 + offset, column, value)
    indicator = book.create_sheet("FNC")
    indicator.cell(2, 1, "Agence")
    indicator.cell(2, 2, "Nom / prénom")
    indicator.cell(2, 3, "Commentaire")
    for offset, row in enumerate(indicators or []):
        indicator.cell(3 + offset, 1, row.get("agency", "ZZ"))
        indicator.cell(3 + offset, 2, row.get("person", "Indicateur mars"))
        indicator.cell(3 + offset, 3, row.get("comment", "Mensuel"))
    book.save(path)


@pytest.fixture(scope="module")
def synced_copy(tmp_path_factory):
    if not (BACKEND / ".env.postgres").exists():
        pytest.skip("PostgreSQL local non configuré")
    values = _env()
    before_version, before_count = _source_guard(values)
    _recreate_target(values, TARGET_DATABASE)
    dump_path = tmp_path_factory.mktemp("qsse-sync") / "beta.dump"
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
        _upgrade_if_behind(values, TARGET_DATABASE, "0011_qsse_sync_scope")
        with _connect(values, TARGET_DATABASE) as connection:
            before = _snapshot(connection)
            statuses = _statuses(connection)
        os.environ["RALAB_DB_ENGINE"] = "postgres"
        os.environ["RALAB_DB_PURPOSE"] = "test"
        os.environ["RALAB_TEST_DATABASE_URL"] = _app_url(values)
        os.environ.pop("RALAB_ALLOW_DEV_DATABASE", None)
        os.environ.pop("RALAB_ALLOW_PERSISTENT_TEST_DATABASE", None)
        get_engine.cache_clear()
        with connect_qsse_db() as conn:
            summary = initialize_existing_identities(conn)
        yield values, before, statuses, summary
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
            raise RuntimeError("La base de travail a changé pendant la synchronisation.")
        with _connect(values, "postgres") as connection:
            connection.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
                (TARGET_DATABASE,),
            )
            connection.execute(f'DROP DATABASE IF EXISTS "{TARGET_DATABASE}"')


def _upgrade_if_behind(values: dict[str, str], database: str, revision: str) -> None:
    """N'avance Alembic que si la copie restaurée est encore en amont."""
    with _connect(values, database) as connection:
        current = str(connection.execute("SELECT version_num FROM alembic_version").fetchone()[0])
    if current.split("_", 1)[0] < revision.split("_", 1)[0]:
        _alembic(values, "upgrade", revision, database)


def _assert_identity_census(conn) -> int:
    """Chaque événement a une identité, sans doublon. Le total n'est pas figé."""
    identities = int(conn.execute("SELECT count(*) FROM qsse_fnc_identity").fetchone()[0] or 0)
    events = int(conn.execute(
        "SELECT count(*) FROM qsse_records WHERE record_kind = 'event'"
    ).fetchone()[0] or 0)
    linked = int(conn.execute(
        "SELECT count(*) FROM qsse_records WHERE record_kind = 'event' AND identity_id IS NOT NULL"
    ).fetchone()[0] or 0)
    duplicate_current = int(conn.execute(
        """
        SELECT count(*) FROM (
            SELECT current_record_id FROM qsse_fnc_identity
            WHERE current_record_id IS NOT NULL
            GROUP BY current_record_id HAVING count(*) > 1
        ) duplicated
        """
    ).fetchone()[0] or 0)
    duplicate_keys = int(conn.execute(
        """
        SELECT count(*) FROM (
            SELECT stable_key FROM qsse_fnc_identity
            GROUP BY stable_key HAVING count(*) > 1
        ) duplicated
        """
    ).fetchone()[0] or 0)
    if identities < 1 or events < 1 or linked != events or duplicate_current or duplicate_keys:
        raise RuntimeError(
            "Identités incohérentes: "
            f"events={events}, linked={linked}, identities={identities}, "
            f"doublons={duplicate_current}/{duplicate_keys}."
        )
    return identities


def _seed_referenced_event(service: QsseSyncService, directory: Path, reference: str, title: str, date_event: str, date_saisie: str):
    """Crée la fiche de ce test si elle n'existe pas encore dans la copie."""
    from app.core.database import connect_qsse_db

    with connect_qsse_db() as conn:
        existing = conn.execute(
            "SELECT id, identity_id FROM qsse_records WHERE document_reference = ?",
            (reference,),
        ).fetchone()
    if existing is not None:
        return existing
    path = directory / f"zz-seed-{reference}.xlsx"
    _workbook(path, [{
        "title": title,
        "reference": reference,
        "date_event": date_event,
        "date_saisie": date_saisie,
    }])
    preview = service.preview(path, 2026)
    _confirm(service, preview)
    service.apply(preview["batch_id"])
    with connect_qsse_db() as conn:
        return conn.execute(
            "SELECT id, identity_id FROM qsse_records WHERE document_reference = ?",
            (reference,),
        ).fetchone()


def _confirm(service: QsseSyncService, preview: dict) -> None:
    """Lie une ligne à l'identité du même titre, ou accepte une ligne sans candidat."""
    decisions = []
    for item in preview["items"]:
        if not item["requires_confirmation"]:
            continue
        candidates = item.get("candidates") or []
        chosen = next(
            (
                candidate
                for candidate in candidates
                if item.get("title") and candidate.get("title") == item.get("title")
            ),
            None,
        )
        if chosen is None and len(candidates) == 1:
            chosen = candidates[0]
        if chosen is None:
            decisions.append({"item_id": item["review_item_id"], "resolution": "created"})
        else:
            decisions.append({
                "item_id": item["review_item_id"],
                "resolution": "linked",
                "identity_id": int(chosen["identity_id"]),
            })
    if decisions:
        ready = service.decide(preview["batch_id"], decisions)
        assert ready["ready_to_apply"] is True


def test_excel_sync_preserves_identity_documents_and_rex(synced_copy, tmp_path: Path):
    _values, before, statuses, summary = synced_copy
    assert summary["identities_created"] == 0
    assert summary["records_linked"] == 0
    assert summary["identities_after"] == summary["identities_before"]
    assert summary["identities_after"] >= summary["events"] > 0
    assert summary["indicator_identities"] == 0
    assert before["qsse_records_count"] >= summary["events"]
    assert statuses and all(count > 0 for _status, count in statuses)
    service = QsseSyncService()
    from app.core.database import connect_qsse_db

    events = [
        {"title": "Fuite vanne A", "reference": "REF-SYNC-A", "date_event": "2025-06-01", "date_saisie": "2026-01-15"},
        {"title": "Fuite vanne B", "reference": "REF-SYNC-B", "date_event": "2026-02-02", "date_saisie": "2026-02-03"},
        {"title": "Doublon un", "reference": "REF-SYNC-DUP", "date_event": "2026-03-03", "date_saisie": "2026-03-04"},
        {"title": "Doublon deux", "reference": "REF-SYNC-DUP", "date_event": "2026-03-05", "date_saisie": "2026-03-06"},
        {"title": "Sans reference unique", "reference": "", "date_event": "2026-04-04", "date_saisie": "2026-04-05"},
        {"title": "Sans reference proche", "reference": "", "date_event": "2026-04-06", "date_saisie": "2026-04-07"},
    ]
    first = tmp_path / "zz-phase3-sync.xlsx"
    _workbook(first, events, [{"person": "Indicateur mars", "comment": "Mars"}])
    blocked = service.preview(first, 2026)
    assert blocked["ambiguous"] == 4
    assert blocked["new"] == 2
    assert any("Sans reference unique" in reason for reason in blocked["block_reasons"])
    assert any("Sans reference proche" in reason for reason in blocked["block_reasons"])
    assert blocked["indicators"] == 1
    assert blocked["ready_to_apply"] is False
    with pytest.raises(ValueError, match="confirmer"):
        service.apply(blocked["batch_id"])
    with _connect(_values, TARGET_DATABASE) as connection:
        assert _snapshot(connection)["qsse_records_count"] == before["qsse_records_count"]

    _confirm(service, blocked)
    applied = service.apply(blocked["batch_id"])
    assert applied["status"] == "applied"
    assert applied["new"] == 6
    assert applied["identities_removed"] == 0
    with connect_qsse_db() as conn:
        stored = conn.execute(
            """
            SELECT id, source_year, date_event, date_saisie, identity_id
            FROM qsse_records
            WHERE document_reference = 'REF-SYNC-A'
            """
        ).fetchone()
        indicator = conn.execute(
            """
            SELECT id, identity_id, record_kind, sheet_name, title FROM qsse_records
            WHERE record_kind <> 'event' AND source_file = 'zz-phase3-sync.xlsx'
            """
        ).fetchone()
        identities = conn.execute("SELECT count(*) FROM qsse_fnc_identity").fetchone()[0]
    assert int(stored["source_year"]) == 2026
    assert str(stored["date_event"]).startswith("2025-06-01")
    assert str(stored["date_saisie"]).startswith("2026-01-15")
    assert indicator["record_kind"] != "event"
    assert indicator["identity_id"] is None
    assert int(identities) == int(summary["identities_after"]) + int(applied["new"])
    from api.qualite import _fnc_presentation_rows
    with connect_qsse_db() as conn:
        in_2025 = {int(row["id"]) for row in _fnc_presentation_rows(conn, 2025)}
        in_2026 = {int(row["id"]) for row in _fnc_presentation_rows(conn, 2026)}
    assert int(stored["id"]) in in_2025
    assert int(stored["id"]) not in in_2026

    again = service.preview(first, 2026)
    assert again["new"] == 0
    assert again["ambiguous"] == 0
    assert again["matched"] == 6
    repeated = service.apply(again["batch_id"])
    assert repeated["identities_created"] == 0
    with connect_qsse_db() as conn:
        same = conn.execute(
            "SELECT id FROM qsse_records WHERE document_reference = 'REF-SYNC-A'"
        ).fetchone()
    assert int(same["id"]) == int(stored["id"])

    moved = [
        {"title": "Fuite vanne B corrigee", "reference": "REF-SYNC-B", "date_event": "2026-02-02", "date_saisie": "2026-02-03"},
        {"title": "Doublon un", "reference": "REF-SYNC-DUP", "date_event": "2026-03-03", "date_saisie": "2026-03-04"},
        {"title": "Doublon deux", "reference": "REF-SYNC-DUP", "date_event": "2026-03-05", "date_saisie": "2026-03-06"},
        {"title": "Sans reference proche", "reference": "", "date_event": "2026-04-06", "date_saisie": "2026-04-07"},
        {"title": "Fuite vanne A", "reference": "REF-SYNC-A", "date_event": "2025-06-01", "date_saisie": "2026-01-15"},
        {"title": "Nouvelle ligne C", "reference": "REF-SYNC-C", "date_event": "2026-08-08", "date_saisie": "2026-08-09"},
    ]
    second = first
    _workbook(second, moved, [{"person": "Indicateur mars", "comment": "Mars revu"}])
    changed = service.preview(second, 2026)
    assert changed["missing"] == 1
    assert changed["new"] == 1
    assert [(item["title"], item["reason"], item["document_reference"]) for item in changed["items"] if item["kind"] == "ambiguous"] == [
        ("Doublon un", "ambiguous_reference", "REF-SYNC-DUP"),
        ("Doublon deux", "ambiguous_reference", "REF-SYNC-DUP"),
        ("Sans reference proche", "fingerprint_candidate", ""),
    ]
    assert changed["ready_to_apply"] is False
    with pytest.raises(ValueError, match="confirmer"):
        service.apply(changed["batch_id"])
    _confirm(service, changed)
    applied_change = service.apply(changed["batch_id"])
    assert applied_change["identities_removed"] == 0
    with connect_qsse_db() as conn:
        row_b = conn.execute(
            "SELECT id, title FROM qsse_records WHERE document_reference = 'REF-SYNC-B'"
        ).fetchone()
        row_a = conn.execute(
            "SELECT id, row_index FROM qsse_records WHERE document_reference = 'REF-SYNC-A'"
        ).fetchone()
        absent = conn.execute(
            """
            SELECT i.link_status, r.id
            FROM qsse_records r
            JOIN qsse_fnc_identity i ON i.id = r.identity_id
            WHERE r.title = 'Sans reference unique'
            """
        ).fetchone()
        indicator_after = conn.execute(
            "SELECT id, identity_id FROM qsse_records WHERE id = ?",
            (int(indicator["id"]),),
        ).fetchone()
    assert "corrigee" in str(row_b["title"])
    assert int(row_a["id"]) == int(stored["id"])
    assert int(row_a["row_index"]) != 3
    assert absent["link_status"] == "missing_from_workbook"
    assert int(indicator_after["id"]) == int(indicator["id"])
    assert indicator_after["identity_id"] is None

    from api.qualite import QsseRecordCellUpdateSchema, qsse_analysis_stats, update_qsse_record_cell
    before_2098 = qsse_analysis_stats(year=2098, include_backlog=True, backlog_year=None)["fnc"]["total"]
    update_qsse_record_cell(
        int(stored["id"]),
        QsseRecordCellUpdateSchema(field="date_event", value="2098-02-15"),
    )
    corrected = [
        {"title": "Fuite vanne B corrigee", "reference": "REF-SYNC-B", "date_event": "2026-02-02", "date_saisie": "2026-02-03"},
        {"title": "Doublon un", "reference": "REF-SYNC-DUP", "date_event": "2026-03-03", "date_saisie": "2026-03-04"},
        {"title": "Doublon deux", "reference": "REF-SYNC-DUP", "date_event": "2026-03-05", "date_saisie": "2026-03-06"},
        {"title": "Sans reference proche", "reference": "", "date_event": "2026-04-06", "date_saisie": "2026-04-07"},
        {"title": "Fuite vanne A", "reference": "REF-SYNC-A", "date_event": "2024-03-01", "date_saisie": "2026-01-15"},
        {"title": "Nouvelle ligne C", "reference": "REF-SYNC-C", "date_event": "2026-08-08", "date_saisie": "2026-08-09"},
        {"title": "Date illisible", "reference": "REF-SYNC-BAD", "date_event": "pas une date", "date_saisie": "2026-09-01"},
    ]
    after_correction = qsse_analysis_stats(year=2098, include_backlog=True, backlog_year=None)["fnc"]["total"]
    assert after_correction == before_2098 + 1
    third = first
    _workbook(third, corrected, [{"person": "Indicateur mars", "comment": "Mars revu"}])
    conflict = service.preview(third, 2026)
    _confirm(service, conflict)
    service.apply(conflict["batch_id"])
    with connect_qsse_db() as conn:
        excel_date = conn.execute(
            "SELECT date_event, date_saisie, source_year FROM qsse_records WHERE id = ?",
            (int(stored["id"]),),
        ).fetchone()
        effective = conn.execute(
            """
            SELECT e.effective_date_event, o.value_text, o.pending_excel_value, o.has_excel_conflict
            FROM qsse_record_effective e
            JOIN qsse_records r ON r.id = e.id
            JOIN qsse_field_override o ON o.identity_id = r.identity_id AND o.field_name = 'date_event'
            WHERE r.id = ?
            """,
            (int(stored["id"]),),
        ).fetchone()
        bad = conn.execute(
            "SELECT id, date_event FROM qsse_records WHERE document_reference = 'REF-SYNC-BAD'"
        ).fetchone()
        years = {
            2024: {int(row["id"]) for row in _fnc_presentation_rows(conn, 2024)},
            2098: {int(row["id"]) for row in _fnc_presentation_rows(conn, 2098)},
        }
    assert str(excel_date["date_event"]).startswith("2024-03-01")
    assert str(excel_date["date_saisie"]).startswith("2026-01-15")
    assert int(excel_date["source_year"]) == 2026
    assert str(effective["value_text"]).startswith("2098-02-15")
    assert str(effective["effective_date_event"]).startswith("2098-02-15")
    assert bool(effective["has_excel_conflict"]) is True
    assert int(stored["id"]) in years[2098]
    assert int(stored["id"]) not in years[2024]
    assert bad["id"] not in years[2024]
    assert bad["id"] not in years[2098]
    after_sync = qsse_analysis_stats(year=2098, include_backlog=True, backlog_year=None)["fnc"]["total"]
    assert after_sync == after_correction

    other_year = tmp_path / "zz-phase3-2025.xlsx"
    _workbook(other_year, [{"title": "Fait archive", "reference": "REF-SYNC-2025", "date_event": "2025-01-10", "date_saisie": "2025-01-11"}])
    older = service.preview(other_year, 2025)
    service.apply(older["batch_id"])
    with connect_qsse_db() as conn:
        still = conn.execute(
            "SELECT count(*) FROM qsse_records WHERE source_file = 'zz-phase3-sync.xlsx'"
        ).fetchone()[0]
        archive = conn.execute(
            "SELECT count(*) FROM qsse_records WHERE document_reference = 'REF-SYNC-2025'"
        ).fetchone()[0]
    assert int(still) > 0
    assert int(archive) == 1

    boom_file = tmp_path / "zz-phase3-boom.xlsx"
    _workbook(
        boom_file,
        [
            {"title": "Boom un", "reference": "REF-SYNC-BOOM-1", "date_event": "2026-10-10", "date_saisie": "2026-10-11"},
            {"title": "Boom deux", "reference": "REF-SYNC-BOOM-2", "date_event": "2026-10-12", "date_saisie": "2026-10-13"},
        ],
    )
    with connect_qsse_db() as conn:
        before_boom = conn.execute("SELECT count(*) FROM qsse_records").fetchone()[0]

    class BoomSync(QsseSyncService):
        def __init__(self):
            super().__init__()
            self.inserts = 0

        def _insert_event(self, conn, item, batch_id):
            self.inserts += 1
            if self.inserts >= 2:
                raise RuntimeError("Interruption volontaire")
            return super()._insert_event(conn, item, batch_id)

    boom_preview = service.preview(boom_file, 2026)
    with pytest.raises(RuntimeError, match="Interruption volontaire"):
        BoomSync().apply(boom_preview["batch_id"])
    with connect_qsse_db() as conn:
        after_boom = conn.execute("SELECT count(*) FROM qsse_records").fetchone()[0]
        boom_rows = conn.execute(
            "SELECT count(*) FROM qsse_records WHERE document_reference LIKE 'REF-SYNC-BOOM%'"
        ).fetchone()[0]
    assert int(after_boom) == int(before_boom)
    assert int(boom_rows) == 0
    recovered = service.preview(boom_file, 2026)
    service.apply(recovered["batch_id"])
    with connect_qsse_db() as conn:
        recovered_rows = conn.execute(
            "SELECT count(*) FROM qsse_records WHERE document_reference LIKE 'REF-SYNC-BOOM%'"
        ).fetchone()[0]

    with _connect(_values, TARGET_DATABASE) as connection:
        final = _snapshot(connection)
        final_statuses = _statuses(connection)
        document = connection.execute(
            "SELECT id, qsse_record_id, stored_name, file_size FROM qsse.qsse_documents"
        ).fetchone()
    assert int(recovered_rows) == 2
    assert final["documents_digest"] == before["documents_digest"]
    assert final["drafts_digest"] == before["drafts_digest"]
    assert final_statuses == statuses
    assert int(document[3]) > 0
    with connect_qsse_db() as conn:
        with pytest.raises(Exception):
            conn.execute("DELETE FROM qsse_records WHERE id = ?", (int(document[1]),))
        still_there = conn.execute(
            "SELECT count(*) FROM qsse_documents WHERE id = ?",
            (int(document[0]),),
        ).fetchone()[0]
        indicator_identities = conn.execute(
            "SELECT count(*) FROM qsse_records WHERE record_kind <> 'event' AND identity_id IS NOT NULL"
        ).fetchone()[0]
    assert int(still_there) == 1
    assert int(indicator_identities) == 0


def test_fingerprint_never_binds_another_occurrence(synced_copy, tmp_path: Path):
    service = QsseSyncService()
    from app.core.database import connect_qsse_db

    same = {"title": "Texte identique", "reference": "", "date_event": "2026-05-05", "date_saisie": "2026-05-06"}
    first = tmp_path / "zz-finger-a.xlsx"
    _workbook(first, [same])
    preview = service.preview(first, 2026)
    assert preview["new"] == 0
    assert preview["ambiguous"] == 1
    assert preview["matched"] == 0
    assert preview["items"][0]["reason"] == "missing_reference"
    with pytest.raises(ValueError, match="confirmer"):
        service.apply(preview["batch_id"])
    service.decide(preview["batch_id"], [{
        "item_id": preview["items"][0]["review_item_id"],
        "resolution": "created",
    }])
    service.apply(preview["batch_id"])

    again = service.preview(first, 2026)
    assert again["matched"] == 1
    assert again["ambiguous"] == 0
    assert again["new"] == 0
    service.apply(again["batch_id"])

    other = tmp_path / "zz-finger-b.xlsx"
    _workbook(other, [same])
    foreign = service.preview(other, 2026)
    assert foreign["matched"] == 0
    assert foreign["ambiguous"] == 1
    assert foreign["items"][0]["reason"] == "fingerprint_candidate"
    with pytest.raises(ValueError, match="confirmer"):
        service.apply(foreign["batch_id"])
    pending = next(item for item in foreign["items"] if item["requires_confirmation"])
    service.decide(foreign["batch_id"], [{
        "item_id": pending["review_item_id"],
        "resolution": "created",
    }])
    created = service.apply(foreign["batch_id"])
    assert created["new"] == 1
    with connect_qsse_db() as conn:
        copies = conn.execute(
            "SELECT count(*) FROM qsse_records WHERE title = 'Texte identique'"
        ).fetchone()[0]
    assert int(copies) == 2

    third = tmp_path / "zz-finger-c.xlsx"
    _workbook(third, [same, same])
    doubled = service.preview(third, 2026)
    assert doubled["matched"] == 0
    assert doubled["ambiguous"] == 2
    assert all(item["reason"] == "fingerprint_candidate" for item in doubled["items"] if item["requires_confirmation"])

    stable = tmp_path / "zz-stable.xlsx"
    _workbook(stable, [{"title": "Titre preview", "reference": "REF-STABLE", "date_event": "2026-06-06", "date_saisie": "2026-06-07"}])
    stored = service.preview(stable, 2026)
    _workbook(stable, [{"title": "Titre change apres", "reference": "REF-STABLE", "date_event": "2026-06-06", "date_saisie": "2026-06-07"}])
    applied = service.apply(stored["batch_id"])
    assert applied["new"] == 1
    with connect_qsse_db() as conn:
        kept = conn.execute(
            "SELECT title FROM qsse_records WHERE document_reference = 'REF-STABLE'"
        ).fetchone()
    assert kept["title"] == "Titre preview"


def test_legacy_column_edit_is_confirmed_before_protection(synced_copy, tmp_path: Path):
    from app.core.database import connect_qsse_db
    from app.services.qsse_legacy_correction_service import (
        inspect_legacy_corrections,
        protect_confirmed_corrections,
    )

    service = QsseSyncService()
    reference = "REF-SYNC-LEGACY"
    _seed_referenced_event(
        service, tmp_path, reference, "Fuite vanne legacy", "2026-02-02", "2026-02-03",
    )
    with connect_qsse_db() as conn:
        conn.execute(
            "UPDATE qsse_records SET title = ? WHERE document_reference = ?",
            ("Titre local ancien", reference),
        )
        before = inspect_legacy_corrections(conn)
        match = [
            item for item in before["items"]
            if item["document_reference"] == reference and item["field"] == "title"
        ]
        assert len(match) == 1
        assert match[0]["stored_value"] == "Titre local ancien"
        protected = protect_confirmed_corrections(conn, [{"record_id": match[0]["record_id"], "field": "title"}])
        assert protected["protected"] == 1
        with pytest.raises(ValueError, match="pas une correction"):
            protect_confirmed_corrections(conn, [{"record_id": match[0]["record_id"], "field": "agency"}])

    book = tmp_path / "zz-phase3-legacy.xlsx"
    _workbook(book, [{
        "title": "Fuite vanne legacy corrigee",
        "reference": reference,
        "date_event": "2026-02-02",
        "date_saisie": "2026-02-03",
    }])
    preview = service.preview(book, 2026)
    title_conflicts = [
        detail["field"]
        for item in preview["items"]
        if item.get("document_reference") == reference
        for detail in item.get("conflict_details") or []
    ]
    assert "title" in title_conflicts
    _confirm(service, preview)
    service.apply(preview["batch_id"])
    with connect_qsse_db() as conn:
        row = conn.execute(
            """
            SELECT r.title, o.value_text
            FROM qsse_records r
            JOIN qsse_field_override o ON o.identity_id = r.identity_id AND o.field_name = 'title'
            WHERE r.document_reference = ?
            """,
            (reference,),
        ).fetchone()
    assert row["title"] == "Fuite vanne legacy corrigee"
    assert row["value_text"] == "Titre local ancien"


def test_sync_keeps_statistical_attachment_and_rex(synced_copy, tmp_path: Path):
    from app.core.database import connect_qsse_db
    from app.services.qsse_rex_case_service import create_case
    from app.services.qsse_statistical_year_service import attach_statistical_year

    service = QsseSyncService()
    reference = "REF-SYNC-KEEP"
    _seed_referenced_event(
        service, tmp_path, reference, "Fuite vanne conservation", "2025-06-01", "2026-01-15",
    )
    with connect_qsse_db() as conn:
        record = conn.execute(
            "SELECT id, identity_id FROM qsse_records WHERE document_reference = ?",
            (reference,),
        ).fetchone()
        attach_statistical_year(conn, [int(record["id"])], 2025, author="Essai sync", justification="Contrôle de conservation.")
        case = create_case(conn, [int(record["id"])], title="REX conservation sync", author="Essai sync")
        stable_before = conn.execute(
            "SELECT stable_key FROM qsse_fnc_identity WHERE id = ?",
            (int(record["identity_id"]),),
        ).fetchone()["stable_key"]
        drafts_before = conn.execute("SELECT count(*) FROM qsse_rex_drafts").fetchone()[0]
        documents_before = conn.execute("SELECT count(*) FROM qsse_documents").fetchone()[0]
    book = tmp_path / "zz-conservation.xlsx"
    _workbook(book, [{
        "title": "Fuite vanne conservation",
        "reference": reference,
        "date_event": "2024-03-01",
        "date_saisie": "2026-01-15",
    }])
    preview = service.preview(book, 2026)
    _confirm(service, preview)
    applied = service.apply(preview["batch_id"])
    assert applied["identities_removed"] == 0
    with connect_qsse_db() as conn:
        kept = conn.execute(
            """
            SELECT i.statistical_year, i.stable_key, r.id
            FROM qsse_records r
            JOIN qsse_fnc_identity i ON i.id = r.identity_id
            WHERE r.document_reference = ?
            """,
            (reference,),
        ).fetchone()
        traces = conn.execute(
            "SELECT count(*) FROM qsse_statistical_attachment WHERE identity_id = ?",
            (int(record["identity_id"]),),
        ).fetchone()[0]
        still_case = conn.execute(
            "SELECT status FROM qsse_rex_case WHERE id = ?",
            (int(case["id"]),),
        ).fetchone()
        copies = conn.execute(
            "SELECT count(*) FROM qsse_records WHERE document_reference = ?",
            (reference,),
        ).fetchone()[0]
        assert conn.execute("SELECT count(*) FROM qsse_rex_drafts").fetchone()[0] == drafts_before
        assert conn.execute("SELECT count(*) FROM qsse_documents").fetchone()[0] == documents_before
    assert int(kept["statistical_year"]) == 2025
    assert str(kept["stable_key"]) == str(stable_before)
    assert int(kept["id"]) == int(record["id"])
    assert int(traces) == 1
    assert still_case["status"] == "draft"
    assert int(copies) == 1


def test_unreferenced_row_needs_a_decision(synced_copy, tmp_path: Path):
    service = QsseSyncService()
    from app.core.database import connect_qsse_db

    path = tmp_path / "zz-noref.xlsx"
    _workbook(path, [{"title": "Sans reference decision", "reference": "", "date_event": "2026-07-07", "date_saisie": "2026-07-08"}])
    preview = service.preview(path, 2026)
    assert preview["new"] == 0
    assert preview["matched"] == 0
    assert preview["ambiguous"] == 1
    assert preview["ready_to_apply"] is False
    assert preview["items"][0]["excel"]["title"] == "Sans reference decision"
    assert preview["items"][0]["candidates"] == []
    with connect_qsse_db() as conn:
        before = conn.execute("SELECT count(*) FROM qsse_records WHERE title = 'Sans reference decision'").fetchone()[0]
    with pytest.raises(ValueError, match="confirmer"):
        service.apply(preview["batch_id"])
    with connect_qsse_db() as conn:
        after = conn.execute("SELECT count(*) FROM qsse_records WHERE title = 'Sans reference decision'").fetchone()[0]
    assert int(before) == 0
    assert int(after) == 0

    service.decide(preview["batch_id"], [{
        "item_id": preview["items"][0]["review_item_id"],
        "resolution": "created",
    }])
    created = service.apply(preview["batch_id"])
    assert created["new"] == 1
    again = service.preview(path, 2026)
    assert again["matched"] == 1
    assert again["new"] == 0
    assert again["ambiguous"] == 0
    service.apply(again["batch_id"])
    with connect_qsse_db() as conn:
        copies = conn.execute("SELECT count(*) FROM qsse_records WHERE title = 'Sans reference decision'").fetchone()[0]
    assert int(copies) == 1


def test_ignore_and_postpone_do_not_create_a_duplicate(synced_copy, tmp_path: Path):
    service = QsseSyncService()
    from app.core.database import connect_qsse_db

    path = tmp_path / "zz-ignore.xlsx"
    _workbook(path, [{"title": "Ligne a ignorer", "reference": "", "date_event": "2026-07-17", "date_saisie": "2026-07-18"}])
    preview = service.preview(path, 2026)
    item_id = preview["items"][0]["review_item_id"]
    held = service.decide(preview["batch_id"], [{"item_id": item_id, "resolution": "postponed"}])
    assert held["ready_to_apply"] is False
    with pytest.raises(ValueError, match="Ligne a ignorer"):
        service.apply(preview["batch_id"])
    service.decide(preview["batch_id"], [{"item_id": item_id, "resolution": "ignored"}])
    ignored = service.apply(preview["batch_id"])
    assert ignored["new"] == 0
    assert ignored["ignored"] == 1
    with connect_qsse_db() as conn:
        stored = conn.execute("SELECT count(*) FROM qsse_records WHERE title = 'Ligne a ignorer'").fetchone()[0]
    assert int(stored) == 0
    replay = service.preview(path, 2026)
    assert replay["ignored"] == 1
    assert replay["new"] == 0
    assert replay["ambiguous"] == 0
    assert replay["ready_to_apply"] is True
    service.apply(replay["batch_id"])
    with connect_qsse_db() as conn:
        still = conn.execute("SELECT count(*) FROM qsse_records WHERE title = 'Ligne a ignorer'").fetchone()[0]
    assert int(still) == 0


def test_row_index_is_only_a_hint(synced_copy, tmp_path: Path):
    service = QsseSyncService()
    from app.core.database import connect_qsse_db

    path = tmp_path / "zz-position.xlsx"
    _workbook(path, [{"title": "Titre origine position", "reference": "", "date_event": "2026-07-21", "date_saisie": "2026-07-22"}])
    preview = service.preview(path, 2026)
    service.decide(preview["batch_id"], [{
        "item_id": preview["items"][0]["review_item_id"],
        "resolution": "created",
    }])
    service.apply(preview["batch_id"])
    with connect_qsse_db() as conn:
        origin = conn.execute(
            """
            SELECT r.id, r.title, i.stable_key
            FROM qsse_records r
            JOIN qsse_fnc_identity i ON i.id = r.identity_id
            WHERE r.title = 'Titre origine position'
            """
        ).fetchone()
    _workbook(path, [{"title": "Titre deplace", "reference": "", "date_event": "2026-07-21", "date_saisie": "2026-07-22"}])
    moved = service.preview(path, 2026)
    pending = next(item for item in moved["items"] if item["title"] == "Titre deplace")
    assert pending["kind"] == "ambiguous"
    assert pending["match"] == "needs_decision"
    assert pending["requires_confirmation"] is True
    assert moved["new"] == 0
    assert [candidate["title"] for candidate in pending["candidates"]] == ["Titre origine position"]
    with pytest.raises(ValueError, match="confirmer"):
        service.apply(moved["batch_id"])
    service.decide(moved["batch_id"], [{
        "item_id": pending["review_item_id"],
        "resolution": "linked",
        "identity_id": pending["candidates"][0]["identity_id"],
    }])
    linked = service.apply(moved["batch_id"])
    assert linked["new"] == 0
    assert linked["matched"] == 1
    with connect_qsse_db() as conn:
        kept = conn.execute(
            """
            SELECT r.id, r.title, i.stable_key
            FROM qsse_records r
            JOIN qsse_fnc_identity i ON i.id = r.identity_id
            WHERE i.stable_key = ?
            """,
            (origin["stable_key"],),
        ).fetchall()
    assert len(kept) == 1
    assert int(kept[0]["id"]) == int(origin["id"])
    assert kept[0]["title"] == "Titre deplace"
    assert str(kept[0]["stable_key"]) == str(origin["stable_key"])


@pytest.fixture(scope="module")
def fnc_register_copy(tmp_path_factory):
    """Copie isolée pour le classeur réel. N'écrit pas dans ralab5_beta."""
    if not (BACKEND / ".env.postgres").exists() or not REAL_FNC_WORKBOOK.exists():
        pytest.skip("Classeur réel ou PostgreSQL local indisponible")
    digest = hashlib.sha256(REAL_FNC_WORKBOOK.read_bytes()).hexdigest()
    if digest != REAL_FNC_SHA256:
        pytest.skip("Le classeur réel ne correspond plus à l'audit")
    values = _env()
    before_version, before_count = _source_guard(values)
    _recreate_target(values, FNC_TARGET_DATABASE)
    dump_path = tmp_path_factory.mktemp("qsse-fnc") / "beta.dump"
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

    url = (
        "postgresql+psycopg://"
        f'{values["POSTGRES_USER"]}:{values["POSTGRES_PASSWORD"]}'
        f'@{values["POSTGRES_HOST"]}:{values["POSTGRES_PORT"]}/{FNC_TARGET_DATABASE}'
    )
    try:
        _restore_source(values, dump_path, FNC_TARGET_DATABASE)
        _upgrade_if_behind(values, FNC_TARGET_DATABASE, "0011_qsse_sync_scope")
        os.environ["RALAB_DB_ENGINE"] = "postgres"
        os.environ["RALAB_DB_PURPOSE"] = "test"
        os.environ["RALAB_TEST_DATABASE_URL"] = url
        os.environ.pop("RALAB_ALLOW_DEV_DATABASE", None)
        os.environ.pop("RALAB_ALLOW_PERSISTENT_TEST_DATABASE", None)
        get_engine.cache_clear()
        with connect_qsse_db() as conn:
            _assert_identity_census(conn)
        yield values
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
            raise RuntimeError("La base de travail a changé pendant la synchronisation FNC.")
        with _connect(values, "postgres") as connection:
            connection.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
                (FNC_TARGET_DATABASE,),
            )
            connection.execute(f'DROP DATABASE IF EXISTS "{FNC_TARGET_DATABASE}"')


def test_real_fnc_register_syncs_without_duplicates(fnc_register_copy):
    values = fnc_register_copy
    service = QsseSyncService()
    from app.core.database import connect_qsse_db

    expected_attachments = set(range(6701, 6714)) | set(range(6715, 6763))
    with _connect(values, FNC_TARGET_DATABASE) as connection:
        others_before = {
            row[0]: int(row[1])
            for row in connection.execute(
                """
                SELECT sheet_name, count(*)
                FROM qsse.qsse_records
                WHERE sheet_name <> 'Registre FNC'
                GROUP BY sheet_name
                """
            ).fetchall()
        }
        kept_before = connection.execute(
            """
            SELECT id, title, date_closed, document_reference
            FROM qsse.qsse_records
            WHERE id IN (6647, 6770, 6865, 6890, 6899, 6900)
            ORDER BY id
            """
        ).fetchall()
        narrative_before = {
            int(row[0]): row
            for row in connection.execute(
                """
                SELECT id, treatment, corrective_action, action_label, date_closed
                FROM qsse.qsse_records
                WHERE id IN (6650, 6849, 6889, 6890)
                ORDER BY id
                """
            ).fetchall()
        }
        records_before = int(connection.execute("SELECT count(*) FROM qsse.qsse_records").fetchone()[0])
        identities_before = int(connection.execute("SELECT count(*) FROM qsse.qsse_fnc_identity").fetchone()[0])
        drafts_before = int(connection.execute("SELECT count(*) FROM qsse.qsse_rex_drafts").fetchone()[0])
        documents_before = int(connection.execute("SELECT count(*) FROM qsse.qsse_documents").fetchone()[0])
    preview = service.preview(REAL_FNC_WORKBOOK, 2026, scope=FNC_REGISTER_SCOPE)
    assert preview["scope"] == FNC_REGISTER_SCOPE
    assert preview["status"] == "preview"
    assert all(item["sheet_name"] == "Registre FNC" for item in preview["items"])
    assert preview["indicators"] == 0
    excel_rows = [item for item in preview["items"] if item["kind"] != "missing"]
    assert preview["new"] == 0
    assert preview["ambiguous"] == 0
    assert preview["changed"] == 0
    assert preview["matched"] == len(excel_rows) > 0
    assert preview["ready_to_apply"] is True
    absent = {int(item["record_id"]): item for item in preview["items"] if item["kind"] == "missing"}
    assert set(absent) == {6899, 6900}
    assert absent[6900]["needs_review"] is True
    assert absent[6899]["needs_review"] is False
    replayed = next(item for item in preview["items"] if item.get("record_id") == 6889)
    assert replayed["match"] == "replayed_file"
    assert replayed["requires_confirmation"] is False
    assert {
        field["field"]
        for conflict in replayed.get("content_conflicts") or []
        for field in conflict.get("fields") or []
    } == {"treatment", "corrective_action", "action_label"}
    applied = service.apply(preview["batch_id"])
    assert applied["status"] == "applied"
    assert applied["new"] == 0
    assert applied["identities_created"] == 0
    assert applied["missing"] == 2
    assert applied["ignored"] == 0
    assert applied["identities_removed"] == 0
    with connect_qsse_db() as conn:
        records = conn.execute("SELECT count(*) FROM qsse_records").fetchone()[0]
        identities = conn.execute("SELECT count(*) FROM qsse_fnc_identity").fetchone()[0]
        duplicate_identity = conn.execute(
            """
            SELECT count(*) FROM (
                SELECT current_record_id FROM qsse_fnc_identity
                GROUP BY current_record_id HAVING count(*) > 1
            ) duplicated
            """
        ).fetchone()[0]
        drafts = conn.execute("SELECT count(*) FROM qsse_rex_drafts").fetchone()[0]
        documents = conn.execute("SELECT count(*) FROM qsse_documents").fetchone()[0]
        attachments = conn.execute(
            """
            SELECT r.id
            FROM qsse_statistical_attachment a
            JOIN qsse_fnc_identity i ON i.id = a.identity_id
            JOIN qsse_records r ON r.id = i.current_record_id
            """
        ).fetchall()
        year_kept = conn.execute(
            "SELECT statistical_year FROM qsse_fnc_identity WHERE current_record_id = 6701"
        ).fetchone()["statistical_year"]
    assert int(records) == records_before + int(applied["new"])
    assert int(identities) == identities_before + int(applied["identities_created"])
    assert int(duplicate_identity) == 0
    assert int(drafts) == drafts_before
    assert int(documents) == documents_before
    assert expected_attachments <= {int(row["id"]) for row in attachments}
    assert int(year_kept) == 2025
    with _connect(values, FNC_TARGET_DATABASE) as connection:
        kept_after = connection.execute(
            """
            SELECT r.id, r.title, r.date_closed, i.link_status, i.statistical_year
            FROM qsse.qsse_records r
            JOIN qsse.qsse_fnc_identity i ON i.id = r.identity_id
            WHERE r.id IN (6647, 6770, 6865, 6890, 6899, 6900)
            ORDER BY r.id
            """
        ).fetchall()
        narrative_after = {
            int(row[0]): row
            for row in connection.execute(
                """
                SELECT id, treatment, corrective_action, action_label, date_closed
                FROM qsse.qsse_records
                WHERE id IN (6650, 6849, 6889, 6890)
                ORDER BY id
                """
            ).fetchall()
        }
        others_after = {
            row[0]: int(row[1])
            for row in connection.execute(
                """
                SELECT sheet_name, count(*)
                FROM qsse.qsse_records
                WHERE sheet_name <> 'Registre FNC'
                GROUP BY sheet_name
                """
            ).fetchall()
        }
    assert others_after == others_before
    after = {int(row[0]): row for row in kept_after}
    before = {int(row[0]): row for row in kept_before}
    assert after[6647][1] == before[6647][1]
    assert str(after[6647][2] or "") == str(before[6647][2] or "")
    assert str(after[6770][2]).startswith("2026-03-25")
    assert str(after[6865][2]).startswith("2026-09-02")
    assert str(after[6890][2] or "") == str(before[6890][2] or "")
    assert after[6899][1] == before[6899][1]
    assert after[6900][1] == before[6900][1]
    assert after[6899][3] == "linked"
    assert after[6900][3] == "linked"
    assert narrative_after[6889][1] == narrative_before[6889][1]
    assert narrative_after[6889][2] == narrative_before[6889][2]
    assert narrative_after[6889][3] == narrative_before[6889][3]
    assert str(narrative_after[6650][4]).startswith("2026-01-30")
    assert str(narrative_after[6849][1]).startswith("Dépose")
    assert narrative_after[6849][2] == narrative_before[6849][2]
    assert narrative_after[6890][4] == narrative_before[6890][4]
    assert str(narrative_after[6890][2] or "").startswith("Rédaction d'un REX")

    again = service.preview(REAL_FNC_WORKBOOK, 2026, scope=FNC_REGISTER_SCOPE)
    assert again["new"] == 0
    assert again["missing"] == 2
    if again["ready_to_apply"]:
        repeated = service.apply(again["batch_id"])
        assert repeated["identities_created"] == 0
        assert repeated["new"] == 0
    else:
        with pytest.raises(ValueError, match="confirmer"):
            service.apply(again["batch_id"])
    with connect_qsse_db() as conn:
        records_again = conn.execute("SELECT count(*) FROM qsse_records").fetchone()[0]
        identities_again = conn.execute("SELECT count(*) FROM qsse_fnc_identity").fetchone()[0]
    assert int(records_again) == int(records)
    assert int(identities_again) == int(identities)


def test_narrative_relocation_detects_grouped_text_only():
    from app.services.qsse_sync_service import _narrative_relocation

    grouped = _narrative_relocation(
        {
            "record_id": 6889,
            "treatment": "Comblement de l'espace excédentaire",
            "corrective_action": "Mise en place d'une tole en INOX 304L sur le piedroit",
            "action_label": "Mise en place d'une tole en INOX 304L sur le piedroit",
        },
        {
            "treatment": "Comblement de l'espace excédentaire\nMise en place d'une tole en INOX 304L sur le piedroit",
            "corrective_action": "",
            "action_label": "",
        },
    )
    assert grouped["kind"] == "grouped"
    assert grouped["record_id"] == 6889
    assert {field["field"] for field in grouped["fields"]} == {"treatment", "corrective_action", "action_label"}
    accent = _narrative_relocation(
        {
            "record_id": 6849,
            "treatment": "depose et repose des bordures",
            "corrective_action": "s'assurer que les consignes transmises soient comprises",
            "action_label": "s'assurer que les consignes transmises soient comprises",
        },
        {
            "treatment": "Dépose et repose des bordures",
            "corrective_action": "s'assurer que les consignes transmises soient comprises",
            "action_label": "s'assurer que les consignes transmises soient comprises",
        },
    )
    assert accent is None
    added = _narrative_relocation(
        {
            "record_id": 6890,
            "treatment": "mise en oeuvre d'un avaloir et remplacement des disjoncteurs",
            "corrective_action": "",
            "action_label": "",
        },
        {
            "treatment": "mise en oeuvre d'un avaloir et remplacement des disjoncteurs",
            "corrective_action": "Rédaction d'un REX sur la pose des bornes foraines",
            "action_label": "Rédaction d'un REX sur la pose des bornes foraines",
        },
    )
    assert added is None


def _narrative_workbook(path: Path, events: list[dict]) -> None:
    headers = [
        "Date de l'évènement",
        "Date de saisie",
        "Date de clôture",
        "Agence",
        "Chantier ou site concerné",
        "Récit de l'événement",
        "Cause",
        "Traitement",
        "Action corrective",
        "Action",
        "Statut",
        "Document de référence",
        "Nom / prénom",
    ]
    book = Workbook()
    sheet = book.active
    sheet.title = "Registre FNC"
    for column, header in enumerate(headers, start=1):
        sheet.cell(2, column, header)
    for offset, event in enumerate(events):
        values = [
            event.get("date_event", "2026-05-01"),
            event.get("date_saisie", "2026-05-02"),
            "",
            "ZZ",
            "Chantier colonnes",
            event.get("title", ""),
            event.get("cause", "Cause stable"),
            event.get("treatment", ""),
            event.get("corrective", ""),
            event.get("action", ""),
            "Ouvert",
            event.get("reference", ""),
            "Equipe sync",
        ]
        for column, value in enumerate(values, start=1):
            sheet.cell(3 + offset, column, value)
    book.save(path)


def test_column_relocation_choice_stays_on_one_fnc(synced_copy, tmp_path: Path):
    service = QsseSyncService()
    from app.core.database import connect_qsse_db

    treatment_a = "Comblement de l'espace excedentaire"
    corrective_a = "Mise en place d'une tole inox de protection"
    treatment_b = "Traitement stable de la fiche temoin"
    corrective_b = "Action corrective stable de la fiche temoin"
    treatment_c = "Texte de traitement a conserver absolument"
    cause_b = "Cause initiale de la fiche temoin"
    first = [
        {
            "reference": "REF-COLONNE-A",
            "title": "Fiche deplacee A",
            "treatment": treatment_a,
            "corrective": corrective_a,
            "action": corrective_a,
        },
        {
            "reference": "REF-COLONNE-B",
            "title": "Fiche temoin B",
            "treatment": treatment_b,
            "corrective": corrective_b,
            "action": corrective_b,
            "cause": cause_b,
        },
        {
            "reference": "REF-COLONNE-C",
            "title": "Fiche videe C",
            "treatment": treatment_c,
        },
    ]
    original = tmp_path / "zz-colonnes-origine.xlsx"
    _narrative_workbook(original, first)
    created = service.preview(original, 2026, scope=FNC_REGISTER_SCOPE)
    assert created["new"] == 3
    service.apply(created["batch_id"])
    moved = [
        {
            "reference": "REF-COLONNE-A",
            "title": "Fiche deplacee A",
            "treatment": f"{treatment_a}\n{corrective_a}",
            "corrective": "",
            "action": "",
        },
        {
            "reference": "REF-COLONNE-B",
            "title": "Fiche temoin B",
            "treatment": treatment_b,
            "corrective": corrective_b,
            "action": corrective_b,
            "cause": f"{cause_b}.",
        },
        {
            "reference": "REF-COLONNE-C",
            "title": "Fiche videe C",
            "treatment": "",
        },
    ]
    updated = tmp_path / "zz-colonnes-deplacees.xlsx"
    _narrative_workbook(updated, moved)
    preview = service.preview(updated, 2026, scope=FNC_REGISTER_SCOPE)
    by_reference = {item.get("document_reference"): item for item in preview["items"]}
    conflict = by_reference["REF-COLONNE-A"]
    witness = by_reference["REF-COLONNE-B"]
    emptied = by_reference["REF-COLONNE-C"]
    assert conflict["content_conflicts"][0]["kind"] == "grouped"
    assert witness.get("content_conflicts") in (None, [])
    assert emptied.get("content_conflicts") in (None, [])
    assert emptied["preserved_fields"][0]["field"] == "treatment"
    assert "treatment" not in {change["field"] for change in emptied.get("field_changes") or []}
    with pytest.raises(ValueError, match="lignes restent à confirmer"):
        service.apply(preview["batch_id"])
    choices = {
        field["field"]: "database"
        for field in conflict["content_conflicts"][0]["fields"]
    }
    choices["treatment"] = "excel"
    service.decide(preview["batch_id"], [{
        "item_id": conflict["review_item_id"],
        "resolution": "linked",
        "identity_id": conflict["candidates"][0]["identity_id"],
        "field_choices": choices,
    }])
    applied = service.apply(preview["batch_id"])
    assert applied["status"] == "applied"
    with connect_qsse_db() as conn:
        rows = {
            row["document_reference"]: row
            for row in conn.execute(
                """
                SELECT document_reference, treatment, corrective_action, action_label, cause
                FROM qsse_records
                WHERE document_reference IN ('REF-COLONNE-A', 'REF-COLONNE-B', 'REF-COLONNE-C')
                """
            ).fetchall()
        }
    assert corrective_a in str(rows["REF-COLONNE-A"]["treatment"])
    assert rows["REF-COLONNE-A"]["corrective_action"] == corrective_a
    assert rows["REF-COLONNE-A"]["action_label"] == corrective_a
    assert rows["REF-COLONNE-B"]["treatment"] == treatment_b
    assert rows["REF-COLONNE-B"]["corrective_action"] == corrective_b
    assert str(rows["REF-COLONNE-B"]["cause"]).endswith(".")
    assert rows["REF-COLONNE-C"]["treatment"] == treatment_c


@pytest.fixture(scope="module")
def manual_fnc_copy(tmp_path_factory):
    """Copie isolée pour la saisie manuelle. N'écrit pas dans ralab5_beta."""
    if not (BACKEND / ".env.postgres").exists() or not REAL_FNC_WORKBOOK.exists():
        pytest.skip("Classeur réel ou PostgreSQL local indisponible")
    values = _env()
    before_version, before_count = _source_guard(values)
    _recreate_target(values, MANUAL_TARGET_DATABASE)
    dump_path = tmp_path_factory.mktemp("qsse-manual") / "beta.dump"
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

    url = (
        "postgresql+psycopg://"
        f'{values["POSTGRES_USER"]}:{values["POSTGRES_PASSWORD"]}'
        f'@{values["POSTGRES_HOST"]}:{values["POSTGRES_PORT"]}/{MANUAL_TARGET_DATABASE}'
    )
    try:
        _restore_source(values, dump_path, MANUAL_TARGET_DATABASE)
        _upgrade_if_behind(values, MANUAL_TARGET_DATABASE, "0011_qsse_sync_scope")
        os.environ["RALAB_DB_ENGINE"] = "postgres"
        os.environ["RALAB_DB_PURPOSE"] = "test"
        os.environ["RALAB_TEST_DATABASE_URL"] = url
        os.environ.pop("RALAB_ALLOW_DEV_DATABASE", None)
        os.environ.pop("RALAB_ALLOW_PERSISTENT_TEST_DATABASE", None)
        get_engine.cache_clear()
        with connect_qsse_db() as conn:
            _assert_identity_census(conn)
        yield values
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
            raise RuntimeError("La base de travail a changé pendant la correction manuelle.")
        with _connect(values, "postgres") as connection:
            connection.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
                (MANUAL_TARGET_DATABASE,),
            )
            connection.execute(f'DROP DATABASE IF EXISTS "{MANUAL_TARGET_DATABASE}"')


def test_manual_value_is_applied_only_on_fnc_6889(manual_fnc_copy):
    values = manual_fnc_copy
    service = QsseSyncService()
    from app.core.database import connect_qsse_db

    manual_text = "Reprise manuelle du seul traitement de la FNC-6889"
    workbook_before = hashlib.sha256(REAL_FNC_WORKBOOK.read_bytes()).hexdigest()
    with _connect(values, MANUAL_TARGET_DATABASE) as connection:
        before = {
            int(row[0]): row
            for row in connection.execute(
                """
                SELECT id, treatment, corrective_action, action_label
                FROM qsse.qsse_records
                WHERE id IN (6849, 6889, 6890)
                """
            ).fetchall()
        }
    with _connect(values, MANUAL_TARGET_DATABASE) as connection:
        if connection.execute("SELECT current_database()").fetchone()[0] != MANUAL_TARGET_DATABASE:
            raise RuntimeError("Réouverture hors de la copie manuelle.")
        reopened = connection.execute(
            """
            UPDATE qsse.qsse_import_review_item AS item
            SET resolution = 'pending'
            FROM qsse.qsse_records AS record
            WHERE item.identity_id = record.identity_id
              AND record.id = 6889
              AND item.resolution = 'linked'
            """
        )
        if reopened.rowcount < 1:
            raise RuntimeError("La décision rejouée de la FNC-6889 est introuvable dans la copie.")
    preview = service.preview(REAL_FNC_WORKBOOK, 2026, scope=FNC_REGISTER_SCOPE)
    relocation = next(
        item for item in preview["items"]
        if int(item.get("record_id") or 0) == 6889
        or any(int(candidate.get("record_id") or 0) == 6889 for candidate in item.get("candidates") or [])
    )
    assert relocation["requires_confirmation"] is True
    assert relocation["candidates"][0]["record_id"] == 6889
    with pytest.raises(ValueError, match="lignes restent à confirmer"):
        service.apply(preview["batch_id"])
    kept = {
        field["field"]: "database"
        for field in relocation["content_conflicts"][0]["fields"]
    }
    kept["treatment"] = "manual"
    with pytest.raises(ValueError, match="valeur corrigée"):
        service.decide(preview["batch_id"], [{
            "item_id": relocation["review_item_id"],
            "resolution": "linked",
            "identity_id": relocation["candidates"][0]["identity_id"],
            "field_choices": kept,
        }])
    with pytest.raises(ValueError, match="n'est pas en conflit"):
        service.decide(preview["batch_id"], [{
            "item_id": relocation["review_item_id"],
            "resolution": "linked",
            "identity_id": relocation["candidates"][0]["identity_id"],
            "field_choices": kept,
            "manual_values": {"treatment": manual_text, "date_closed": "2026-01-01"},
        }])
    service.decide(preview["batch_id"], [{
        "item_id": relocation["review_item_id"],
        "resolution": "linked",
        "identity_id": relocation["candidates"][0]["identity_id"],
        "field_choices": kept,
        "manual_values": {"treatment": manual_text},
    }])
    applied = service.apply(preview["batch_id"])
    assert applied["status"] == "applied"
    manual_changes = [
        change
        for item in applied["items"]
        if item.get("record_id") == 6889
        for change in item.get("field_changes") or []
        if change.get("action") == "manual"
    ]
    assert [change["field"] for change in manual_changes] == ["treatment"]
    assert manual_changes[0]["incoming"] == manual_text
    with connect_qsse_db() as conn:
        rows = {
            int(row["id"]): row
            for row in conn.execute(
                """
                SELECT id, treatment, corrective_action, action_label
                FROM qsse_records
                WHERE id IN (6849, 6889, 6890)
                """
            ).fetchall()
        }
        copies = conn.execute(
            "SELECT count(*) FROM qsse_records WHERE treatment = ? AND id <> 6889",
            (manual_text,),
        ).fetchone()[0]
        payloads = [
            json.loads(row["payload_json"] or "{}")
            for row in conn.execute(
                "SELECT payload_json FROM qsse_import_review_item WHERE batch_id = ?",
                (preview["batch_id"],),
            ).fetchall()
        ]
    assert rows[6889]["treatment"] == manual_text
    assert rows[6889]["corrective_action"] == before[6889][2]
    assert rows[6889]["action_label"] == before[6889][3]
    assert "Reprise manuelle" not in str(rows[6849]["treatment"] or "")
    assert "Reprise manuelle" not in str(rows[6890]["corrective_action"] or "")
    assert int(copies) == 0
    manual_payloads = [payload for payload in payloads if payload.get("manual_values")]
    assert len(manual_payloads) == 1
    assert manual_payloads[0]["manual_values"] == {"treatment": manual_text}
    assert hashlib.sha256(REAL_FNC_WORKBOOK.read_bytes()).hexdigest() == workbook_before


def _register_url(values: dict[str, str]) -> str:
    return (
        "postgresql+psycopg://"
        f'{values["POSTGRES_USER"]}:{values["POSTGRES_PASSWORD"]}'
        f'@{values["POSTGRES_HOST"]}:{values["POSTGRES_PORT"]}/{REGISTER_TARGET_DATABASE}'
    )


def _sheet_key(name: str) -> str:
    return " ".join(str(name or "").casefold().split())


def _apply_selected_register(service: QsseSyncService, preview: dict, conflict_choice: str = "database") -> dict:
    """Lie les correspondances sûres, crée les lignes nouvelles, ignore un sujet différent."""
    decisions = []
    for item in preview["items"]:
        if not item.get("requires_confirmation"):
            continue
        candidates = item.get("candidates") or []
        if item.get("uncertain"):
            decisions.append({"item_id": item["review_item_id"], "resolution": "ignored"})
            continue
        if item.get("content_conflicts") and len(candidates) == 1:
            fields = {
                str(field.get("field")): conflict_choice
                for conflict in item["content_conflicts"]
                for field in conflict.get("fields") or []
                if field.get("field")
            }
            decisions.append({
                "item_id": item["review_item_id"],
                "resolution": "linked",
                "identity_id": int(candidates[0]["identity_id"]),
                "field_choices": fields,
            })
            continue
        if len(candidates) == 1 and (
            item.get("verified_group") in {"unique_content", "discriminating_event"}
            or item.get("reason") == "fingerprint_changed"
        ):
            decisions.append({
                "item_id": item["review_item_id"],
                "resolution": "linked",
                "identity_id": int(candidates[0]["identity_id"]),
            })
            continue
        if item.get("reason") == "missing_reference" or item.get("kind") == "new":
            decisions.append({"item_id": item["review_item_id"], "resolution": "created"})
            continue
        raise AssertionError(f"Décision inattendue: {item.get('sheet_name')} {item.get('row_index')} {item.get('reason')}")
    if decisions:
        ready = service.decide(preview["batch_id"], decisions)
        assert ready["ready_to_apply"] is True
    return service.apply(preview["batch_id"])


@pytest.fixture(scope="module")
def register_copy(tmp_path_factory):
    """Copie isolée des registres. N'écrit pas dans ralab5_beta."""
    if not (BACKEND / ".env.postgres").exists() or not REAL_FNC_WORKBOOK.exists():
        pytest.skip("Classeur réel ou PostgreSQL local indisponible")
    digest = hashlib.sha256(REAL_FNC_WORKBOOK.read_bytes()).hexdigest()
    if digest != REAL_FNC_SHA256:
        pytest.skip("Le classeur réel ne correspond plus à l'audit")
    values = _env()
    before_version, before_count = _source_guard(values)
    _recreate_target(values, REGISTER_TARGET_DATABASE)
    dump_path = tmp_path_factory.mktemp("qsse-registers") / "beta.dump"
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
        _restore_source(values, dump_path, REGISTER_TARGET_DATABASE)
        _upgrade_if_behind(values, REGISTER_TARGET_DATABASE, "0012_qsse_sync_registers")
        os.environ["RALAB_DB_ENGINE"] = "postgres"
        os.environ["RALAB_DB_PURPOSE"] = "test"
        os.environ["RALAB_TEST_DATABASE_URL"] = _register_url(values)
        os.environ.pop("RALAB_ALLOW_DEV_DATABASE", None)
        os.environ.pop("RALAB_ALLOW_PERSISTENT_TEST_DATABASE", None)
        get_engine.cache_clear()
        with connect_qsse_db() as conn:
            _assert_identity_census(conn)
        yield values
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
            raise RuntimeError("La base de travail a changé pendant la synchronisation des registres.")
        with _connect(values, "postgres") as connection:
            connection.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
                (REGISTER_TARGET_DATABASE,),
            )
            connection.execute(f'DROP DATABASE IF EXISTS "{REGISTER_TARGET_DATABASE}"')


def test_selected_registers_sync_without_touching_fnc(register_copy):
    service = QsseSyncService()
    from app.core.database import connect_qsse_db

    def fact_counts():
        with connect_qsse_db() as conn:
            ready = effective_view_ready(conn)
            source = event_from_clause(ready)
            date_event = display_expr(ready, "date_event")
            year = fact_year_expr(date_event)
            rows = {}
            for register in ("PASD", "AT", "BP", "FAE"):
                rows[register] = int(conn.execute(
                    f"""
                    SELECT count(*) FROM {source}
                    WHERE r.register_code = ? AND r.record_kind = 'event' AND {year} = '2026'
                    """,
                    (register,),
                ).fetchone()[0])
            rows["casse"] = int(conn.execute(
                f"""
                SELECT count(*) FROM {source}
                WHERE r.register_code = 'FNC' AND r.record_kind = 'event'
                  AND btrim(coalesce(r.sheet_name, '')) = 'Casses réseaux' AND {year} = '2026'
                """
            ).fetchone()[0])
            rows["pasd_all"] = int(conn.execute(
                """
                SELECT count(*) FROM qsse_records
                WHERE btrim(sheet_name) = 'Registre PASD' AND record_kind = 'event' AND source_year = 2026
                """
            ).fetchone()[0])
            return rows

    def digest(sheet_names):
        marks = ", ".join("?" for _ in sheet_names)
        with connect_qsse_db() as conn:
            row = conn.execute(
                f"""
                SELECT count(*) AS n,
                       md5(coalesce(string_agg(
                         id::text || '|' || coalesce(title, '') || '|' || coalesce(treatment, '')
                         || '|' || coalesce(date_closed, '') || '|' || coalesce(person, '')
                         || '|' || coalesce(metrics_json, ''),
                         ',' ORDER BY id
                       ), '')) AS digest
                FROM qsse_records
                WHERE btrim(sheet_name) IN ({marks})
                """,
                tuple(sheet_names),
            ).fetchone()
        return int(row["n"]), str(row["digest"])

    def persons():
        with connect_qsse_db() as conn:
            return {
                int(row["id"]): str(row["person"] or "")
                for row in conn.execute(
                    """
                    SELECT id, person FROM qsse_records
                    WHERE btrim(sheet_name) = 'Registre PASD' AND record_kind = 'event' AND source_year = 2026
                    """
                ).fetchall()
            }

    before_facts = fact_counts()
    assert before_facts["pasd_all"] >= before_facts["PASD"] >= 0
    assert before_facts["casse"] >= 0
    fnc_before = digest(["Registre FNC"])
    indicators_before = digest(["5 PM", "Eveil Musculaire", "FNC", "Remontées d'infos", "Visites QSSE - 5PM_Eveils"])
    plan_before = digest(["Plan d'actions"])
    unread_before = digest(["Quart heure CC - CE", "Quart heure Encadrant", "Liste des affaires"])
    pasd_persons = persons()
    workbook_before = hashlib.sha256(REAL_FNC_WORKBOOK.read_bytes()).hexdigest()

    scopes = list(REGISTER_SCOPE_SHEETS)
    first = {}
    for scope in scopes:
        preview = service.preview(REAL_FNC_WORKBOOK, 2026, scope=scope)
        expected_sheet = REGISTER_SCOPE_SHEETS[scope]
        assert preview["scope"] == scope
        assert preview["indicators"] == 0
        assert all(_sheet_key(item["sheet_name"]) == expected_sheet for item in preview["items"] if item["kind"] != "missing")
        assert not any(_sheet_key(item["sheet_name"]) == "registre fnc" for item in preview["items"])
        assert set(preview["unrecognized_sheets"]) == {
            "Quart heure CC - CE",
            "Quart heure Encadrant",
            "Liste des affaires",
        }
        first[scope] = {
            "excel": sum(1 for item in preview["items"] if item["kind"] != "missing"),
            "matched": preview["matched"],
            "changed": preview["changed"],
            "new": preview["new"],
            "unique": sum(1 for item in preview["items"] if item.get("verified_group") == "unique_content"),
            "explicit": sum(1 for item in preview["items"] if item.get("reason") == "missing_reference"),
            "uncertain": [
                {
                    "row": item["row_index"],
                    "record_id": item.get("record_id"),
                    "fields": [change["field"] for change in item.get("field_changes") or []],
                    "title": item.get("title"),
                }
                for item in preview["items"] if item.get("uncertain")
            ],
            "named": sum(1 for item in preview["items"] if str(item.get("person") or "").strip()),
        }
        applied = _apply_selected_register(service, preview)
        assert applied["status"] == "applied"
        again = service.preview(REAL_FNC_WORKBOOK, 2026, scope=scope)
        assert again["new"] == 0
        second = _apply_selected_register(service, again)
        assert second["new"] == 0

    assert first["casse_register"]["excel"] == 21
    assert first["casse_register"]["uncertain"] == []
    assert first["pasd_register"]["excel"] == 250
    assert first["pasd_register"]["uncertain"] == []
    assert first["pasd_register"]["named"] >= 220

    after_facts = fact_counts()
    assert after_facts["casse"] == before_facts["casse"] + first["casse_register"]["new"]
    assert after_facts["AT"] == before_facts["AT"] + first["at_register"]["explicit"]
    assert after_facts["BP"] == before_facts["BP"] + first["bp_register"]["new"]
    assert after_facts["FAE"] == before_facts["FAE"] + first["fae_register"]["new"]
    assert after_facts["pasd_all"] == before_facts["pasd_all"] + first["pasd_register"]["explicit"]
    assert before_facts["PASD"] <= after_facts["PASD"] <= after_facts["pasd_all"]
    assert digest(["Registre FNC"]) == fnc_before
    assert digest(["5 PM", "Eveil Musculaire", "FNC", "Remontées d'infos", "Visites QSSE - 5PM_Eveils"]) == indicators_before
    assert digest(["Plan d'actions"]) == plan_before
    assert digest(["Quart heure CC - CE", "Quart heure Encadrant", "Liste des affaires"]) == unread_before
    kept = persons()
    for record_id, person in pasd_persons.items():
        assert kept[record_id] == person
    with connect_qsse_db() as conn:
        heyraud = int(conn.execute(
            """
            SELECT count(*) FROM qsse_records
            WHERE coalesce(document_reference, '') ILIKE '%261014%HEYRAUD%'
            """
        ).fetchone()[0])
        duplicate_identity = int(conn.execute(
            """
            SELECT count(*) FROM (
                SELECT identity_id FROM qsse_records
                WHERE identity_id IS NOT NULL
                GROUP BY identity_id HAVING count(*) > 1
            ) duplicated
            """
        ).fetchone()[0])
    assert heyraud == 1
    assert duplicate_identity == 0
    assert hashlib.sha256(REAL_FNC_WORKBOOK.read_bytes()).hexdigest() == workbook_before
    assert first["pasd_register"]["uncertain"] == []


def _pasd_url(values: dict[str, str]) -> str:
    return (
        "postgresql+psycopg://"
        f'{values["POSTGRES_USER"]}:{values["POSTGRES_PASSWORD"]}'
        f'@{values["POSTGRES_HOST"]}:{values["POSTGRES_PORT"]}/{PASD_TARGET_DATABASE}'
    )


@pytest.fixture(scope="module")
def pasd_copy(tmp_path_factory):
    """Copie isolée pour le seul registre PASD. N'écrit pas dans ralab5_beta."""
    if not (BACKEND / ".env.postgres").exists() or not REAL_FNC_WORKBOOK.exists():
        pytest.skip("Classeur réel ou PostgreSQL local indisponible")
    digest = hashlib.sha256(REAL_FNC_WORKBOOK.read_bytes()).hexdigest()
    if digest != REAL_FNC_SHA256:
        pytest.skip("Le classeur réel ne correspond plus à l'audit")
    values = _env()
    before_version, before_count = _source_guard(values)
    _recreate_target(values, PASD_TARGET_DATABASE)
    dump_path = tmp_path_factory.mktemp("qsse-pasd") / "beta.dump"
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
        _restore_source(values, dump_path, PASD_TARGET_DATABASE)
        _upgrade_if_behind(values, PASD_TARGET_DATABASE, "0012_qsse_sync_registers")
        os.environ["RALAB_DB_ENGINE"] = "postgres"
        os.environ["RALAB_DB_PURPOSE"] = "test"
        os.environ["RALAB_TEST_DATABASE_URL"] = _pasd_url(values)
        os.environ.pop("RALAB_ALLOW_DEV_DATABASE", None)
        os.environ.pop("RALAB_ALLOW_PERSISTENT_TEST_DATABASE", None)
        get_engine.cache_clear()
        yield values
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
            raise RuntimeError("La base de travail a changé pendant la synchronisation PASD.")
        with _connect(values, "postgres") as connection:
            connection.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
                (PASD_TARGET_DATABASE,),
            )
            connection.execute(f'DROP DATABASE IF EXISTS "{PASD_TARGET_DATABASE}"')


def test_pasd_sync_adds_only_missing_events(pasd_copy):
    service = QsseSyncService()
    from app.core.database import connect_qsse_db
    from app.services.qsse_identity_service import display_expr, effective_view_ready, event_from_clause, fact_year_expr

    def sheet_counts():
        with connect_qsse_db() as conn:
            return {
                str(row["sheet"]): int(row["n"])
                for row in conn.execute(
                    "SELECT btrim(sheet_name) AS sheet, count(*) AS n FROM qsse_records GROUP BY 1"
                ).fetchall()
            }

    def pasd_rows():
        with connect_qsse_db() as conn:
            ready = effective_view_ready(conn)
            source = event_from_clause(ready)
            year = fact_year_expr(display_expr(ready, "date_event"))
            stored = conn.execute(
                """
                SELECT id, identity_id, person, date_event, date_saisie, raw_json, title, description, agency, site
                FROM qsse_records
                WHERE btrim(sheet_name) = 'Registre PASD' AND record_kind = 'event' AND source_year = 2026
                ORDER BY id
                """
            ).fetchall()
            panel = int(conn.execute(
                f"""
                SELECT count(*) FROM {source}
                WHERE r.register_code = 'PASD' AND r.record_kind = 'event'
                  AND btrim(r.sheet_name) = 'Registre PASD' AND r.source_year = 2026
                  AND {year} = '2026'
                """
            ).fetchone()[0])
        return stored, panel

    before_counts = sheet_counts()
    before_rows, before_panel = pasd_rows()
    assert len(before_rows) >= before_panel >= 0
    before_by_id = {int(row["id"]): row for row in before_rows}
    stored_event = str(before_by_id[6397]["date_event"])[:10]
    stored_saisie = str(before_by_id[6397]["date_saisie"])[:10]

    preview = service.preview(REAL_FNC_WORKBOOK, 2026, scope="pasd_register")
    assert preview["scope"] == "pasd_register"
    assert all(_sheet_key(item["sheet_name"]) == "registre pasd" for item in preview["items"])
    assert not any(item.get("match") == "sheet_position" for item in preview["items"])
    excel_rows = [item for item in preview["items"] if item.get("kind") != "missing"]
    assert len(excel_rows) == 250
    fresh = [item for item in preview["items"] if item.get("reason") == "missing_reference"]
    conflicts = [item for item in preview["items"] if item.get("date_conflict")]
    assert len(conflicts) <= 1
    if conflicts:
        conflict = conflicts[0]
        assert int(conflict["record_id"]) == 6397
        date_fields = {
            field["field"]: field
            for field in conflict["content_conflicts"][0]["fields"]
        }
        assert date_fields["date_event"]["database_value"].startswith(stored_event)
        assert date_fields["date_event"]["excel_value"].startswith("2026-10-06")
        expected_event = "2026-10-06"
        expected_saisie = "2026-10-06"
    else:
        assert stored_event == "2026-10-06"
        expected_event = stored_event
        expected_saisie = stored_saisie
    if fresh:
        same_day = [
            item for item in fresh
            if (item.get("date_event") or "").startswith("2026-10-28") and "RAQ30C" in str(item.get("site") or "")
        ]
        assert len(same_day) >= 2
        assert len({item.get("description") for item in same_day}) == len(same_day)
        untitled = [item for item in fresh if str(item.get("title") or "").strip() in {"", "1"}]
        assert untitled
        assert len({(item.get("date_event"), item.get("person"), item.get("site")) for item in untitled}) == len(untitled)
        assert any(
            "géotextile" in str(item.get("title") or "").lower()
            or "geotextile" in str(item.get("description") or "").lower()
            for item in fresh
        )

    _apply_selected_register(service, preview, conflict_choice="excel")
    after_rows, after_panel = pasd_rows()
    assert len(after_rows) == len(before_rows) + len(fresh)
    after_by_id = {int(row["id"]): row for row in after_rows}
    for record_id, original in before_by_id.items():
        kept = after_by_id[record_id]
        assert kept["person"] == original["person"]
        assert kept["raw_json"] == original["raw_json"]
        assert kept["identity_id"] == original["identity_id"]
        if record_id != 6397:
            assert kept["date_event"] == original["date_event"]
    assert str(after_by_id[6397]["date_event"])[:10] == expected_event
    assert str(after_by_id[6397]["date_saisie"])[:10] == expected_saisie
    added = [row for row in after_rows if int(row["id"]) not in before_by_id]
    assert len(added) == len(fresh)
    assert len({(row["date_event"], row["person"], row["site"], row["description"]) for row in added}) == len(added)
    added_in_2026 = sum(1 for row in added if str(row["date_event"] or "").startswith("2026"))
    assert after_panel == before_panel + added_in_2026

    again = service.preview(REAL_FNC_WORKBOOK, 2026, scope="pasd_register")
    assert again["new"] == 0
    assert sum(1 for item in again["items"] if item.get("reason") == "missing_reference") == 0
    _apply_selected_register(service, again, conflict_choice="excel")
    final_rows, final_panel = pasd_rows()
    assert len(final_rows) == len(after_rows)
    assert final_panel == after_panel
    final_by_id = {int(row["id"]): row for row in final_rows}
    assert str(final_by_id[6397]["date_event"])[:10] == expected_event
    assert str(final_by_id[6397]["date_saisie"])[:10] == expected_saisie
    assert final_by_id[6397]["raw_json"] == before_by_id[6397]["raw_json"]
    final_counts = sheet_counts()
    for sheet, count in before_counts.items():
        if sheet != "Registre PASD":
            assert final_counts.get(sheet) == count
    assert final_counts["Registre PASD"] == before_counts["Registre PASD"] + len(added)
    assert hashlib.sha256(REAL_FNC_WORKBOOK.read_bytes()).hexdigest() == REAL_FNC_SHA256
