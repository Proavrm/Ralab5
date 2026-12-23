"""DOC01 finalisation : soumission signée, atomicité, réviseur, audit, A80."""
from __future__ import annotations

import json
import threading

import psycopg

from tests.doc01_signature_fixture import (
    TEST_PIN,
    current_user,
    ensure_pin,
    login_as,
    signed_corrections,
    signed_submit,
)
from tests.norme_association_fixture import ensure_principal_association
from tests.postgres_isolation import activate_disposable_postgres
from tests.test_essai_lifecycle import _context
from tests.test_postgres_operational import _http, _url
from tests.test_postgres_phase7c import _login_headers, _post

DOC01_DB = "ralab5_beta_tmp_doc01_final"


def _activate(monkeypatch):
    activate_disposable_postgres(monkeypatch, auth=True, database=DOC01_DB)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)


def _create_pmt(headers, intervention_id, label="PMT DOC01"):
    ensure_principal_association("PMT")
    status, feuille, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention_id,
        "code_feuille": "PMT",
        "label": label,
        "date_feuille": "2099-01-04",
        "operateur": "ZZ-BETA",
    })
    assert status == 201, raw[:400]
    uid = feuille["uid"]
    status, _saved, raw = _http(
        "PUT", f"/api/feuilles-terrain/{uid}", headers=headers,
        body=json.dumps({
            "payload": {
                "meta": {
                    "date_essai": "2099-01-04",
                    "observations": "Observation initiale",
                    "description_visuelle": "Surface homogène",
                    "produit_controle": "BB 6",
                    "ftp_identifiant": "FTP-TEST",
                    "criteres": {"pmt_min_mm": "0.6"},
                    "conclusion_courte": "Conforme",
                },
                "points_rows": [{
                    "point": "P1",
                    "profondeur_macrotexture_mm": 0.72,
                    "pmt_saisie_mm": "0,72",
                    "acquisition": "pmt_directe",
                }],
            },
            "date_feuille": "2099-01-04",
            "operateur": "ZZ-BETA",
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:500]
    return uid


def _pg_row(sql, params=()):
    with psycopg.connect(_url()) as connection:
        connection.execute("SET default_transaction_read_only = on")
        row = connection.execute(sql, params).fetchone()
        return row


def test_unsigned_submit_and_corrections_are_refused(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    uid = _create_pmt(headers, intervention["uid"])
    report = f"PMT:{uid}"
    status, _refused, raw = _post(f"/api/rapports/validation/{report}/status", headers, {
        "action": "submit", "status": "À valider",
    })
    assert status == 409, raw[:400]
    assert _pg_row("SELECT lifecycle_status FROM core.feuilles_terrain WHERE id = %s", (uid,))[0] in {"", "Brouillon", None}
    signed_submit(headers, report)
    status, _asked, raw = _post(f"/api/rapports/validation/{report}/status", headers, {
        "action": "correction_requested",
        "comment": "Revoir P1",
        "correction_reasons": ["data_entry_error"],
    })
    assert status == 200, raw[:400]
    status, _refused_done, raw = _post(f"/api/rapports/validation/{report}/status", headers, {
        "action": "corrections_done", "comment": "sans signature",
    })
    assert status == 409, raw[:400]
    assert _pg_row("SELECT lifecycle_status FROM core.feuilles_terrain WHERE id = %s", (uid,))[0] == "Correction demandée"


def test_full_correction_circuit_keeps_index_and_signatures(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    uid = _create_pmt(headers, intervention["uid"], "PMT correction")
    report = f"PMT:{uid}"
    signed_submit(headers, report)
    working = int(_pg_row("SELECT working_revision FROM core.feuilles_terrain WHERE id = %s", (uid,))[0] or 1)
    status, feuille, raw = _http("GET", f"/api/feuilles-terrain/{uid}", headers=headers)
    realisation_before = feuille["payload"]["document_signatures"]["applicable"]["realisation"]
    redaction_before = feuille["payload"]["document_signatures"]["applicable"]["redaction"]
    assert realisation_before and redaction_before
    status, _asked, raw = _post(f"/api/rapports/validation/{report}/status", headers, {
        "action": "correction_requested",
        "comment": "Corriger la mesure P1",
        "correction_reasons": ["data_entry_error"],
    })
    assert status == 200, raw[:400]
    payload = feuille["payload"]
    point_id = payload["points_rows"][0]["id"]
    payload["points_rows"][0]["profondeur_macrotexture_mm"] = 0.81
    payload["points_rows"][0]["pmt_saisie_mm"] = "0,81"
    payload["meta"]["observations"] = "Observation corrigée"
    payload["meta"]["description_visuelle"] = "Surface reprise"
    payload["meta"]["produit_controle"] = "BB 6 corrigé"
    payload["meta"]["ftp_identifiant"] = "FTP-TEST-2"
    payload["meta"]["conclusion_courte"] = "Conforme après correction"
    payload["meta"]["date_essai"] = "2099-01-05"
    payload["meta"]["heure_debut_reelle"] = "08:30"
    payload["meta"]["criteres"] = {"pmt_min_mm": "0.7"}
    status, _saved, raw = _http(
        "PUT", f"/api/feuilles-terrain/{uid}", headers=headers,
        body=json.dumps({"payload": payload, "date_feuille": "2099-01-05", "operateur": "ZZ-BETA"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:500]
    status, history, raw = _http("GET", f"/api/rapports/validation/{report}/revisions", headers=headers)
    edits = [item for item in history.get("events") or [] if item.get("event_type") == "documentary_edit"]
    assert edits, raw[:400]
    details = edits[-1].get("details") or {}
    assert details.get("actor_email")
    assert details.get("working_revision") == working
    assert details.get("correction") is True
    fields = {item["field"] for item in details.get("changes") or []}
    assert any(str(point_id) in field for field in fields)
    assert any("observations" in field or "date" in field or "heure" in field for field in fields)
    signed_corrections(headers, report, reply="Mesure reprise")
    status, after, raw = _http("GET", f"/api/feuilles-terrain/{uid}", headers=headers)
    assert after.get("lifecycle_status") == "À valider"
    assert int(after.get("working_revision") or 1) == working
    applicable = after["payload"]["document_signatures"]["applicable"]
    assert applicable["realisation"][0]["email"] == realisation_before[0]["email"]
    assert applicable["redaction"]
    events = [item.get("event_type") for item in history.get("events") or []]
    status, history, raw = _http("GET", f"/api/rapports/validation/{report}/revisions", headers=headers)
    events = [item.get("event_type") for item in history.get("events") or []]
    assert events.count("signature_realisation") == 1
    assert events.count("signature_redaction") >= 2
    assert after.get("technician_reply") == "Mesure reprise" or after["payload"].get("technician_reply") == "Mesure reprise"


def test_signatures_and_writes_are_refused_after_submit(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    uid = _create_pmt(headers, intervention["uid"], "PMT lock")
    report = f"PMT:{uid}"
    signed_submit(headers, report)
    me = current_user(headers)
    for responsibility in ("realisation", "redaction"):
        status, _refused, raw = _post(
            f"/api/rapports/validation/{report}/signatures",
            headers,
            {"responsibility": responsibility, "pin": TEST_PIN, "identity_email": me["email"]},
        )
        assert status == 409, raw[:400]
    status, _redacteur, raw = _http(
        "PUT", f"/api/rapports/validation/{report}/redacteur", headers=headers,
        body=json.dumps({"email": me["email"]}).encode(),
        content_type="application/json",
    )
    assert status == 409, raw[:300]
    status, feuille, raw = _http("GET", f"/api/feuilles-terrain/{uid}", headers=headers)
    payload = feuille["payload"]
    payload["meta"]["observations"] = "Interdit"
    payload["meta"]["ftp_identifiant"] = "FTP-INTERDIT"
    payload["meta"]["criteres"] = {"pmt_min_mm": "0.9"}
    payload["points_rows"][0]["profondeur_macrotexture_mm"] = 1.11
    status, _denied, raw = _http(
        "PUT", f"/api/feuilles-terrain/{uid}", headers=headers,
        body=json.dumps({"payload": payload, "date_feuille": "2099-01-04"}).encode(),
        content_type="application/json",
    )
    assert status == 409, raw[:300]
    assert _pg_row("SELECT statut, lifecycle_status FROM core.feuilles_terrain WHERE id = %s", (uid,))[1] == "À valider"


def test_revision_with_distinct_reviser_and_a80_freeze(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    affaire, _demande, _campaign, intervention = _context(headers)
    uid = _create_pmt(headers, intervention["uid"], "PMT revision")
    report = f"PMT:{uid}"
    signed_submit(headers, report)
    me = current_user(headers)
    status, validated, raw = _post(
        f"/api/rapports/validation/{report}/signatures",
        headers,
        {"responsibility": "validation", "pin": TEST_PIN, "identity_email": me["email"]},
    )
    assert status == 200, raw[:500]
    status, issued, raw = _post(f"/api/rapports/validation/{report}/issue", headers, {"comment": "émission DOC01"})
    assert status == 200, raw[:400]
    status, revision, raw = _http("GET", f"/api/rapports/validation/{report}/revisions/1", headers=headers)
    context = revision.get("context") if isinstance(revision.get("context"), dict) else {}
    assert context.get("affaire_nge") is not None
    assert context.get("report_filename")
    assert "Ind01" in str(context.get("report_filename"))
    frozen_name = context.get("report_filename")
    frozen_nge = context.get("affaire_nge")
    frozen_chantier = context.get("chantier")
    signatures = ((revision.get("payload") or {}).get("payload") or {}).get("document_signatures") or {}
    validation_sign = ((signatures.get("applicable") or {}).get("validation") or [{}])[0]
    assert validation_sign.get("signature_display_name")
    assert validation_sign.get("signed_at")
    with psycopg.connect(_url()) as connection:
        connection.execute(
            "UPDATE core.affaires_rst SET chantier = %s WHERE id = %s",
            ("Chantier modifié après validation", int(affaire["uid"])),
        )
        connection.commit()
    status, revision_again, raw = _http("GET", f"/api/rapports/validation/{report}/revisions/1", headers=headers)
    kept = revision_again.get("context") if isinstance(revision_again.get("context"), dict) else {}
    assert kept.get("report_filename") == frozen_name
    assert kept.get("affaire_nge") == frozen_nge
    assert kept.get("chantier") == frozen_chantier
    status, live, raw = _http("GET", f"/api/feuilles-terrain/{uid}", headers=headers)
    assert status == 200, raw[:300]
    assert live.get("report_filename") == frozen_name

    reviser = "zz-doc01-reviseur@nge.fr"
    role = _pg_row("SELECT role_code FROM security.roles ORDER BY role_code LIMIT 1")[0]
    lab = _pg_row("SELECT service_code FROM security.users WHERE lower(email) = lower(%s)", (me["email"],))[0]
    with psycopg.connect(_url()) as connection:
        connection.execute(
            """
            INSERT INTO security.users (email, display_name, role_code, service_code, is_active, employment_level_code)
            VALUES (%s, 'Réviseur DOC01', %s, %s, 1, 'referent_scientifique_technique')
            ON CONFLICT (email) DO NOTHING
            """,
            (reviser, role, lab),
        )
        connection.commit()
    status, created, raw = _post(f"/api/rapports/validation/{report}/status", headers, {
        "action": "revision_requested",
        "comment": "Erreur constatée après émission",
        "correction_reasons": ["error_after_validation"],
        "reviser_email": reviser,
        "reviser_name": "Réviseur DOC01",
    })
    assert status == 200, raw[:400]
    assert created.get("status") == "Brouillon"
    assert int(created.get("working_revision") or 0) == 2
    status, current, raw = _http("GET", f"/api/feuilles-terrain/{uid}", headers=headers)
    assert current["payload"]["redacteur"]["email"] == reviser
    assert current["payload"]["redacteur"]["role"] == "reviseur"
    assert current["payload"].get("redacteur_precedent", {}).get("email") == me["email"].lower()
    assert current["payload"]["document_signatures"]["applicable"]["realisation"]
    reviser_headers, _ = login_as(reviser)
    ensure_pin(reviser_headers)
    status, revised, raw = _post(
        f"/api/rapports/validation/{report}/signatures",
        reviser_headers,
        {"responsibility": "redaction", "pin": TEST_PIN, "identity_email": reviser},
    )
    assert status == 200, raw[:500]
    assert "réviseur" in str(revised.get("signature", {}).get("declaration") or revised.get("signature") or "").lower() or revised.get("submitted") is True
    status, after, raw = _http("GET", f"/api/feuilles-terrain/{uid}", headers=headers)
    redaction = after["payload"]["document_signatures"]["applicable"]["redaction"]
    assert redaction and redaction[0]["email"] == reviser
    status, history, raw = _http("GET", f"/api/rapports/validation/{report}/revisions", headers=headers)
    stored = next(item for item in history["events"] if item.get("event_type") == "signature_redaction" and (item.get("details") or {}).get("signature", {}).get("email") == reviser)
    assert stored["details"]["signature"].get("role") == "reviseur"
    assert stored["details"]["signature"].get("signature_display_name")
    assert stored["details"]["signature"].get("signed_at")


def test_transaction_failures_leave_no_partial_submit(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    uid = _create_pmt(headers, intervention["uid"], "PMT tx")
    report = f"PMT:{uid}"
    ensure_pin(headers)
    me = current_user(headers)
    signed_submit  # keep import used by other tests
    from tests.doc01_signature_fixture import _align_document_lab, _ensure_operator

    _align_document_lab(headers, report)
    _ensure_operator(headers, report)
    _http(
        "PUT", f"/api/rapports/validation/{report}/redacteur", headers=headers,
        body=json.dumps({"email": me["email"]}).encode(),
        content_type="application/json",
    )
    status, _bad_pin, raw = _post(
        f"/api/rapports/validation/{report}/signatures",
        headers,
        {"responsibility": "realisation", "pin": "000000", "identity_email": me["email"]},
    )
    assert status == 403, raw[:300]
    assert _pg_row("SELECT lifecycle_status FROM core.feuilles_terrain WHERE id = %s", (uid,))[0] in {"", "Brouillon", None}
    status, realised, raw = _post(
        f"/api/rapports/validation/{report}/signatures",
        headers,
        {"responsibility": "realisation", "pin": TEST_PIN, "identity_email": me["email"]},
    )
    assert status == 200, raw[:400]

    def boom(*_args, **_kwargs):
        raise RuntimeError("échec de soumission simulé")

    from app.services.essai_lifecycle import set_preparing_status as original_submit

    monkeypatch.setattr("app.services.essai_lifecycle.set_preparing_status", boom)
    try:
        status, _failed, raw = _post(
            f"/api/rapports/validation/{report}/signatures",
            headers,
            {"responsibility": "redaction", "pin": TEST_PIN, "identity_email": me["email"]},
        )
        assert status >= 500, raw[:300]
    except RuntimeError as exc:
        assert "échec de soumission simulé" in str(exc)
    assert _pg_row("SELECT lifecycle_status FROM core.feuilles_terrain WHERE id = %s", (uid,))[0] in {"", "Brouillon", None}
    events = _pg_row(
        "SELECT count(*) FROM core.essai_events WHERE subject_kind = 'feuille' AND subject_id = %s AND event_type = 'signature_redaction'",
        (uid,),
    )[0]
    assert int(events) == 0

    monkeypatch.setattr("app.services.essai_lifecycle.set_preparing_status", original_submit)
    status, feuille, raw = _http("GET", f"/api/feuilles-terrain/{uid}", headers=headers)
    generation = int(feuille.get("write_generation") or 1)
    payload = feuille["payload"]
    payload["meta"]["observations"] = "Modifié avant confirmation"
    status, saved, raw = _http(
        "PUT", f"/api/feuilles-terrain/{uid}", headers=headers,
        body=json.dumps({"payload": payload, "date_feuille": "2099-01-04"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    status, _stale, raw = _post(
        f"/api/rapports/validation/{report}/signatures",
        headers,
        {
            "responsibility": "redaction",
            "pin": TEST_PIN,
            "identity_email": me["email"],
            "write_generation": generation,
        },
    )
    assert status == 409, raw[:400]


def test_concurrent_submit_and_revision_requests(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    uid = _create_pmt(headers, intervention["uid"], "PMT concurrent")
    report = f"PMT:{uid}"
    signed_submit(headers, report)
    results = []

    def submit_again():
        results.append(_post(f"/api/rapports/validation/{report}/status", headers, {
            "action": "submit", "status": "À valider",
        })[0])

    threads = [threading.Thread(target=submit_again) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results == [409, 409]
    assert _pg_row("SELECT lifecycle_status FROM core.feuilles_terrain WHERE id = %s", (uid,))[0] == "À valider"

    me = current_user(headers)
    status, _validated, raw = _post(
        f"/api/rapports/validation/{report}/signatures",
        headers,
        {"responsibility": "validation", "pin": TEST_PIN, "identity_email": me["email"]},
    )
    assert status == 200, raw[:400]
    revision_results = []

    def create_revision():
        revision_results.append(_post(f"/api/rapports/validation/{report}/status", headers, {
            "action": "revision_requested",
            "comment": "Révision concurrente",
        })[0])

    threads = [threading.Thread(target=create_revision) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(revision_results) == [200, 409]
    assert int(_pg_row("SELECT working_revision FROM core.feuilles_terrain WHERE id = %s", (uid,))[0]) == 2
    assert int(_pg_row("SELECT count(*) FROM core.essai_revisions WHERE subject_kind = 'feuille' AND subject_id = %s", (uid,))[0]) == 1


def test_concurrent_validation_and_correction(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    uid = _create_pmt(headers, intervention["uid"], "PMT decision")
    report = f"PMT:{uid}"
    signed_submit(headers, report)
    me = current_user(headers)
    outcomes = []

    def validate():
        outcomes.append(("validate", _post(
            f"/api/rapports/validation/{report}/signatures",
            headers,
            {"responsibility": "validation", "pin": TEST_PIN, "identity_email": me["email"]},
        )[0]))

    def correct():
        outcomes.append(("correct", _post(f"/api/rapports/validation/{report}/status", headers, {
            "action": "correction_requested",
            "comment": "Correction concurrente",
            "correction_reasons": ["data_entry_error"],
        })[0]))

    threads = [threading.Thread(target=validate), threading.Thread(target=correct)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    statuses = {item[0]: item[1] for item in outcomes}
    assert 200 in statuses.values()
    final = _pg_row("SELECT lifecycle_status FROM core.feuilles_terrain WHERE id = %s", (uid,))[0]
    assert final in {"Validé technique", "Correction demandée"}
    revisions = int(_pg_row("SELECT count(*) FROM core.essai_revisions WHERE subject_kind = 'feuille' AND subject_id = %s", (uid,))[0])
    if final == "Validé technique":
        assert revisions == 1
    else:
        assert revisions == 0


def test_competence_situation_covers_existing_cases(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    me = current_user(headers)
    status, unevaluated, raw = _http(
        "GET",
        "/api/qualite/competency-situation",
        headers=headers,
        query={"method": "PMT", "on_date": "2099-01-04", "email": me["email"], "evaluation_scope": "reelle"},
    )
    assert status == 200, raw[:400]
    assert unevaluated.get("operators")
    status, undated, raw = _http(
        "GET",
        "/api/qualite/competency-situation",
        headers=headers,
        query={"method": "PMT", "email": me["email"], "evaluation_scope": "non_datee"},
    )
    assert status == 200, raw[:400]
    _affaire, _demande, _campaign, intervention = _context(headers)
    uid = _create_pmt(headers, intervention["uid"], "PMT competence")
    report = f"PMT:{uid}"
    ensure_pin(headers)
    from tests.doc01_signature_fixture import _align_document_lab, _ensure_operator

    _align_document_lab(headers, report)
    _ensure_operator(headers, report)
    _http(
        "PUT", f"/api/rapports/validation/{report}/redacteur", headers=headers,
        body=json.dumps({"email": me["email"]}).encode(),
        content_type="application/json",
    )
    status, _realised, raw = _post(
        f"/api/rapports/validation/{report}/signatures",
        headers,
        {"responsibility": "realisation", "pin": TEST_PIN, "identity_email": me["email"]},
    )
    assert status == 200, raw[:400]
    status, submitted, raw = _post(
        f"/api/rapports/validation/{report}/signatures",
        headers,
        {
            "responsibility": "redaction",
            "pin": TEST_PIN,
            "identity_email": me["email"],
            "competence_ack": "Avertissement de compétence confirmé pour la recette DOC01.",
        },
    )
    assert status == 200, raw[:400]
    status, history, raw = _http("GET", f"/api/rapports/validation/{report}/revisions", headers=headers)
    assert any(item.get("event_type") == "competence_ack" for item in history.get("events") or [])
    del undated


def test_event_failure_and_double_signature_leave_no_partial_state(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    uid = _create_pmt(headers, intervention["uid"], "PMT events")
    report = f"PMT:{uid}"
    ensure_pin(headers)
    me = current_user(headers)
    from tests.doc01_signature_fixture import _align_document_lab, _ensure_operator

    _align_document_lab(headers, report)
    _ensure_operator(headers, report)
    status, _designated, raw = _http(
        "PUT", f"/api/rapports/validation/{report}/redacteur", headers=headers,
        body=json.dumps({"email": me["email"]}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, _realised, raw = _post(
        f"/api/rapports/validation/{report}/signatures",
        headers,
        {"responsibility": "realisation", "pin": TEST_PIN, "identity_email": me["email"]},
    )
    assert status == 200, raw[:400]

    original_insert = __import__("app.services.document_signature_flow", fromlist=["_insert_event"])._insert_event

    def fail_signature_event(*args, **kwargs):
        if kwargs.get("event_type") == "signature_redaction" or (len(args) > 3 and args[3] == "signature_redaction"):
            raise RuntimeError("échec d'enregistrement d'événement simulé")
        return original_insert(*args, **kwargs)

    monkeypatch.setattr("app.services.document_signature_flow._insert_event", fail_signature_event)
    try:
        status, _failed, raw = _post(
            f"/api/rapports/validation/{report}/signatures",
            headers,
            {"responsibility": "redaction", "pin": TEST_PIN, "identity_email": me["email"]},
        )
        assert status >= 500, raw[:300]
    except RuntimeError as exc:
        assert "événement simulé" in str(exc)
    assert _pg_row("SELECT lifecycle_status FROM core.feuilles_terrain WHERE id = %s", (uid,))[0] in {"", "Brouillon", None}
    assert int(_pg_row(
        "SELECT count(*) FROM core.essai_events WHERE subject_kind = 'feuille' AND subject_id = %s AND event_type = 'signature_redaction'",
        (uid,),
    )[0]) == 0

    monkeypatch.setattr("app.services.document_signature_flow._insert_event", original_insert)
    results = []

    def sign_twice():
        try:
            results.append(_post(
                f"/api/rapports/validation/{report}/signatures",
                headers,
                {"responsibility": "redaction", "pin": TEST_PIN, "identity_email": me["email"]},
            )[0])
        except Exception:
            results.append(500)

    threads = [threading.Thread(target=sign_twice) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert 200 in results
    assert results.count(200) == 1
    assert _pg_row("SELECT lifecycle_status FROM core.feuilles_terrain WHERE id = %s", (uid,))[0] == "À valider"
    assert int(_pg_row(
        "SELECT count(*) FROM core.essai_events WHERE subject_kind = 'feuille' AND subject_id = %s AND event_type = 'signature_redaction'",
        (uid,),
    )[0]) == 1
    assert int(_pg_row(
        "SELECT count(*) FROM core.essai_revisions WHERE subject_kind = 'feuille' AND subject_id = %s",
        (uid,),
    )[0]) == 0
