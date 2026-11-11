"""Estudos G3 em PostgreSQL: a consulta conserva os dados gravados."""
from __future__ import annotations

import json
import sqlite3

import psycopg

from app.core.domain_connection import open_domain, use_bound_connection
from tests.test_postgres_operational import (
    MARKER,
    SQLITE,
    _http,
    _postgres,
    _restore_sequences,
    _sequences,
    _signature,
    _url,
)
from tests.test_postgres_phase7c import _login_headers, _post
from tests.test_postgres_phase8b import _purge_phase8b


def _pairs(table: str, columns: str) -> tuple[list, list]:
    sqlite_connection = sqlite3.connect(f"file:{SQLITE.as_posix()}?mode=ro", uri=True)
    try:
        left = sqlite_connection.execute(f"SELECT {columns} FROM {table} ORDER BY 1").fetchall()
    finally:
        sqlite_connection.close()
    with psycopg.connect(_url()) as connection:
        connection.execute("SET default_transaction_read_only = on")
        right = connection.execute(f"SELECT {columns} FROM core.{table} ORDER BY 1").fetchall()
    return list(left), [tuple(row) for row in right]


def test_g3_reads_and_edits_stay_on_postgres(monkeypatch):
    _postgres(monkeypatch)
    for table, columns in (
        ("g3_missions", "id, reference, status, mission_types_json"),
        ("g3_zones", "id, mission_id, name, plan_id"),
        ("g3_documents", "id, mission_id, name, stored_path"),
        ("g3_tests", "id, mission_id, result, payload_json"),
        ("g3_interventions", "id, mission_id, phase, status"),
        ("g3_objectives", "id, mission_id, label, status"),
        ("g3_notices", "id, mission_id, status, payload_json"),
        ("g3_hold_points", "id, mission_id, status"),
        ("g3_deliverables", "id, mission_id, type, status"),
        ("g3_photos", "id, mission_id, stored_path"),
        ("g3_history", "id, mission_id, action"),
    ):
        left, right = _pairs(table, columns)
        assert left == right, table

    before = _sequences()
    tables = (
        "g3_missions", "g3_zones", "g3_documents", "g3_tests", "g3_interventions",
        "g3_objectives", "g3_history", "affaires_rst", "demandes",
        "calculations", "alize_layers", "alize_criteria",
    )
    signatures = {table: _signature(table) for table in tables}
    headers = _login_headers()
    core = open_domain("core", SQLITE, rollback=True)
    try:
        with use_bound_connection(core):
            status, affaire, raw = _post("/api/affaires", headers, {
                "reference": MARKER, "client": "ZZ-BETA", "chantier": "ZZ-BETA", "responsable": "ZZ-BETA",
            })
            assert status == 201, raw[:300]
            status, demande, raw = _post("/api/demandes_rst", headers, {
                "affaire_rst_id": affaire["uid"], "demandeur": "ZZ-BETA",
                "date_reception": "2099-01-03", "labo_code": "ZZ",
            })
            assert status == 201, raw[:300]
            status, missing, raw = _http("GET", "/api/g3/missions/0", headers=headers)
            assert status == 404, raw[:200]
            status, mission, raw = _post("/api/g3/missions", headers, {
                "demande_id": demande["uid"],
                "title": "ZZ-BETA",
                "description": "ZZ-BETA",
            })
            assert status == 200, raw[:500]
            mission_id = int(mission["id"])
            stored = core.execute(
                "SELECT title, description, updated_at FROM g3_missions WHERE id = ?",
                (mission_id,),
            ).fetchone()
            status, loaded, raw = _http("GET", f"/api/g3/missions/{mission_id}", headers=headers)
            assert status == 200 and loaded["id"] == mission_id, raw[:300]
            reread = core.execute(
                "SELECT title, description, updated_at FROM g3_missions WHERE id = ?",
                (mission_id,),
            ).fetchone()
            assert reread["title"] == stored["title"]
            assert reread["description"] == stored["description"]
            assert reread["updated_at"] == stored["updated_at"]

            status, listed, raw = _http(
                "GET", "/api/g3/missions", headers=headers, query={"demande_id": demande["uid"]},
            )
            assert status == 200 and any(item["id"] == mission_id for item in listed), raw[:300]
            status, zone, raw = _post(f"/api/g3/missions/{mission_id}/zones", headers, {
                "name": "ZZ-BETA", "plan_id": "", "description": "ZZ-BETA",
            })
            assert status == 200 or status == 201, raw[:400]
            zone_id = int(zone["id"])
            status, test_row, raw = _post(f"/api/g3/missions/{mission_id}/tests", headers, {
                "label": "ZZ-BETA", "result": "1.00", "payload": {"valeur": 1},
            })
            assert status in (200, 201), raw[:400]
            test_id = int(test_row["id"])
            core.execute(
                "UPDATE g3_tests SET result = ?, payload_json = ?, updated_at = ? WHERE id = ?",
                ("7.77", json.dumps({"valeur": 7.77}), "2099-11-11 11:11:11", test_id),
            )
            status, kept, raw = _http("GET", f"/api/g3/missions/{mission_id}", headers=headers)
            assert status == 200, raw[:300]
            kept_row = core.execute(
                "SELECT result, payload_json, updated_at FROM g3_tests WHERE id = ?",
                (test_id,),
            ).fetchone()
            assert kept_row["result"] == "7.77"
            assert "7.77" in kept_row["payload_json"]
            assert kept_row["updated_at"] == "2099-11-11 11:11:11"
            status, edited, raw = _http(
                "PATCH", f"/api/g3/tests/{test_id}", headers=headers,
                body=json.dumps({"label": "ZZ-BETA-EDIT"}).encode(),
                content_type="application/json",
            )
            assert status == 200 and edited["result"] == "7.77", raw[:300]
            status, document, raw = _post(f"/api/g3/missions/{mission_id}/documents", headers, {
                "name": "ZZ-BETA", "reference": "ZZ-BETA", "stored_path": "beta-temp/zz-beta.txt",
            })
            assert status in (200, 201), raw[:400]
            assert document["stored_path"] == "beta-temp/zz-beta.txt"
            before_doc = core.execute(
                "SELECT updated_at FROM g3_missions WHERE id = ?", (mission_id,),
            ).fetchone()
            status, g3002, raw = _http(
                "GET", f"/api/g3/missions/{mission_id}/documents/g3002", headers=headers,
            )
            assert status == 200 and "<" in (g3002 or {}).get("html", ""), raw[:300]
            after_doc = core.execute(
                "SELECT updated_at FROM g3_missions WHERE id = ?", (mission_id,),
            ).fetchone()
            assert after_doc["updated_at"] == before_doc["updated_at"]
            status, calcul, raw = _post("/api/calculs/calculations", headers, {
                "type_calcul": "alize",
                "nom_calcul": "ZZ-BETA",
                "demande_id": demande["uid"],
                "mission_id": mission_id,
            })
            assert status == 201 and calcul["mission_id"] == mission_id, raw[:400]
            status, planning, raw = _http(
                "GET", f"/api/g3/missions/{mission_id}/planning", headers=headers,
            )
            assert status == 200, raw[:300]
            status, _removed, raw = _http("DELETE", f"/api/g3/zones/{zone_id}", headers=headers)
            assert status == 200, raw[:200]
            assert core.execute("SELECT id FROM g3_zones WHERE id = ?", (zone_id,)).fetchone() is None
    finally:
        core.close()
        _purge_phase8b()
        _restore_sequences(before)
    for table, signature in signatures.items():
        assert _signature(table) == signature, table
