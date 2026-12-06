"""Consultation commune des fiches et compteurs d'intervention."""

from __future__ import annotations

import json

from app.core.essai_reference import build_essai_reference_from_row
from app.services.fiche_consultation import (
    intervention_counters,
    measurement_rows,
    method_role,
    present_laboratoire_essai,
    present_terrain_feuille,
    recorded_fiche_dates,
)
from tests.postgres_isolation import activate_disposable_postgres
from tests.test_essai_lifecycle import _context, _http, _login_headers, _post

CONSULTATION_DB = "ralab5_beta_tmp_consultation"


def test_recorded_fiche_dates_keep_planned_and_realized_apart():
    planned_only = recorded_fiche_dates(
        {"date_feuille": "2026-12-01"},
        {"preparation": {"date_prevue": "2026-12-01"}},
    )
    assert planned_only["date_prevue"] == "2026-12-01"
    assert planned_only["date_realisee"] == ""
    assert planned_only["date_realisee_fin"] == ""

    realized = recorded_fiche_dates(
        {"date_feuille": "2026-12-09", "created_at": "2026-11-28 13:04:00", "updated_at": "2026-11-28 13:04:00"},
        {"preparation": {"date_prevue": "2026-12-01"}, "meta": {"date_essai": "2026-12-09"}},
    )
    assert realized["date_prevue"] == "2026-12-01"
    assert realized["date_realisee"] == "2026-12-09"
    assert realized["created_at"] == "2026-11-28 13:04:00"
    assert realized["updated_at"] == "2026-11-28 13:04:00"

    period = recorded_fiche_dates(
        {"date_debut": "2026-12-09", "date_fin": "2026-12-12"},
        {},
    )
    assert period["date_prevue"] == ""
    assert period["date_realisee"] == "2026-12-09"
    assert period["date_realisee_fin"] == "2026-12-12"

    same_day = recorded_fiche_dates({"date_debut": "2026-12-09", "date_fin": "2026-12-09"}, {})
    assert same_day["date_realisee_fin"] == ""

    inherited = recorded_fiche_dates(
        {"date_feuille": "2026-12-01"},
        {"preparation": {"date_prevue": "2026-12-01"}, "meta": {"date_essai": "2026-12-01", "valeurs_heritees": ["date_essai"]}},
    )
    assert inherited["programmation_explicite"] is True
    assert inherited["date_realisee"] == ""

    sheet_only = recorded_fiche_dates({"date_feuille": "2026-11-27"}, {})
    assert sheet_only["programmation_explicite"] is False
    assert sheet_only["date_prevue"] == ""
    assert sheet_only["date_realisee"] == "2026-11-27"
    assert sheet_only["created_at"] == ""
    assert sheet_only["updated_at"] == ""


def test_pmt_feuille_is_an_essai_and_measurements_stay_separate():
    assert method_role("PMT") == "essai"
    assert method_role("DE") == "essai"
    assert method_role("PL") == "essai"
    assert method_role("SC") == "coupe"
    assert method_role("SO") == "coupe"
    assert method_role("SCB") == "essai"

    payload = {
        "points_rows": [{"point": "1"}, {"point": "2"}],
        "points": [{"point": "ne pas additionner"}],
    }
    assert len(measurement_rows(payload)) == 2
    assert measurement_rows({}) is None
    assert measurement_rows({"points": [{"a": 1}]}) == [{"a": 1}]
    assert len(measurement_rows({"rows": [{"Diamètre": "1"}, {"Diamètre": "2"}]})) == 2
    assert measurement_rows({"rows": ["pas un objet"]}) is None

    feuille = present_terrain_feuille({
        "uid": 85,
        "code_feuille": "PMT",
        "label": "Profondeur de macrotexture (PMT)",
        "reference": "2026-SP-PMT0001",
        "date_feuille": "2026-11-27",
        "operateur": "Marco",
        "statut": "Brouillon",
        "resultats_json": json.dumps(payload),
        "resultat_principal": None,
        "resultat_label": "",
        "resultat_unite": "",
        "points_count": 3,
    })
    assert feuille["identity"] == "feuille:85"
    assert feuille["objet"] == "essai"
    assert feuille["mesures_count"] == 0
    assert feuille["prevu_count"] == 2
    assert feuille["synthese"] in (None, "")
    measured = present_terrain_feuille({
        "uid": 86,
        "code_feuille": "PMT",
        "label": "PMT",
        "reference": "2026-SP-PMT0002",
        "resultats_json": json.dumps({
            "preparation": {
                "code": "PMT",
                "nb_points_prevus": "20",
                "date_prevue": "2026-12-01",
                "surfaces": [{"representation_id": 3, "revision_id": 9}],
            },
            "points_rows": [
                {"point": "P1", "profondeur_macrotexture_mm": "0.72"},
                {"point": "P2"},
            ],
        }),
    })
    assert measured["mesures_count"] == 1
    assert measured["prevu_count"] == 20
    assert measured["date_prevue"] == "2026-12-01"
    assert measured["representation_id"] == 3
    assert measured["revision_id"] == 9
    portance = present_terrain_feuille({
        "uid": 3,
        "code_feuille": "PL",
        "label": "Plaque",
        "reference": "2026-SP-PL0001",
        "resultats_json": json.dumps({"points_rows": [{}, {}]}),
    })
    assert portance["mesures_count"] == 2
    assert portance["prevu_count"] is None
    historique = present_terrain_feuille({
        "uid": 106,
        "code_feuille": "PMT",
        "label": "PMT",
        "reference": "2026-SP-PMT0003",
        "resultats_json": json.dumps({
            "resume": {"points": 0},
            "meta": {"provenance": {"statistiques_historiques": {"profondeur_moyenne_mm": 0.72}}},
        }),
    })
    assert historique["synthese"] == "Profondeur moyenne historique 0,72 mm"
    assert "points" not in (historique["synthese"] or "")
    assert "resultats_json" not in feuille

    coupe = present_terrain_feuille({
        "uid": 9,
        "code_feuille": "SC",
        "label": "Sondage",
        "reference": "2026-SP-SC0001",
        "resultats_json": "{}",
    })
    essai = present_laboratoire_essai({
        "uid": 85,
        "essai_code": "PMT",
        "type_essai": "Mesure de la profondeur de macrotexture",
        "statut": "Programmé",
        "source_label": "04_050326 Car. Péri Philip",
        "resultats": "{}",
        "resultat_principal": None,
    })
    assert essai["identity"] == "essai:85"
    assert essai["chrono"] == build_essai_reference_from_row(essai)
    assert essai["mesures_count"] is None
    assert essai["source_label"] == "04_050326 Car. Péri Philip"

    counters = intervention_counters(
        [feuille, coupe],
        [essai],
        [{"uid": 1}, {"uid": 2}, {"uid": 3}],
        [],
        [],
        [],
    )
    assert counters == {
        "essais": 2,
        "coupes": 1,
        "points_mesure": 0,
        "points_implantation": 3,
        "couches": 0,
        "prelevements": 0,
        "echantillons": 0,
    }


