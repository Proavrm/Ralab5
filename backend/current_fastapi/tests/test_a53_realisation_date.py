"""A53 : date réelle obligatoire hors brouillon, sans substitution de la date prévue."""
from __future__ import annotations

import json

from app.services.realisation_date import REALISATION_DATE_REQUIRED, realisation_date
import psycopg

from tests.postgres_isolation import activate_disposable_postgres
from tests.test_essai_lifecycle import _context, _create_essai
from tests.test_postgres_operational import _http, _pg, _url
from tests.test_postgres_phase7c import _login_headers, _post

DATABASE = "ralab5_beta_tmp_a53"


def _activate(monkeypatch):
    activate_disposable_postgres(monkeypatch, auth=True, database=DATABASE)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)


def _create_pmt(headers, intervention_id, *, date_feuille="", creation=None):
    from tests.norme_association_fixture import ensure_principal_association

    ensure_principal_association("PMT")
    body = {
        "intervention_id": intervention_id,
        "code_feuille": "PMT",
        "label": "PMT A53",
        "date_feuille": date_feuille,
        "operateur": "ZZ-BETA",
    }
    if creation:
        body["creation"] = creation
    status, feuille, raw = _post("/api/feuilles-terrain", headers, body)
    assert status == 201, raw[:400]
    return feuille


def _put(headers, uid, payload, date_feuille=""):
    return _http(
        "PUT",
        f"/api/feuilles-terrain/{uid}",
        headers=headers,
        body=json.dumps({
            "payload": payload,
            "date_feuille": date_feuille,
            "operateur": "ZZ-BETA",
        }).encode(),
        content_type="application/json",
    )


def test_realisation_date_ignores_planned_and_feuille_copy():
    row = {
        "code_feuille": "PMT",
        "date_feuille": "2026-12-01",
        "resultats_json": json.dumps({
            "meta": {"date_essai": ""},
            "preparation": {"date_prevue": "2026-12-01"},
        }),
    }
    assert realisation_date("feuille", row) == "2026-12-01"
    row["date_feuille"] = ""
    row["resultats_json"] = json.dumps({
        "meta": {"date_essai": ""},
        "preparation": {"date_prevue": "2026-12-01"},
    })
    assert realisation_date("feuille", row) == ""
    row["date_feuille"] = "2026-11-26"
    row["resultats_json"] = json.dumps({
        "meta": {"date_essai": "2026-11-26"},
        "preparation": {"date_prevue": "2026-12-01"},
    })
    assert realisation_date("feuille", row) == "2026-11-26"


def test_pmt_save_reopen_and_draft_without_date(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    created = _create_pmt(
        headers,
        intervention["uid"],
        date_feuille="2099-04-01",
        creation={"date_prevue": "2099-04-01", "nb_points_prevus": "1", "identification": "A53"},
    )
    uid = created["uid"]
    assert created.get("date_feuille") in {"", None}
    status, saved, raw = _put(headers, uid, {"meta": {"date_essai": ""}, "points_rows": [{"point": "P1"}]})
    assert status == 200, raw[:400]
    status, loaded, raw = _http("GET", f"/api/feuilles-terrain/{uid}", headers=headers)
    assert status == 200, raw[:300]
    assert (loaded.get("payload") or {}).get("meta", {}).get("date_essai", "") == ""
    assert (loaded.get("date_feuille") or "") == ""

    status, saved, raw = _put(
        headers, uid, {"meta": {"date_essai": "2099-04-02"}, "points_rows": [{"point": "P1"}]},
    )
    assert status == 200, raw[:400]
    status, loaded, raw = _http("GET", f"/api/feuilles-terrain/{uid}", headers=headers)
    assert status == 200
    assert loaded["payload"]["meta"]["date_essai"] == "2099-04-02"
    assert loaded["date_feuille"] == "2099-04-02"
    stored = _pg("SELECT date_debut_reelle FROM core.feuilles_terrain WHERE id = %s", (uid,))
    assert str(stored[0])[:10] == "2099-04-02"
    with psycopg.connect(_url()) as connection:
        names = {
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_schema='core' AND table_name='pmt_fiche'"
            )
        }
        feuille_names = {
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_schema='core' AND table_name='feuilles_terrain'"
            )
        }
    assert "date_essai" not in names
    assert "date_prevue" not in names
    assert "date_debut_prevue" in feuille_names
    assert "date_debut_reelle" in feuille_names


