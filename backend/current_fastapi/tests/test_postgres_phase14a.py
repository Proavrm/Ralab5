"""Auditoria operacional: audits, laboratórios e normas em PostgreSQL."""
from __future__ import annotations

import io
import json
import sqlite3

import psycopg
from openpyxl import Workbook

from app.core.domain_connection import open_domain, use_bound_connection
from tests.test_postgres_operational import (
    SQLITE,
    _http,
    _postgres,
    _restore_sequences,
    _sequences,
    _signature,
    _url,
)
from tests.test_postgres_phase7c import _login_headers, _post


def _count(sql: str, schema: str = "core") -> tuple[int, int]:
    connection = sqlite3.connect(f"file:{SQLITE.as_posix()}?mode=ro", uri=True)
    try:
        left = int(connection.execute(sql).fetchone()[0])
    finally:
        connection.close()
    with psycopg.connect(_url()) as postgres:
        postgres.execute("SET default_transaction_read_only = on")
        postgres.execute(f"SET search_path TO {schema}, public")
        right = int(postgres.execute(sql.replace("?", "%s")).fetchone()[0])
    assert left == right, (sql, left, right)
    return left, right


def _workbook() -> bytes:
    book = Workbook()
    first = book.active
    first.title = "Normes à jour"
    first.append(["Indice européen", "Indice français", "Classement", "Date", "Catégorie", "Titre", "Objet", "Classe", "Statut", "Revue"])
    first.append(["NF EN 1234", "", "", "2020-01-01", "Béton", "ZZ-BETA", "", "", "En vigueur", ""])
    book.create_sheet("Normes annulées")
    cobaz = book.create_sheet("Liste norme COBAZ")
    cobaz.append(["NF EN 1234"])
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def test_operational_sqlite_paths_use_postgres(monkeypatch):
    _postgres(monkeypatch)
    dst_sqlite = SQLITE.parent / "dst.db"
    dst_connection = sqlite3.connect(f"file:{dst_sqlite.as_posix()}?mode=ro", uri=True)
    try:
        dst_count = int(dst_connection.execute("SELECT COUNT(*) FROM dst").fetchone()[0])
    finally:
        dst_connection.close()
    with psycopg.connect(_url()) as postgres:
        postgres.execute("SET default_transaction_read_only = on")
        dst_postgres = int(postgres.execute("SELECT COUNT(*) FROM reference.dst").fetchone()[0])
    assert dst_count == dst_postgres
    audits, _ = _count("SELECT COUNT(*) FROM audits")
    _count("SELECT COUNT(*) FROM non_conformites")
    normes, _ = _count("SELECT COUNT(*) FROM qualite_normes")
    assert audits >= 0 and normes >= 0

    before = _sequences()
    tables = (
        "audits", "non_conformites", "laboratoires", "essais", "qualite_normes",
        "qualite_norme_editions", "task_assignments", "g3_missions",
    )
    signatures = {table: _signature(table) for table in tables}
    headers = _login_headers()
    core = open_domain("core", SQLITE, rollback=True)
    try:
        with use_bound_connection(core):
            essai = core.execute(
                "SELECT id, resultats, updated_at FROM essais ORDER BY id LIMIT 1"
            ).fetchone()
            mission = core.execute(
                "SELECT id, updated_at FROM g3_missions ORDER BY id LIMIT 1"
            ).fetchone()
            org = core.execute(
                "SELECT region, agence_code FROM laboratoires WHERE COALESCE(agence_code, '') <> '' LIMIT 1"
            ).fetchone()
            assert essai is not None and mission is not None and org is not None
            status, listed, raw = _http("GET", "/api/audits", headers=headers)
            assert status == 200 and len(listed) == audits, raw[:300]
            status, stats, raw = _http("GET", "/api/audits/stats", headers=headers)
            assert status == 200 and "total_year" in stats, raw[:300]
            status, created, raw = _post("/api/audits", headers, {
                "type_audit": "Interne",
                "organisme": "ZZ-BETA",
                "responsable": "ZZ-BETA",
                "perimetre": "ZZ-BETA",
                "statut": "Planifié",
            })
            assert status == 201 and created["organisme"] == "ZZ-BETA", raw[:400]
            status, summary, raw = _http("GET", "/api/work/inbox/me/summary", headers=headers)
            assert status == 200, raw[:300]
            open_after_first = int(core.execute(
                "SELECT COUNT(*) FROM task_assignments WHERE status IN ('OPEN', 'ACKED', 'IN_PROGRESS')"
            ).fetchone()[0])
            status, again, raw = _http("GET", "/api/work/inbox/me/summary", headers=headers)
            assert status == 200 and again["assigned_open"] == summary["assigned_open"], raw[:300]
            open_after_second = int(core.execute(
                "SELECT COUNT(*) FROM task_assignments WHERE status IN ('OPEN', 'ACKED', 'IN_PROGRESS')"
            ).fetchone()[0])
            assert open_after_second == open_after_first
            status, report, raw = _http(
                "GET", f"/api/g3/missions/{int(mission['id'])}/report/g3008", headers=headers,
            )
            assert status == 200 and "html" in report, raw[:300]
            unchanged_mission = core.execute(
                "SELECT updated_at FROM g3_missions WHERE id = ?", (int(mission["id"]),),
            ).fetchone()
            assert unchanged_mission["updated_at"] == mission["updated_at"]
            status, absent, raw = _http(
                "GET", "/api/qualite/normes", headers=headers,
                query={"search": "zz-beta-absent-2099"},
            )
            assert status == 200 and absent == [], raw[:400]
            payload = _workbook()
            boundary = "----ralabphase14a"
            body = (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="file"; filename="zz-beta.xlsx"\r\n'
                "Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet\r\n\r\n"
            ).encode() + payload + f"\r\n--{boundary}--\r\n".encode()
            status, plan, raw = _http(
                "POST", "/api/qualite/normes/import-excel/plan", headers=headers,
                body=body, content_type=f"multipart/form-data; boundary={boundary}",
            )
            assert status == 200 and isinstance(plan, dict), raw[:400]
            status, lab, raw = _post("/api/admin/labs", headers, {
                "code": "ZZBETA",
                "nom": "ZZ-BETA",
                "region": org["region"],
                "agence_code": org["agence_code"],
            })
            assert status == 201 and lab["code"] == "ZZBETA", raw[:400]
            status, dst, raw = _http("GET", "/api/dst/status", headers=headers)
            assert status == 200 and dst["row_count"] == dst_count, raw[:300]
            status, blocked, raw = _http("GET", "/api/import-historique-labo/status", headers=headers)
            assert status == 409, raw[:300]
            status, removed, raw = _http("DELETE", "/api/admin/labs/ZZBETA", headers=headers)
            assert status == 200 and removed["deleted_code"] == "ZZBETA", raw[:400]
            unchanged = core.execute(
                "SELECT resultats, updated_at FROM essais WHERE id = ?", (int(essai["id"]),),
            ).fetchone()
            assert unchanged["resultats"] == essai["resultats"]
            assert unchanged["updated_at"] == essai["updated_at"]
    finally:
        core.close()
        _restore_sequences(before)
    for table, signature in signatures.items():
        assert _signature(table) == signature, table
