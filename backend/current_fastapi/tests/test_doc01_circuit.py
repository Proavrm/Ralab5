"""DOC01 : verrou À valider, correction, révision et nommage, sur base jetable."""
from __future__ import annotations

import json

from tests.postgres_isolation import activate_disposable_postgres
from tests.test_essai_lifecycle import _context, _create_essai
from tests.test_postgres_operational import _http
from tests.test_postgres_phase7c import _login_headers, _post

DOC01_DB = "ralab5_beta_tmp_doc01"


def _activate(monkeypatch):
    activate_disposable_postgres(monkeypatch, auth=True, database=DOC01_DB)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)


def test_submit_locks_writes_and_correction_keeps_index(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    essai = _create_essai(headers, intervention["uid"], "WE", {"w_moyen": 10.4})
    report_id = f"ESSAI:{essai['uid']}"

    status, submitted, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
        "action": "submit",
        "status": "À valider",
    })
    assert status == 200, raw[:400]
    assert submitted.get("status") == "À valider"

    status, current, raw = _http("GET", f"/api/essais/{essai['uid']}", headers=headers)
    assert status == 200, raw[:300]
    assert current.get("lifecycle_locked") is True
    working = int(current.get("working_revision") or 1)

    status, _locked, raw = _http(
        "PUT", f"/api/essais/{essai['uid']}", headers=headers,
        body=json.dumps({"resultats": json.dumps({"w_moyen": 99})}).encode(),
        content_type="application/json",
    )
    assert status == 409, raw[:300]

    status, refused, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
        "action": "revision_requested",
        "comment": "Trop tôt",
    })
    assert status == 409, raw[:300]

    status, asked, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
        "action": "correction_requested",
        "comment": "Préciser la valeur",
        "correction_reasons": ["data_entry_error"],
    })
    assert status == 200, raw[:400]
    assert asked.get("status") == "Correction demandée"
    assert int(asked.get("working_revision") or 1) == working

    status, current, raw = _http("GET", f"/api/essais/{essai['uid']}", headers=headers)
    assert current.get("lifecycle_status") == "Correction demandée"
    assert str(current.get("statut") or "") in {"En cours", "Terminé", "terminé"}

    status, _saved, raw = _http(
        "PUT", f"/api/essais/{essai['uid']}", headers=headers,
        body=json.dumps({"resultats": json.dumps({"w_moyen": 10.8})}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]

    status, replied, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
        "action": "correction_reply",
        "comment": "Valeur revue",
    })
    assert status == 200, raw[:300]

    status, done, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
        "action": "corrections_done",
        "comment": "",
    })
    assert status == 200, raw[:400]
    assert done.get("status") == "À valider"
    assert int(done.get("working_revision") or 1) == working

    status, current, raw = _http("GET", f"/api/essais/{essai['uid']}", headers=headers)
    assert current.get("technician_reply") == "Valeur revue"


def test_revision_from_validated_increments_index_and_keeps_history(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    affaire, _demande, _campaign, intervention = _context(headers)
    essai = _create_essai(headers, intervention["uid"], "WE", {"w_moyen": 11.0})
    report_id = f"ESSAI:{essai['uid']}"

    status, validated, raw = _post(f"/api/rapports/validation/{report_id}/validate", headers, {
        "comment": "Validation DOC01",
    })
    assert status == 200, raw[:400]
    assert validated.get("revision_no") == 1

    status, pack, raw = _http("GET", f"/api/rapports/validation/{report_id}/revisions", headers=headers)
    assert status == 200, raw[:300]
    first = (pack.get("revisions") or [None])[0]
    assert first
    frozen_name = ((first.get("context") or {}) if isinstance(first.get("context"), dict) else {}).get("report_filename")
    status, revision, raw = _http(
        "GET", f"/api/rapports/validation/{report_id}/revisions/1", headers=headers,
    )
    assert status == 200, raw[:300]
    context = revision.get("context") if isinstance(revision.get("context"), dict) else {}
    assert context.get("affaire_nge") is not None
    assert context.get("report_filename")
    assert "Ind01" in str(context.get("report_filename"))
    original_name = context.get("report_filename")

    status, created, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
        "action": "revision_requested",
        "comment": "Erreur constatée après validation",
        "correction_reasons": ["error_after_validation"],
    })
    assert status == 200, raw[:400]
    assert created.get("status") == "Brouillon"
    assert int(created.get("working_revision") or 0) == 2

    status, again, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
        "action": "revision_requested",
        "comment": "Deuxième tentative",
    })
    assert status == 409, raw[:300]

    status, current, raw = _http("GET", f"/api/essais/{essai['uid']}", headers=headers)
    assert current.get("lifecycle_status") == "Brouillon"
    assert int(current.get("working_revision") or 0) == 2

    status, _saved, raw = _http(
        "PUT", f"/api/essais/{essai['uid']}", headers=headers,
        body=json.dumps({"resultats": json.dumps({"w_moyen": 11.4})}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]

    status, pack, raw = _http("GET", f"/api/rapports/validation/{report_id}/revisions", headers=headers)
    assert any(item.get("event_type") == "revision_created" for item in pack.get("events") or [])
    status, revision, raw = _http(
        "GET", f"/api/rapports/validation/{report_id}/revisions/1", headers=headers,
    )
    kept = revision.get("context") if isinstance(revision.get("context"), dict) else {}
    assert kept.get("report_filename") == original_name
    del affaire, frozen_name


def test_other_correction_reason_requires_written_detail(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    essai = _create_essai(headers, intervention["uid"], "WE", {"w_moyen": 9.9})
    report_id = f"ESSAI:{essai['uid']}"
    status, _submitted, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
        "action": "submit",
        "status": "À valider",
    })
    assert status == 200, raw[:300]
    status, _refused, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
        "action": "correction_requested",
        "comment": "",
        "correction_reasons": ["other"],
    })
    assert status == 400, raw[:300]
