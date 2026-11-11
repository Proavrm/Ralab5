"""ALIZÉ em PostgreSQL: a consulta conserva o resultado gravado e o cálculo explícito continua no serviço existente."""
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


def test_alize_reads_and_explicit_run_stay_on_postgres(monkeypatch):
    _postgres(monkeypatch)
    for table, columns in (
        ("calculations", "id, reference, type_calcul, results_note"),
        ("alize_projects", "calculation_id, results_json"),
        ("alize_layers", "id, calculation_id, ordre, materiau, epaisseur, module"),
        ("alize_criteria", "id, calculation_id, critere, valeur_admissible, valeur_calculee"),
        ("ref_alize_etudes", "id, is_primary"),
        ("ref_alize_couches", "id, id_etude"),
        ("ref_alize_criteres", "id, id_etude"),
    ):
        if table == "calculations":
            columns = "id, reference, type_calcul, statut"
        left, right = _pairs(table, columns)
        assert left == right, table

    before = _sequences()
    tables = (
        "calculations", "alize_layers", "alize_criteria", "calculation_change_log",
        "affaires_rst", "demandes", "avis_instances",
    )
    signatures = {table: _signature(table) for table in tables}
    projects_before = _pairs("alize_projects", "calculation_id, results_json")[1]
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
            status, missing, raw = _http("GET", "/api/calculs/calculations/0", headers=headers)
            assert status == 404, raw[:200]
            status, created, raw = _post("/api/calculs/calculations", headers, {
                "type_calcul": "alize",
                "nom_calcul": "ZZ-BETA",
                "demande_id": demande["uid"],
                "ouvrage": "ZZ-BETA",
            })
            assert status == 201, raw[:500]
            calc_id = int(created["id"])
            assert created["type_calcul"] == "alize"
            assert created["demande_id"] == demande["uid"]
            stored = core.execute(
                "SELECT results_json, updated_at FROM alize_projects WHERE calculation_id = ?",
                (calc_id,),
            ).fetchone()
            status, loaded, raw = _http("GET", f"/api/calculs/calculations/{calc_id}", headers=headers)
            assert status == 200 and loaded["id"] == calc_id, raw[:300]
            reread = core.execute(
                "SELECT results_json, updated_at FROM alize_projects WHERE calculation_id = ?",
                (calc_id,),
            ).fetchone()
            assert reread["results_json"] == stored["results_json"]
            assert reread["updated_at"] == stored["updated_at"]

            core.execute(
                "UPDATE alize_projects SET results_json = ?, updated_at = ? WHERE calculation_id = ?",
                (json.dumps({"epsT_calc": 7.77, "result_status": "legacy"}), "2099-10-10 10:10:10", calc_id),
            )
            status, historic, raw = _http("GET", f"/api/calculs/calculations/{calc_id}", headers=headers)
            assert status == 200, raw[:300]
            kept = core.execute(
                "SELECT results_json, updated_at FROM alize_projects WHERE calculation_id = ?",
                (calc_id,),
            ).fetchone()
            assert "7.77" in kept["results_json"]
            assert kept["updated_at"] == "2099-10-10 10:10:10"

            status, listed, raw = _http(
                "GET", "/api/calculs/calculations", headers=headers,
                query={"demande_id": demande["uid"], "type_calcul": "alize"},
            )
            assert status == 200 and any(item["id"] == calc_id for item in listed), raw[:300]
            status, catalogs, raw = _http("GET", "/api/calculs/catalogs/alize", headers=headers)
            assert status == 200 and isinstance(catalogs.get("materials"), list) and catalogs["materials"], raw[:300]
            status, refs, raw = _http(
                "GET", "/api/calculs/references/alize", headers=headers, query={"search": "ZZ-BETA", "limit": 5},
            )
            assert status == 200 and refs == [], raw[:300]

            layers = historic["alize"]["layers"]
            for layer in layers:
                if layer.get("poisson") in (None, ""):
                    layer["poisson"] = 0.35
            status, patched, raw = _http(
                "PATCH", f"/api/calculs/calculations/{calc_id}/alize", headers=headers,
                body=json.dumps({
                    "traffic": {"mja_pl": 50, "duree_ans": 20, "cam": 0.8, "risque": 5, "croissance_pct": 2},
                    "layers": layers,
                }).encode(),
                content_type="application/json",
            )
            assert status == 200, raw[:400]
            status, ran, raw = _http(
                "POST", f"/api/calculs/calculations/{calc_id}/alize/run-complet", headers=headers,
            )
            assert status == 200, raw[:500]
            after_run = core.execute(
                "SELECT results_json FROM alize_projects WHERE calculation_id = ?",
                (calc_id,),
            ).fetchone()
            assert "7.77" not in after_run["results_json"]
            status, after_get, raw = _http("GET", f"/api/calculs/calculations/{calc_id}", headers=headers)
            assert status == 200, raw[:300]
            after_get_row = core.execute(
                "SELECT results_json, updated_at FROM alize_projects WHERE calculation_id = ?",
                (calc_id,),
            ).fetchone()
            assert after_get_row["results_json"] == after_run["results_json"]

            before_pdf = after_get_row["results_json"]
            status, _pdf, raw = _http(
                "GET", f"/api/calculs/calculations/{calc_id}/fiche.pdf", headers=headers,
            )
            assert status == 200 and raw.startswith(b"%PDF"), raw[:120]
            assert core.execute(
                "SELECT results_json FROM alize_projects WHERE calculation_id = ?",
                (calc_id,),
            ).fetchone()["results_json"] == before_pdf

            status, copy, raw = _post(f"/api/calculs/calculations/{calc_id}/duplicate", headers, {})
            assert status == 201 and int(copy["id"]) != calc_id, raw[:400]
            status, _removed, raw = _http("DELETE", f"/api/calculs/calculations/{copy['id']}", headers=headers)
            assert status == 204, raw[:200]
            status, _removed, raw = _http("DELETE", f"/api/calculs/calculations/{calc_id}", headers=headers)
            assert status == 204, raw[:200]
            assert core.execute("SELECT id FROM calculations WHERE id = ?", (calc_id,)).fetchone() is None
    finally:
        core.close()
        _purge_phase8b()
        _restore_sequences(before)
    for table, signature in signatures.items():
        assert _signature(table) == signature, table
    assert _pairs("alize_projects", "calculation_id, results_json")[1] == projects_before
