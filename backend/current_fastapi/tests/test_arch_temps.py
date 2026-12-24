"""ARCH-TEMPS : socle DATE/TIME commun, reprise et protections."""
from __future__ import annotations

import json
from pathlib import Path

import psycopg

BACKEND = Path(__file__).resolve().parents[1]

from app.services.temporal_parse import parse_period
from tests.postgres_isolation import activate_disposable_postgres
from tests.test_essai_lifecycle import _context
from tests.test_postgres_operational import _http, _url
from tests.test_postgres_phase7c import _login_headers, _post

DATABASE = "ralab5_beta_tmp_arch_temps"


def _activate(monkeypatch):
    activate_disposable_postgres(monkeypatch, auth=True, database=DATABASE)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)


def _rows(sql, params=()):
    with psycopg.connect(_url()) as connection:
        connection.execute("SET default_transaction_read_only = on")
        return connection.execute(sql, params).fetchall()


def _one(sql, params=()):
    rows = _rows(sql, params)
    return rows[0] if rows else None


def _create_essai(headers, intervention_id, date_debut="2099-01-04"):
    from tests.norme_association_fixture import ensure_principal_association

    ensure_principal_association("GR")
    status, essai, raw = _post("/api/essais", headers, {
        "intervention_id": intervention_id,
        "essai_code": "GR",
        "type_essai": "Granulométrie",
        "statut": "Brouillon",
        "operateur": "ZZ-BETA",
        "date_debut": date_debut or None,
        "resultats": json.dumps({"passant_80": 33.3}),
    })
    assert status == 201, raw[:400]
    return essai


def test_arch_temps_parse_certain_periods():
    night = parse_period("Nuit 07-08/03/2024")
    assert night["certain"] is True
    assert night["start"].isoformat() == "2024-03-07"
    assert night["end"].isoformat() == "2024-03-08"
    span = parse_period("04-05/03/2026")
    assert span["start"].isoformat() == "2026-03-04"
    assert span["end"].isoformat() == "2026-03-05"
    ambiguous = parse_period("semaine 12")
    assert ambiguous["ambiguous"] is True
    assert ambiguous["start"] is None


def test_arch_temps_schema_uses_date_time_columns(monkeypatch):
    _activate(monkeypatch)
    for table in ("interventions", "feuilles_terrain", "essais"):
        rows = _rows(
            """
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_schema = 'core' AND table_name = %s
              AND column_name IN (
                'date_debut_prevue', 'heure_debut_prevue', 'date_fin_prevue', 'heure_fin_prevue',
                'date_debut_reelle', 'heure_debut_reelle', 'date_fin_reelle', 'heure_fin_reelle'
              )
            """,
            (table,),
        )
        types = {row[0]: row[1] for row in rows}
        assert types["date_debut_prevue"] == "date"
        assert types["heure_debut_prevue"] == "time without time zone"
        assert types["date_debut_reelle"] == "date"
        assert types["heure_fin_reelle"] == "time without time zone"
    leftover = _rows(
        """
        SELECT table_name, column_name
        FROM information_schema.columns
        WHERE table_schema = 'core'
          AND (
            (table_name = 'interventions' AND column_name IN ('date_intervention', 'date_fin', 'heure_debut', 'heure_fin'))
            OR (table_name = 'feuilles_terrain' AND column_name = 'date_feuille')
            OR (table_name = 'essais' AND column_name IN ('date_debut', 'date_fin'))
            OR (table_name = 'pmt_fiche' AND column_name IN ('date_prevue', 'date_fin_prevue', 'heure_debut', 'heure_fin'))
          )
        """
    )
    assert leftover == []
    historical = (BACKEND / "postgres" / "operational_views.sql").read_text(encoding="utf-8")
    current = (BACKEND / "postgres" / "operational_views_0042.sql").read_text(encoding="utf-8")
    assert "i.date_intervention AS candidate_date" in historical
    assert "date_debut_prevue" not in historical
    assert "i.date_debut_prevue::text AS candidate_date" in current
    definition = _one("SELECT pg_get_viewdef('core.vw_intervention_creation_candidates'::regclass, true)")
    assert definition is not None
    assert "date_debut_prevue" in str(definition[0])
    assert "date_intervention" not in str(definition[0])


