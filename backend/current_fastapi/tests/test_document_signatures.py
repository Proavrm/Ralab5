"""Règles pures du PIN et des signatures, sans base et sans secret en clair."""
import json

import psycopg
import pytest

from app.services.document_signatures import (
    applicable_signatures,
    content_hashes,
    invalidated_responsibilities,
    missing_prior_signature,
    official_operator_emails,
    reset_matches_proxy_identity,
    signer_in_scope,
)
from app.services.preview_signature_store import clear_preview_pins, read_preview_pin, store_preview_pin
from app.services.signature_pin import hash_pin, pin_is_acceptable, pin_matches


def test_pin_is_hashed_and_not_recoverable():
    salt, digest = hash_pin("1234")
    assert salt != "1234"
    assert digest != "1234"
    assert "1234" not in digest
    assert pin_matches("1234", salt, digest)
    assert not pin_matches("9999", salt, digest)
    assert not pin_is_acceptable("12")
    assert not pin_is_acceptable("abcd")


def test_technical_change_renews_every_signature():
    original = content_hashes({"points_rows": [{"point": "1", "profondeur_macrotexture_mm": 0.6}], "meta": {"conclusion_courte": "OK"}})
    changed = content_hashes({"points_rows": [{"point": "1", "profondeur_macrotexture_mm": 0.7}], "meta": {"conclusion_courte": "OK"}})
    assert invalidated_responsibilities(original, changed) == {"realisation", "redaction", "validation"}


def test_editorial_change_keeps_the_realisation_signature():
    original = content_hashes({"points_rows": [{"point": "1"}], "meta": {"conclusion_courte": "A"}})
    changed = content_hashes({"points_rows": [{"point": "1"}], "meta": {"conclusion_courte": "B"}})
    assert invalidated_responsibilities(original, changed) == {"redaction", "validation"}
    record = {"responsibility": "realisation", "email": "tech@nge.fr", "hashes": original}
    assert applicable_signatures([record], changed)["realisation"]


def test_scope_follows_the_laboratory_and_not_a_single_region():
    assert signer_in_scope("own_lab", "SP", "SP")
    assert not signer_in_scope("own_lab", "SP", "LC")
    assert signer_in_scope("all_regions", "SP", "LC")
    assert not signer_in_scope("own_lab", "", "SP")


def test_later_profile_is_not_part_of_the_stored_signature():
    stored = {
        "responsibility": "validation",
        "email": "val@nge.fr",
        "signature_display_name": "Ancien nom",
        "signature_image_data": "data:image/png;base64,AAAA",
        "hashes": content_hashes({"points_rows": []}),
    }
    shown = applicable_signatures([stored], stored["hashes"])["validation"][0]
    assert shown["signature_display_name"] == "Ancien nom"
    assert shown["signature_image_data"].startswith("data:image/")


def test_preview_signature_does_not_count_as_official():
    hashes = content_hashes({"points_rows": [{"point": "1"}]})
    trial = {"responsibility": "realisation", "email": "tech@nge.fr", "hashes": hashes, "preview": True}
    official = applicable_signatures([trial], hashes)
    assert official["realisation"] == []
    assert applicable_signatures([trial], hashes, preview=True)["realisation"]


def test_signature_order_requires_realisation_then_redaction():
    assert missing_prior_signature("redaction", {"realisation": []})
    assert not missing_prior_signature("redaction", {"realisation": [{"email": "tech@nge.fr"}]})
    assert missing_prior_signature("validation", {"realisation": [{"email": "tech@nge.fr"}], "redaction": []}, "red@nge.fr")
    applicable = {
        "realisation": [{"email": "tech@nge.fr"}],
        "redaction": [{"email": "red@nge.fr"}],
    }
    assert not missing_prior_signature("validation", applicable, "red@nge.fr")
    assert missing_prior_signature("validation", applicable, "")


def test_model_change_renews_redaction_and_keeps_realisation():
    before = content_hashes({"presentation_model": "actuel", "points_rows": [{"point": "1"}]})
    after = content_hashes({"presentation_model": "concept03", "points_rows": [{"point": "1"}]})
    changed = invalidated_responsibilities(before, after)
    assert "realisation" not in changed
    assert changed == {"redaction", "validation"}


