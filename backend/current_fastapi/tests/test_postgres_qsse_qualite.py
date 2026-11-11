"""QSSE, qualidade e metrologia em PostgreSQL, sem gravar a importação de referência."""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import threading
from pathlib import Path
from urllib.parse import urlencode

import psycopg
import pytest
from openpyxl import Workbook

from app.core.database import connect_db
from app.core.db_engine import PostgresAccessError
from app.core.domain_connection import open_domain, use_bound_connection
from app.core.postgres_engine import get_engine
from app.models.metrology_check import (
    CheckItemWrite,
    CheckResultWrite,
    CheckSessionStart,
    CheckSessionWrite,
    CheckTemplateWrite,
)
from app.services.equipment_retention import EquipmentRetentionError
from app.models.qualite import (
    EquipmentCreateSchema,
    EquipmentUpdateSchema,
    MetrologyCreateSchema,
    MetrologyPlanCreateSchema,
    NcCreateSchema,
    ProcedureCreateSchema,
)
from app.repositories.qualite_repository import (
    EquipmentRepository,
    MetrologyPlanRepository,
    MetrologyRepository,
    NcRepository,
    ProcedureRepository,
)
from app.services.metrology_check_service import MetrologyCheckService
from app.services.qsse_import_service import QsseImportService, WorkbookSource

BACKEND = Path(__file__).resolve().parents[1]
BETA = BACKEND.parents[2]
SCHEMAS = ("qsse", "core")


def _postgres(monkeypatch):
    monkeypatch.setenv("RALAB_DB_ENGINE", "postgres")
    monkeypatch.setenv("RALAB_DB_PURPOSE", "test")
    monkeypatch.setenv("RALAB_AUTH_MODE", "passwordless")
    monkeypatch.setenv("RALAB_ALLOWED_HOSTS", "*")
    for line in (BACKEND / ".env.postgres").read_text(encoding="utf-8").splitlines():
        if line.startswith("RALAB_TEST_DATABASE_URL="):
            monkeypatch.setenv("RALAB_TEST_DATABASE_URL", line.split("=", 1)[1].strip())
    get_engine("test").dispose()
    get_engine.cache_clear()