def test_arch_temps_intervention_and_independent_essais(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, demande, _campaign, intervention = _context(headers)
    uid = intervention["uid"]
    status, _saved, raw = _http(
        "PUT",
        f"/api/interventions/{uid}",
        headers=headers,
        body=json.dumps({
            "date_intervention": "2099-04-01",
            "date_fin": "2099-04-02",
            "heure_debut": "22:00",
            "heure_fin": "05:00",
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    first = _create_essai(headers, uid, date_debut="2099-04-01")
    second = _create_essai(headers, uid, date_debut="2099-04-02")
    status, saved, raw = _http(
        "PUT",
        f"/api/essais/{first['uid']}",
        headers=headers,
        body=json.dumps({
            "date_debut": "2099-04-01",
            "heure_debut_reelle": "22:30",
            "date_fin": "2099-04-02",
            "heure_fin_reelle": "01:00",
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    status, other, raw = _http("GET", f"/api/essais/{second['uid']}", headers=headers)
    assert status == 200, raw[:400]
    assert str(other.get("date_debut") or "")[:10] == "2099-04-02"
    assert not other.get("heure_debut_reelle")
    row = _one(
        "SELECT date_debut_reelle, heure_debut_reelle, date_fin_reelle FROM core.essais WHERE id = %s",
        (first["uid"],),
    )
    assert str(row[0]) == "2099-04-01"
    assert str(row[1]).startswith("22:30")
    assert str(row[2]) == "2099-04-02"


def test_arch_temps_program_without_real_and_reprogram_lock(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    status, feuille, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "PMT",
        "label": "PMT TEMPS",
        "date_feuille": "",
        "operateur": "ZZ-BETA",
        "creation": {
            "date_prevue": "2099-05-01",
            "nb_points_prevus": "1",
            "identification": "Rue Temps",
        },
    })
    assert status == 201, raw[:400]
    stored = _one(
        "SELECT date_debut_prevue, date_debut_reelle FROM core.feuilles_terrain WHERE id = %s",
        (feuille["uid"],),
    )
    assert str(stored[0]) == "2099-05-01"
    assert stored[1] is None
    status, loaded, raw = _http("GET", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers)
    assert status == 200, raw[:400]
    payload = loaded["payload"]
    payload["meta"]["date_essai"] = "2099-05-02"
    payload["meta"]["heure_debut_reelle"] = "08:15"
    status, _saved, raw = _http(
        "PUT",
        f"/api/feuilles-terrain/{feuille['uid']}",
        headers=headers,
        body=json.dumps({"payload": payload, "date_feuille": "2099-05-02", "operateur": "ZZ-BETA"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    real = _one(
        "SELECT date_debut_reelle, heure_debut_reelle, date_debut_prevue FROM core.feuilles_terrain WHERE id = %s",
        (feuille["uid"],),
    )
    assert str(real[0]) == "2099-05-02"
    assert str(real[1]).startswith("08:15")
    assert str(real[2]) == "2099-05-01"
    status, _locked, raw = _http(
        "PUT",
        f"/api/interventions/{intervention['uid']}",
        headers=headers,
        body=json.dumps({"statut": "Réalisée", "technicien": "ZZ-BETA"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    status, _denied, raw = _http(
        "PUT",
        f"/api/interventions/{intervention['uid']}",
        headers=headers,
        body=json.dumps({"date_intervention": "2099-06-01"}).encode(),
        content_type="application/json",
    )
    assert status == 409, raw[:400]


def test_arch_temps_planning_writes_planned_not_real(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, demande, _campaign, intervention = _context(headers)
    essai = _create_essai(headers, intervention["uid"], date_debut="")
    status, _patched, raw = _http(
        "PATCH",
        f"/api/planning/items/essai/{essai['uid']}",
        headers=headers,
        body=json.dumps({"start": "2099-07-01", "ech": "2099-07-02"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    row = _one(
        "SELECT date_debut_prevue, date_fin_prevue, date_debut_reelle, date_fin_reelle FROM core.essais WHERE id = %s",
        (essai["uid"],),
    )
    assert str(row[0]) == "2099-07-01"
    assert str(row[1]) == "2099-07-02"
    assert row[2] is None
    assert row[3] is None


def test_arch_temps_one_day_night_and_multiday(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    uid = intervention["uid"]
    status, _saved, raw = _http(
        "PUT", f"/api/interventions/{uid}", headers=headers,
        body=json.dumps({"date_intervention": "2099-08-01", "date_fin": None, "heure_debut": "08:00", "heure_fin": "17:00"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    one = _one("SELECT date_debut_prevue, date_fin_prevue, heure_debut_prevue, heure_fin_prevue FROM core.interventions WHERE id = %s", (uid,))
    assert str(one[0]) == "2099-08-01"
    assert one[1] is None
    status, _saved, raw = _http(
        "PUT", f"/api/interventions/{uid}", headers=headers,
        body=json.dumps({"date_intervention": "2099-08-01", "heure_debut": "22:00", "heure_fin": "05:00"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    night = _one("SELECT heure_debut_prevue, heure_fin_prevue, heure_debut_reelle FROM core.interventions WHERE id = %s", (uid,))
    assert str(night[0]).startswith("22:00")
    assert str(night[1]).startswith("05:00")
    assert night[2] is None
    status, _saved, raw = _http(
        "PUT", f"/api/interventions/{uid}", headers=headers,
        body=json.dumps({
            "date_debut_reelle": "2099-08-01",
            "heure_debut_reelle": "22:15",
            "date_fin_reelle": "2099-08-03",
            "heure_fin_reelle": "01:00",
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    real = _one("SELECT date_debut_reelle, date_fin_reelle, date_debut_prevue FROM core.interventions WHERE id = %s", (uid,))
    assert str(real[0]) == "2099-08-01"
    assert str(real[1]) == "2099-08-03"
    assert str(real[2]) == "2099-08-01"


def test_arch_temps_lab_and_terrain_and_real_date_lock(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    status, feuille, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "PL",
        "label": "PL TEMPS",
        "date_feuille": "",
        "operateur": "ZZ-BETA",
    })
    assert status == 201, raw[:400]
    status, _saved, raw = _http(
        "PUT", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers,
        body=json.dumps({
            "payload": {"date_essai": "2099-09-01", "heure_debut_reelle": "09:00", "date_fin_reelle": "2099-09-02", "heure_fin_reelle": "01:30"},
            "date_feuille": "2099-09-01",
            "operateur": "ZZ-BETA",
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    terrain = _one(
        "SELECT date_debut_reelle, heure_debut_reelle, date_fin_reelle FROM core.feuilles_terrain WHERE id = %s",
        (feuille["uid"],),
    )
    assert str(terrain[0]) == "2099-09-01"
    assert str(terrain[1]).startswith("09:00")
    assert str(terrain[2]) == "2099-09-02"
    essai = _create_essai(headers, intervention["uid"], date_debut="2099-09-01")
    status, _done, raw = _http(
        "PUT", f"/api/essais/{essai['uid']}", headers=headers,
        body=json.dumps({"statut": "Terminé", "operateur": "ZZ-BETA", "date_debut": "2099-09-01"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    status, _denied, raw = _http(
        "PUT", f"/api/essais/{essai['uid']}", headers=headers,
        body=json.dumps({"date_debut": "2099-09-03"}).encode(),
        content_type="application/json",
    )
    assert status == 409, raw[:400]
    status, items, raw = _http("GET", "/api/planning/items", headers=headers)
    assert status == 200, raw[:400]


def test_arch_temps_create_does_not_copy_planned_date(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    status, _saved, raw = _http(
        "PUT", f"/api/interventions/{intervention['uid']}", headers=headers,
        body=json.dumps({"date_intervention": "2099-10-01"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    status, feuille, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "PL",
        "label": "PL SANS DATE",
        "date_feuille": "",
        "operateur": "ZZ-BETA",
    })
    assert status == 201, raw[:400]
    stored = _one(
        "SELECT date_debut_prevue, date_debut_reelle FROM core.feuilles_terrain WHERE id = %s",
        (feuille["uid"],),
    )
    assert stored[1] is None
    status, loaded, raw = _http("GET", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers)
    assert status == 200, raw[:400]
    assert (loaded.get("date_feuille") or "") == ""
    assert (loaded.get("date_debut_reelle") or "") == ""


def test_arch_temps_save_reopen_and_controlled_correction(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    essai = _create_essai(headers, intervention["uid"], date_debut="2099-11-01")
    status, saved, raw = _http(
        "PUT", f"/api/essais/{essai['uid']}", headers=headers,
        body=json.dumps({
            "date_debut": "2099-11-01",
            "heure_debut_reelle": "08:00",
            "date_fin": "2099-11-01",
            "heure_fin_reelle": "16:30",
            "operateur": "ZZ-BETA",
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    status, loaded, raw = _http("GET", f"/api/essais/{essai['uid']}", headers=headers)
    assert status == 200, raw[:400]
    assert str(loaded.get("date_debut") or "")[:10] == "2099-11-01"
    assert str(loaded.get("heure_debut_reelle") or "").startswith("08:00")
    report = f"ESSAI:{essai['uid']}"
    from tests.doc01_signature_fixture import (
        TEST_PIN,
        _align_document_lab,
        _ensure_operator,
        current_user,
        ensure_pin,
        signed_submit,
    )

    ensure_pin(headers)
    me = current_user(headers)
    _align_document_lab(headers, report)
    _ensure_operator(headers, report)
    status, _realised, raw = _post(
        f"/api/rapports/validation/{report}/signatures",
        headers,
        {"responsibility": "realisation", "pin": TEST_PIN, "identity_email": me["email"]},
    )
    assert status == 200, raw[:400]
    status, _done, raw = _http(
        "PUT", f"/api/essais/{essai['uid']}", headers=headers,
        body=json.dumps({"statut": "Terminé", "operateur": "ZZ-BETA", "date_debut": "2099-11-01"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    status, _denied, raw = _http(
        "PUT", f"/api/essais/{essai['uid']}", headers=headers,
        body=json.dumps({"date_debut": "2099-11-02"}).encode(),
        content_type="application/json",
    )
    assert status == 409, raw[:400]
    submitted = signed_submit(headers, report, sign_realisation=False)
    assert submitted.get("status") == "À valider"
    status, _validated, raw = _post(
        f"/api/rapports/validation/{report}/validate", headers, {"comment": "ARCH-TEMPS"},
    )
    assert status == 200, raw[:400]
    status, _unlocked, raw = _post(
        f"/api/rapports/validation/{report}/unlock", headers,
        {"reason": "Correction de date", "correction_reasons": ["data_entry_error"]},
    )
    assert status == 200, raw[:400]
    status, corrected, raw = _http(
        "PUT", f"/api/essais/{essai['uid']}", headers=headers,
        body=json.dumps({"date_debut": "2099-11-03", "heure_debut_reelle": "09:15"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    row = _one("SELECT date_debut_reelle, heure_debut_reelle FROM core.essais WHERE id = %s", (essai["uid"],))
    assert str(row[0]) == "2099-11-03"
    assert str(row[1]).startswith("09:15")