def test_consultation_lists_terrain_and_laboratoire_identities(monkeypatch):
    activate_disposable_postgres(monkeypatch, auth=True, database=CONSULTATION_DB)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    status, feuille, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "PMT",
        "label": "PMT consultation",
        "date_feuille": "2099-03-01",
        "operateur": "ZZ-BETA",
    })
    assert status == 201, raw[:400]
    status, saved, raw = _http(
        "PUT",
        f"/api/feuilles-terrain/{feuille['uid']}",
        headers=headers,
        body=json.dumps({
            "payload": {"points_rows": [{"point": "A", "profondeur_macrotexture_mm": "0.66"}, {"point": "B"}]},
            "operateur": "ZZ-BETA",
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    status, essai, raw = _post("/api/essais", headers, {
        "intervention_id": intervention["uid"],
        "essai_code": "IPI",
        "type_essai": "Indice portant immédiat",
        "statut": "Programmé",
    })
    assert status == 201, raw[:400]

    status, chain, raw = _http("GET", f"/api/interventions/{intervention['uid']}/linked-chain", headers=headers)
    assert status == 200, raw[:400]
    feuille_row = next(item for item in chain["feuilles_terrain"] if item["uid"] == feuille["uid"])
    essai_row = next(item for item in chain["essais"] if item["uid"] == essai["uid"])
    assert feuille_row["identity"] == f"feuille:{feuille['uid']}"
    assert feuille_row["objet"] == "essai"
    assert feuille_row["mesures_count"] == 1
    assert essai_row["identity"] == f"essai:{essai['uid']}"
    assert chain["compteurs"]["essais"] == 2
    assert chain["compteurs"]["coupes"] == 0
    assert chain["compteurs"]["points_mesure"] == 1
    assert chain["compteurs"]["points_implantation"] == 0

    status, listed, raw = _http("GET", "/api/consultation/fiches", headers=headers, query={"q": "PMT consultation"})
    assert status == 200, raw[:400]
    found = next(item for item in listed if item["identity"] == f"feuille:{feuille['uid']}")
    assert found["subject_kind"] == "feuille"
    assert found["chrono"] == (saved.get("reference") or feuille["reference"])
    assert found["mesures_count"] == 1
    status, by_code, raw = _http("GET", "/api/consultation/fiches", headers=headers, query={"q": "IPI"})
    assert status == 200, raw[:300]
    assert any(item["identity"] == f"essai:{essai['uid']}" for item in by_code)


def test_consultation_sync_does_not_create_essai(monkeypatch):
    activate_disposable_postgres(monkeypatch, auth=True, database="ralab5_beta_tmp_consultation_sync")
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    from app.core.domain_connection import open_domain

    core = open_domain("core")
    try:
        core.execute(
            "UPDATE interventions SET observations = ? WHERE id = ?",
            (json.dumps({
                "essai_code": "PMT",
                "essai_label": "Mesure de la profondeur de macrotexture",
                "payload": {"rows": [{"profondeur_macrotexture_mm": 0.72}]},
            }), intervention["uid"]),
        )
        core.commit()
    finally:
        core.close()

    status, before, raw = _http("GET", f"/api/interventions/{intervention['uid']}/linked-chain", headers=headers)
    assert status == 200, raw[:400]
    assert before["compteurs"]["essais"] == 0
    status, synced, raw = _http(
        "POST", f"/api/essais/interventions/{intervention['uid']}/sync", headers=headers,
    )
    assert status == 200 and synced == [], raw[:400]
    status, after, raw = _http("GET", f"/api/interventions/{intervention['uid']}/linked-chain", headers=headers)
    assert status == 200, raw[:400]
    assert after["compteurs"]["essais"] == 0
    assert after["feuilles_terrain"] == []
