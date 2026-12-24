"""Nivelamentos e planos de implantação em PostgreSQL, sem substituir o resultado guardado."""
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


def _stored_rows(table: str) -> list[tuple]:
    sqlite_connection = sqlite3.connect(f"file:{SQLITE.as_posix()}?mode=ro", uri=True)
    try:
        left = sqlite_connection.execute(
            f"SELECT id, reference, payload_json FROM {table} ORDER BY id"
        ).fetchall()
    finally:
        sqlite_connection.close()
    with psycopg.connect(_url()) as connection:
        connection.execute("SET default_transaction_read_only = on")
        right = connection.execute(
            f"SELECT id, reference, payload_json FROM core.{table} ORDER BY id"
        ).fetchall()
    return [(int(row[0]), row[1], row[2]) for row in left], [(int(row[0]), row[1], row[2]) for row in right]


def test_nivellements_and_plans_keep_stored_results(monkeypatch):
    _postgres(monkeypatch)
    for table in ("nivellements", "plans_implantation"):
        left, right = _stored_rows(table)
        assert left == right, table

    before = _sequences()
    tables = (
        "nivellements", "nivellement_points", "plans_implantation", "plan_implantation_points",
        "points_terrain", "feuilles_terrain", "series_essais_terrain", "essais",
        "interventions", "demandes", "campagnes", "affaires_rst", "demande_enabled_modules",
    )
    signatures = {table: _signature(table) for table in tables}
    headers = _login_headers()
    core = open_domain("core", rollback=True)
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
            demande_id = demande["uid"]
            status, _modules, raw = _http(
                "PUT", f"/api/demandes_rst/{demande_id}/enabled-modules", headers=headers,
                body=json.dumps({"modules": [
                    {"module_code": "interventions", "is_enabled": True},
                    {"module_code": "essais_terrain", "is_enabled": True},
                ]}).encode(),
                content_type="application/json",
            )
            assert status == 200, raw[:300]
            status, campaign, raw = _post("/api/intervention-campaigns", headers, {
                "demande_id": demande_id, "label": "ZZ-BETA", "code": "ZZB", "labo_code": "SP",
            })
            assert status == 201, raw[:300]
            status, intervention, raw = _post("/api/interventions", headers, {
                "demande_id": demande_id, "campagne_id": campaign["uid"], "sujet": "ZZ-BETA",
                "date_intervention": "2099-01-04", "statut": "Planifiée", "type_intervention": "Visite de contrôle",
                "labo_code": "SP",
            })
            assert status == 201, raw[:400]
            status, feuille, raw = _post("/api/feuilles-terrain", headers, {
                "intervention_id": intervention["uid"],
                "code_feuille": "PL",
                "label": "ZZ-BETA",
                "date_feuille": "2099-01-04",
                "operateur": "ZZ-BETA",
            })
            assert status == 201, raw[:400]
            status, with_point, raw = _post(
                f"/api/feuilles-terrain/{feuille['uid']}/points", headers,
                {"point_code": "ZZ-P1", "localisation": "Zone beta", "notes": "ZZ-BETA"},
            )
            assert status == 200, raw[:400]
            point_uid = next(item["uid"] for item in with_point["points"] if item.get("point_code") == "ZZ-P1")

            status, missing, raw = _http("GET", "/api/nivellements/0", headers=headers)
            assert status == 404, raw[:200]
            status, plan, raw = _post("/api/plans-implantation", headers, {
                "scope": "intervention",
                "demande_id": demande_id,
                "campagne_id": campaign["uid"],
                "intervention_id": intervention["uid"],
                "titre": "ZZ-BETA",
                "date_plan": "2099-01-04",
                "operateur": "ZZ-BETA",
                "observations": "ZZ-BETA",
            })
            assert status == 201, raw[:500]
            plan_id = int(plan["uid"])
            status, listed, raw = _http(
                "GET", "/api/plans-implantation", headers=headers, query={"demande_id": demande_id},
            )
            assert status == 200 and any(item["uid"] == plan_id for item in listed), raw[:300]
            before_plan = core.execute(
                "SELECT payload_json, updated_at FROM plans_implantation WHERE id = ?",
                (plan_id,),
            ).fetchone()
            status, consulted, raw = _http("GET", f"/api/plans-implantation/{plan_id}", headers=headers)
            assert status == 200 and consulted["uid"] == plan_id, raw[:300]
            after_plan = core.execute(
                "SELECT payload_json, updated_at FROM plans_implantation WHERE id = ?",
                (plan_id,),
            ).fetchone()
            assert after_plan["payload_json"] == before_plan["payload_json"]
            assert after_plan["updated_at"] == before_plan["updated_at"]

            status, canvas, raw = _http(
                "PUT", f"/api/plans-implantation/{plan_id}/canvas", headers=headers,
                body=json.dumps({
                    "points": [{
                        "code": "REP-1",
                        "type": "Repère",
                        "is_virtual": True,
                        "z": 7.77,
                    }],
                }).encode(),
                content_type="application/json",
            )
            assert status == 200, raw[:500]
            stored_canvas = core.execute(
                "SELECT payload_json, updated_at FROM plans_implantation WHERE id = ?",
                (plan_id,),
            ).fetchone()
            assert "7.77" in stored_canvas["payload_json"]
            status, reread, raw = _http("GET", f"/api/plans-implantation/{plan_id}", headers=headers)
            assert status == 200 and "7.77" in json.dumps(reread["payload"]), raw[:300]
            reread_row = core.execute(
                "SELECT payload_json, updated_at FROM plans_implantation WHERE id = ?",
                (plan_id,),
            ).fetchone()
            assert reread_row["payload_json"] == stored_canvas["payload_json"]
            assert reread_row["updated_at"] == stored_canvas["updated_at"]
            status, images, raw = _http(
                "GET", f"/api/plans-implantation/{plan_id}/image-files", headers=headers,
            )
            assert status == 200 and images["files"] == [], raw[:300]

            status, ensured, raw = _http(
                "POST", f"/api/nivellements/ensure-for-intervention/{intervention['uid']}", headers=headers,
            )
            assert status == 200, raw[:400]
            status, ensured_again, raw = _http(
                "POST", f"/api/nivellements/ensure-for-intervention/{intervention['uid']}", headers=headers,
            )
            assert status == 200 and ensured_again["uid"] == ensured["uid"], raw[:300]
            nivellement_id = int(ensured["uid"])
            before_ni = core.execute(
                "SELECT payload_json, updated_at FROM nivellements WHERE id = ?",
                (nivellement_id,),
            ).fetchone()
            status, ni, raw = _http("GET", f"/api/nivellements/{nivellement_id}", headers=headers)
            assert status == 200 and ni["intervention_id"] == intervention["uid"], raw[:300]
            after_ni = core.execute(
                "SELECT payload_json, updated_at FROM nivellements WHERE id = ?",
                (nivellement_id,),
            ).fetchone()
            assert after_ni["payload_json"] == before_ni["payload_json"]
            assert after_ni["updated_at"] == before_ni["updated_at"]

            status, updated_point, raw = _http(
                "PATCH", f"/api/nivellements/{nivellement_id}/terrain-points/{point_uid}", headers=headers,
                body=json.dumps({"z": 7.77}).encode(),
                content_type="application/json",
            )
            assert status == 200 and float(updated_point["z"]) == 7.77, raw[:300]
            status, ni_after, raw = _http("GET", f"/api/nivellements/{nivellement_id}", headers=headers)
            assert status == 200, raw[:300]
            kept_point = next(item for item in ni_after["terrain_points"] if item["uid"] == point_uid)
            assert float(kept_point["z"]) == 7.77
            status, edited_point, raw = _http(
                "PATCH", f"/api/nivellements/{nivellement_id}/terrain-points/{point_uid}", headers=headers,
                body=json.dumps({"z": 8.25}).encode(),
                content_type="application/json",
            )
            assert status == 200 and float(edited_point["z"]) == 8.25, raw[:300]

            status, _deleted_plan, raw = _http(
                "DELETE", f"/api/plans-implantation/{plan_id}", headers=headers,
            )
            assert status == 204, raw[:200]
            status, _deleted_ni, raw = _http(
                "DELETE", f"/api/nivellements/{nivellement_id}", headers=headers,
            )
            assert status == 204, raw[:200]
            assert core.execute("SELECT id FROM plans_implantation WHERE id = ?", (plan_id,)).fetchone() is None
            assert core.execute("SELECT id FROM nivellements WHERE id = ?", (nivellement_id,)).fetchone() is None
    finally:
        core.close()
        _purge_phase8b()
        _restore_sequences(before)
    for table, signature in signatures.items():
        assert _signature(table) == signature, table