def _url() -> str:
    return os.environ["RALAB_TEST_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)


def _pg(sql: str, params=()):
    with psycopg.connect(_url()) as connection:
        connection.execute("SET default_transaction_read_only = on")
        row = connection.execute(sql, params).fetchone()
        name = connection.execute("SELECT current_database()").fetchone()[0]
    assert name == "ralab5_beta_test"
    return row


def _sqlite(path: Path, sql: str):
    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        return connection.execute(sql).fetchone()[0]
    finally:
        connection.close()


def _sequences() -> dict[tuple[str, str], int | None]:
    with psycopg.connect(_url()) as connection:
        connection.execute("SET default_transaction_read_only = on")
        rows = connection.execute(
            "SELECT schemaname, sequencename, last_value FROM pg_sequences WHERE schemaname = ANY(%s)",
            (list(SCHEMAS),),
        )
        return {(schema, name): value for schema, name, value in rows}


def _restore_sequences(before: dict[tuple[str, str], int | None]) -> None:
    with psycopg.connect(_url()) as connection:
        for (schema, name), value in before.items():
            if value is None:
                continue
            current = connection.execute(
                "SELECT last_value FROM pg_sequences WHERE schemaname = %s AND sequencename = %s",
                (schema, name),
            ).fetchone()
            if current and current[0] != value:
                connection.execute("SELECT setval(%s::regclass, %s, true)", (f"{schema}.{name}", int(value)))
        connection.commit()


def _signature(schema: str, table: str) -> tuple:
    return _pg(f"SELECT COUNT(*), COALESCE(SUM(id), 0), MIN(id), MAX(id) FROM {schema}.{table}")


def test_reads_match_sqlite_and_postgres_does_not_open_sqlite(monkeypatch):
    _postgres(monkeypatch)
    pairs = {
        "qsse_records": ("qsse", BACKEND / "data" / "qsse.db", "SELECT COUNT(*), COALESCE(SUM(id), 0), MIN(id), MAX(id) FROM qsse_records"),
        "qsse_import_runs": ("qsse", BACKEND / "data" / "qsse.db", "SELECT COUNT(*), COALESCE(SUM(id), 0), MIN(id), MAX(id) FROM qsse_import_runs"),
        "qsse_documents": ("qsse", BACKEND / "data" / "qsse.db", "SELECT COUNT(*), COALESCE(SUM(id), 0), MIN(id), MAX(id) FROM qsse_documents"),
        "qsse_rex_drafts": ("qsse", BACKEND / "data" / "qsse.db", "SELECT COUNT(*), COALESCE(SUM(id), 0), MIN(id), MAX(id) FROM qsse_rex_drafts"),
        "qsse_analysis_documents": ("qsse", BACKEND / "data" / "qsse.db", "SELECT COUNT(*), COALESCE(SUM(id), 0), MIN(id), MAX(id) FROM qsse_analysis_documents"),
        "qsse_meetings": ("qsse", BACKEND / "data" / "qsse.db", "SELECT COUNT(*), COALESCE(SUM(id), 0), MIN(id), MAX(id) FROM qsse_meetings"),
        "equipment": ("core", BACKEND / "data" / "ralab5.db", "SELECT COUNT(*), COALESCE(SUM(id), 0), MIN(id), MAX(id) FROM qualite_equipment"),
        "metrology": ("core", BACKEND / "data" / "ralab5.db", "SELECT COUNT(*), COALESCE(SUM(id), 0), MIN(id), MAX(id) FROM qualite_metrology"),
        "plans": ("core", BACKEND / "data" / "ralab5.db", "SELECT COUNT(*), COALESCE(SUM(id), 0), MIN(id), MAX(id) FROM qualite_metrology_plan"),
        "documents": ("core", BACKEND / "data" / "ralab5.db", "SELECT COUNT(*), COALESCE(SUM(id), 0), MIN(id), MAX(id) FROM qualite_metrology_documents"),
        "templates": ("core", BACKEND / "data" / "ralab5.db", "SELECT COUNT(*), COALESCE(SUM(id), 0), MIN(id), MAX(id) FROM qualite_metrology_check_template"),
        "sessions": ("core", BACKEND / "data" / "ralab5.db", "SELECT COUNT(*), COALESCE(SUM(id), 0), MIN(id), MAX(id) FROM qualite_metrology_check_session"),
    }
    for name, (schema, path, sql) in pairs.items():
        sqlite_row = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        try:
            left = sqlite_row.execute(sql).fetchone()
        finally:
            sqlite_row.close()
        right = _signature(schema, sql.split("FROM", 1)[1].strip())
        assert left == tuple(right), name

    assert _pg("SELECT COUNT(*) FROM core.qualite_equipment")[0] == 1076
    orphans_items = _pg(
        """
        SELECT COUNT(*) FROM core.qualite_metrology_check_item AS item
        LEFT JOIN core.qualite_metrology_check_template AS template ON template.id = item.template_id
        WHERE template.id IS NULL
        """
    )[0]
    orphans_normes = _pg(
        """
        SELECT COUNT(*) FROM core.qualite_norme_document_familles AS link
        LEFT JOIN core.qualite_norme_documents AS document ON document.id = link.document_id
        WHERE document.id IS NULL
        """
    )[0]
    assert orphans_items == 66
    assert orphans_normes == 13

    def refuse_sqlite(*args, **kwargs):
        raise AssertionError("PostgreSQL abriu SQLite")

    monkeypatch.setattr(sqlite3, "connect", refuse_sqlite)
    status = QsseImportService().status()
    assert status["record_count"] == 3435
    found = EquipmentRepository().all(search="ra cv/ca 001")
    assert any(row.code == "RA CV/CA 001" for row in found)
    with pytest.raises(PostgresAccessError):
        connect_db(BACKEND / "data" / "ralab5.db")


def test_repository_writes_roll_back(monkeypatch):
    _postgres(monkeypatch)
    before = _sequences()
    equipment_before = _signature("core", "qualite_equipment")
    meetings_before = _signature("qsse", "qsse_meetings")
    core = open_domain("core", BACKEND / "data" / "ralab5.db", rollback=True)
    try:
        with use_bound_connection(core):
            created = EquipmentRepository().create(EquipmentCreateSchema(code="ZZ-BETA-PG", label="Essai PostgreSQL"))
            EquipmentRepository().update(created.uid, EquipmentUpdateSchema(label="Essai modifié", equipment_type="ZZ beta"))
            plan = MetrologyPlanRepository().create(created.uid, MetrologyPlanCreateSchema(control_type="Vérification", periodicity_months=12))
            operation = MetrologyRepository().create(MetrologyCreateSchema(
                equipment_id=created.uid, control_type="Vérification", status="Valide",
                performed_on="2026-11-11", valid_until="2027-11-11", reference="ZZ-BETA",
            ))
            template = MetrologyCheckService().create_template(CheckTemplateWrite(
                name="ZZ beta",
                equipment_type="ZZ beta",
                review_status="valide",
                items=[CheckItemWrite(label="Point beta", result_kind="text")],
            ))
            session = MetrologyCheckService().start_session(created.uid, CheckSessionStart(template_id=template["uid"]))
            saved = MetrologyCheckService().save_session(session["uid"], CheckSessionWrite(
                observations="Contrôle beta",
                results=[CheckResultWrite(
                    item_key=template["items"][0]["item_key"],
                    text_value="ok",
                    conform_status="conforme",
                )],
            ))
            assert created.uid and plan.uid and operation.uid and template["uid"] and saved["uid"]
            assert EquipmentRepository().get(created.uid).label == "Essai modifié"
            MetrologyRepository().delete(operation.uid)
            MetrologyPlanRepository().delete(plan.uid)
            with pytest.raises(EquipmentRetentionError):
                EquipmentRepository().delete(created.uid)
            EquipmentRepository().update(created.uid, EquipmentUpdateSchema(status="Hors service"))
            procedure = ProcedureRepository().create(ProcedureCreateSchema(code="ZZ-BETA-PROC", title="Procédure beta"))
            nonconformity = NcRepository().create(NcCreateSchema(title="NC beta", source_type="Essai"))
            ProcedureRepository().delete(procedure.uid)
            NcRepository().delete(nonconformity.uid)
    finally:
        core.close()
        _restore_sequences(before)
    assert _signature("core", "qualite_equipment") == equipment_before
    assert _signature("qsse", "qsse_meetings") == meetings_before
    assert _pg("SELECT COUNT(*) FROM core.qualite_equipment WHERE code = 'ZZ-BETA-PG'")[0] == 0


def test_import_and_meeting_roll_back(monkeypatch, tmp_path):
    _postgres(monkeypatch)
    before = _sequences()
    records_before = _signature("qsse", "qsse_records")
    runs_before = _signature("qsse", "qsse_import_runs")
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Registre FNC"
    sheet["A2"] = "Titre"
    sheet["B2"] = "Agence"
    sheet["A3"] = "Incident beta postgresql"
    sheet["B3"] = "ZZ"
    path = tmp_path / "zz-beta-qsse-phase4.xlsx"
    workbook.save(path)
    qsse = open_domain("qsse", BACKEND / "data" / "qsse.db", rollback=True)
    try:
        with use_bound_connection(qsse):
            summary = QsseImportService().import_sources([
                WorkbookSource(path=path, source_year=2099, source_mode="live")
            ], replace_existing=True)
            assert summary["inserted_count"] == 1
            from api.qualite import (
                QsseMeetingCreateSchema,
                QsseRecordCellUpdateSchema,
                create_qsse_meeting,
                delete_qsse_meeting,
                update_qsse_record_cell,
            )

            imported = qsse.execute(
                "SELECT id FROM qsse_records WHERE source_year = ? AND title = ?",
                (2099, "Incident beta postgresql"),
            ).fetchone()
            updated = update_qsse_record_cell(int(imported[0]), QsseRecordCellUpdateSchema(field="status", value="Clos"))
            assert updated["ok"] is True and updated["field"] == "status"
            stored = qsse.execute("SELECT status FROM qsse_records WHERE id = ?", (int(imported[0]),)).fetchone()
            assert stored["status"] == "Clos"
            created = create_qsse_meeting(QsseMeetingCreateSchema(
                title="Réunion beta", date_debut="2026-11-11", meeting_type="autre", statut="Planifie",
            ))
            delete_qsse_meeting(int(created["item"]["id"]))
    finally:
        qsse.close()
        _restore_sequences(before)
    assert _signature("qsse", "qsse_records") == records_before
    assert _signature("qsse", "qsse_import_runs") == runs_before


def _http(method: str, path: str, *, headers=None, body=b"", query=None, content_type=None):
    from api_main import app

    merged = dict(headers or {})
    if content_type:
        merged["content-type"] = content_type
    if "host" not in {key.lower() for key in merged}:
        merged["host"] = "127.0.0.1"

    async def _call():
        payload = {"status": 0, "body": []}
        sent = False

        async def receive():
            nonlocal sent
            if sent:
                return {"type": "http.disconnect"}
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}

        async def send(message):
            if message["type"] == "http.response.start":
                payload["status"] = message["status"]
            elif message["type"] == "http.response.body":
                payload["body"].append(message.get("body") or b"")

        await app({
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.4"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "query_string": urlencode(query or {}).encode(),
            "headers": [(key.lower().encode(), value.encode()) for key, value in merged.items()],
            "client": ("127.0.0.1", 50000),
            "server": ("127.0.0.1", 8010),
        }, receive, send)
        return payload["status"], b"".join(payload["body"])

    status, raw = asyncio.run(_call())
    parsed = None
    if raw and raw[:1] in (b"{", b"["):
        parsed = json.loads(raw)
    return status, parsed, raw