def test_revision_keeps_the_model_stored_on_the_working_copy():
    from app.services.essai_lifecycle import merge_lifecycle_payload_fields, resolved_presentation_model

    assert resolved_presentation_model("", {"presentation_model": "concept03"}) == "concept03"
    assert resolved_presentation_model("actuel", {"presentation_model": "concept03"}) == "actuel"
    assert resolved_presentation_model("", {}) == ""
    kept = merge_lifecycle_payload_fields({"points_rows": []}, {"presentation_model": "concept03", "points_rows": []})
    assert kept["presentation_model"] == "concept03"
    replaced = merge_lifecycle_payload_fields(
        {"presentation_model": "actuel", "points_rows": []},
        {"presentation_model": "concept03"},
    )
    assert replaced["presentation_model"] == "actuel"


def test_historical_name_and_external_are_not_official_operators():
    payload = {"meta": {"operateur_identites": [
        {"display_name": "Sylvain LHOPITAL", "email": "", "source": "historique"},
        {"display_name": "Entreprise X", "email": "", "source": "externe"},
        {"display_name": "Ada", "email": "ada@nge.fr", "source": "officiel"},
        {"display_name": "Berthe", "email": "berthe@nge.fr"},
        {"display_name": "Doublon", "email": "ada@nge.fr", "source": "officiel"},
    ]}}
    assert official_operator_emails(payload) == {"ada@nge.fr", "berthe@nge.fr"}


def test_proxy_reset_must_match_the_existing_identity():
    assert reset_matches_proxy_identity(auth_mode="proxy", proxy_identity="ada@nge.fr", email="ada@nge.fr")
    assert not reset_matches_proxy_identity(auth_mode="proxy", proxy_identity="autre@nge.fr", email="ada@nge.fr")
    assert reset_matches_proxy_identity(auth_mode="passwordless", proxy_identity="", email="ada@nge.fr")
    assert reset_matches_proxy_identity(auth_mode="access_key", proxy_identity="", email="ada@nge.fr")


def test_preview_pin_stays_outside_the_real_account():
    clear_preview_pins()
    store_preview_pin("admin@nge.fr", "ada@nge.fr", "sel", "empreinte")
    assert read_preview_pin("admin@nge.fr", "ada@nge.fr")["signature_pin_hash"] == "empreinte"
    assert read_preview_pin("ada@nge.fr", "ada@nge.fr") is None
    clear_preview_pins()


