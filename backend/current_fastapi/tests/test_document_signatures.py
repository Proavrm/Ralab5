"""Règles pures du PIN et des signatures, sans base et sans secret en clair."""
import json
import os
import subprocess
import sys
from pathlib import Path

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
    assert not pin_is_acceptable("1234")
    assert not pin_is_acceptable("123456")
    assert pin_is_acceptable("864209")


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
    assert resolved_presentation_model("", {"presentation_model": "concept04"}) == "concept04"
    assert resolved_presentation_model("concept04", {"presentation_model": "concept03"}) == "concept04"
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


SIGNATURE_DB = "ralab5_beta_tmp_pin_http"
HOLDER = "zz-pmt09-titulaire@nge.fr"
GRANTOR = "marcovrm@gmail.com"


def _prepare_signature_database() -> None:
    """Copie jetable du socle de test, puis 0036 seulement. Jamais ralab5_beta."""
    from tests.postgres_isolation import _admin, disposable_sqlalchemy_url

    if not SIGNATURE_DB.startswith("ralab5_beta_tmp_"):
        raise RuntimeError(SIGNATURE_DB)
    with _admin("postgres") as connection:
        connection.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
            (SIGNATURE_DB,),
        )
        connection.execute(f'DROP DATABASE IF EXISTS "{SIGNATURE_DB}"')
    url = disposable_sqlalchemy_url(SIGNATURE_DB)
    if url.rsplit("/", 1)[-1].split("?")[0] != SIGNATURE_DB:
        raise RuntimeError("La migration de test ne vise pas la base jetable.")
    env = os.environ.copy()
    env["RALAB_DATABASE_URL"] = url
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "0036_pin_security"],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr[-500:])


