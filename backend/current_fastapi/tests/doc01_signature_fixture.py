"""Parcours signé DOC01 pour les tests. Aucun secret n'est journalisé."""
from __future__ import annotations

import json

import psycopg

from tests.test_postgres_operational import _http, _pg, _url
from tests.test_postgres_phase7c import _post

GRANTOR = "marcovrm@gmail.com"
TEST_PIN = "864209"


def current_user(headers):
    status, me, raw = _http("GET", "/api/auth/me", headers=headers)
    assert status == 200, raw[:300]
    return me


def _login(email):
    status, login, raw = _http(
        "POST", "/api/auth/login",
        body=json.dumps({"identifier": email}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    return {"authorization": f"Bearer {login['token']}"}, login.get("user") or {}


def ensure_pin(headers, pin=TEST_PIN):
    me = current_user(headers)
    email = me["email"]
    status, state, raw = _http("GET", "/api/auth/signature-pin", headers=headers)
    assert status == 200, raw[:300]
    if state.get("configured"):
        return pin
    grantor_headers, _ = _login(GRANTOR)
    status, granted, raw = _http(
        "POST", f"/api/admin/users/{email}/pin-reset", headers=grantor_headers,
        body=json.dumps({"reason": "PIN de test DOC01."}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, _saved, raw = _http(
        "POST", "/api/auth/signature-pin", headers=headers,
        body=json.dumps({
            "identity_email": email,
            "pin": pin,
            "pin_confirmation": pin,
            "activation_code": granted["activation_code"],
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    return pin


def _align_document_lab(headers, report_id):
    me = current_user(headers)
    lab = str(me.get("service_code") or "").strip()
    if not lab:
        return
    kind, uid = report_id.split(":", 1)
    with psycopg.connect(_url()) as connection:
        if kind == "ESSAI":
            row = connection.execute(
                """
                SELECT COALESCE(ech.demande_id, i.demande_id)
                FROM core.essais e
                LEFT JOIN core.echantillons ech ON ech.id = e.echantillon_id
                LEFT JOIN core.interventions i ON i.id = e.intervention_id
                WHERE e.id = %s
                """,
                (int(uid),),
            ).fetchone()
        else:
            row = connection.execute(
                "SELECT demande_id FROM core.feuilles_terrain WHERE id = %s",
                (int(uid),),
            ).fetchone()
        if row and row[0]:
            connection.execute("UPDATE core.demandes SET labo_code = %s WHERE id = %s", (lab, int(row[0])))
            connection.commit()


def _ensure_operator(headers, report_id):
    me = current_user(headers)
    kind, uid = report_id.split(":", 1)
    identity = {"email": me["email"], "display_name": me.get("display_name") or me["email"], "source": "officiel"}
    if kind == "ESSAI":
        status, essai, raw = _http("GET", f"/api/essais/{uid}", headers=headers)
        assert status == 200, raw[:300]
        resultats = essai.get("resultats")
        payload = json.loads(resultats) if isinstance(resultats, str) else dict(resultats or {})
        meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
        identities = meta.get("operateur_identites") if isinstance(meta.get("operateur_identites"), list) else []
        if not any(str(item.get("email") or "").lower() == me["email"].lower() for item in identities if isinstance(item, dict)):
            identities.append(identity)
        meta["operateur_identites"] = identities
        meta.setdefault("date_essai", essai.get("date_debut") or "2099-01-04")
        payload["meta"] = meta
        status, _saved, raw = _http(
            "PUT", f"/api/essais/{uid}", headers=headers,
            body=json.dumps({"resultats": json.dumps(payload), "date_debut": essai.get("date_debut") or "2099-01-04"}).encode(),
            content_type="application/json",
        )
        assert status == 200, raw[:400]
        return
    status, feuille, raw = _http("GET", f"/api/feuilles-terrain/{uid}", headers=headers)
    assert status == 200, raw[:300]
    payload = feuille.get("payload") if isinstance(feuille.get("payload"), dict) else {}
    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    identities = meta.get("operateur_identites") if isinstance(meta.get("operateur_identites"), list) else []
    if not any(str(item.get("email") or "").lower() == me["email"].lower() for item in identities if isinstance(item, dict)):
        identities.append(identity)
    meta["operateur_identites"] = identities
    meta["operateurs"] = [item.get("display_name") or item.get("email") for item in identities]
    meta["operateur"] = ", ".join(meta["operateurs"])
    meta.setdefault("date_essai", feuille.get("date_feuille") or feuille.get("date_essai") or "2099-01-04")
    payload["meta"] = meta
    status, _saved, raw = _http(
        "PUT", f"/api/feuilles-terrain/{uid}", headers=headers,
        body=json.dumps({
            "payload": payload,
            "date_feuille": feuille.get("date_feuille") or meta.get("date_essai") or "2099-01-04",
            "operateur": meta["operateur"],
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]


def signed_submit(headers, report_id, *, pin=TEST_PIN, sign_realisation=True):
    ensure_pin(headers, pin)
    me = current_user(headers)
    _align_document_lab(headers, report_id)
    _ensure_operator(headers, report_id)
    status, _designated, raw = _http(
        "PUT", f"/api/rapports/validation/{report_id}/redacteur", headers=headers,
        body=json.dumps({"email": me["email"]}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    if sign_realisation:
        status, realised, raw = _post(
            f"/api/rapports/validation/{report_id}/signatures",
            headers,
            {"responsibility": "realisation", "pin": pin, "identity_email": me["email"]},
        )
        assert status == 200, raw[:500]
    status, submitted, raw = _post(
        f"/api/rapports/validation/{report_id}/signatures",
        headers,
        {"responsibility": "redaction", "pin": pin, "identity_email": me["email"]},
    )
    assert status == 200, raw[:500]
    assert submitted.get("submitted") is True
    assert submitted.get("status") == "À valider"
    return submitted


def signed_corrections(headers, report_id, *, pin=TEST_PIN, reply=""):
    ensure_pin(headers, pin)
    me = current_user(headers)
    _align_document_lab(headers, report_id)
    if reply:
        status, _replied, raw = _post(
            f"/api/rapports/validation/{report_id}/status",
            headers,
            {"action": "correction_reply", "comment": reply},
        )
        assert status == 200, raw[:300]
    status, submitted, raw = _post(
        f"/api/rapports/validation/{report_id}/signatures",
        headers,
        {"responsibility": "redaction", "pin": pin, "identity_email": me["email"]},
    )
    assert status == 200, raw[:500]
    assert submitted.get("status") == "À valider"
    return submitted


def login_as(email):
    return _login(email)
