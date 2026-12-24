"""Fotografias imutáveis e relatórios históricos em PostgreSQL + storage isolados."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import psycopg
import pytest

from tests.postgres_isolation import activate_disposable_postgres
from tests.test_essai_lifecycle import _context, _create_essai, _login_headers
from tests.test_postgres_operational import _http, _url
from tests.test_postgres_phase7c import _post

PHOTO_DB = "ralab5_beta_tmp_photos"

PNG_A = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf"
    b"\xc0\xd0\x0f\x00\x04!\x01\x80\xa1\xa9\xcc!\x00\x00\x00\x00IEND\xaeB`\x82"
)
PNG_B = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _isolate(monkeypatch, tmp_path: Path):
    activate_disposable_postgres(monkeypatch, auth=True, database=PHOTO_DB)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    monkeypatch.setenv("RALAB_STORAGE_ROOT", str(tmp_path))
    import api.photos as photos
    from app.services import photo_archive

    monkeypatch.setattr(photos, "STORAGE_ROOT", tmp_path)
    operational = Path(__file__).resolve().parents[3] / "storage"
    return photos, photo_archive, operational


def _png_form(filename: str, affaire: str, content: bytes, replace_name: str = "") -> tuple[bytes, str]:
    boundary = "----ralabphotos"
    chunks = [
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="affaire"\r\n\r\n',
        affaire.encode(),
        b"\r\n",
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode(),
        b"Content-Type: image/png\r\n\r\n",
        content,
        b"\r\n",
    ]
    if replace_name:
        chunks.extend([
            f"--{boundary}\r\n".encode(),
            b'Content-Disposition: form-data; name="replace_stored_name"\r\n\r\n',
            replace_name.encode(),
            b"\r\n",
        ])
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _upload_essai_photo(headers, essai_id, affaire, content, filename="a.png", replace_name=""):
    body, content_type = _png_form(filename, affaire, content, replace_name)
    return _http(
        "POST", f"/api/photos/essai/{essai_id}",
        headers=headers, body=body, content_type=content_type,
    )


def test_sc_photos_are_immutable_across_revisions(monkeypatch, tmp_path):
    photos, photo_archive, operational = _isolate(monkeypatch, tmp_path)
    from tests.norme_association_fixture import ensure_principal_association

    ensure_principal_association("SC")
    headers = _login_headers()
    affaire, _demande, _campaign, intervention = _context(headers)
    status, feuille, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "SC",
        "label": "Sondage photos",
        "date_feuille": "2099-01-04",
        "operateur": "ZZ-BETA",
    })
    assert status == 201, raw[:400]
    feuille_id = feuille["uid"]
    report_id = f"SC:{feuille_id}"
    affaire_ref = affaire["reference"]

    hashes_v1 = []
    names_v1 = []
    for index, payload in enumerate((PNG_A, PNG_A, PNG_B, PNG_A), start=1):
        body, content_type = _png_form(f"sc{index}.png", affaire_ref, payload)
        status, uploaded, raw = _http(
            "POST", f"/api/photos/feuille/{feuille_id}",
            headers=headers, body=body, content_type=content_type,
        )
        assert status == 200, raw[:400]
        names_v1.append(uploaded["filename"])
        hashes_v1.append(uploaded["sha256"])
        digest = hashlib.sha256(payload).hexdigest()
        assert uploaded["sha256"] == digest
        blob = tmp_path / photo_archive.immutable_relative_path(digest, ".png")
        assert blob.exists()
        assert blob.read_bytes() == payload

    status, validated, raw = _post(f"/api/rapports/validation/{report_id}/validate", headers, {"comment": "SC v1"})
    assert status == 200 and validated.get("revision_no") == 1, raw[:400]
    status, v1, raw = _http("GET", f"/api/rapports/validation/{report_id}/revisions/1", headers=headers)
    assert status == 200, raw[:400]
    photos_v1 = v1["payload"]["photos"]
    assert len(photos_v1) == 4
    assert [item["sha256"] for item in photos_v1] == hashes_v1

    status, _unlocked, raw = _post(f"/api/rapports/validation/{report_id}/unlock", headers, {
        "reason": "Remplacer une photographie",
        "correction_reasons": ["data_entry_error"],
    })
    assert status == 200, raw[:400]

    replace_name = names_v1[2]
    body, content_type = _png_form("sc3b.png", affaire_ref, PNG_A, replace_name)
    status, replaced, raw = _http(
        "POST", f"/api/photos/feuille/{feuille_id}",
        headers=headers, body=body, content_type=content_type,
    )
    assert status == 200 and replaced.get("replaced") is True, raw[:400]
    assert replaced["filename"] != replace_name
    assert replaced["sha256"] == hashlib.sha256(PNG_A).hexdigest()
    old_blob = tmp_path / photo_archive.immutable_relative_path(hashes_v1[2], ".png")
    assert old_blob.exists() and old_blob.read_bytes() == PNG_B

    status, v2, raw = _post(f"/api/rapports/validation/{report_id}/validate", headers, {"comment": "SC v2"})
    assert status == 200 and v2.get("revision_no") == 2, raw[:400]
    status, rev1, raw = _http("GET", f"/api/rapports/validation/{report_id}/revisions/1", headers=headers)
    status2, rev2, raw2 = _http("GET", f"/api/rapports/validation/{report_id}/revisions/2", headers=headers)
    assert status == 200 and status2 == 200, raw[:300] + raw2[:300]
    assert [item["sha256"] for item in rev1["payload"]["photos"]] == hashes_v1
    assert [item["sha256"] for item in rev2["payload"]["photos"]][2] == hashlib.sha256(PNG_A).hexdigest()

    status, archive, raw = _http(
        "GET", f"/api/photos/archive/{hashes_v1[2]}",
        headers=headers,
        query={"report_id": report_id, "revision": 1},
    )
    assert status == 200 and raw == PNG_B

    status, _unlock2, raw = _post(f"/api/rapports/validation/{report_id}/unlock", headers, {
        "reason": "Tentative de suppression protégée",
        "correction_reasons": ["data_entry_error"],
    })
    assert status == 200, raw[:300]
    status, _delete_historic, raw = _http(
        "DELETE", f"/api/photos/feuille/{feuille_id}/files/{names_v1[0]}",
        headers=headers,
    )
    assert status == 409, raw[:300]
    status, _delete, raw = _http(
        "DELETE", f"/api/photos/feuille/{feuille_id}/files/{replaced['filename']}",
        headers=headers,
    )
    assert status == 409, raw[:300]

    status, _anon, _raw = _http(
        "GET", f"/api/photos/archive/{hashes_v1[0]}",
        query={"report_id": report_id, "revision": 1},
    )
    assert status in {401, 403}

    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert operational not in path.resolve().parents
            assert operational != path.resolve()
    assert not any(tmp_path.rglob("*.pdf"))


def test_replace_before_validation_keeps_new_identity(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    headers = _login_headers()
    affaire, _demande, _campaign, intervention = _context(headers)
    essai = _create_essai(headers, intervention["uid"], "WE", {"w_moyen": 10.1})
    essai_id = essai["uid"]
    status, first, raw = _upload_essai_photo(headers, essai_id, affaire["reference"], PNG_A)
    assert status == 200, raw[:400]
    old_name = first["filename"]
    old_path = tmp_path / "essais_photos" / affaire["reference"] / old_name
    assert old_path.exists()
    status, second, raw = _upload_essai_photo(
        headers, essai_id, affaire["reference"], PNG_B, filename="b.png", replace_name=old_name,
    )
    assert status == 200, raw[:400]
    assert second["filename"] != old_name
    assert (second.get("photo") or {}).get("is_primary") is True
    assert old_path.exists()
    assert old_path.read_bytes() == PNG_A
    new_path = tmp_path / "essais_photos" / affaire["reference"] / second["filename"]
    assert new_path.read_bytes() == PNG_B


def test_tv_pl_pld_historical_sources(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    from tests.norme_association_fixture import ensure_principal_association

    for code in ("ID", "TX", "PH", "MO", "CA", "PL", "PLD"):
        ensure_principal_association(code)
    headers = _login_headers()
    _affaire, demande, _campaign, intervention = _context(headers)
    demande_id = demande["uid"]
    status, prelevement, raw = _post(
        "/api/intervention-requalification/prelevements",
        headers,
        {"raw_ids": [intervention["uid"]], "notes": "TV-ISO"},
    )
    assert status in {200, 201}, raw[:400]
    status, sample, raw = _post("/api/essais/echantillons", headers, {
        "demande_id": demande_id,
        "prelevement_id": prelevement["uid"],
        "designation": "TV isolé",
        "localisation": "Zone TV",
        "date_prelevement": "2099-01-04",
        "statut": "Reçu",
    })
    assert status == 201, raw[:400]
    ech_id = sample["uid"]
    related = {}
    for code, payload in (
        ("ID", {"wl": 32.1, "wp": 18.4}),
        ("TX", {"passant_80": 41.2}),
        ("PH", {"ph": 8.1}),
        ("MO", {"mo": 1.2}),
        ("CA", {"caco3": 4.4}),
    ):
        status, essai, raw = _post("/api/essais", headers, {
            "echantillon_id": ech_id,
            "essai_code": code,
            "type_essai": code,
            "statut": "Programmé",
            "date_debut": "2099-01-08",
            "operateur": "ZZ-BETA",
            "resultats": json.dumps(payload),
        })
        if status != 201:
            essai = _create_essai(headers, intervention["uid"], code, payload)
            with psycopg.connect(_url()) as connection:
                connection.execute(
                    "UPDATE core.essais SET echantillon_id = %s WHERE id = %s",
                    (ech_id, essai["uid"]),
                )
                connection.commit()
        related[code] = payload

    status, tv_val, raw = _post(f"/api/rapports/validation/TV:{ech_id}/validate", headers, {"comment": "TV v1"})
    assert status == 200, raw[:400]
    status, revision, raw = _http("GET", f"/api/rapports/validation/TV:{ech_id}/revisions/1", headers=headers)
    assert status == 200, raw[:400]
    essais = revision["payload"]["related"]["essais"]
    codes = {str(item.get("essai_code") or "").upper() for item in essais}
    assert {"ID", "TX", "PH", "MO", "CA"} <= codes
    live_change = _create_essai(headers, intervention["uid"], "ID", {"wl": 99.9})
    status, live, raw = _http("GET", f"/api/essais/{live_change['uid']}", headers=headers)
    assert status == 200
    snapshot_id = next(item for item in essais if str(item.get("essai_code") or "").upper() == "ID")
    payload = snapshot_id.get("resultats") or snapshot_id.get("resultats_json") or {}
    if isinstance(payload, str):
        payload = json.loads(payload)
    assert payload.get("wl") == 32.1

    status, pl, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "PL",
        "label": "Plaque isolée",
        "date_feuille": "2099-01-04",
        "operateur": "ZZ-BETA",
    })
    assert status == 201, raw[:400]
    pl_id = pl["uid"]
    status, _saved, raw = _http(
        "PUT", f"/api/feuilles-terrain/{pl_id}", headers=headers,
        body=json.dumps({"payload": {"moyenne_ev2_mpa": 77, "date_essai": "2099-01-04", "mesures": [{"ev2": 77}]}, "operateur": "ZZ-BETA"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, pl_val, raw = _post(f"/api/rapports/validation/PL:{pl_id}/validate", headers, {"comment": "PL v1"})
    assert status == 200, raw[:400]
    status, _blocked, raw = _http(
        "PUT", f"/api/feuilles-terrain/{pl_id}", headers=headers,
        body=json.dumps({"payload": {"moyenne_ev2_mpa": 1}}).encode(),
        content_type="application/json",
    )
    assert status == 409, raw[:300]
    status, _unlock, raw = _post(f"/api/rapports/validation/PL:{pl_id}/unlock", headers, {
        "reason": "Correction plaque",
        "correction_reasons": ["data_entry_error"],
    })
    assert status == 200, raw[:300]
    status, _v2write, raw = _http(
        "PUT", f"/api/feuilles-terrain/{pl_id}", headers=headers,
        body=json.dumps({"payload": {"moyenne_ev2_mpa": 81, "date_essai": "2099-01-04"}}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, _pl2, raw = _post(f"/api/rapports/validation/PL:{pl_id}/validate", headers, {"comment": "PL v2"})
    assert status == 200, raw[:300]
    status, pl1, raw = _http("GET", f"/api/rapports/validation/PL:{pl_id}/revisions/1", headers=headers)
    assert status == 200
    pl_payload = pl1["payload"]["payload"] if isinstance(pl1.get("payload"), dict) else {}
    inner = pl_payload.get("payload") if isinstance(pl_payload.get("payload"), dict) else pl_payload
    assert inner.get("moyenne_ev2_mpa") == 77

    pld_essai = _create_essai(headers, intervention["uid"], "PLD", {"ev2": 50})
    status, pld_feuille_route, raw = _http(
        "GET", f"/api/feuilles-terrain/{pld_essai['uid']}", headers=headers,
    )
    assert status == 404, raw[:300]
    status, pld_lab, raw = _http("GET", f"/api/essais/{pld_essai['uid']}", headers=headers)
    assert status == 200 and str(pld_lab.get("essai_code") or "").upper() == "PLD"

    status, pld_feuille, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "PLD",
        "label": "Dynaplaque isolée",
        "date_feuille": "2099-01-04",
        "operateur": "ZZ-BETA",
    })
    assert status == 201, raw[:400]
    assert pld_feuille["uid"] != pld_essai["uid"]
    status, _pld_saved, raw = _http(
        "PUT", f"/api/feuilles-terrain/{pld_feuille['uid']}", headers=headers,
        body=json.dumps({"payload": {"date_essai": "2099-01-04"}, "operateur": "ZZ-BETA"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, pld_val, raw = _post(
        f"/api/rapports/validation/PLD:{pld_feuille['uid']}/validate",
        headers,
        {"comment": "PLD feuille"},
    )
    assert status == 200, raw[:400]


def test_gr_mva_cfe_snapshots_do_not_invent_values(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    from tests.norme_association_fixture import ensure_principal_association

    for code in ("GR", "MVA", "CFE"):
        ensure_principal_association(code)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    gr = _create_essai(headers, intervention["uid"], "GR", {
        "calcs": [
            {"d": 80, "passant": 12.5},
            {"d": 20, "passant": ""},
            {"d": 2, "passant": None},
        ],
        "passant_80": 12.5,
    })
    report_id = f"ESSAI:{gr['uid']}"
    status, _v1, raw = _post(f"/api/rapports/validation/{report_id}/validate", headers, {"comment": "GR v1"})
    assert status == 200, raw[:400]
    status, rev, raw = _http("GET", f"/api/rapports/validation/{report_id}/revisions/1", headers=headers)
    assert status == 200
    payload = rev["payload"]["payload"]
    calcs = payload.get("calcs") or []
    assert calcs[0]["passant"] == 12.5
    assert calcs[1]["passant"] == ""
    assert calcs[2]["passant"] is None

    mva = _create_essai(headers, intervention["uid"], "MVA", {
        "worksheet_kind": "mva",
        "header": {"affairNumber": "ISO-MVA"},
        "specimens": [{"massAir": 1200, "massWater": 700}],
    })
    status, _mv, raw = _post(f"/api/rapports/validation/ESSAI:{mva['uid']}/validate", headers, {"comment": "MVA"})
    assert status == 200, raw[:400]
    status, mva_rev, raw = _http("GET", f"/api/rapports/validation/ESSAI:{mva['uid']}/revisions/1", headers=headers)
    assert mva_rev["payload"]["payload"]["specimens"][0]["massAir"] == 1200

    cfe = _create_essai(headers, intervention["uid"], "CFE", {
        "essai": {"reference": "CFE-ISO"},
        "mesures": [{"numero_mesure": 1, "teneur_liant": 5.2}],
    })
    status, _cf, raw = _post(f"/api/rapports/validation/ESSAI:{cfe['uid']}/validate", headers, {"comment": "CFE"})
    assert status == 200, raw[:400]
    status, cfe_rev, raw = _http("GET", f"/api/rapports/validation/ESSAI:{cfe['uid']}/revisions/1", headers=headers)
    assert cfe_rev["payload"]["payload"]["mesures"][0]["teneur_liant"] == 5.2


def test_archive_authorization_and_static_routes(monkeypatch, tmp_path):
    from app.services.photo_archive import is_blocked_static_photo_path

    assert is_blocked_static_photo_path("photos_immutable/ab/abcd.png")
    assert is_blocked_static_photo_path("essais_photos/AFF/file.jpg")
    assert is_blocked_static_photo_path("feuilles_photos/AFF/file.jpg")
    assert is_blocked_static_photo_path("%2e%2e/photos_immutable/ab/x.png")
    assert is_blocked_static_photo_path("documents/../photos_immutable/ab/x.png")
    assert not is_blocked_static_photo_path("documents/2026-RA-023/note.pdf")
    assert not is_blocked_static_photo_path("qsse/fnc/1/scan.jpg")
    assert not is_blocked_static_photo_path("Plans/REF/plan.pdf")

    photos, photo_archive, _operational = _isolate(monkeypatch, tmp_path)
    from tests.norme_association_fixture import ensure_principal_association

    ensure_principal_association("SC")
    ensure_principal_association("WE")
    headers = _login_headers()
    affaire, _demande, _campaign, intervention = _context(headers)
    status, feuille, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "SC",
        "label": "SC auth",
        "date_feuille": "2099-01-04",
        "operateur": "ZZ-BETA",
    })
    assert status == 201, raw[:400]
    feuille_id = feuille["uid"]
    report_id = f"SC:{feuille_id}"
    body, content_type = _png_form("auth.png", affaire["reference"], PNG_A)
    status, uploaded, raw = _http(
        "POST", f"/api/photos/feuille/{feuille_id}",
        headers=headers, body=body, content_type=content_type,
    )
    assert status == 200, raw[:400]
    digest = uploaded["sha256"]
    live_name = uploaded["filename"]
    status, _v1, raw = _post(f"/api/rapports/validation/{report_id}/validate", headers, {"comment": "auth v1"})
    assert status == 200, raw[:400]

    query = {"report_id": report_id, "revision": 1}
    status, _ok, raw = _http("GET", f"/api/photos/archive/{digest}", headers=headers, query=query)
    assert status == 200 and raw == PNG_A

    status, _live, raw = _http(
        "GET", f"/api/photos/feuille/{feuille_id}/files/{live_name}",
        headers=headers,
    )
    assert status == 200 and raw == PNG_A

    status, _missing_ctx, raw = _http("GET", f"/api/photos/archive/{digest}", headers=headers)
    assert status in {400, 422}

    status, _anon, raw = _http("GET", f"/api/photos/archive/{digest}", query=query)
    assert status == 401
    status, _bad, raw = _http(
        "GET", f"/api/photos/archive/{digest}",
        headers={"authorization": "Bearer not-a-valid-token"},
        query=query,
    )
    assert status == 401

    missing = "0" * 64
    status, _unknown, raw = _http("GET", f"/api/photos/archive/{missing}", headers=headers, query=query)
    assert status == 404

    other = _create_essai(headers, intervention["uid"], "WE", {"w_moyen": 8.2})
    other_report = f"ESSAI:{other['uid']}"
    status, _swap, raw = _http(
        "GET", f"/api/photos/archive/{digest}",
        headers=headers,
        query={"report_id": other_report, "revision": 1},
    )
    assert status == 404

    status, shared_upload, raw = _upload_essai_photo(headers, other["uid"], affaire["reference"], PNG_A, filename="shared.png")
    assert status == 200, raw[:400]
    status, _ov1, raw = _post(f"/api/rapports/validation/{other_report}/validate", headers, {"comment": "WE share v1"})
    assert status == 200, raw[:400]
    status, _shared, raw = _http(
        "GET", f"/api/photos/archive/{digest}",
        headers=headers,
        query={"report_id": other_report, "revision": 1},
    )
    assert status == 200 and raw == PNG_A

    status, _bad_rev, raw = _http(
        "GET", f"/api/photos/archive/{digest}",
        headers=headers,
        query={"report_id": report_id, "revision": 99},
    )
    assert status == 404

    status, _legacy, raw = _http(
        "GET", f"/api/photos/sc/{affaire['reference']}/1",
        headers=headers,
    )
    assert status == 404
    status, _legacy_trav, raw = _http(
        "GET", "/api/photos/sc/..%2Fphotos_immutable/ab",
        headers=headers,
    )
    assert status in {400, 404, 405, 422}

    from fastapi import HTTPException
    first = photo_archive.store_immutable_bytes(PNG_A, suffix=".png", original_name="auth.png", storage_root=tmp_path)
    reused = photo_archive.store_immutable_bytes(PNG_A, suffix=".png", original_name="auth.png", storage_root=tmp_path)
    assert reused["reused"] is True
    assert Path(first["path"]).read_bytes() == PNG_A
    monkeypatch.setattr(photo_archive, "sha256_bytes", lambda _content: digest)
    with pytest.raises(HTTPException) as conflict:
        photo_archive.store_immutable_bytes(PNG_B, suffix=".png", storage_root=tmp_path)
    assert conflict.value.status_code == 409

    rel = photo_archive.immutable_relative_path(digest, ".png")
    status, _static, raw = _http("GET", f"/storage/{rel}")
    assert status == 404
    status, _api_static, raw = _http("GET", f"/api/storage/{rel}", headers=headers)
    assert status == 404
    status, _encoded, raw = _http("GET", "/storage/documents/../photos_immutable/ab/x.png")
    assert status == 404
    status, _traversal, raw = _http("GET", "/api/storage/%2e%2e/photos_immutable/ab/x.png")
    assert status == 404
    status, _triple, raw = _http("GET", "/storage/%252e%252e/photos_immutable/ab/x.png")
    assert status == 404

    import api.photos as photos_mod
    from api.auth import authorizations_for_user as real_authorizations

    monkeypatch.setattr(photos_mod, "authorizations_for_user", lambda _current: {"full_control": False, "cells": []})
    status, _denied, raw = _http("GET", f"/api/photos/archive/{digest}", headers=headers, query=query)
    assert status == 403, raw[:300]
    monkeypatch.setattr(photos_mod, "authorizations_for_user", real_authorizations)

