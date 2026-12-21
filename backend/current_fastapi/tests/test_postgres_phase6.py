"""Contactos, passations, documentos, preparação, prestações e intervenções."""
from __future__ import annotations

import json
import sqlite3

import psycopg
import pytest

from app.core.database import connect_db
from app.core.db_engine import PostgresAccessError
from app.core.domain_connection import open_domain, use_bound_connection
from tests.test_postgres_operational import (
    BACKEND,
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


def _point_storage(tmp_path):
    from api_main import app

    mounts = []
    for route in app.routes:
        if getattr(route, "name", "") in {"storage", "api-storage"}:
            mounts.append((route, route.app.directory, list(route.app.all_directories)))
            route.app.directory = str(tmp_path)
            route.app.all_directories = [str(tmp_path)]
    return mounts


def _restore_storage(mounts):
    for route, directory, directories in mounts:
        route.app.directory = directory
        route.app.all_directories = directories


def _multipart(filename: str, content: bytes, document_type: str) -> tuple[bytes, str]:
    boundary = "----ralabphase6"
    body = b"".join([
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="document_type"\r\n\r\n',
        document_type.encode(),
        b"\r\n",
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode(),
        b"Content-Type: text/plain\r\n\r\n",
        content,
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ])
    return body, f"multipart/form-data; boundary={boundary}"


def _cleanup_phase6() -> None:
    with psycopg.connect(_url()) as connection:
        connection.execute(
            """
            DELETE FROM core.task_notifications
            WHERE assignment_uid IN (
                SELECT id FROM core.task_assignments WHERE object_reference LIKE '2099-%-INT%'
            )
            """
        )
        connection.execute("DELETE FROM core.task_assignments WHERE object_reference LIKE '2099-%-INT%'")
        connection.execute("DELETE FROM core.interventions WHERE sujet = 'ZZ-BETA'")
        connection.execute(
            """
            DELETE FROM core.demande_prestations
            WHERE demande_id IN (SELECT id FROM core.demandes WHERE demandeur = 'ZZ-BETA')
            """
        )
        connection.execute(
            """
            DELETE FROM core.demande_enabled_modules
            WHERE demande_id IN (SELECT id FROM core.demandes WHERE demandeur = 'ZZ-BETA')
            """
        )
        connection.execute(
            """
            DELETE FROM core.demande_preparations
            WHERE demande_id IN (SELECT id FROM core.demandes WHERE demandeur = 'ZZ-BETA')
            """
        )
        connection.commit()
    _cleanup_markers()


def test_intervention_reads_from_postgres_and_refuse_sqlite(monkeypatch):
    _postgres(monkeypatch)
    expected = _signature("interventions")

    def refuse_sqlite(*args, **kwargs):
        raise AssertionError("PostgreSQL abriu SQLite")

    monkeypatch.setattr(sqlite3, "connect", refuse_sqlite)
    headers = _login_headers()
    status, listed, raw = _http("GET", "/api/interventions", headers=headers)
    assert status == 200, raw[:400]
    assert len(listed) == expected[0]
    with pytest.raises(PostgresAccessError, match="SQLite"):
        connect_db(SQLITE)


def test_remaining_operational_and_intervention_flow(monkeypatch, tmp_path):
    _postgres(monkeypatch)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    import app.services.demande_document_storage_service as storage

    monkeypatch.setattr(storage, "STORAGE_ROOT", tmp_path)
    mounts = _point_storage(tmp_path)
    before = _sequences()
    tables = (
        "affaires_rst", "demandes", "passations", "campagnes", "affaire_contacts",
        "demande_documents", "demande_preparations", "demande_prestations", "interventions",
    )
    signatures = {table: _signature(table) for table in tables}
    headers = _login_headers()
    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            status, affaire, raw = _http(
                "POST", "/api/affaires", headers=headers,
                body=json.dumps({
                    "reference": MARKER,
                    "client": "ZZ-BETA",
                    "chantier": "ZZ-BETA",
                    "responsable": "ZZ-BETA",
                    "adresse_ouvrage": "1 rue ZZ-BETA, 00000 Test",
                }).encode(),
                content_type="application/json",
            )
            assert status == 201, raw[:500]
            affaire_id = affaire["uid"]
            status, contact, raw = _http(
                "POST", f"/api/affaires/{affaire_id}/contacts", headers=headers,
                body=json.dumps({"full_name": "ZZ-BETA", "organisation": "ZZ-BETA"}).encode(),
                content_type="application/json",
            )
            assert status == 201, raw[:400]
            status, changed_contact, raw = _http(
                "PUT", f"/api/affaires/{affaire_id}/contacts/{contact['id']}", headers=headers,
                body=json.dumps({
                    "full_name": "ZZ-BETA",
                    "organisation": "ZZ-BETA-2",
                    "role_label": "Suivi",
                }).encode(),
                content_type="application/json",
            )
            assert status == 200 and changed_contact["organisation"] == "ZZ-BETA-2", raw[:400]
            status, touched, raw = _http(
                "POST", f"/api/affaires/{affaire_id}/contacts/{contact['id']}/touch", headers=headers,
            )
            assert status == 200 and touched["id"] == contact["id"], raw[:300]

            status, demande, raw = _http(
                "POST", "/api/demandes_rst", headers=headers,
                body=json.dumps({
                    "affaire_rst_id": affaire_id,
                    "demandeur": "ZZ-BETA",
                    "date_reception": "2099-01-03",
                    "labo_code": "ZZ",
                }).encode(),
                content_type="application/json",
            )
            assert status == 201, raw[:500]
            demande_id = demande["uid"]

            status, preparation, raw = _http(
                "PUT", f"/api/demandes_rst/{demande_id}/preparation", headers=headers,
                body=json.dumps({"objectifs": "ZZ-BETA", "zone_localisation": "Zone beta"}).encode(),
                content_type="application/json",
            )
            assert status == 200 and preparation["objectifs"] == "ZZ-BETA", raw[:400]
            status, modules, raw = _http(
                "PUT", f"/api/demandes_rst/{demande_id}/enabled-modules", headers=headers,
                body=json.dumps({"modules": [{"module_code": "interventions", "is_enabled": True}]}).encode(),
                content_type="application/json",
            )
            assert status == 200 and any(item["module_code"] == "interventions" and item["is_enabled"] for item in modules), raw[:400]
            status, prestations, raw = _http(
                "PUT", f"/api/demandes_rst/{demande_id}/prestations", headers=headers,
                body=json.dumps({"prestations": [{
                    "need_code": "ZZ-BETA",
                    "need_label": "Prestation beta",
                    "description": "Controle beta",
                    "quantity": "1",
                }]}).encode(),
                content_type="application/json",
            )
            assert status == 200 and prestations["prestations"][0]["need_code"] == "ZZ-BETA", raw[:400]

            upload_body, upload_type = _multipart("zz-beta.txt", b"plan beta", "documents")
            status, uploaded, raw = _http(
                "POST", f"/api/affaires/{affaire_id}/documents/upload", headers=headers,
                body=upload_body, content_type=upload_type,
            )
            assert status == 200 and uploaded["stored_path"], raw[:400]
            stored_path = uploaded["stored_path"]
            status, documents, raw = _http(
                "PUT", f"/api/demandes_rst/{demande_id}/documents", headers=headers,
                body=json.dumps({"documents": [{
                    "document_type": "Plan de situation",
                    "stored_path": stored_path,
                    "comment": "ZZ-BETA",
                    "is_received": True,
                }]}).encode(),
                content_type="application/json",
            )
            assert status == 200, raw[:500]
            assert documents["documents"][0]["stored_path"] == stored_path
            status, navigation, raw = _http("GET", f"/api/demandes_rst/{demande_id}/navigation", headers=headers)
            assert status == 200, raw[:400]
            assert any(item["stored_path"] == stored_path for item in navigation["documents"])
            assert navigation["preparation"]["objectifs"] == "ZZ-BETA"
            assert any(item["need_code"] == "ZZ-BETA" for item in navigation["demande_prestations"])
            status, _body, raw = _http("GET", "/api/storage/" + stored_path, headers=headers)
            assert status == 200 and raw == b"plan beta", raw[:200]

            status, passation, raw = _http(
                "POST", "/api/passations", headers=headers,
                body=json.dumps({
                    "affaire_rst_id": affaire_id,
                    "client": "ZZ-BETA",
                    "chantier": "ZZ-BETA",
                    "documents": [{
                        "document_type": "Plan de situation",
                        "stored_path": stored_path,
                    }],
                }).encode(),
                content_type="application/json",
            )
            assert status == 201, raw[:500]
            status, changed_passation, raw = _http(
                "PATCH", f"/api/passations/{passation['uid']}", headers=headers,
                body=json.dumps({
                    "notes": "ZZ-BETA",
                    "documents": [{
                        "document_type": "Plan de situation",
                        "stored_path": stored_path,
                        "comment": "plan conserve",
                    }],
                }).encode(),
                content_type="application/json",
            )
            assert status == 200 and changed_passation["notes"] == "ZZ-BETA", raw[:500]

            status, campaign, raw = _http(
                "POST", "/api/intervention-campaigns", headers=headers,
                body=json.dumps({
                    "demande_id": demande_id, "label": "ZZ-BETA", "notes": "ZZ-BETA", "code": "ZZB", "labo_code": "SP",
                }).encode(),
                content_type="application/json",
            )
            assert status == 201, raw[:400]
            status, intervention, raw = _http(
                "POST", "/api/interventions", headers=headers,
                body=json.dumps({
                    "demande_id": demande_id,
                    "campagne_id": campaign["uid"],
                    "sujet": "ZZ-BETA",
                    "date_intervention": "2099-01-04",
                    "statut": "Planifiée",
                    "type_intervention": "Visite de contrôle",
                    "labo_code": "SP",
                }).encode(),
                content_type="application/json",
            )
            assert status == 201, raw[:500]
            assert intervention["demande_id"] == demande_id
            assert intervention["campagne_id"] == campaign["uid"]
            status, changed_intervention, raw = _http(
                "PUT", f"/api/interventions/{intervention['uid']}", headers=headers,
                body=json.dumps({"sujet": "ZZ-BETA", "zone": "Zone beta"}).encode(),
                content_type="application/json",
            )
            assert status == 200 and changed_intervention["zone"] == "Zone beta", raw[:400]
            status, started, raw = _http(
                "PUT", f"/api/interventions/{intervention['uid']}", headers=headers,
                body=json.dumps({"statut": "En cours", "technicien": "ZZ-BETA"}).encode(),
                content_type="application/json",
            )
            assert status == 200 and started["statut"] == "En cours", raw[:400]
            status, found, raw = _http(
                "GET", "/api/interventions", headers=headers,
                query={"demande_id": demande_id, "campagne_id": campaign["uid"]},
            )
            assert status == 200 and any(item["uid"] == intervention["uid"] for item in found), raw[:400]
            status, planning, raw = _http("GET", "/api/planning/items", headers=headers)
            assert status == 200, raw[:400]
            assert any(item["kind"] == "intervention" and item["uid"] == intervention["uid"] for item in planning)
            status, _denied, raw = _http(
                "PATCH", f"/api/planning/items/intervention/{intervention['uid']}", headers=headers,
                body=json.dumps({"start": "2099-01-05"}).encode(),
                content_type="application/json",
            )
            assert status == 409, raw[:400]
            status, patched, raw = _http(
                "PATCH", f"/api/planning/items/intervention/{intervention['uid']}", headers=headers,
                body=json.dumps({"ech": "2099-01-06"}).encode(),
                content_type="application/json",
            )
            assert status == 200, raw[:400]
            assert str(patched.get("ech") or patched.get("start") or "").startswith("2099-01-0")

            status, _deleted, raw = _http("DELETE", f"/api/interventions/{intervention['uid']}", headers=headers)
            assert status == 204, raw[:300]
            status, _deleted, raw = _http("DELETE", f"/api/intervention-campaigns/{campaign['uid']}", headers=headers)
            assert status == 200, raw[:300]
            status, _deleted, raw = _http("DELETE", f"/api/passations/{passation['uid']}", headers=headers)
            assert status == 204, raw[:300]
            status, _deleted, raw = _http("DELETE", f"/api/demandes_rst/{demande_id}", headers=headers)
            assert status == 204, raw[:300]
            status, _deleted, raw = _http("DELETE", f"/api/affaires/{affaire_id}/contacts/{contact['id']}", headers=headers)
            assert status == 204, raw[:300]
            status, _deleted, raw = _http("DELETE", f"/api/affaires/{affaire_id}", headers=headers)
            assert status == 204, raw[:300]
    finally:
        core.close()
        _restore_storage(mounts)
        _cleanup_phase6()
        _restore_sequences(before)
    for table, signature in signatures.items():
        assert _signature(table) == signature, table