def test_signature_flow_on_an_isolated_sheet(monkeypatch):
    from tests.postgres_isolation import activate_disposable_postgres
    from tests.test_essai_lifecycle import _context
    from tests.test_postgres_operational import _http, _pg, _url
    from tests.test_postgres_phase7c import _post

    os.environ["RALAB_TEST_HTTP_PORT"] = "8099"
    assert os.environ["RALAB_TEST_HTTP_PORT"] != "8010"
    _prepare_signature_database()
    activate_disposable_postgres(monkeypatch, auth=True, database=SIGNATURE_DB)
    assert _pg("SELECT current_database()")[0] == SIGNATURE_DB
    with psycopg.connect(_url()) as connection:
        versions = [row[0] for row in connection.execute("SELECT version_num FROM public.alembic_version ORDER BY 1")]
        labs = [row[0] for row in connection.execute("SELECT code FROM core.laboratoires ORDER BY code")]
        already = connection.execute("SELECT 1 FROM security.users WHERE lower(email) = lower(%s)", (HOLDER,)).fetchone()
    assert "0045_auth02_autorisations" in versions
    assert "0028_core_point_metier" not in versions
    assert already is None
    role_code = _pg("SELECT role_code FROM security.roles ORDER BY role_code LIMIT 1")[0]
    lab = next((code for code in labs if signer_in_scope("own_region", code, code)), "")
    assert lab, "aucun laboratoire utilisable pour l'identité fictive"
    with psycopg.connect(_url()) as connection:
        connection.execute(
            """
            INSERT INTO security.users (email, display_name, role_code, service_code, is_active, employment_level_code)
            VALUES (%s, 'Titulaire fictif PMT09', %s, %s, 1, 'referent_scientifique_technique')
            """,
            (HOLDER, role_code, lab),
        )
        connection.commit()
    email = HOLDER
    status, login, raw = _http(
        "POST", "/api/auth/login",
        body=json.dumps({"identifier": email}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    headers = {"authorization": f"Bearer {login['token']}"}
    status, grantor_login, raw = _http(
        "POST", "/api/auth/login",
        body=json.dumps({"identifier": GRANTOR}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    grantor_headers = {"authorization": f"Bearer {grantor_login['token']}"}
    grantor_pin_before = _pg(
        "SELECT signature_pin_hash FROM security.user_profile_details WHERE lower(user_email) = lower(%s)",
        (GRANTOR,),
    )
    status, _self, raw = _http(
        "POST", f"/api/admin/users/{GRANTOR}/pin-reset", headers=grantor_headers,
        body=json.dumps({"reason": "Ne doit pas s'autoriser lui-même."}).encode(),
        content_type="application/json",
    )
    assert status == 403, raw[:300]
    assert _pg(
        "SELECT signature_pin_hash FROM security.user_profile_details WHERE lower(user_email) = lower(%s)",
        (GRANTOR,),
    ) == grantor_pin_before

    def define_pin(target, auth, pin):
        status, refused, raw = _http(
            "POST", "/api/auth/signature-pin", headers=auth,
            body=json.dumps({"identity_email": target, "pin": pin, "pin_confirmation": pin}).encode(),
            content_type="application/json",
        )
        assert status in {403, 409}, raw[:300]
        status, granted, raw = _http(
            "POST", f"/api/admin/users/{target}/pin-reset", headers=grantor_headers,
            body=json.dumps({"reason": "Vérification d'identité fictive."}).encode(),
            content_type="application/json",
        )
        assert status == 200, raw[:300]
        assert granted["activation_code"].isalpha()
        status, saved, raw = _http(
            "POST", "/api/auth/signature-pin", headers=auth,
            body=json.dumps({
                "identity_email": target,
                "pin": pin,
                "pin_confirmation": pin,
                "activation_code": granted["activation_code"],
            }).encode(),
            content_type="application/json",
        )
        assert status == 200, raw[:300]
        return saved

    define_pin(email, headers, "864209")
    status, _changed, raw = _http(
        "POST", "/api/auth/signature-pin", headers=headers,
        body=json.dumps({
            "identity_email": email, "pin": "975310", "pin_confirmation": "975310", "current_pin": "864209",
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, reset_grant, raw = _http(
        "POST", f"/api/admin/users/{email}/pin-reset", headers=grantor_headers,
        body=json.dumps({"reason": "Réinitialisation après vérification fictive."}).encode(),
        content_type="application/json",
    )
    assert status == 200 and reset_grant["purpose"] == "reset", raw[:300]
    status, _restored, raw = _http(
        "POST", "/api/auth/signature-pin", headers=headers,
        body=json.dumps({
            "identity_email": email,
            "pin": "864209",
            "pin_confirmation": "864209",
            "activation_code": reset_grant["activation_code"],
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, refused_reset, raw = _http(
        "POST", "/api/auth/signature-pin", headers=headers,
        body=json.dumps({
            "identity_email": email,
            "pin": "135702",
            "pin_confirmation": "135702",
            "reset": True,
        }).encode(),
        content_type="application/json",
    )
    assert status == 403, raw[:300]
    assert "864209" not in json.dumps(refused_reset)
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
    from tests.test_postgres_phase7c import _login_headers

    lab_headers = _login_headers()
    _affaire, demande, _campaign, intervention = _context(lab_headers)
    with psycopg.connect(_url()) as connection:
        intervention_lab = connection.execute(
            "SELECT labo_code FROM core.interventions WHERE id = %s",
            (int(intervention["uid"]),),
        ).fetchone()[0]
        connection.execute(
            "UPDATE core.demandes SET labo_code = %s WHERE id = %s",
            (intervention_lab, int(demande["uid"])),
        )
        connection.execute(
            "UPDATE security.users SET service_code = %s WHERE lower(email) = lower(%s)",
            (intervention_lab, email),
        )
        connection.commit()
    from tests.norme_association_fixture import ensure_principal_association

    ensure_principal_association("PMT")
    status, feuille, raw = _post("/api/feuilles-terrain", lab_headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "PMT",
        "label": "Signature",
        "date_feuille": "2099-01-04",
        "operateur": "ZZ-BETA",
    })
    assert status == 201, raw[:400]
    report = f"PMT:{feuille['uid']}"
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
        connection.execute(
            "UPDATE security.users SET service_code = (SELECT labo_code FROM core.interventions WHERE id = %s) WHERE lower(email) = lower(%s)",
            (int(intervention["uid"]), colleague),
        )
        connection.commit()

    def sign(pin, responsibility="realisation", identity=email, auth=headers):
        return _http(
            "POST", f"/api/rapports/validation/{report}/signatures", headers=auth,
            body=json.dumps({"responsibility": responsibility, "pin": pin, "identity_email": identity}).encode(),
            content_type="application/json",
        )

    status, _without_operator, raw = sign("864209")
    assert status == 403, raw[:300]
    assert "Seul un opérateur réel identifié peut signer sa propre participation." in raw.decode()
    status, _recorded, raw = _http(
        "PUT", f"/api/feuilles-terrain/{feuille['uid']}", headers=lab_headers,
        body=json.dumps({
            "payload": {
                "meta": {
                    "conclusion_courte": "A",
                    "operateur_identites": [
                        {"email": email, "display_name": "Nom figé", "source": "officiel"},
                        {"email": colleague, "display_name": "Second opérateur", "source": "officiel"},
                    ],
                },
                "points_rows": [{"point": "P1", "profondeur_macrotexture_mm": 0.6}],
            },
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]

    status, _wrong, raw = sign("0000")
    assert status == 403, raw[:300]
    status, _other, raw = sign("2468", identity="autre@nge.fr")
    assert status == 403, raw[:300]
    status, signed, raw = sign("864209")
    assert status == 200, raw[:500]
    assert signed["signature"]["signature_display_name"] == "Nom figé"
    status, _again, raw = sign("864209")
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
        "PUT", f"/api/feuilles-terrain/{feuille['uid']}", headers=lab_headers,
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
        "PUT", f"/api/feuilles-terrain/{feuille['uid']}", headers=lab_headers,
        body=json.dumps({"payload": measured_body}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, measured, raw = _http("GET", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers)
    assert measured["payload"]["document_signatures"]["applicable"]["realisation"], raw[:500]
    status, history, raw = _http("GET", f"/api/rapports/validation/{report}/revisions", headers=headers)
    assert any(item.get("event_type") == "signature_realisation" for item in history["events"]), raw[:300]
    status, signed_again, raw = sign("864209")
    assert status == 409, raw[:400]
    colleague = f"zz-operateur-{feuille['uid']}@nge.fr"
    status, colleague_login, raw = _http(
        "POST", "/api/auth/login",
        body=json.dumps({"identifier": colleague}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    colleague_headers = {"authorization": f"Bearer {colleague_login['token']}"}
    define_pin(colleague, colleague_headers, "482916")
    status, _colleague_signed, raw = sign("482916", "realisation", colleague, colleague_headers)
    assert status == 409, raw[:400]
    status, both, raw = _http("GET", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers)
    assert len(both["payload"]["document_signatures"]["applicable"]["realisation"]) == 1, raw[:400]
    status, designated, raw = _http(
        "PUT", f"/api/rapports/validation/{report}/redacteur", headers=headers,
        body=json.dumps({"email": email}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, redacted, raw = sign("864209", "redaction")
    assert status == 200, raw[:400]
    assert redacted.get("submitted") is True
    assert redacted.get("status") == "À valider"
    status, after_submit, raw = _http("GET", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers)
    assert after_submit.get("lifecycle_status") == "À valider", raw[:300]
    status, validated, raw = sign("864209", "validation")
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
    define_pin(outsider, outside_headers, "975310")
    status, _refused, raw = sign("975310", "realisation", outsider, outside_headers)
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
            "identity_email": outsider, "pin": "246801", "pin_confirmation": "246801", "current_pin": "975310",
        }).encode(),
        content_type="application/json",
    )
    assert status == 429, raw[:300]
    expire_user = "zz-pmt09-expire@nge.fr"
    with psycopg.connect(_url()) as connection:
        connection.execute(
            """
            INSERT INTO security.users (email, display_name, role_code, service_code, is_active, employment_level_code)
            VALUES (%s, 'Expiration fictive', %s, %s, 1, 'technicien_laboratoire')
            """,
            (expire_user, role_code, lab),
        )
        connection.commit()
    status, expire_login, raw = _http(
        "POST", "/api/auth/login",
        body=json.dumps({"identifier": expire_user}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    expire_headers = {"authorization": f"Bearer {expire_login['token']}"}
    status, expire_grant, raw = _http(
        "POST", f"/api/admin/users/{expire_user}/pin-reset", headers=grantor_headers,
        body=json.dumps({"reason": "Contrôle d'expiration du code."}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    with psycopg.connect(_url()) as connection:
        connection.execute(
            """
            UPDATE security.pin_activation_codes
            SET expires_at = '2000-01-01 00:00:00'
            WHERE authorization_id IN (
                SELECT id FROM security.pin_reset_authorizations
                WHERE lower(user_email) = lower(%s) AND consumed_at IS NULL AND revoked_at IS NULL
            )
            """,
            (expire_user,),
        )
        connection.commit()
    status, _expired_code, raw = _http(
        "POST", "/api/auth/signature-pin", headers=expire_headers,
        body=json.dumps({
            "identity_email": expire_user, "pin": "864209", "pin_confirmation": "864209",
            "activation_code": expire_grant["activation_code"],
        }).encode(),
        content_type="application/json",
    )
    assert status == 403, raw[:300]
    status, _still_closed, raw = _http(
        "POST", "/api/auth/signature-pin", headers=expire_headers,
        body=json.dumps({"identity_email": expire_user, "pin": "864209", "pin_confirmation": "864209"}).encode(),
        content_type="application/json",
    )
    assert status == 403, raw[:300]
    status, _duplicate, raw = _http(
        "POST", f"/api/admin/users/{expire_user}/pin-reset", headers=grantor_headers,
        body=json.dumps({"reason": "Le code a expiré, l'autorisation tient encore."}).encode(),
        content_type="application/json",
    )
    assert status == 409, raw[:300]
    status, _revoked, raw = _http(
        "POST", f"/api/admin/users/{expire_user}/pin-reset/revoke", headers=grantor_headers,
        body=json.dumps({"reason": "Code expiré, nouvelle vérification."}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, _after_revoke, raw = _http(
        "POST", "/api/auth/signature-pin", headers=expire_headers,
        body=json.dumps({"identity_email": expire_user, "pin": "864209", "pin_confirmation": "864209"}).encode(),
        content_type="application/json",
    )
    assert status == 409, raw[:300]
    define_pin(expire_user, expire_headers, "246801")
    status, me, raw = _http("GET", "/api/auth/me", headers=expire_headers)
    assert status == 200, raw[:200]
    status, _off, raw = _http(
        "PATCH", f"/api/admin/users/{expire_user}/active", headers=grantor_headers,
        body=json.dumps({"is_active": False}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, _inactive, raw = _http("GET", "/api/auth/me", headers=expire_headers)
    assert status == 401, raw[:300]
    status, colleague_again, raw = _http(
        "POST", "/api/auth/login",
        body=json.dumps({"identifier": colleague}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    colleague_token = {"authorization": f"Bearer {colleague_again['token']}"}
    status, _revoke_sessions, raw = _http(
        "POST", f"/api/admin/users/{colleague}/sessions/revoke", headers=grantor_headers,
    )
    assert status == 200, raw[:300]
    status, _old_session, raw = _http("GET", "/api/auth/me", headers=colleague_token)
    assert status == 401, raw[:300]
    status, colleague_new, raw = _http(
        "POST", "/api/auth/login",
        body=json.dumps({"identifier": colleague}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    assert colleague_new["token"] != colleague_again["token"]
    real_hash = _pg(
        "SELECT signature_pin_hash FROM security.user_profile_details WHERE lower(user_email) = lower(%s)",
        (email,),
    )[0]
    status, preview_login, raw = _http(
        "POST", "/api/auth/preview-session", headers=grantor_headers,
        body=json.dumps({"email": email}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    preview_headers = {"authorization": f"Bearer {preview_login['token']}"}
    status, preview_pin, raw = _http(
        "POST", "/api/auth/signature-pin", headers=preview_headers,
        body=json.dumps({"identity_email": email, "pin": "135702", "pin_confirmation": "135702"}).encode(),
        content_type="application/json",
    )
    assert status == 200 and preview_pin.get("preview") is True, raw[:300]
    assert _pg(
        "SELECT signature_pin_hash FROM security.user_profile_details WHERE lower(user_email) = lower(%s)",
        (email,),
    )[0] == real_hash
    status, history, raw = _http("GET", f"/api/rapports/validation/{report}/revisions", headers=headers)
    assert any(item.get("event_type") == "signature_realisation" for item in history["events"])
    assert any(item.get("event_type") == "signature_validation" for item in history["events"])
    with psycopg.connect(_url()) as connection:
        with pytest.raises(psycopg.Error):
            connection.execute("UPDATE core.essai_events SET actor_label = 'modifié' WHERE subject_id = %s", (int(feuille["uid"]),))
            connection.commit()


def _point(point_id, identification, x, y, **extra):
    record = {
        "point_id": point_id,
        "identification": identification,
        "x": x,
        "y": y,
        "symbole": "cercle",
        "couleur": "#003170",
        "etat": "previsionnel",
    }
    record.update(extra)
    return record


def _restitution(records, **view):
    from app.services.document_signatures import restitution_from_records

    return restitution_from_records(
        representation_id=3,
        revision_id=9,
        records=records,
        orientation=view.get("orientation", "portrait"),
        cadrage=view.get("cadrage"),
        legende=view.get("legende"),
        composition=view.get("composition"),
    )


def _sheet(points_rows, document=None):
    payload = {"points_rows": points_rows, "meta": {"conclusion_courte": "OK"}}
    if document is not None:
        payload["implantation_documentaire"] = document
    return payload


def test_unchanged_restitution_does_not_renew_signatures():
    from app.services.document_signatures import merge_prepared_restitution, signature_applies

    rows = [{"point": "1", "profondeur_macrotexture_mm": 0.6}]
    document = _restitution([_point(5, "P1", 1.25, 2.5)], cadrage={"cadre_largeur_mm": 180})
    payload = _sheet(rows)
    prepared_again = dict(document)
    prepared_again["prepared_at"] = "2026-12-06T12:00:00+01:00"
    prepared_again["created_by"] = "marco@exemple.fr"
    merged = merge_prepared_restitution(payload, document, prepared_again)
    assert merged is payload
    before = content_hashes(payload)
    assert content_hashes(merged) == before
    redaction = {"responsibility": "redaction", "email": "red@nge.fr", "hashes": before}
    assert signature_applies(redaction, content_hashes(merged))


def test_added_points_renew_redaction_and_keep_historical_realisation():
    from app.services.document_signatures import merge_prepared_restitution, signature_applies

    rows = [{"point": "1"}]
    previous = _restitution([_point(5, "P1", 1, 2)])
    updated = _restitution([
        _point(5, "P1", 1, 2),
        _point(23, "P2", 3, 4),
    ])
    payload = _sheet(rows)
    merged = merge_prepared_restitution(payload, previous, updated)
    assert merged is not payload
    before = content_hashes(payload)
    after = content_hashes(merged)
    assert invalidated_responsibilities(before, after) == {"redaction", "validation"}
    historical = {"responsibility": "realisation", "email": "tech@nge.fr", "hashes": before}
    assert signature_applies(historical, after)
    redaction = {"responsibility": "redaction", "email": "red@nge.fr", "hashes": before}
    assert not signature_applies(redaction, after)
    located = {"responsibility": "realisation", "email": "tech@nge.fr", "hashes": content_hashes(_sheet(rows, previous))}
    assert not signature_applies(located, after)


def test_framing_change_is_documentary_and_keeps_a_located_realisation():
    from app.services.document_signatures import signature_applies

    rows = [{"point": "1"}]
    points = [_point(5, "P1", 1, 2)]
    original = _sheet(rows, _restitution(points, cadrage={"cadre_largeur_mm": 180}))
    reframed = _sheet(rows, _restitution(points, cadrage={"cadre_largeur_mm": 210}))
    before = content_hashes(original)
    after = content_hashes(reframed)
    assert before["localisation"] == after["localisation"]
    assert invalidated_responsibilities(before, after) == {"redaction", "validation"}
    realisation = {"responsibility": "realisation", "email": "tech@nge.fr", "hashes": before}
    assert signature_applies(realisation, after)


def test_business_location_change_renews_a_signature_that_recorded_it():
    from app.services.document_signatures import signature_applies

    rows = [{"point": "1"}]
    original = _sheet(rows, _restitution([_point(5, "P1", 1, 2)]))
    moved = _sheet(rows, _restitution([_point(5, "P1", 9, 2)]))
    before = content_hashes(original)
    after = content_hashes(moved)
    assert before["localisation"] != after["localisation"]
    assert invalidated_responsibilities(before, after) == {"realisation", "redaction", "validation"}
    historical = {"responsibility": "realisation", "email": "tech@nge.fr", "hashes": content_hashes(_sheet(rows))}
    assert signature_applies(historical, after)
    located = {"responsibility": "realisation", "email": "tech@nge.fr", "hashes": before}
    assert not signature_applies(located, after)


def test_graphic_color_change_does_not_move_the_business_location():
    rows = [{"point": "1"}]
    original = _sheet(rows, _restitution([_point(5, "P1", 1, 2, couleur="#003170")]))
    recolored = _sheet(rows, _restitution([_point(5, "P1", 1, 2, couleur="#aa0000")]))
    before = content_hashes(original)
    after = content_hashes(recolored)
    assert before["localisation"] == after["localisation"]
    assert before["implantation"] != after["implantation"]
    assert invalidated_responsibilities(before, after) == {"redaction", "validation"}


def test_technical_change_still_renews_every_signature_with_a_restitution():
    document = _restitution([_point(5, "P1", 1, 2)])
    original = content_hashes(_sheet([{"point": "1", "valeur": 1}], document))
    changed = content_hashes(_sheet([{"point": "1", "valeur": 2}], document))
    assert invalidated_responsibilities(original, changed) == {"realisation", "redaction", "validation"}


def test_consultation_zoom_does_not_change_the_fingerprint():
    from app.services.document_signatures import canonical_restitution

    points = [_point(5, "P1", 1, 2)]
    plain = _restitution(points, cadrage={"cadre_largeur_mm": 180}, composition={"facteur_projection": 12})
    zoomed = _restitution(
        points,
        cadrage={"cadre_largeur_mm": 180, "zoom": 4, "zoom_consultation": 2.5},
        composition={"facteur_projection": 12, "zoom_rapport": 8},
    )
    assert canonical_restitution(zoomed) == canonical_restitution(plain)
    assert content_hashes(_sheet([{"point": "1"}], zoomed)) == content_hashes(_sheet([{"point": "1"}], plain))


def test_recorded_signature_stays_applicable_until_the_content_changes():
    from app.services.document_signature_flow import SIGNATURE_ALREADY_RECORDED
    from app.services.document_signatures import signature_applies

    payload = _sheet([{"point": "1"}], _restitution([_point(5, "P1", 1, 2)]))
    hashes = content_hashes(payload)
    record = {"responsibility": "redaction", "email": "red@nge.fr", "hashes": hashes}
    assert signature_applies(record, hashes)
    assert "déjà enregistrée" in SIGNATURE_ALREADY_RECORDED


def test_official_revision_keeps_the_signature_of_its_own_snapshot():
    from app.services.document_signatures import signature_applies

    frozen_payload = _sheet([{"point": "1"}])
    frozen_hashes = content_hashes(frozen_payload)
    frozen_signature = {"responsibility": "validation", "email": "val@nge.fr", "hashes": dict(frozen_hashes)}
    working = _sheet([{"point": "1"}], _restitution([_point(5, "P1", 1, 2), _point(23, "P2", 3, 4)]))
    assert signature_applies(frozen_signature, frozen_hashes)
    assert applicable_signatures([frozen_signature], frozen_hashes)["validation"]
    assert not signature_applies(frozen_signature, content_hashes(working))
    assert frozen_signature["hashes"] == frozen_hashes


def test_obsolete_restitution_refusal_is_distinct_from_the_other_signature_refusals():
    from app.services.document_signature_flow import PIN_INCORRECT, SIGNATURE_ALREADY_RECORDED
    from app.services.document_signatures import (
        RESTITUTION_POINTS_OBSOLETE,
        RESTITUTION_PUBLICATION_OBSOLETE,
        missing_prior_signature,
        restitution_obsolete_detail,
    )
    from app.services.essai_lifecycle import ALREADY_VALIDATED

    obsolete = restitution_obsolete_detail(points_differ=True)
    publication = restitution_obsolete_detail(selection_differs=True)
    absent = restitution_obsolete_detail(absent=True)
    assert obsolete == RESTITUTION_POINTS_OBSOLETE
    assert publication == RESTITUTION_PUBLICATION_OBSOLETE
    assert absent is None
    messages = {
        SIGNATURE_ALREADY_RECORDED,
        obsolete,
        PIN_INCORRECT,
        ALREADY_VALIDATED,
        missing_prior_signature("validation", {"realisation": [], "redaction": []}, "red@nge.fr"),
    }
    assert len(messages) == 5
    assert "Code PIN" not in obsolete
    assert "déjà validé" not in obsolete
    assert "déjà enregistrée" not in obsolete


def test_other_sheets_without_a_prepared_restitution_keep_the_legacy_fingerprint():
    from app.services.document_signatures import signature_applies

    payload = {"points_rows": [{"point": "1"}], "preparation": {"plans": "plan-a"}}
    first = content_hashes(payload)
    second = content_hashes({"points_rows": [{"point": "1"}], "preparation": {"plans": "plan-a"}, "zoom_consultation": 6})
    assert first == second
    assert first["localisation"] == ""
    record = {"responsibility": "redaction", "email": "red@nge.fr", "hashes": {key: first[key] for key in ("technical", "documentary", "implantation", "document")}}
    assert signature_applies(record, first)


def test_multiview_order_is_stable_and_orientation_is_documentary():
    from app.services.document_signatures import canonical_restitution

    first = {"ordre": 1, "orientation": "portrait", "cadrage": {"cadre_largeur_mm": 180}, "legende": {"legende_mode": "reservee"}, "points": [_point(5, "P1", 1, 2)]}
    second = {"ordre": 2, "orientation": "paysage", "cadrage": {"cadre_largeur_mm": 260}, "legende": {"legende_mode": "calculee"}, "points": [_point(23, "P2", 3, 4)]}
    forward = canonical_restitution({"publication": {"representation_id": 3, "revision_id": 9}, "vues": [second, first]})
    reverse = canonical_restitution({"publication": {"representation_id": 3, "revision_id": 9}, "vues": [first, second]})
    assert forward == reverse
    turned = canonical_restitution({"publication": {"representation_id": 3, "revision_id": 9}, "vues": [first, {**second, "orientation": "portrait"}]})
    assert content_hashes(_sheet([{"point": "1"}], forward))["implantation"] != content_hashes(_sheet([{"point": "1"}], turned))["implantation"]
    assert content_hashes(_sheet([{"point": "1"}], forward))["localisation"] == content_hashes(_sheet([{"point": "1"}], turned))["localisation"]


def test_a_sheet_save_keeps_a_prepared_restitution_it_does_not_send():
    from app.services.document_signatures import retain_prepared_restitution

    document = _restitution([_point(5, "P1", 1, 2)])
    previous = _sheet([{"point": "1"}], document)
    incoming = {"points_rows": [{"point": "1"}], "meta": {"conclusion_courte": "OK"}}
    kept = retain_prepared_restitution(previous, incoming)
    assert kept["implantation_documentaire"] == document
    replaced = retain_prepared_restitution(previous, {**incoming, "implantation_documentaire": None})
    assert replaced["implantation_documentaire"] is None