def test_pmt_forbidden_actions_without_real_date(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    created = _create_pmt(
        headers,
        intervention["uid"],
        creation={"date_prevue": "2099-04-01", "nb_points_prevus": "1"},
    )
    uid = created["uid"]
    status, _saved, raw = _put(headers, uid, {"meta": {"date_essai": ""}, "points_rows": [{"point": "P1"}]})
    assert status == 200, raw[:400]
    report = f"PMT:{uid}"
    for path, body in (
        (f"/api/rapports/validation/{report}/status", {"action": "submit", "status": "À valider"}),
        (f"/api/rapports/validation/{report}/validate", {"comment": "sans date"}),
        (f"/api/rapports/validation/{report}/issue", {"comment": "sans date"}),
    ):
        status, _body, raw = _post(path, headers, body)
        assert status == 400, raw[:400]
        assert REALISATION_DATE_REQUIRED in raw.decode("utf-8", "replace")

    status, _saved, raw = _put(
        headers, uid, {"meta": {"date_essai": "2099-04-03"}, "points_rows": [{"point": "P1"}]},
    )
    assert status == 200, raw[:300]
    status, submitted, raw = _post(
        f"/api/rapports/validation/{report}/status", headers, {"action": "submit", "status": "À valider"},
    )
    assert status == 200, raw[:400]
    status, _cleared, raw = _put(headers, uid, {"meta": {"date_essai": ""}, "points_rows": [{"point": "P1"}]})
    assert status == 409, raw[:300]
    status, _blocked, raw = _post(
        f"/api/rapports/validation/{report}/validate", headers, {"comment": "date conservée"},
    )
    assert status == 200, raw[:400]


def test_pmt_date_change_keeps_metrology_on_real_date(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, demande, _campaign, intervention = _context(headers)
    status, _modules, raw = _http(
        "PUT", f"/api/demandes_rst/{demande['uid']}/enabled-modules", headers=headers,
        body=json.dumps({"modules": [
            {"module_code": "interventions", "is_enabled": True},
            {"module_code": "essais_terrain", "is_enabled": True},
            {"module_code": "qualite", "is_enabled": True},
        ]}).encode(),
        content_type="application/json",
    )
    created = _create_pmt(headers, intervention["uid"])
    uid = created["uid"]
    status, _saved, raw = _put(
        headers, uid, {"meta": {"date_essai": "2099-04-04"}, "points_rows": [{"point": "P1"}]},
    )
    assert status == 200, raw[:300]
    status, first, raw = _http(
        "GET",
        "/api/qualite/equipment-candidates",
        headers=headers,
        query={"role": "macrotexture", "intervention_id": intervention["uid"], "on_date": "2099-04-04"},
    )
    assert status == 200, raw[:300]
    status, second, raw = _http(
        "GET",
        "/api/qualite/equipment-candidates",
        headers=headers,
        query={"role": "macrotexture", "intervention_id": intervention["uid"], "on_date": "2099-04-05"},
    )
    assert status == 200, raw[:300]
    status, _saved, raw = _put(
        headers, uid, {"meta": {"date_essai": "2099-04-05"}, "points_rows": [{"point": "P1"}]},
    )
    assert status == 200, raw[:300]
    status, loaded, raw = _http("GET", f"/api/feuilles-terrain/{uid}", headers=headers)
    assert loaded["payload"]["meta"]["date_essai"] == "2099-04-05"
    assert loaded["date_feuille"] == "2099-04-05"
    status, after, raw = _http(
        "GET",
        "/api/qualite/equipment-candidates",
        headers=headers,
        query={
            "role": "macrotexture",
            "intervention_id": intervention["uid"],
            "on_date": loaded["payload"]["meta"]["date_essai"],
        },
    )
    assert status == 200, raw[:300]
    assert after == second


def test_lab_essai_termine_requires_real_date(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    essai = _create_essai(headers, intervention["uid"], "GR", {"passant_80": 20})
    with psycopg.connect(_url()) as connection:
        connection.execute("UPDATE core.essais SET date_debut_reelle = NULL WHERE id = %s", (essai["uid"],))
        connection.commit()
    status, _finished, raw = _http(
        "PUT", f"/api/essais/{essai['uid']}", headers=headers,
        body=json.dumps({"statut": "Terminé", "operateur": "ZZ-BETA"}).encode(),
        content_type="application/json",
    )
    assert status == 400, raw[:400]
    assert REALISATION_DATE_REQUIRED in raw.decode("utf-8", "replace")
