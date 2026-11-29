"""Créneau d'intervention : une date, une nuit, une période. Base isolée."""
from __future__ import annotations

import json

from tests.postgres_isolation import activate_disposable_postgres
from tests.test_essai_lifecycle import _context
from tests.test_postgres_operational import _http
from tests.test_postgres_phase7c import _login_headers


def test_intervention_creneau_save_reload(monkeypatch):
    activate_disposable_postgres(monkeypatch, auth=True, database="ralab5_beta_tmp_creneau")
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    uid = intervention["uid"]

    def put(body):
        status, saved, raw = _http(
            "PUT",
            f"/api/interventions/{uid}",
            headers=headers,
            body=json.dumps(body).encode(),
            content_type="application/json",
        )
        assert status == 200, raw[:500]
        status, loaded, raw = _http("GET", f"/api/interventions/{uid}", headers=headers)
        assert status == 200, raw[:500]
        assert loaded["uid"] == saved["uid"]
        return loaded

    day = put({
        "date_intervention": "2026-12-09",
        "date_fin": None,
        "heure_debut": "08:00",
        "heure_fin": "17:00",
    })
    assert day["date_intervention"].startswith("2026-12-09")
    assert not str(day["date_fin"] or "").strip()
    assert day["heure_debut"] == "08:00"
    assert day["heure_fin"] == "17:00"

    night = put({
        "date_intervention": "2026-12-09",
        "date_fin": None,
        "heure_debut": "22:00",
        "heure_fin": "06:00",
        "observations": json.dumps({"notes_terrain": "historique", "heure_debut": "21:00", "heure_fin": "05:00"}),
    })
    assert night["heure_debut"] == "22:00"
    assert night["heure_fin"] == "06:00"
    assert not str(night["date_fin"] or "").strip()
    assert "historique" in night["observations"]

    span = put({
        "date_intervention": "2026-12-09",
        "date_fin": "2026-12-12",
        "heure_debut": "",
        "heure_fin": "",
    })
    assert span["date_intervention"].startswith("2026-12-09")
    assert span["date_fin"].startswith("2026-12-12")
    assert span["heure_debut"] == ""
    assert span["heure_fin"] == ""

    cleared = put({
        "date_intervention": "2026-12-09",
        "date_fin": None,
    })
    assert not str(cleared["date_fin"] or "").strip()
    assert cleared["date_intervention"].startswith("2026-12-09")
