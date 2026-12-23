"""Validação, bloqueio e versões imutáveis dos ensaios em PostgreSQL isolado."""
from __future__ import annotations

import json
import time

import psycopg
import pytest

from tests.postgres_isolation import activate_disposable_postgres
from tests.test_postgres_operational import _http, _pg, _url
from tests.test_postgres_phase7c import _login_headers, _post

LIFECYCLE_DB = "ralab5_beta_tmp_lifecycle"


def test_mc01_pmt_report_id_targets_the_terrain_sheet():
    from app.services.essai_lifecycle import KIND_ESSAI, KIND_FEUILLE, parse_subject_ref

    assert parse_subject_ref("PMT:42") == (KIND_FEUILLE, 42)
    assert parse_subject_ref("DE:42") == (KIND_FEUILLE, 42)
    assert parse_subject_ref("ESSAI:42") == (KIND_ESSAI, 42)
    assert parse_subject_ref("PMT:42") != parse_subject_ref("ESSAI:42")


def test_pmt01_blank_save_uses_the_feuille_reference(monkeypatch):
    _postgres(monkeypatch)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    assert _pg("SELECT to_regclass('core.pmt_essais')")[0] is None
    created = []
    for label in ("PMT A", "PMT B"):
        status, feuille, raw = _post("/api/feuilles-terrain", headers, {
            "intervention_id": intervention["uid"],
            "code_feuille": "PMT",
            "label": label,
            "date_feuille": "2099-01-04",
            "operateur": "ZZ-BETA",
        })
        assert status == 201, raw[:400]
        created.append(feuille)
    assert created[0]["uid"] != created[1]["uid"]
    assert created[0]["reference"]
    assert created[0]["reference"] != created[1]["reference"]
    assert "chrono" not in (created[0].get("payload") or {})
    status, saved, raw = _http(
        "PUT", f"/api/feuilles-terrain/{created[0]['uid']}", headers=headers,
        body=json.dumps({
            "payload": {"meta": {"date_essai": "2099-01-04"}, "points_rows": [{"point": "P1"}]},
            "operateur": "ZZ-BETA",
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    status, again, raw = _http("GET", f"/api/feuilles-terrain/{created[0]['uid']}", headers=headers)
    assert status == 200, raw[:300]
    assert again["reference"] == created[0]["reference"]
    assert again["reference"] == saved.get("reference", again["reference"])
    assert again["intervention_id"] == intervention["uid"]
    assert _pg("SELECT to_regclass('core.pmt_essais')")[0] is None
    status, _other, raw = _http("GET", f"/api/feuilles-terrain/{created[1]['uid']}", headers=headers)
    assert status == 200 and _other["uid"] == created[1]["uid"]


def _postgres(monkeypatch):
    activate_disposable_postgres(monkeypatch, auth=True, database=LIFECYCLE_DB)


def _marker():
    return f"2099-ZZ-{8000000 + (int(time.time() * 1000) % 999999)}"


def _context(headers, marker=None):
    reference = marker or _marker()
    status, affaire, raw = _post("/api/affaires", headers, {
        "reference": reference, "client": "ZZ-BETA", "chantier": "ZZ-BETA", "responsable": "ZZ-BETA",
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
            {"module_code": "echantillons", "is_enabled": True},
        ]}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, campaign, raw = _post("/api/intervention-campaigns", headers, {
        "demande_id": demande_id, "label": "ZZ-BETA", "code": "ZZL", "labo_code": "SP",
    })
    assert status == 201, raw[:300]
    status, intervention, raw = _post("/api/interventions", headers, {
        "demande_id": demande_id, "campagne_id": campaign["uid"], "sujet": "ZZ-BETA",
        "date_intervention": "2099-01-04", "statut": "Planifiée", "type_intervention": "Visite de contrôle",
        "labo_code": "SP",
    })
    assert status == 201, raw[:400]
    return affaire, demande, campaign, intervention


def _create_essai(headers, intervention_id, code="GR", payload=None):
    from tests.norme_association_fixture import ensure_principal_association

    ensure_principal_association(code)
    body = {
        "intervention_id": intervention_id,
        "essai_code": code,
        "type_essai": "Granulométrie" if code == "GR" else code,
        "statut": "En cours",
        "operateur": "ZZ-BETA",
        "date_debut": "2099-01-04",
        "resultats": json.dumps(payload or {"passant_80": 33.3}),
    }
    status, essai, raw = _post("/api/essais", headers, body)
    assert status == 201, raw[:400]
    return essai


def test_schema_and_lab_lock_unlock_versions(monkeypatch):
    _postgres(monkeypatch)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    essai = _create_essai(headers, intervention["uid"], "WE", {"w_moyen": 12.5})
    essai_id = essai["uid"]
    report_id = f"ESSAI:{essai_id}"

    status, _saved, raw = _http(
        "PUT", f"/api/essais/{essai_id}", headers=headers,
        body=json.dumps({"resultats": json.dumps({"w_moyen": 12.5})}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]

    status, validated, raw = _post(f"/api/rapports/validation/{report_id}/validate", headers, {
        "comment": "Validation WE isolée",
    })
    assert status == 200 and validated.get("persisted") is True, raw[:400]
    assert validated.get("revision_no") == 1

    status, _locked, raw = _http(
        "PUT", f"/api/essais/{essai_id}", headers=headers,
        body=json.dumps({"resultats": json.dumps({"w_moyen": 99})}).encode(),
        content_type="application/json",
    )
    assert status == 409, raw[:300]

    status, _deleted, raw = _http("DELETE", f"/api/essais/{essai_id}", headers=headers)
    assert status == 409, raw[:300]

    status, _no_reason, raw = _post(f"/api/rapports/validation/{report_id}/unlock", headers, {})
    assert status == 400, raw[:300]

    status, unlocked, raw = _post(f"/api/rapports/validation/{report_id}/unlock", headers, {
        "reason": "Correction de la teneur en eau",
        "correction_reasons": ["data_entry_error"],
    })
    assert status == 200, raw[:400]
    assert unlocked.get("working_revision") == 2

    status, _corrected, raw = _http(
        "PUT", f"/api/essais/{essai_id}", headers=headers,
        body=json.dumps({"resultats": json.dumps({"w_moyen": 13.1})}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]

    status, revalidated, raw = _post(f"/api/rapports/validation/{report_id}/validate", headers, {
        "comment": "Revalidation",
    })
    assert status == 200, raw[:400]
    assert revalidated.get("revision_no") == 2

    status, pack, raw = _http("GET", f"/api/rapports/validation/{report_id}/revisions", headers=headers)
    assert status == 200, raw[:300]
    assert len(pack["revisions"]) == 2
    status, v1, raw = _http("GET", f"/api/rapports/validation/{report_id}/revisions/1", headers=headers)
    assert status == 200, raw[:300]
    payload_v1 = v1["payload"]["payload"] if isinstance(v1["payload"].get("payload"), dict) else v1["payload"]
    assert payload_v1.get("w_moyen") == 12.5

    with psycopg.connect(_url()) as connection:
        name = connection.execute("SELECT current_database()").fetchone()[0]
        assert str(name).startswith("ralab5_beta_tmp_")
        rows = connection.execute(
            "SELECT revision_no, payload FROM core.essai_revisions WHERE subject_kind = 'essai' AND subject_id = %s ORDER BY revision_no",
            (essai_id,),
        ).fetchall()
        assert len(rows) == 2
        first = rows[0][1]
        if isinstance(first, str):
            first = json.loads(first)
        inner = first.get("payload") if isinstance(first, dict) else {}
        assert inner.get("w_moyen") == 12.5
        try:
            connection.execute(
                "UPDATE core.essai_revisions SET norme_code = 'X' WHERE subject_kind = 'essai' AND subject_id = %s AND revision_no = 1",
                (essai_id,),
            )
            connection.commit()
            immutable = False
        except Exception:
            connection.rollback()
            immutable = True
        still = connection.execute(
            "SELECT norme_code FROM core.essai_revisions WHERE subject_kind = 'essai' AND subject_id = %s AND revision_no = 1",
            (essai_id,),
        ).fetchone()
        assert still is not None
        assert still[0] != "X"
        assert immutable is True


def test_feuille_points_locked_and_pmt_lock(monkeypatch):
    _postgres(monkeypatch)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    from tests.norme_association_fixture import ensure_principal_association

    ensure_principal_association("PL")
    ensure_principal_association("SC")
    status, feuille, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "PL",
        "label": "Plaque",
        "date_feuille": "2099-01-04",
        "operateur": "ZZ-BETA",
    })
    assert status == 201, raw[:400]
    feuille_id = feuille["uid"]
    status, _saved, raw = _http(
        "PUT", f"/api/feuilles-terrain/{feuille_id}", headers=headers,
        body=json.dumps({"payload": {"moyenne_ev2_mpa": 80, "date_essai": "2099-01-04"}, "operateur": "ZZ-BETA"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    report_id = f"PL:{feuille_id}"
    status, validated, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
        "action": "validate",
        "status": "Validé technique",
        "comment": "PL ok",
    })
    assert status == 200 and validated.get("persisted") is True, raw[:400]
    status, _point, raw = _post(f"/api/feuilles-terrain/{feuille_id}/points", headers, {
        "point_code": "P1",
        "operateur": "ZZ-BETA",
    })
    assert status == 409, raw[:300]
    status, _deleted, raw = _http("DELETE", f"/api/feuilles-terrain/{feuille_id}", headers=headers)
    assert status == 409, raw[:300]

    status, sc, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "SC",
        "label": "Sondage",
        "date_feuille": "2099-01-04",
        "operateur": "ZZ-BETA",
    })
    assert status == 201, raw[:400]
    sc_id = sc["uid"]
    status, _sc_val, raw = _post(f"/api/rapports/validation/SC:{sc_id}/validate", headers, {"comment": "SC"})
    assert status == 200, raw[:400]
    status, _couche, raw = _post(
        f"/api/feuilles-terrain/{sc_id}/points",
        headers,
        {"point_code": "C1", "operateur": "ZZ-BETA"},
    )
    assert status == 409, raw[:300]


def _lifecycle_tuple(table, subject_id):
    return _pg(
        f"""
        SELECT lifecycle_status, working_revision, write_generation,
               current_immutable_revision_id, updated_at
        FROM core.{table}
        WHERE id = %s
        """,
        (subject_id,),
    )


def test_validated_nested_writes_keep_metadata(monkeypatch):
    _postgres(monkeypatch)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)

    essai = _create_essai(headers, intervention["uid"], "WE", {"w_moyen": 10.1})
    essai_id = essai["uid"]
    status, _validated, raw = _post(f"/api/rapports/validation/ESSAI:{essai_id}/validate", headers, {
        "comment": "WE nested",
    })
    assert status == 200, raw[:400]
    essai_guard = _lifecycle_tuple("essais", essai_id)
    status, _put, raw = _http(
        "PUT", f"/api/essais/{essai_id}", headers=headers,
        body=json.dumps({"resultats": json.dumps({"w_moyen": 99})}).encode(),
        content_type="application/json",
    )
    assert status == 409, raw[:300]
    status, _patch, raw = _http(
        "PATCH", f"/api/essais/{essai_id}", headers=headers,
        body=json.dumps({"resultats": json.dumps({"w_moyen": 99})}).encode(),
        content_type="application/json",
    )
    assert status == 409, raw[:300]
    status, _deleted, raw = _http("DELETE", f"/api/essais/{essai_id}", headers=headers)
    assert status == 409, raw[:300]
    assert _lifecycle_tuple("essais", essai_id) == essai_guard

    status, sc, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "SC",
        "label": "Sondage",
        "date_feuille": "2099-01-04",
        "operateur": "ZZ-BETA",
    })
    assert status == 201, raw[:400]
    sc_id = sc["uid"]
    status, with_point, raw = _post(f"/api/feuilles-terrain/{sc_id}/points", headers, {
        "point_code": "C1",
        "operateur": "ZZ-BETA",
    })
    assert status == 200, raw[:400]
    point_id = int((with_point.get("points") or [{}])[0]["uid"])
    status, with_couche, raw = _post(
        f"/api/feuilles-terrain/{sc_id}/points/{point_id}/couches",
        headers,
        {"z_haut": 0, "z_bas": 1.2},
    )
    assert status == 200, raw[:400]
    couche_id = int(((with_couche.get("points") or [{}])[0].get("couches") or [{}])[0]["uid"])
    status, with_prelev, raw = _post(
        f"/api/feuilles-terrain/{sc_id}/points/{point_id}/couches/{couche_id}/prelevements",
        headers,
        {"profondeur": "0.50", "quantite": "1"},
    )
    assert status in (200, 201), raw[:400]
    prelev_id = int((with_prelev.get("prelevements") or [{}])[0]["uid"])
    status, _sc_val, raw = _post(f"/api/rapports/validation/SC:{sc_id}/validate", headers, {"comment": "SC nested"})
    assert status == 200, raw[:400]
    feuille_guard = _lifecycle_tuple("feuilles_terrain", sc_id)

    for method, path, body in (
        ("PUT", f"/api/feuilles-terrain/{sc_id}", {"payload": {"note": "x"}}),
        ("PUT", f"/api/feuilles-terrain/{sc_id}/points/{point_id}", {"point_code": "C9"}),
        ("POST", f"/api/feuilles-terrain/{sc_id}/points", {"point_code": "C2"}),
        ("POST", f"/api/feuilles-terrain/{sc_id}/points/{point_id}/couches", {"z_haut": 1.2, "z_bas": 2.0}),
        ("PUT", f"/api/feuilles-terrain/{sc_id}/points/{point_id}/couches/{couche_id}", {"z_bas": 9}),
        ("POST", f"/api/feuilles-terrain/{sc_id}/points/{point_id}/couches/{couche_id}/prelevements", {"profondeur": "1"}),
        ("PATCH", f"/api/feuilles-terrain/{sc_id}/prelevements/{prelev_id}", {"ignore_sondage_couche_match": True}),
    ):
        status, _body, raw = _http(
            method, path, headers=headers,
            body=json.dumps(body).encode(),
            content_type="application/json",
        )
        assert status == 409, (method, path, raw[:300])
    for path in (
        f"/api/feuilles-terrain/{sc_id}/points/{point_id}/couches/{couche_id}",
        f"/api/feuilles-terrain/{sc_id}/points/{point_id}",
        f"/api/feuilles-terrain/{sc_id}/prelevements/{prelev_id}",
        f"/api/feuilles-terrain/{sc_id}",
    ):
        status, _body, raw = _http("DELETE", path, headers=headers)
        assert status == 409, (path, raw[:300])
    assert _lifecycle_tuple("feuilles_terrain", sc_id) == feuille_guard

    assert _pg("SELECT to_regclass('core.pmt_essais')")[0] is None
    from tests.norme_association_fixture import ensure_principal_association

    ensure_principal_association("PMT")
    status, first_pmt, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "PMT",
        "label": "PMT 1",
        "date_feuille": "2099-01-04",
        "operateur": "ZZ-BETA",
    })
    assert status == 201, raw[:400]
    status, second_pmt, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "PMT",
        "label": "PMT 2",
        "date_feuille": "2099-01-05",
        "operateur": "ZZ-BETA",
    })
    assert status == 201, raw[:400]
    assert int(first_pmt["uid"]) != int(second_pmt["uid"])
    assert _pg("SELECT to_regclass('core.pmt_essais')")[0] is None
    pmt_id = first_pmt["uid"]
    status, _pmt_saved, raw = _http(
        "PUT", f"/api/feuilles-terrain/{pmt_id}", headers=headers,
        body=json.dumps({"payload": {"meta": {"date_essai": "2099-01-04"}, "points_rows": [{"point": "P1"}]}, "date_feuille": "2099-01-04"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, _pmt_val, raw = _post(f"/api/rapports/validation/PMT:{pmt_id}/validate", headers, {"comment": "PMT feuille"})
    assert status == 200, raw[:400]
    pmt_guard = _lifecycle_tuple("feuilles_terrain", pmt_id)
    status, _runtime, raw = _http(
        "PUT", f"/api/feuilles-terrain/{pmt_id}", headers=headers,
        body=json.dumps({"payload": {"meta": {"observations": "x"}, "points_rows": [{"point": "P1"}]}}).encode(),
        content_type="application/json",
    )
    assert status == 409, raw[:300]
    assert _lifecycle_tuple("feuilles_terrain", pmt_id) == pmt_guard
    status, _open_second, raw = _http("GET", f"/api/feuilles-terrain/{second_pmt['uid']}", headers=headers)
    assert status == 200, raw[:300]
    assert _pg("SELECT to_regclass('core.pmt_essais')")[0] is None


def test_unlock_requires_validate_permission(monkeypatch):
    _postgres(monkeypatch)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    headers = _login_headers()
    operator = _pg(
        """
        SELECT email FROM security.users
        WHERE is_active = 1 AND employment_level_code = 'operateur_laboratoire'
        ORDER BY email LIMIT 1
        """
    )
    if not operator:
        pytest.skip("Nenhum operador de laboratório na cópia de teste.")
    _affaire, _demande, _campaign, intervention = _context(headers)
    essai = _create_essai(headers, intervention["uid"], "GR", {"passant_80": 20})
    report_id = f"ESSAI:{essai['uid']}"
    status, _validated, raw = _post(f"/api/rapports/validation/{report_id}/validate", headers, {
        "comment": "GR",
    })
    assert status == 200, raw[:300]
    status, login, raw = _http(
        "POST", "/api/auth/login",
        body=json.dumps({"identifier": operator[0]}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    op_headers = {"authorization": f"Bearer {login['token']}"}
    status, _denied, raw = _post(f"/api/rapports/validation/{report_id}/unlock", op_headers, {
        "reason": "Tentative opérateur",
    })
    assert status == 403, raw[:300]


PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _multipart_png(essai_id: int) -> tuple[bytes, str]:
    boundary = "----RaLabLifecycleBoundary"
    body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="lock.png"\r\n'
        "Content-Type: image/png\r\n\r\n"
    ).encode() + PNG_1X1 + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def test_pmt_photos_equipment_concurrency_and_diff(monkeypatch):
    _postgres(monkeypatch)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    snapshot = {"id": 11, "code": "EQ-HIST", "labo_code": "ZZ"}
    essai = _create_essai(headers, intervention["uid"], "GR", {
        "passant_80": 21.5,
        "equipment_snapshot": snapshot,
    })
    essai_id = essai["uid"]
    status, current, raw = _http("GET", f"/api/essais/{essai_id}", headers=headers)
    assert status == 200, raw[:300]
    generation = int(current.get("write_generation") or 1)

    status, _first, raw = _http(
        "PUT", f"/api/essais/{essai_id}", headers=headers,
        body=json.dumps({
            "resultats": json.dumps({"passant_80": 21.7, "equipment_snapshot": snapshot}),
            "write_generation": generation,
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, _stale, raw = _http(
        "PUT", f"/api/essais/{essai_id}", headers=headers,
        body=json.dumps({
            "resultats": json.dumps({"passant_80": 22.0, "equipment_snapshot": snapshot}),
            "write_generation": generation,
        }).encode(),
        content_type="application/json",
    )
    assert status == 409, raw[:300]

    report_id = f"ESSAI:{essai_id}"
    status, validated, raw = _post(f"/api/rapports/validation/{report_id}/validate", headers, {"comment": "GR lock"})
    assert status == 200 and validated.get("revision_no") == 1, raw[:400]

    status, _equip, raw = _http(
        "PUT", f"/api/essais/{essai_id}", headers=headers,
        body=json.dumps({"resultats": json.dumps({"passant_80": 99, "equipment_id": 99})}).encode(),
        content_type="application/json",
    )
    assert status == 409, raw[:300]

    photo_body, photo_type = _multipart_png(essai_id)
    status, _photo, raw = _http(
        "POST", f"/api/photos/essai/{essai_id}", headers=headers,
        body=photo_body, content_type=photo_type,
    )
    assert status == 409, raw[:300]

    from tests.norme_association_fixture import ensure_principal_association

    ensure_principal_association("PMT")
    status, pmt_feuille, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "PMT",
        "label": "PMT",
        "date_feuille": "2099-01-04",
        "operateur": "ZZ-BETA",
    })
    assert status == 201, raw[:400]
    pmt_id = pmt_feuille["uid"]
    status, _pmt_saved, raw = _http(
        "PUT", f"/api/feuilles-terrain/{pmt_id}", headers=headers,
        body=json.dumps({"payload": {"meta": {"date_essai": "2099-01-04"}, "points_rows": [{"point": "P1"}]}, "date_feuille": "2099-01-04"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, pmt_val, raw = _post(f"/api/rapports/validation/PMT:{pmt_id}/validate", headers, {"comment": "PMT"})
    assert status == 200, raw[:400]
    status, _pmt_write, raw = _http(
        "PUT", f"/api/feuilles-terrain/{pmt_id}", headers=headers,
        body=json.dumps({"payload": {"meta": {"observations": "x"}, "points_rows": [{"point": "P1"}]}}).encode(),
        content_type="application/json",
    )
    assert status == 409, raw[:300]

    status, unlocked, raw = _post(f"/api/rapports/validation/{report_id}/unlock", headers, {
        "reason": "Correction granulométrie",
        "correction_reasons": ["data_entry_error"],
    })
    assert status == 200, raw[:400]
    status, _fixed, raw = _http(
        "PUT", f"/api/essais/{essai_id}", headers=headers,
        body=json.dumps({
            "resultats": json.dumps({"passant_80": 24.0, "equipment_snapshot": snapshot}),
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, _v2, raw = _post(f"/api/rapports/validation/{report_id}/validate", headers, {"comment": "GR v2"})
    assert status == 200, raw[:300]
    status, v1, raw = _http("GET", f"/api/rapports/validation/{report_id}/revisions/1", headers=headers)
    assert status == 200, raw[:300]
    payload_v1 = v1["payload"]["payload"] if isinstance(v1.get("payload"), dict) and isinstance(v1["payload"].get("payload"), dict) else v1.get("payload")
    assert payload_v1.get("passant_80") == 21.7
    assert payload_v1.get("equipment_snapshot", {}).get("code") == "EQ-HIST"
    status, diff, raw = _http("GET", f"/api/rapports/validation/{report_id}/revisions/1/diff/2", headers=headers)
    assert status == 200, raw[:300]
    assert diff.get("left_no") == 1
    assert diff.get("right_no") == 2
    assert (diff.get("left") or {}).get("revision_no") == 1
    assert (diff.get("right") or {}).get("revision_no") == 2
    paths = {item.get("path") for item in diff.get("changes") or []}
    assert "passant_80" in paths


def test_snapshot_failure_rolls_back(monkeypatch):
    _postgres(monkeypatch)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    essai = _create_essai(headers, intervention["uid"], "WE", {"w_moyen": 8.8})
    essai_id = essai["uid"]
    report_id = f"ESSAI:{essai_id}"

    def _boom(*_args, **_kwargs):
        raise RuntimeError("snapshot fail")

    monkeypatch.setattr("app.services.essai_lifecycle.build_snapshot", _boom)
    try:
        status, _body, raw = _post(f"/api/rapports/validation/{report_id}/validate", headers, {"comment": "fail"})
    except RuntimeError:
        status, raw = 500, b"snapshot fail"
    assert status >= 500, raw[:300]
    status, current, raw = _http("GET", f"/api/essais/{essai_id}", headers=headers)
    assert status == 200, raw[:300]
    assert current.get("lifecycle_status") in ("Brouillon", "", None) or current.get("lifecycle_locked") is not True
    with psycopg.connect(_url()) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM core.essai_revisions WHERE subject_kind = 'essai' AND subject_id = %s",
            (essai_id,),
        ).fetchone()[0]
        assert count == 0


def test_correction_request_without_unlock_and_inbox_search(monkeypatch):
    _postgres(monkeypatch)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    essai = _create_essai(headers, intervention["uid"], "WE", {"w_moyen": 11.1})
    essai_id = essai["uid"]
    report_id = f"ESSAI:{essai_id}"

    status, submitted, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
        "action": "submit",
        "status": "À valider",
    })
    assert status == 200, raw[:400]
    assert submitted.get("status") == "À valider"

    status, found, raw = _http(
        "GET", "/api/rapports/validation",
        headers=headers,
        query={"q": report_id, "reference": report_id},
    )
    assert status == 200, raw[:300]
    items = found if isinstance(found, list) else found.get("items") or found.get("reports") or []
    assert any(str(item.get("uid") or "") == report_id for item in items), raw[:400]

    status, _missing, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
        "action": "correction_requested",
        "comment": "",
        "correction_reasons": [],
    })
    assert status == 400, raw[:300]

    status, asked, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
        "action": "correction_requested",
        "comment": "Recalculer w moyen",
        "correction_reasons": ["data_entry_error"],
    })
    assert status == 200, raw[:400]
    assert asked.get("unlocked") is False
    assert asked.get("status") == "Correction demandée"

    status, current, raw = _http("GET", f"/api/essais/{essai_id}", headers=headers)
    assert status == 200, raw[:300]
    assert current.get("lifecycle_locked") is not True
    assert current.get("lifecycle_status") == "Correction demandée"
    assert current.get("correction_requested_by")
    working = int(current.get("working_revision") or 1)

    status, _saved, raw = _http(
        "PUT", f"/api/essais/{essai_id}", headers=headers,
        body=json.dumps({"resultats": json.dumps({"w_moyen": 12.2})}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]

    status, done, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
        "action": "corrections_done",
        "comment": "Valeur corrigée à 12.2",
    })
    assert status == 200, raw[:400]
    assert done.get("status") == "À valider"
    assert done.get("action") == "corrections_done"

    status, current, raw = _http("GET", f"/api/essais/{essai_id}", headers=headers)
    assert status == 200, raw[:300]
    assert current.get("lifecycle_status") == "À valider"
    assert current.get("technician_reply") == "Valeur corrigée à 12.2"
    assert int(current.get("working_revision") or 1) == working

    status, found, raw = _http(
        "GET", "/api/rapports/validation",
        headers=headers,
        query={"q": report_id},
    )
    assert status == 200, raw[:300]
    items = found if isinstance(found, list) else found.get("items") or []
    match = next((item for item in items if str(item.get("uid") or "") == report_id), None)
    assert match is not None
    assert match.get("technician_reply") == "Valeur corrigée à 12.2"

    status, pack, raw = _http("GET", f"/api/rapports/validation/{report_id}/revisions", headers=headers)
    assert status == 200, raw[:300]
    assert pack.get("revisions") == [] or len(pack.get("revisions") or []) == 0

    operator = _pg(
        """
        SELECT email FROM security.users
        WHERE is_active = 1 AND employment_level_code = 'operateur_laboratoire'
        ORDER BY email LIMIT 1
        """
    )
    if operator:
        status, login, raw = _http(
            "POST", "/api/auth/login",
            body=json.dumps({"identifier": operator[0]}).encode(),
            content_type="application/json",
        )
        assert status == 200, raw[:300]
        op_headers = {"authorization": f"Bearer {login['token']}"}
        status, _denied, raw = _post(f"/api/rapports/validation/{report_id}/status", op_headers, {
            "action": "correction_requested",
            "comment": "Sans droit de validation",
        })
        assert status == 403, raw[:300]


def test_historical_report_view_and_issue_without_pdf_archive(monkeypatch):
    _postgres(monkeypatch)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    essai = _create_essai(headers, intervention["uid"], "WE", {"w_moyen": 11.1, "determinations": []})
    essai_id = essai["uid"]
    report_id = f"ESSAI:{essai_id}"

    status, _issue_too_soon, raw = _post(f"/api/rapports/validation/{report_id}/issue", headers, {
        "comment": "Impression",
    })
    assert status == 409, raw[:400]

    status, validated, raw = _post(f"/api/rapports/validation/{report_id}/validate", headers, {
        "comment": "Validation v1",
    })
    assert status == 200, raw[:400]
    assert validated.get("revision_no") == 1

    status, missing, raw = _http("GET", f"/api/rapports/validation/{report_id}/revisions/9", headers=headers)
    assert status == 404, raw[:300]

    status, v1, raw = _http("GET", f"/api/rapports/validation/{report_id}/revisions/1", headers=headers)
    assert status == 200, raw[:400]
    assert v1.get("pdf_archived") is False
    assert v1.get("historical_data") is True
    inner = v1["payload"]["payload"] if isinstance(v1.get("payload"), dict) and isinstance(v1["payload"].get("payload"), dict) else v1.get("payload")
    assert inner.get("w_moyen") == 11.1
    view = v1.get("report_view") or {}
    assert view.get("resultats", {}).get("w_moyen") == 11.1
    assert view.get("pdf_archived") is False

    status, issued, raw = _post(f"/api/rapports/validation/{report_id}/issue", headers, {
        "comment": "Diffusion",
    })
    assert status == 200, raw[:400]
    assert issued.get("pdf_archived") is False
    assert issued.get("report_archived") is False
    assert "archiv" in str(issued.get("message") or "").lower() or "navigateur" in str(issued.get("message") or "").lower()

    status, v1_again, raw = _http("GET", f"/api/rapports/validation/{report_id}/revisions/1", headers=headers)
    assert status == 200, raw[:300]
    inner_again = v1_again["payload"]["payload"] if isinstance(v1_again.get("payload"), dict) and isinstance(v1_again["payload"].get("payload"), dict) else v1_again.get("payload")
    assert inner_again.get("w_moyen") == 11.1

    with psycopg.connect(_url()) as connection:
        count = connection.execute("SELECT COUNT(*) FROM core.essai_revision_documents").fetchone()[0]
        assert int(count) == 0
        revisions = connection.execute(
            "SELECT COUNT(*) FROM core.essai_revisions WHERE subject_kind = 'essai' AND subject_id = %s",
            (essai_id,),
        ).fetchone()[0]
        assert int(revisions) == 1

    status, anon, raw = _http("GET", f"/api/rapports/validation/{report_id}/revisions/1")
    assert status in {401, 403}, raw[:300]
