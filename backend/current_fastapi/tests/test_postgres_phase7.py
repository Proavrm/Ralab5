"""Amostras e prelevamentos em PostgreSQL, com anulação das escritas."""
from __future__ import annotations

import json
import sqlite3

import psycopg

import pytest

from app.core.database import connect_db
from app.core.db_engine import PostgresAccessError
from app.core.domain_connection import DatabaseIntegrityError, open_domain, use_bound_connection
from tests.test_postgres_operational import (
    MARKER,
    SQLITE,
    _cleanup_markers,
    _http,
    _pg,
    _postgres,
    _restore_sequences,
    _sequences,
    _signature,
    _sqlite_signature,
    _url,
)


def _login_headers():
    email = _pg(
        """
        SELECT u.email FROM security.users u
        JOIN core.laboratoires l ON upper(u.service_code) = upper(l.code)
        WHERE u.is_active = 1
          AND u.employment_level_code IN ('chef_section_laboratoire', 'chef_section_laboratoire_principal')
        ORDER BY CASE WHEN upper(u.service_code) = 'SP' THEN 0 ELSE 1 END, u.email
        LIMIT 1
        """
    )[0]
    status, login, raw = _http(
        "POST",
        "/api/auth/login",
        body=json.dumps({"identifier": email}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw
    return {"authorization": f"Bearer {login['token']}"}


def _visible_echantillon_count() -> int:
    connection = sqlite3.connect(f"file:{SQLITE.as_posix()}?mode=ro", uri=True)
    try:
        row = connection.execute(
            """
            SELECT COUNT(*)
            FROM echantillons ech
            WHERE EXISTS (
                SELECT 1
                FROM demande_enabled_modules dem
                WHERE dem.demande_id = ech.demande_id
                  AND dem.is_enabled = 1
                  AND dem.module_code IN ('echantillons', 'essais_laboratoire')
            )
            """
        ).fetchone()
    finally:
        connection.close()
    return int(row[0])


def _post(path: str, headers: dict, payload: dict):
    return _http(
        "POST",
        path,
        headers=headers,
        body=json.dumps(payload).encode(),
        content_type="application/json",
    )


def _cleanup_phase7() -> None:
    with psycopg.connect(_url()) as connection:
        demande_ids = [
            row[0]
            for row in connection.execute(
                "SELECT id FROM core.demandes WHERE demandeur = 'ZZ-BETA'"
            )
        ]
        if demande_ids:
            connection.execute(
                """
                DELETE FROM core.task_notifications
                WHERE assignment_uid IN (
                    SELECT id FROM core.task_assignments WHERE demande_id = ANY(%s)
                )
                """,
                (demande_ids,),
            )
            connection.execute(
                "DELETE FROM core.task_assignments WHERE demande_id = ANY(%s)",
                (demande_ids,),
            )
            connection.execute(
                "DELETE FROM core.essais WHERE echantillon_id IN (SELECT id FROM core.echantillons WHERE demande_id = ANY(%s))",
                (demande_ids,),
            )
            connection.execute("DELETE FROM core.echantillons WHERE demande_id = ANY(%s)", (demande_ids,))
            connection.execute("DELETE FROM core.prelevements WHERE demande_id = ANY(%s)", (demande_ids,))
        connection.execute("DELETE FROM core.essais WHERE essai_code = 'ZZ-BETA'")
        connection.execute("DELETE FROM core.echantillons WHERE designation = 'ZZ-BETA'")
        connection.execute(
            "DELETE FROM core.prelevements WHERE notes = 'ZZ-BETA' OR description = 'ZZ-BETA'"
        )
        connection.execute("DELETE FROM core.interventions WHERE sujet = 'ZZ-BETA'")
        connection.commit()
    _cleanup_markers()


def _refuse_sqlite(monkeypatch) -> None:
    def refuse(*args, **kwargs):
        raise AssertionError("PostgreSQL abriu SQLite")

    monkeypatch.setattr(sqlite3, "connect", refuse)


def test_sample_reads_match_sqlite(monkeypatch):
    _postgres(monkeypatch)
    expected = {
        table: _sqlite_signature(table)
        for table in ("echantillons", "prelevements")
    }
    visible = _visible_echantillon_count()
    for table, signature in expected.items():
        assert _signature(table) == signature, table

    _refuse_sqlite(monkeypatch)
    headers = _login_headers()
    status, samples, raw = _http("GET", "/api/essais/echantillons", headers=headers)
    assert status == 200, raw[:400]
    assert len(samples) == visible
    status, prelevements, raw = _http(
        "GET", "/api/intervention-requalification/prelevements", headers=headers,
    )
    assert status == 200, raw[:400]
    assert len(prelevements) == expected["prelevements"][0]
    before_sqlite = SQLITE.read_bytes()
    with pytest.raises(PostgresAccessError, match="SQLite"):
        connect_db(SQLITE)
    assert SQLITE.read_bytes() == before_sqlite


def test_sample_and_prelevement_flow(monkeypatch):
    _postgres(monkeypatch)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    before = _sequences()
    tables = (
        "affaires_rst", "demandes", "campagnes", "interventions",
        "prelevements", "echantillons", "essais", "task_assignments",
    )
    signatures = {table: _signature(table) for table in tables}
    headers = _login_headers()
    _refuse_sqlite(monkeypatch)
    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            status, affaire, raw = _post("/api/affaires", headers, {
                "reference": MARKER,
                "client": "ZZ-BETA",
                "chantier": "ZZ-BETA",
                "responsable": "ZZ-BETA",
            })
            assert status == 201, raw[:500]
            affaire_id = affaire["uid"]
            status, demande, raw = _post("/api/demandes_rst", headers, {
                "affaire_rst_id": affaire_id,
                "demandeur": "ZZ-BETA",
                "date_reception": "2099-01-03",
                "labo_code": "ZZ",
            })
            assert status == 201, raw[:500]
            demande_id = demande["uid"]

            status, blocked, raw = _post("/api/essais/echantillons", headers, {
                "demande_id": demande_id,
                "designation": "ZZ-BETA",
            })
            assert status == 403, raw[:400]

            status, modules, raw = _http(
                "PUT", f"/api/demandes_rst/{demande_id}/enabled-modules", headers=headers,
                body=json.dumps({"modules": [
                    {"module_code": "interventions", "is_enabled": True},
                    {"module_code": "echantillons", "is_enabled": True},
                ]}).encode(),
                content_type="application/json",
            )
            assert status == 200, raw[:400]
            enabled = {item["module_code"] for item in modules if item["is_enabled"]}
            assert {"interventions", "echantillons"} <= enabled

            status, campaign, raw = _post("/api/intervention-campaigns", headers, {
                "demande_id": demande_id, "label": "ZZ-BETA", "notes": "ZZ-BETA", "code": "ZZB", "labo_code": "SP",
            })
            assert status == 201, raw[:400]
            status, intervention, raw = _post("/api/interventions", headers, {
                "demande_id": demande_id,
                "campagne_id": campaign["uid"],
                "sujet": "ZZ-BETA",
                "date_intervention": "2099-01-04",
                "statut": "Planifiée",
                "type_intervention": "Visite de contrôle",
                "labo_code": "SP",
                "zone": "Zone beta",
            })
            assert status == 201, raw[:500]
            status, second, raw = _post("/api/interventions", headers, {
                "demande_id": demande_id,
                "campagne_id": campaign["uid"],
                "sujet": "ZZ-BETA",
                "date_intervention": "2099-01-04",
                "statut": "Planifiée",
                "type_intervention": "Visite de contrôle",
                "labo_code": "SP",
            })
            assert status == 201, raw[:400]

            status, created, raw = _post(
                "/api/intervention-requalification/prelevements",
                headers,
                {"raw_ids": [intervention["uid"]], "notes": "ZZ-BETA"},
            )
            assert status == 201, raw[:500]
            prelevement_id = created["uid"]
            assert created["demande_id"] == demande_id
            assert created["intervention_id"] == intervention["uid"]
            assert created["affaire_reference"] == MARKER
            assert str(created["reference"]).startswith(f"2099-{intervention['labo_code']}-PRL")

            status, rejected, raw = _http(
                "PATCH", f"/api/intervention-requalification/prelevements/{prelevement_id}",
                headers=headers,
                body=json.dumps({"statut": "En cours"}).encode(),
                content_type="application/json",
            )
            assert status == 400, raw[:400]
            status, changed, raw = _http(
                "PATCH", f"/api/intervention-requalification/prelevements/{prelevement_id}",
                headers=headers,
                body=json.dumps({
                    "statut": "En cours",
                    "receptionnaire": "ZZ-BETA",
                    "zone": "Zone beta",
                    "notes": "ZZ-BETA",
                }).encode(),
                content_type="application/json",
            )
            assert status == 200, raw[:500]
            assert changed["statut"] == "En cours"
            assert changed["receptionnaire"] == "ZZ-BETA"

            status, assigned, raw = _post(
                "/api/intervention-requalification/prelevements/assign",
                headers,
                {"raw_ids": [second["uid"]], "prelevement_id": prelevement_id},
            )
            assert status == 200 and assigned["updated"] == 1, raw[:300]
            status, raw_rows, raw = _http(
                "GET", "/api/intervention-requalification/raw", headers=headers, query={"year": "2099"},
            )
            assert status == 200, raw[:400]
            linked = {item["uid"]: item["prelevement_id"] for item in raw_rows}
            assert linked[intervention["uid"]] == prelevement_id
            assert linked[second["uid"]] == prelevement_id
            status, cleared, raw = _post(
                "/api/intervention-requalification/prelevements/clear",
                headers,
                {"raw_ids": [second["uid"]]},
            )
            assert status == 200 and cleared["updated"] == 1, raw[:300]

            status, missing, raw = _post("/api/essais/echantillons", headers, {
                "demande_id": demande_id,
                "prelevement_id": 999999999,
                "designation": "ZZ-BETA",
            })
            assert status == 404, raw[:300]
            status, other, raw = _post("/api/demandes_rst", headers, {
                "affaire_rst_id": affaire_id,
                "demandeur": "ZZ-BETA",
                "date_reception": "2099-01-03",
                "labo_code": "ZZ",
            })
            assert status == 201, raw[:400]
            status, _modules, raw = _http(
                "PUT", f"/api/demandes_rst/{other['uid']}/enabled-modules", headers=headers,
                body=json.dumps({"modules": [{"module_code": "echantillons", "is_enabled": True}]}).encode(),
                content_type="application/json",
            )
            assert status == 200, raw[:300]
            status, mismatch, raw = _post("/api/essais/echantillons", headers, {
                "demande_id": other["uid"],
                "prelevement_id": prelevement_id,
                "designation": "ZZ-BETA",
            })
            assert status == 400, raw[:400]

            status, sample, raw = _post("/api/essais/echantillons", headers, {
                "demande_id": demande_id,
                "prelevement_id": prelevement_id,
                "designation": "ZZ-BETA",
                "localisation": "Zone beta",
                "date_prelevement": "2099-01-04",
                "statut": "Reçu",
            })
            assert status == 201, raw[:500]
            sample_id = sample["uid"]
            assert sample["demande_id"] == demande_id
            assert sample["prelevement_id"] == prelevement_id
            assert sample["intervention_id"] == intervention["uid"]
            assert str(sample["reference"]).startswith(f"2099-{intervention['labo_code']}-E")
            status, updated, raw = _http(
                "PUT", f"/api/essais/echantillons/{sample_id}", headers=headers,
                body=json.dumps({"designation": "ZZ-BETA", "localisation": "Zone beta 2"}).encode(),
                content_type="application/json",
            )
            assert status == 200 and updated["localisation"] == "Zone beta 2", raw[:400]

            status, found_samples, raw = _http(
                "GET", "/api/essais/echantillons", headers=headers,
                query={"demande_id": demande_id, "intervention_id": intervention["uid"]},
            )
            assert status == 200 and any(item["uid"] == sample_id for item in found_samples), raw[:400]
            status, found_prelevements, raw = _http(
                "GET", "/api/intervention-requalification/prelevements", headers=headers,
                query={"demande_id": demande_id, "intervention_id": intervention["uid"]},
            )
            assert status == 200 and any(item["uid"] == prelevement_id for item in found_prelevements), raw[:400]
            status, detail, raw = _http(
                "GET", f"/api/intervention-requalification/prelevements/{prelevement_id}", headers=headers,
            )
            assert status == 200, raw[:400]
            assert any(item["uid"] == sample_id for item in detail["echantillons"])

            status, planning, raw = _http("GET", "/api/planning/items", headers=headers)
            assert status == 200, raw[:300]
            assert any(item["kind"] == "prelevement" and item["uid"] == prelevement_id for item in planning)
            assert any(item["kind"] == "echantillon" and item["uid"] == sample_id for item in planning)
            status, planned_sample, raw = _http(
                "PATCH", f"/api/planning/items/echantillon/{sample_id}", headers=headers,
                body=json.dumps({"start": "2099-01-06"}).encode(),
                content_type="application/json",
            )
            assert status == 200 and str(planned_sample.get("start") or "").startswith("2099-01-06"), raw[:300]
            status, planned_prelevement, raw = _http(
                "PATCH", f"/api/planning/items/prelevement/{prelevement_id}", headers=headers,
                body=json.dumps({"start": "2099-01-07"}).encode(),
                content_type="application/json",
            )
            assert status == 200 and str(planned_prelevement.get("start") or "").startswith("2099-01-07"), raw[:300]

            core.execute(
                "INSERT INTO essais (echantillon_id, essai_code, type_essai) VALUES (?, 'ZZ-BETA', 'ZZ-BETA')",
                (sample_id,),
            )
            core._raw.execute("SAVEPOINT phase7_dep")
            try:
                status, _body, raw = _http("DELETE", f"/api/essais/echantillons/{sample_id}", headers=headers)
            except DatabaseIntegrityError as exc:
                assert "fk_essais_1" in str(exc)
            else:
                raise AssertionError(
                    "DELETE de amostra com ensaios associados devolveu HTTP "
                    f"{status} em vez de recusar a FK: {raw[:300]}"
                )
            core._raw.execute("ROLLBACK TO SAVEPOINT phase7_dep")
            core._raw.execute("RELEASE SAVEPOINT phase7_dep")
            status, still_there, raw = _http(
                "GET", f"/api/essais/echantillons/{sample_id}", headers=headers,
            )
            assert status == 200 and still_there["uid"] == sample_id, raw[:300]
            core.execute("DELETE FROM essais WHERE echantillon_id = ?", (sample_id,))
            status, _deleted, raw = _http(
                "DELETE", f"/api/essais/echantillons/{sample_id}", headers=headers,
            )
            assert status == 204, raw[:300]

            core._raw.execute("SAVEPOINT phase7_dep")
            try:
                status, _body, raw = _http("DELETE", f"/api/demandes_rst/{demande_id}", headers=headers)
            except DatabaseIntegrityError as exc:
                assert "fk_interventions_0" in str(exc)
            else:
                raise AssertionError(
                    "DELETE de demanda com intervenções associadas devolveu HTTP "
                    f"{status} em vez de recusar a FK: {raw[:300]}"
                )
            core._raw.execute("ROLLBACK TO SAVEPOINT phase7_dep")
            core._raw.execute("RELEASE SAVEPOINT phase7_dep")

            status, _deleted, raw = _http("DELETE", f"/api/interventions/{intervention['uid']}", headers=headers)
            assert status == 204, raw[:300]
            status, _deleted, raw = _http("DELETE", f"/api/interventions/{second['uid']}", headers=headers)
            assert status == 204, raw[:300]
            status, _removed, raw = _http(
                "DELETE", f"/api/intervention-requalification/prelevements/{prelevement_id}", headers=headers,
            )
            assert status == 405, raw[:200]
            core.execute("DELETE FROM prelevements WHERE id = ?", (prelevement_id,))
            status, _deleted, raw = _http("DELETE", f"/api/intervention-campaigns/{campaign['uid']}", headers=headers)
            assert status == 200, raw[:300]
            status, _deleted, raw = _http("DELETE", f"/api/demandes_rst/{other['uid']}", headers=headers)
            assert status == 204, raw[:300]
            status, _deleted, raw = _http("DELETE", f"/api/demandes_rst/{demande_id}", headers=headers)
            assert status == 204, raw[:300]
            status, _deleted, raw = _http("DELETE", f"/api/affaires/{affaire_id}", headers=headers)
            assert status == 204, raw[:300]
    finally:
        core.close()
        _cleanup_phase7()
        _restore_sequences(before)
    for table, signature in signatures.items():
        assert _signature(table) == signature, table
