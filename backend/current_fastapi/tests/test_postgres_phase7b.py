"""Ensaios de laboratório, folhas de terreno e fotografias em PostgreSQL."""
from __future__ import annotations

import base64
import json
import sqlite3

import psycopg

import pytest

from app.core.database import connect_db
from app.core.db_engine import PostgresAccessError
from app.core.domain_connection import open_domain, use_bound_connection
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

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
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


def _sqlite_ids(sql: str) -> list[int]:
    connection = sqlite3.connect(f"file:{SQLITE.as_posix()}?mode=ro", uri=True)
    try:
        return [int(row[0]) for row in connection.execute(sql)]
    finally:
        connection.close()


def _post(path: str, headers: dict, payload: dict):
    return _http(
        "POST",
        path,
        headers=headers,
        body=json.dumps(payload).encode(),
        content_type="application/json",
    )


def _png_form(filename: str, affaire: str) -> tuple[bytes, str]:
    boundary = "----ralabphase7b"
    body = b"".join([
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="affaire"\r\n\r\n',
        affaire.encode(),
        b"\r\n",
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode(),
        b"Content-Type: image/png\r\n\r\n",
        PNG,
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ])
    return body, f"multipart/form-data; boundary={boundary}"


def _cleanup_phase7b() -> None:
    with psycopg.connect(_url()) as connection:
        demande_ids = [
            row[0]
            for row in connection.execute("SELECT id FROM core.demandes WHERE demandeur = 'ZZ-BETA'")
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
            connection.execute("DELETE FROM core.task_assignments WHERE demande_id = ANY(%s)", (demande_ids,))
            connection.execute(
                """
                DELETE FROM core.sondage_couches
                WHERE point_terrain_id IN (
                    SELECT id FROM core.points_terrain WHERE demande_id = ANY(%s)
                )
                """,
                (demande_ids,),
            )
            connection.execute("DELETE FROM core.points_terrain WHERE demande_id = ANY(%s)", (demande_ids,))
            connection.execute("DELETE FROM core.essais WHERE echantillon_id IN (SELECT id FROM core.echantillons WHERE demande_id = ANY(%s))", (demande_ids,))
            connection.execute("DELETE FROM core.echantillons WHERE demande_id = ANY(%s)", (demande_ids,))
            connection.execute("DELETE FROM core.prelevements WHERE demande_id = ANY(%s)", (demande_ids,))
            connection.execute("DELETE FROM core.feuilles_terrain WHERE demande_id = ANY(%s)", (demande_ids,))
            connection.execute("DELETE FROM core.series_essais_terrain WHERE demande_id = ANY(%s)", (demande_ids,))
        connection.execute("DELETE FROM core.essais WHERE essai_code = 'WE' AND operateur = 'ZZ-BETA'")
        connection.execute("DELETE FROM core.interventions WHERE sujet = 'ZZ-BETA'")
        connection.commit()
    _cleanup_markers()


def _refuse_sqlite(monkeypatch) -> None:
    def refuse(*args, **kwargs):
        raise AssertionError("PostgreSQL abriu SQLite")

    monkeypatch.setattr(sqlite3, "connect", refuse)


def test_essai_and_feuille_reads_match_sqlite(monkeypatch):
    _postgres(monkeypatch)
    tables = (
        "essais",
        "feuilles_terrain",
        "points_terrain",
        "sondage_couches",
        "series_essais_terrain",
        "echantillons",
        "prelevements",
    )
    expected = {table: _sqlite_signature(table) for table in tables}
    essai_ids = _sqlite_ids(
        """
        SELECT e.id
        FROM essais e
        LEFT JOIN echantillons ech ON ech.id = e.echantillon_id
        LEFT JOIN interventions i ON i.id = e.intervention_id
        JOIN demandes d ON d.id = COALESCE(ech.demande_id, i.demande_id)
        ORDER BY e.id DESC
        LIMIT 20
        """
    )
    feuille_ids = _sqlite_ids(
        """
        SELECT f.id
        FROM feuilles_terrain f
        ORDER BY
            CASE WHEN f.date_feuille IS NULL OR f.date_feuille = '' THEN 1 ELSE 0 END,
            f.date_feuille DESC,
            f.id DESC
        LIMIT 20
        """
    )
    for table, signature in expected.items():
        assert _signature(table) == signature, table
    headers = _login_headers()
    _refuse_sqlite(monkeypatch)
    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            status, essais, raw = _http("GET", "/api/essais", headers=headers, query={"limit": 20})
            assert status == 200, raw[:400]
            assert [item["uid"] for item in essais] == essai_ids
            status, feuilles, raw = _http(
                "GET", "/api/feuilles-terrain", headers=headers, query={"limit": 20},
            )
            assert status == 200, raw[:400]
            assert [item["uid"] for item in feuilles] == feuille_ids
            status, custom, raw = _http("GET", "/api/feuilles-terrain/custom-values", headers=headers)
            assert status == 200 and isinstance(custom, dict), raw[:300]
    finally:
        core.close()
    for table, signature in expected.items():
        assert _signature(table) == signature, table
    assert expected["echantillons"][0] == 23
    assert expected["prelevements"][0] == 9
    before_sqlite = SQLITE.read_bytes()
    with pytest.raises(PostgresAccessError, match="SQLite"):
        connect_db(SQLITE)
    assert SQLITE.read_bytes() == before_sqlite


def test_essai_feuille_and_photo_flow(monkeypatch, tmp_path):
    _postgres(monkeypatch)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    import api.photos as photos

    monkeypatch.setattr(photos, "STORAGE_ROOT", tmp_path)
    before = _sequences()
    tables = (
        "affaires_rst", "demandes", "campagnes", "interventions",
        "prelevements", "echantillons", "essais", "feuilles_terrain",
        "points_terrain", "sondage_couches", "series_essais_terrain", "task_assignments",
    )
    signatures = {table: _signature(table) for table in tables}
    headers = _login_headers()
    _refuse_sqlite(monkeypatch)
    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            status, affaire, raw = _post("/api/affaires", headers, {
                "reference": MARKER, "client": "ZZ-BETA", "chantier": "ZZ-BETA", "responsable": "ZZ-BETA",
            })
            assert status == 201, raw[:400]
            status, demande, raw = _post("/api/demandes_rst", headers, {
                "affaire_rst_id": affaire["uid"],
                "demandeur": "ZZ-BETA",
                "date_reception": "2099-01-03",
                "labo_code": "ZZ",
            })
            assert status == 201, raw[:400]
            demande_id = demande["uid"]
            status, _modules, raw = _http(
                "PUT", f"/api/demandes_rst/{demande_id}/enabled-modules", headers=headers,
                body=json.dumps({"modules": [
                    {"module_code": "interventions", "is_enabled": True},
                    {"module_code": "echantillons", "is_enabled": True},
                    {"module_code": "essais_laboratoire", "is_enabled": True},
                ]}).encode(),
                content_type="application/json",
            )
            assert status == 200, raw[:300]
            status, campaign, raw = _post("/api/intervention-campaigns", headers, {
                "demande_id": demande_id, "label": "ZZ-BETA", "notes": "ZZ-BETA", "code": "ZZB", "labo_code": "SP",
            })
            assert status == 201, raw[:300]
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
            assert status == 201, raw[:400]
            status, prelevement, raw = _post(
                "/api/intervention-requalification/prelevements", headers,
                {"raw_ids": [intervention["uid"]], "notes": "ZZ-BETA"},
            )
            assert status == 201, raw[:400]
            status, sample, raw = _post("/api/essais/echantillons", headers, {
                "demande_id": demande_id,
                "prelevement_id": prelevement["uid"],
                "designation": "ZZ-BETA",
                "localisation": "Zone beta",
                "date_prelevement": "2099-01-04",
                "statut": "Reçu",
            })
            assert status == 201, raw[:400]

            status, blocked, raw = _post("/api/essais", headers, {
                "echantillon_id": sample["uid"],
                "essai_code": "WE",
                "type_essai": "Teneur en eau",
                "statut": "En cours",
                "resultats": json.dumps({"w_moyen": 12.5}),
            })
            assert status == 400, raw[:300]
            status, essai, raw = _post("/api/essais", headers, {
                "echantillon_id": sample["uid"],
                "essai_code": "WE",
                "type_essai": "Teneur en eau",
                "statut": "Programmé",
                "date_debut": "2099-01-08",
                "resultats": json.dumps({"w_moyen": 12.5}),
            })
            assert status == 201, raw[:500]
            assert essai["echantillon_id"] == sample["uid"]
            assert essai["resultat_principal"] == 12.5
            assert essai["resultat_unite"] == "%"
            assert essai["resultat_label"] == "w = 12.50 %"
            status, changed, raw = _http(
                "PATCH", f"/api/essais/{essai['uid']}", headers=headers,
                body=json.dumps({
                    "statut": "En cours",
                    "operateur": "ZZ-BETA",
                    "resultats": json.dumps({"w_moyen": 13.25}),
                }).encode(),
                content_type="application/json",
            )
            assert status == 200, raw[:400]
            assert changed["statut"] == "En cours"
            assert changed["resultat_principal"] == 13.25
            status, found, raw = _http(
                "GET", "/api/essais", headers=headers, query={"echantillon_id": sample["uid"]},
            )
            assert status == 200 and any(item["uid"] == essai["uid"] for item in found), raw[:300]
            status, planned, raw = _http(
                "PATCH", f"/api/planning/items/essai/{essai['uid']}", headers=headers,
                body=json.dumps({"start": "2099-01-09"}).encode(),
                content_type="application/json",
            )
            assert status == 200 and str(planned.get("start") or "").startswith("2099-01-09"), raw[:300]
            status, synced, raw = _http(
                "POST", f"/api/essais/interventions/{intervention['uid']}/sync", headers=headers,
            )
            assert status == 200 and synced == [], raw[:300]

            upload, upload_type = _png_form("zz-beta.png", MARKER)
            status, uploaded, raw = _http(
                "POST", f"/api/photos/essai/{essai['uid']}", headers=headers,
                body=upload, content_type=upload_type,
            )
            assert status == 200 and uploaded["affaire"] == MARKER, raw[:400]
            photo_name = uploaded["filename"]
            status, gallery, raw = _http(
                "GET", f"/api/photos/essai/{essai['uid']}/gallery", headers=headers,
            )
            assert status == 200 and any(item["stored_name"] == photo_name for item in gallery["photos"]), raw[:300]
            status, _body, raw = _http(
                "GET", f"/api/photos/essai/{essai['uid']}/files/{photo_name}", headers=headers,
            )
            assert status == 200 and raw == PNG, raw[:80]

            status, feuille, raw = _post("/api/feuilles-terrain", headers, {
                "intervention_id": intervention["uid"],
                "code_feuille": "SO",
                "label": "ZZ-BETA",
                "date_feuille": "2099-01-04",
                "operateur": "ZZ-BETA",
                "observations": "ZZ-BETA",
            })
            assert status == 201, raw[:500]
            assert feuille["demande_id"] == demande_id
            assert feuille["intervention_id"] == intervention["uid"]
            status, renamed, raw = _http(
                "PUT", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers,
                body=json.dumps({
                    "label": "ZZ-BETA-2",
                    "date_feuille": "2099-01-04",
                    "operateur": "ZZ-BETA",
                    "observations": "ZZ-BETA",
                }).encode(),
                content_type="application/json",
            )
            assert status == 200 and renamed["label"] == "ZZ-BETA-2", raw[:400]
            status, with_point, raw = _post(
                f"/api/feuilles-terrain/{feuille['uid']}/points", headers,
                {"point_code": "ZZ-P1", "localisation": "Zone beta", "notes": "ZZ-BETA"},
            )
            assert status == 200, raw[:500]
            point = next(item for item in with_point["points"] if item.get("point_code") == "ZZ-P1")
            status, with_couche, raw = _post(
                f"/api/feuilles-terrain/{feuille['uid']}/points/{point['uid']}/couches", headers,
                {"z_haut": 0, "z_bas": 0.4, "description_libre": "ZZ-BETA"},
            )
            assert status == 200, raw[:500]
            couche = with_couche["points"][0]["couches"][0]
            status, with_sample, raw = _post(
                f"/api/feuilles-terrain/{feuille['uid']}/points/{point['uid']}/couches/{couche['uid']}/prelevements",
                headers,
                {"profondeur": "0.40", "quantite": "1"},
            )
            assert status == 201, raw[:500]
            terrain_prelevement = next(
                item for item in with_sample["prelevements"] if item.get("point_terrain_id") == point["uid"]
            )
            upload, upload_type = _png_form("feuille-zz.png", MARKER)
            status, feuille_photo, raw = _http(
                "POST", f"/api/photos/feuille/{feuille['uid']}", headers=headers,
                body=upload, content_type=upload_type,
            )
            assert status == 200 and feuille_photo["affaire"] == MARKER, raw[:400]
            status, _body, raw = _http(
                "GET",
                f"/api/photos/feuille/{feuille['uid']}/files/{feuille_photo['filename']}",
                headers=headers,
            )
            assert status == 200 and raw == PNG, raw[:80]

            status, _deleted, raw = _http(
                "DELETE",
                f"/api/feuilles-terrain/{feuille['uid']}/prelevements/{terrain_prelevement['uid']}",
                headers=headers,
            )
            assert status == 200, raw[:300]
            status, _deleted, raw = _http(
                "DELETE",
                f"/api/feuilles-terrain/{feuille['uid']}/points/{point['uid']}/couches/{couche['uid']}",
                headers=headers,
            )
            assert status == 200, raw[:300]
            status, _deleted, raw = _http(
                "DELETE", f"/api/feuilles-terrain/{feuille['uid']}/points/{point['uid']}", headers=headers,
            )
            assert status == 200, raw[:300]
            status, _deleted, raw = _http(
                "DELETE", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers,
            )
            assert status == 200, raw[:300]
            status, _deleted, raw = _http("DELETE", f"/api/essais/{essai['uid']}", headers=headers)
            assert status == 204, raw[:300]
            status, _deleted, raw = _http(
                "DELETE", f"/api/essais/echantillons/{sample['uid']}", headers=headers,
            )
            assert status == 204, raw[:300]
            core.execute("DELETE FROM prelevements WHERE id = ?", (prelevement["uid"],))
            status, _deleted, raw = _http(
                "DELETE", f"/api/interventions/{intervention['uid']}", headers=headers,
            )
            assert status == 204, raw[:300]
            status, _deleted, raw = _http(
                "DELETE", f"/api/intervention-campaigns/{campaign['uid']}", headers=headers,
            )
            assert status == 200, raw[:300]
            status, _deleted, raw = _http("DELETE", f"/api/demandes_rst/{demande_id}", headers=headers)
            assert status == 204, raw[:300]
            status, _deleted, raw = _http("DELETE", f"/api/affaires/{affaire['uid']}", headers=headers)
            assert status == 204, raw[:300]
    finally:
        core.close()
        _cleanup_phase7b()
        _restore_sequences(before)
    for table, signature in signatures.items():
        assert _signature(table) == signature, table
