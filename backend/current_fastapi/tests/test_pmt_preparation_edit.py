"""Modification de la préparation PMT. Base isolée, aucun essai historique réécrit."""
from __future__ import annotations

import json

from app.core.database import connect_domain
from tests.postgres_isolation import activate_disposable_postgres
from tests.test_essai_lifecycle import _context
from tests.test_postgres_operational import _http
from tests.test_postgres_phase7c import _login_headers, _post


def test_pmt_preparation_can_be_reprogrammed(monkeypatch):
    activate_disposable_postgres(monkeypatch, auth=True, database="ralab5_beta_tmp_preparation")
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)

    status, historical, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "PMT",
        "label": "PMT historique",
        "date_feuille": "2020-06-22",
    })
    assert status == 201, raw[:400]
    assert "preparation" not in (historical.get("payload") or {})
    status, listed, raw = _http("GET", f"/api/interventions/{intervention['uid']}/linked-chain", headers=headers)
    assert status == 200, raw[:400]
    shown = next(item for item in listed["feuilles_terrain"] if item["uid"] == historical["uid"])
    assert shown["programmation_explicite"] is False
    assert shown["date_prevue"] == ""
    assert shown["date_realisee"] == "2020-06-22"

    status, created, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "PMT",
        "label": "PMT préparé",
        "creation": {
            "date_prevue": "2099-01-04",
            "nb_points_prevus": "2",
            "technicien_prevu": "Prévu",
            "identification": "Voie 1",
        },
    })
    assert status == 201, raw[:400]
    uid = created["uid"]

    def prepare(body):
        return _http(
            "PUT",
            f"/api/feuilles-terrain/{uid}/preparation",
            headers=headers,
            body=json.dumps(body).encode(),
            content_type="application/json",
        )

    night_body = {
        "date_prevue": "2099-01-04",
        "plusieurs_jours": False,
        "heure_debut": "22:00",
        "heure_fin": "06:00",
        "nb_points_prevus": "3",
        "techniciens_prevus": ["Prévu", "Second"],
        "identification": "Voie 1",
    }
    status, refused, raw = prepare(night_body)
    assert status == 409, raw[:500]
    assert "écart" in raw.decode()
    status, unchanged, raw = _http("GET", f"/api/feuilles-terrain/{uid}", headers=headers)
    assert status == 200, raw[:300]
    assert unchanged["payload"]["preparation"]["heure_debut"] in ("", None)
    status, night, raw = prepare({**night_body, "motif": "Nuit acceptée"})
    assert status == 200, raw[:500]
    preparation = night["payload"]["preparation"]
    assert preparation["heure_debut"] == "22:00"
    assert preparation["heure_fin"] == "06:00"
    assert preparation["date_fin_prevue"] == ""
    assert len(night["payload"]["points_rows"]) == 3
    assert night["payload"]["meta"].get("date_essai", "") == ""
    assert "date_essai" not in (night["payload"]["meta"].get("valeurs_heritees") or [])
    assert night["payload"]["meta"]["section_controlee"] == "Voie 1"
    assert night["payload"]["meta"]["operateurs"] == ["Prévu", "Second"]
    assert night["reference"] == created["reference"]

    measured = dict(night["payload"])
    measured["points_rows"][0]["profondeur_macrotexture_mm"] = "0.91"
    measured["meta"]["date_essai"] = "2099-01-05"
    measured["meta"]["operateurs"] = ["Réalisé"]
    measured["meta"]["operateur"] = "Réalisé"
    status, _saved, raw = _http(
        "PUT",
        f"/api/feuilles-terrain/{uid}",
        headers=headers,
        body=json.dumps({"payload": measured, "operateur": "Réalisé"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]

    shift_body = {
        "date_prevue": "2099-01-06",
        "plusieurs_jours": True,
        "date_fin_prevue": "2099-01-08",
        "nb_points_prevus": "1",
        "techniciens_prevus": ["Réalisé"],
        "identification": "Voie 1",
    }
    status, blocked, raw = prepare(shift_body)
    assert status == 409, raw[:500]
    status, protected, raw = _http("GET", f"/api/feuilles-terrain/{uid}", headers=headers)
    assert protected["payload"]["meta"]["date_essai"] == "2099-01-05"
    status, shifted, raw = prepare({**shift_body, "motif": "Période confirmée"})
    assert status == 200, raw[:500]
    assert shifted["payload"]["meta"]["date_essai"] == "2099-01-05"
    assert shifted["payload"]["points_rows"][0]["profondeur_macrotexture_mm"] == "0.91"
    assert shifted["operateur"] == "Réalisé"
    assert shifted["payload"]["meta"]["operateur"] == "Réalisé"
    assert shifted["payload"]["preparation"]["date_fin_prevue"] == "2099-01-08"

    before = shifted["updated_at"]
    status, same, raw = prepare({
        "date_prevue": "2099-01-06",
        "plusieurs_jours": True,
        "date_fin_prevue": "2099-01-08",
        "nb_points_prevus": "1",
        "techniciens_prevus": ["Réalisé"],
        "identification": "Voie 1",
    })
    assert status == 200, raw[:400]
    assert same["updated_at"] == before

    with connect_domain("core") as conn:
        events = conn.execute(
            "SELECT event_type, details FROM essai_events WHERE subject_kind = 'feuille' AND subject_id = ? ORDER BY id",
            (uid,),
        ).fetchall()
    assert len(events) == 2
    assert all(event["event_type"] == "preparation_modifiee" for event in events)

    status, other, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "PL",
        "label": "PL inchangé",
    })
    assert status == 201, raw[:400]
    portance = dict(other["payload"])
    portance["points"] = [{"ev2_mpa": "80"}]
    portance["preparation"] = {
        **(portance.get("preparation") or {}),
        "criteres": {"objectif_ev2": "50"},
        "zones": [
            {"id": "z1", "methode": "PL", "identification": "PF", "nb_points_prevus": "2", "points": [{"code": "1"}]},
            {"id": "z2", "methode": "PL", "identification": "Accotement", "nb_points_prevus": "1", "points": [{"code": "2"}]},
        ],
    }
    status, _stored, raw = _http(
        "PUT",
        f"/api/feuilles-terrain/{other['uid']}",
        headers=headers,
        body=json.dumps({"payload": portance}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    status, programmed, raw = _http(
        "PUT",
        f"/api/feuilles-terrain/{other['uid']}/preparation",
        headers=headers,
        body=json.dumps({
            "date_prevue": "2099-03-04",
            "heure_debut": "22:00",
            "heure_fin": "06:00",
            "nb_points_prevus": "9",
            "technicien_prevu": "Équipe nuit",
            "motif": "Programmation hors période confirmée",
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:500]
    assert programmed["payload"]["points"][0]["ev2_mpa"] == "80"
    assert programmed["payload"]["preparation"]["criteres"]["objectif_ev2"] == "50"
    assert [zone["nb_points_prevus"] for zone in programmed["payload"]["preparation"]["zones"]] == ["2", "1"]
    assert programmed["payload"]["preparation"]["date_prevue"] == "2099-03-04"
    assert programmed["payload"]["preparation"]["heure_fin"] == "06:00"

    status, essai, raw = _post("/api/essais", headers, {
        "intervention_id": intervention["uid"],
        "essai_code": "IPI",
        "type_essai": "Indice portant immédiat",
        "statut": "Programmé",
        "operateur": "Réalisé labo",
        "resultats": json.dumps({"valeur": "12"}),
    })
    assert status == 201, raw[:400]
    status, laboratory, raw = _http(
        "PUT",
        f"/api/essais/{essai['uid']}/preparation",
        headers=headers,
        body=json.dumps({
            "date_prevue": "2099-05-01",
            "plusieurs_jours": True,
            "date_fin_prevue": "2099-05-03",
            "nb_points_prevus": "3",
            "technicien_prevu": "Prévu labo",
            "motif": "Programmation laboratoire confirmée",
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:500]
    stored_results = laboratory["resultats"]
    if isinstance(stored_results, str):
        stored_results = json.loads(stored_results)
    assert stored_results["valeur"] == "12"
    assert stored_results["preparation"]["date_fin_prevue"] == "2099-05-03"
    assert stored_results["preparation"]["nb_points_prevus"] == "3"
    assert laboratory["operateur"] == "Prévu labo"
    assert not str(laboratory.get("date_debut") or "").strip()

    with connect_domain("core") as conn:
        conn.execute("UPDATE feuilles_terrain SET lifecycle_status = 'Émis' WHERE id = ?", (uid,))
        conn.commit()
    status, _locked, raw = prepare({"date_prevue": "2099-02-01", "identification": "Voie 1"})
    assert status == 409, raw[:300]


def test_modal_fields_survive_save_database_and_reread(monkeypatch):
    activate_disposable_postgres(monkeypatch, auth=True, database="ralab5_beta_tmp_preparation_fields")
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    sent = {
        "date_prevue": "2099-04-02",
        "nb_points_prevus": "4",
        "techniciens_prevus": ["CLARA", "DEFAY Baptiste"],
        "technicien_prevu": "CLARA, DEFAY Baptiste",
        "identification": "Section A",
        "couche": "Roulement",
        "nature_revetement": "BBSG",
    }
    status, created, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "PMT",
        "label": "PMT champs",
        "creation": sent,
    })
    assert status == 201, raw[:500]
    uid = created["uid"]
    reference = created["reference"]

    def stored_meta():
        with connect_domain("core") as conn:
            row = conn.execute(
                "SELECT reference, operateur, resultats_json FROM feuilles_terrain WHERE id = ?",
                (uid,),
            ).fetchone()
        from app.services.pmt_relational import load_pmt_operational_payload

        with connect_domain("core") as conn:
            payload = load_pmt_operational_payload(conn, uid, row["resultats_json"], "PMT")
        return row["reference"], row["operateur"], payload

    db_reference, db_operator, db_payload = stored_meta()
    assert db_reference == reference
    assert db_operator == "CLARA, DEFAY Baptiste"
    assert db_payload["meta"]["operateurs"] == ["CLARA", "DEFAY Baptiste"]
    assert db_payload["meta"]["couche"] == "Roulement"
    assert db_payload["meta"]["produit_controle"] == "BBSG"
    assert db_payload["meta"]["section_controlee"] == "Section A"
    assert len(db_payload["points_rows"]) == 4
    assert created["payload"]["meta"]["couche"] == "Roulement"
    assert created["payload"]["meta"]["produit_controle"] == "BBSG"
    assert created["operateur"] == "CLARA, DEFAY Baptiste"

    modified = {
        **sent,
        "techniciens_prevus": ["CLARA", "DEFAY Baptiste"],
        "technicien_prevu": "CLARA, DEFAY Baptiste",
        "couche": "Liaison",
        "nature_revetement": "BBM",
    }
    status, updated, raw = _http(
        "PUT",
        f"/api/feuilles-terrain/{uid}/preparation",
        headers=headers,
        body=json.dumps(modified).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:500]
    assert updated["uid"] == uid
    assert updated["reference"] == reference
    assert updated["payload"]["meta"]["couche"] == "Liaison"
    assert updated["payload"]["meta"]["produit_controle"] == "BBM"
    assert updated["payload"]["meta"]["operateurs"] == ["CLARA", "DEFAY Baptiste"]
    assert updated["operateur"] == "CLARA, DEFAY Baptiste"
    _db_reference, db_operator, db_payload = stored_meta()
    assert db_operator == "CLARA, DEFAY Baptiste"
    assert db_payload["meta"]["couche"] == "Liaison"
    assert db_payload["meta"]["produit_controle"] == "BBM"

    status, reread, raw = _http("GET", f"/api/feuilles-terrain/{uid}", headers=headers)
    assert status == 200, raw[:400]
    assert reread["reference"] == reference
    assert reread["payload"]["meta"]["couche"] == "Liaison"
    assert reread["payload"]["meta"]["produit_controle"] == "BBM"
    assert reread["payload"]["meta"]["operateurs"] == ["CLARA", "DEFAY Baptiste"]

    sheet = json.loads(json.dumps(reread["payload"]))
    sheet["meta"]["couche"] = "Base"
    sheet["meta"]["produit_controle"] = "GB"
    sheet["meta"]["operateurs"] = ["MARCO"]
    sheet["meta"]["operateur"] = "MARCO"
    status, _sheet_saved, raw = _http(
        "PUT",
        f"/api/feuilles-terrain/{uid}",
        headers=headers,
        body=json.dumps({"payload": sheet, "operateur": "MARCO"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    status, after_sheet, raw = _http("GET", f"/api/feuilles-terrain/{uid}", headers=headers)
    assert status == 200, raw[:400]
    assert after_sheet["reference"] == reference
    assert after_sheet["operateur"] == "MARCO"
    assert after_sheet["payload"]["meta"]["couche"] == "Base"
    assert after_sheet["payload"]["meta"]["produit_controle"] == "GB"
    assert after_sheet["payload"]["meta"]["operateurs"] == ["MARCO"]
    _db_reference, db_operator, db_payload = stored_meta()
    assert db_operator == "MARCO"
    assert db_payload["meta"]["couche"] == "Base"
    assert db_payload["meta"]["produit_controle"] == "GB"