def test_signature_flow_on_an_isolated_sheet(monkeypatch):
    from api.auth import authorizations_for_user
    from app.services.document_signatures import signer_in_scope
    from tests.test_essai_lifecycle import _context, _postgres
    from tests.test_postgres_operational import _http, _pg, _url
    from tests.test_postgres_phase7c import _login_headers, _post

    _postgres(monkeypatch)
    email = _pg(
        """
        SELECT email FROM security.users
        WHERE is_active = 1 AND employment_level_code = 'referent_scientifique_technique'
        ORDER BY email LIMIT 1
        """
    )[0]
    service = _pg("SELECT service_code FROM security.users WHERE email = %s", (email,))[0]
    resolved = authorizations_for_user({"sub": email})
    with psycopg.connect(_url()) as connection:
        labs = [row[0] for row in connection.execute("SELECT code FROM core.laboratoires ORDER BY code")]
    role_code = _pg("SELECT role_code FROM security.roles ORDER BY role_code LIMIT 1")[0]
    lab = next((
        code for code in labs
        if signer_in_scope(resolved.get("scope_code") or "", service, code, full_control=bool(resolved.get("full_control")))
    ), "")
    assert lab, "aucun laboratoire du périmètre du référent de test"
    headers = _login_headers()
    status, pin_body, raw = _http(
        "POST", "/api/auth/signature-pin", headers=headers,
        body=json.dumps({
            "identity_email": email,
            "pin": "2468",
            "pin_confirmation": "2468",
            "reset": True,
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    assert "2468" not in json.dumps(pin_body)
    status, changed, raw = _http(
        "POST", "/api/auth/signature-pin", headers=headers,
        body=json.dumps({
            "identity_email": email,
            "pin": "1357",
            "pin_confirmation": "1357",
            "current_pin": "2468",
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, _reset, raw = _http(
        "POST", "/api/auth/signature-pin", headers=headers,
        body=json.dumps({
            "identity_email": email,
            "pin": "2468",
            "pin_confirmation": "2468",
            "reset": True,
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    with psycopg.connect(_url()) as connection:
        connection.execute(
            """
            INSERT INTO security.user_profile_details (
                user_email, signature_display_name, signature_role_title, signature_image_data
            ) VALUES (%s, 'Nom figé', 'Technicien essai', 'data:image/png;base64,AAAA')
            ON CONFLICT (user_email) DO UPDATE
            SET signature_display_name = EXCLUDED.signature_display_name,
                signature_role_title = EXCLUDED.signature_role_title,
                signature_image_data = EXCLUDED.signature_image_data
            """,
            (email,),
        )
        connection.commit()
    _affaire, demande, _campaign, intervention = _context(headers)
    with psycopg.connect(_url()) as connection:
        connection.execute("UPDATE core.demandes SET labo_code = %s WHERE id = %s", (lab, int(demande["uid"])))
        connection.commit()
    status, feuille, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "PMT",
        "label": "Signature",
        "date_feuille": "2099-01-04",
        "operateur": "ZZ-BETA",
        "payload": {"meta": {"conclusion_courte": "A"}, "points_rows": [{"point": "P1", "profondeur_macrotexture_mm": 0.6}]},
    })
    assert status == 201, raw[:400]
    report = f"PMT:{feuille['uid']}"

    def sign(pin, responsibility="realisation", identity=email, auth=headers):
        return _http(
            "POST", f"/api/rapports/validation/{report}/signatures", headers=auth,
            body=json.dumps({"responsibility": responsibility, "pin": pin, "identity_email": identity}).encode(),
            content_type="application/json",
        )

    status, _wrong, raw = sign("0000")
    assert status == 403, raw[:300]
    status, _other, raw = sign("2468", identity="autre@nge.fr")
    assert status == 403, raw[:300]
    status, signed, raw = sign("2468")
    assert status == 200, raw[:500]
    assert signed["signature"]["signature_display_name"] == "Nom figé"
    status, _again, raw = sign("2468")
    assert status == 409, raw[:300]
    with psycopg.connect(_url()) as connection:
        connection.execute(
            "UPDATE security.user_profile_details SET signature_display_name = 'Nom modifié' WHERE user_email = %s",
            (email,),
        )
        connection.commit()
    status, loaded, raw = _http("GET", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers)
    assert status == 200, raw[:300]
    realisation = loaded["payload"]["document_signatures"]["applicable"]["realisation"]
    assert realisation[0]["signature_display_name"] == "Nom figé"
    status, history, raw = _http("GET", f"/api/rapports/validation/{report}/revisions", headers=headers)
    frozen = next(item for item in history["events"] if item.get("event_type") == "signature_realisation")
    assert frozen["details"]["signature"]["signature_display_name"] == "Nom figé"
    assert realisation[0]["signature_image_data"].startswith("data:image/")
    assert loaded["payload"]["document_signatures"]["visa_kind"] == "visa_graphique"
    editorial = json.loads(json.dumps(loaded["payload"]))
    editorial.pop("document_signatures", None)
    editorial.setdefault("meta", {})["conclusion_courte"] = "B"
    status, _saved, raw = _http(
        "PUT", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers,
        body=json.dumps({"payload": editorial}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, edited, raw = _http("GET", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers)
    assert edited["payload"]["document_signatures"]["applicable"]["realisation"], raw[:500]
    assert not edited["payload"]["document_signatures"]["applicable"]["redaction"]
    measured_body = json.loads(json.dumps(edited["payload"]))
    measured_body.pop("document_signatures", None)
    rows = measured_body.get("points_rows") if isinstance(measured_body.get("points_rows"), list) else []
    if rows:
        rows[0]["profondeur_macrotexture_mm"] = 0.7
    else:
        measured_body["points_rows"] = [{"point": "P1", "profondeur_macrotexture_mm": 0.7}]
    status, _measured, raw = _http(
        "PUT", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers,
        body=json.dumps({"payload": measured_body}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, measured, raw = _http("GET", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers)
    assert not measured["payload"]["document_signatures"]["applicable"]["realisation"]
    status, history, raw = _http("GET", f"/api/rapports/validation/{report}/revisions", headers=headers)
    assert any(item.get("event_type") == "signature_realisation" for item in history["events"]), raw[:300]
    status, signed_again, raw = sign("2468")
    assert status == 200, raw[:400]
    colleague = f"zz-operateur-{feuille['uid']}@nge.fr"
    with psycopg.connect(_url()) as connection:
        connection.execute(
            """
            INSERT INTO security.users (email, display_name, role_code, service_code, is_active, employment_level_code)
            VALUES (%s, 'Second opérateur', %s, %s, 1, 'technicien_laboratoire')
            ON CONFLICT (email) DO NOTHING
            """,
            (colleague, role_code, lab),
        )
        connection.commit()
    status, colleague_login, raw = _http(
        "POST", "/api/auth/login",
        body=json.dumps({"identifier": colleague}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    colleague_headers = {"authorization": f"Bearer {colleague_login['token']}"}
    status, _colleague_pin, raw = _http(
        "POST", "/api/auth/signature-pin", headers=colleague_headers,
        body=json.dumps({"identity_email": colleague, "pin": "8642", "pin_confirmation": "8642", "reset": True}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, _colleague_signed, raw = sign("8642", "realisation", colleague, colleague_headers)
    assert status == 200, raw[:400]
    status, both, raw = _http("GET", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers)
    assert len(both["payload"]["document_signatures"]["applicable"]["realisation"]) == 2, raw[:400]
    status, designated, raw = _http(
        "PUT", f"/api/rapports/validation/{report}/redacteur", headers=headers,
        body=json.dumps({"email": email}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, redacted, raw = sign("2468", "redaction")
    assert status == 200, raw[:400]
    status, validated, raw = sign("2468", "validation")
    assert status == 200, raw[:500]
    assert validated.get("status") == "Validé technique"
    status, revision, raw = _http(
        "GET", f"/api/rapports/validation/{report}/revisions/{validated['revision_no']}", headers=headers,
    )
    assert status == 200, raw[:300]
    stored = json.dumps(revision, ensure_ascii=False)
    assert "data:image/png;base64,AAAA" in stored
    assert revision["payload"]["payload"]["document_signatures"]["applicable"]["validation"]
    status, issued, raw = _http(
        "POST", f"/api/rapports/validation/{report}/issue", headers=headers,
        body=json.dumps({"comment": "émission"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    status, after_issue, raw = _http("GET", f"/api/rapports/validation/{report}/revisions", headers=headers)
    assert sum(1 for item in after_issue["events"] if item.get("event_type") == "signature_validation") == 1
    assert any(item.get("event_type") == "issue" for item in after_issue["events"])
    outsider = f"zz-hors-perimetre-{feuille['uid']}@nge.fr"
    other_lab = next(code for code in labs if code != lab)
    with psycopg.connect(_url()) as connection:
        connection.execute(
            """
            INSERT INTO security.users (email, display_name, role_code, service_code, is_active, employment_level_code)
            VALUES (%s, 'Hors périmètre', %s, %s, 1, 'chef_section_laboratoire')
            ON CONFLICT (email) DO NOTHING
            """,
            (outsider, role_code, other_lab),
        )
        connection.commit()
    status, login, raw = _http(
        "POST", "/api/auth/login",
        body=json.dumps({"identifier": outsider}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    outside_headers = {"authorization": f"Bearer {login['token']}"}
    status, _pin, raw = _http(
        "POST", "/api/auth/signature-pin", headers=outside_headers,
        body=json.dumps({"identity_email": outsider, "pin": "9753", "pin_confirmation": "9753"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, _refused, raw = sign("9753", "realisation", outsider, outside_headers)
    assert status == 403, raw[:300]
    for _attempt in range(5):
        _http(
            "POST", "/api/auth/signature-pin", headers=outside_headers,
            body=json.dumps({
                "identity_email": outsider, "pin": "1111", "pin_confirmation": "1111", "current_pin": "0000",
            }).encode(),
            content_type="application/json",
        )
    status, locked, raw = _http(
        "POST", "/api/auth/signature-pin", headers=outside_headers,
        body=json.dumps({
            "identity_email": outsider, "pin": "2222", "pin_confirmation": "2222", "current_pin": "9753",
        }).encode(),
        content_type="application/json",
    )
    assert status == 429, raw[:300]
    with psycopg.connect(_url()) as connection:
        with pytest.raises(psycopg.Error):
            connection.execute("UPDATE core.essai_events SET actor_label = 'modifié' WHERE subject_id = %s", (int(feuille["uid"]),))
            connection.commit()