def test_fastapi_reads_and_documents(monkeypatch):
    _postgres(monkeypatch)
    from api.qualite import PROJECT_ROOT

    email = _pg(
        """
        SELECT email FROM security.users
        WHERE is_active = 1 AND employment_level_code = 'referent_scientifique_technique'
        ORDER BY email LIMIT 1
        """
    )[0]
    status, login, raw = _http(
        "POST",
        "/api/auth/login",
        body=json.dumps({"identifier": email}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw
    headers = {"authorization": f"Bearer {login['token']}"}

    status, overview, raw = _http("GET", "/api/qualite/qsse/overview", headers=headers)
    assert status == 200, raw
    assert overview["totals"]["total_records"] == 3435

    status, records, raw = _http("GET", "/api/qualite/qsse/records", headers=headers, query={"search": "incident", "limit": 5})
    assert status == 200, raw
    assert records["total"] >= 1

    status, meetings, raw = _http("GET", "/api/qualite/qsse/meetings", headers=headers)
    assert status == 200, raw
    assert len(meetings["items"]) == _sqlite(BACKEND / "data" / "qsse.db", "SELECT COUNT(*) FROM qsse_meetings")

    status, _stats, raw = _http("GET", "/api/qualite/qsse/analysis-stats", headers=headers)
    assert status == 200, raw[:500]

    status, equipment, raw = _http("GET", "/api/qualite/equipment", headers=headers, query={"search": "ra cv/ca 001"})
    assert status == 200, raw[:500]
    match = next(row for row in equipment if row["code"] == "RA CV/CA 001")
    status, _usability, raw = _http("GET", f"/api/qualite/equipment/{match['uid']}/usability", headers=headers)
    assert status == 200, raw[:500]
    status, operations, raw = _http("GET", f"/api/qualite/equipment/{match['uid']}/metrology", headers=headers)
    assert status == 200, raw[:500]
    assert any(row["uid"] == 95 for row in operations)

    status, documents, raw = _http("GET", "/api/qualite/metrology/95/documents", headers=headers)
    assert status == 200, raw[:500]
    missing = next(row for row in documents if row["uid"] == 2)
    assert missing["file_name"].startswith("CE - RA CV")
    stored = (PROJECT_ROOT / "storage" / missing["stored_path"]).resolve()
    assert not stored.exists()
    status, _body, raw = _http("GET", "/api/storage/" + missing["stored_path"].replace("\\", "/"), headers=headers)
    assert status == 404

    present_path = None
    present_id = None
    with psycopg.connect(_url()) as connection:
        connection.execute("SET default_transaction_read_only = on")
        for document_id, stored_path in connection.execute(
            """
            SELECT id, stored_path FROM core.qualite_metrology_documents
            WHERE id <> 2 AND stored_path IS NOT NULL ORDER BY id
            """
        ):
            candidate = (PROJECT_ROOT / "storage" / str(stored_path).replace("\\", "/")).resolve()
            if candidate.is_file():
                present_path = str(stored_path).replace("\\", "/")
                present_id = document_id
                break
    assert present_path
    status, _body, raw = _http("GET", "/api/storage/" + present_path, headers=headers)
    assert status == 200 and raw
    metrology_id = _pg("SELECT metrology_id FROM core.qualite_metrology_documents WHERE id = %s", (present_id,))[0]
    status, listed, raw = _http("GET", f"/api/qualite/metrology/{metrology_id}/documents", headers=headers)
    assert status == 200, raw[:500]
    assert any(row["uid"] == present_id for row in listed)

    status, _templates, raw = _http("GET", "/api/qualite/metrology/check-templates", headers=headers)
    assert status == 200, raw[:500]
    status, _conformity, raw = _http("GET", "/api/qualite/metrology/status", headers=headers)
    assert status == 200, raw[:500]
    rex_id = _pg("SELECT qsse_record_id FROM qsse.qsse_rex_drafts ORDER BY id LIMIT 1")[0]
    status, draft, raw = _http("GET", f"/api/qualite/qsse/records/{rex_id}/rex-draft", headers=headers)
    assert status == 200 and draft
    for path in ("/api/qualite/stats", "/api/qualite/procedures", "/api/qualite/standards", "/api/qualite/nc"):
        status, _payload, raw = _http("GET", path, headers=headers)
        assert status == 200, (path, raw[:300])
    status, closure, raw = _http("GET", "/api/qualite/equipment/park-closure", headers=headers)
    assert status == 200, raw[:500]
    assert closure["summary"]["total"] == 1076
    assert closure["park_unchanged"] is True


def test_fastapi_writes_roll_back(monkeypatch, tmp_path):
    _postgres(monkeypatch)
    from api import qualite as qualite_api

    monkeypatch.setattr(qualite_api, "METROLOGY_STORAGE_ROOT", tmp_path / "metrology")
    monkeypatch.setattr(qualite_api, "QSSE_ATTACHMENTS_ROOT", tmp_path / "qsse")
    before = _sequences()
    email = _pg(
        """
        SELECT email FROM security.users
        WHERE is_active = 1 AND employment_level_code = 'referent_scientifique_technique'
        ORDER BY email LIMIT 1
        """
    )[0]
    status, login, raw = _http(
        "POST", "/api/auth/login",
        body=json.dumps({"identifier": email}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw
    headers = {"authorization": f"Bearer {login['token']}"}
    equipment_before = _signature("core", "qualite_equipment")
    meetings_before = _signature("qsse", "qsse_meetings")
    core = open_domain("core", BACKEND / "data" / "ralab5.db", rollback=True)
    try:
        with use_bound_connection(core):
            status, created, raw = _http(
                "POST", "/api/qualite/equipment", headers=headers,
                body=json.dumps({"code": "ZZ-BETA-HTTP", "label": "Essai HTTP"}).encode(),
                content_type="application/json",
            )
            assert status == 201, raw
            equipment_id = created["uid"]
            status, operation, raw = _http(
                "POST", f"/api/qualite/equipment/{equipment_id}/metrology", headers=headers,
                body=json.dumps({
                    "control_type": "Vérification", "status": "Valide",
                    "performed_on": "2026-11-11", "valid_until": "2027-11-11", "reference": "ZZ-HTTP",
                }).encode(),
                content_type="application/json",
            )
            assert status == 201, raw
            boundary = "----ralabbeta"
            payload = (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="file"; filename="zz-beta.pdf"\r\n'
                "Content-Type: application/pdf\r\n\r\n"
            ).encode() + b"%PDF-1.4 beta" + f"\r\n--{boundary}--\r\n".encode()
            status, uploaded, raw = _http(
                "POST",
                f"/api/qualite/metrology/{operation['uid']}/documents/upload",
                headers=headers,
                query={"document_kind": "certificat"},
                body=payload,
                content_type=f"multipart/form-data; boundary={boundary}",
            )
            assert status == 201, raw
            assert uploaded["stored_path"].startswith(f"qualite/metrology/{operation['uid']}/")
            stored = tmp_path / "metrology" / str(operation["uid"])
            assert any(stored.glob("*.pdf"))
            status, listed, raw = _http("GET", f"/api/qualite/metrology/{operation['uid']}/documents", headers=headers)
            assert status == 200 and any(row["uid"] == uploaded["uid"] for row in listed)
    finally:
        core.close()
        _restore_sequences(before)
    equipment_after = _signature("core", "qualite_equipment")
    qsse = open_domain("qsse", BACKEND / "data" / "qsse.db", rollback=True)
    try:
        with use_bound_connection(qsse):
            status, meeting, raw = _http(
                "POST", "/api/qualite/qsse/meetings", headers=headers,
                body=json.dumps({
                    "title": "Réunion beta http", "date_debut": "2026-11-11",
                    "meeting_type": "autre", "statut": "Planifie",
                }).encode(),
                content_type="application/json",
            )
            assert status == 200, raw
            meeting_id = meeting["item"]["id"]
            status, _patched, raw = _http(
                "PATCH", f"/api/qualite/qsse/meetings/{meeting_id}", headers=headers,
                body=json.dumps({"notes": "note beta"}).encode(),
                content_type="application/json",
            )
            assert status == 200, raw
            status, _deleted, raw = _http("DELETE", f"/api/qualite/qsse/meetings/{meeting_id}", headers=headers)
            assert status in {200, 204}, raw
    finally:
        qsse.close()
        _restore_sequences(before)
    meetings_after = _signature("qsse", "qsse_meetings")
    with psycopg.connect(_url()) as connection:
        connection.execute(
            """
            DELETE FROM core.qualite_metrology_documents
            WHERE metrology_id IN (
                SELECT id FROM core.qualite_metrology
                WHERE equipment_id IN (SELECT id FROM core.qualite_equipment WHERE code = 'ZZ-BETA-HTTP')
            )
            """
        )
        connection.execute(
            "DELETE FROM core.qualite_metrology WHERE equipment_id IN (SELECT id FROM core.qualite_equipment WHERE code = 'ZZ-BETA-HTTP')"
        )
        connection.execute(
            "DELETE FROM core.qualite_metrology_plan WHERE equipment_id IN (SELECT id FROM core.qualite_equipment WHERE code = 'ZZ-BETA-HTTP')"
        )
        connection.execute("DELETE FROM core.qualite_equipment WHERE code = 'ZZ-BETA-HTTP'")
        connection.execute("DELETE FROM qsse.qsse_meetings WHERE title = 'Réunion beta http'")
        connection.commit()
    _restore_sequences(before)
    assert equipment_after == equipment_before
    assert meetings_after == meetings_before
    assert list(tmp_path.rglob("*.pdf"))


def test_concurrent_read_during_rolled_back_write(monkeypatch):
    _postgres(monkeypatch)
    before = _signature("core", "qualite_equipment")
    errors = []

    def read_count():
        try:
            connection = open_domain("core", BACKEND / "data" / "ralab5.db")
            try:
                count = int(connection.execute("SELECT COUNT(*) FROM qualite_equipment").fetchone()[0])
                if count not in {1076, 1077}:
                    errors.append(count)
            finally:
                connection.close()
        except Exception as exc:
            errors.append(repr(exc))

    writer = open_domain("core", BACKEND / "data" / "ralab5.db", rollback=True)
    try:
        with use_bound_connection(writer):
            EquipmentRepository().create(EquipmentCreateSchema(code="ZZ-BETA-CONC", label="Concurrence"))
            threads = [threading.Thread(target=read_count) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
    finally:
        writer.close()
    assert errors == []
    assert _signature("core", "qualite_equipment") == before
