"""Fase 7 — fluxo Demande → Campagne → Intervention → EV2 → validation → rapport.

Exclusivamente PostgreSQL descartável (ralab5_beta_tmp_*).
Não escreve em ralab5_beta nem em ralab5_beta_test persistente.
Um resultado SQLite não conta como validação deste ficheiro.
"""
from __future__ import annotations

import json
import sqlite3

import psycopg

from tests.test_postgres_operational import _http, _pg, _postgres, _url
from tests.test_postgres_phase7c import _login_headers, _post

AFFAIRE_REF = "2099-RA-9999"
TECHNICIEN = "Tech Fase7 PG"
EQUIPEMENT = "Plaque EV2 FASE7-PL-01"


def _rnd(value, digits):
    if value is None:
        return None
    return float(f"{float(value):.{int(digits)}f}")


def _to_float(value):
    if value is None or value == "":
        return None
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _average(values, digits):
    if not values:
        return None
    return _rnd(sum(values) / len(values), digits)


def _independent_pl_resultats(payload: dict) -> dict:
    points = []
    for row in payload.get("points") or []:
        ev1 = _to_float(row.get("ev1_mpa"))
        ev2 = _to_float(row.get("ev2_mpa"))
        ratio = None
        if ev1 not in (None, 0) and ev2 is not None:
            ratio = _rnd(ev2 / ev1, 2)
        points.append({**row, "rapport_ev2_ev1": ratio})
    ev1_values = [_to_float(p.get("ev1_mpa")) for p in points]
    ev1_values = [v for v in ev1_values if v is not None]
    ev2_values = [_to_float(p.get("ev2_mpa")) for p in points]
    ev2_values = [v for v in ev2_values if v is not None]
    ratio_values = [p["rapport_ev2_ev1"] for p in points if p["rapport_ev2_ev1"] is not None]
    critere = _to_float(payload.get("critere_ev2_min_mpa"))
    judged = [p for p in points if _to_float(p.get("ev2_mpa")) is not None]
    taux = None
    if critere is not None and judged:
        ok = sum(1 for p in judged if _to_float(p.get("ev2_mpa")) >= critere)
        taux = _rnd((ok / len(judged)) * 100, 0)
    return {
        "moyenne_ev1_mpa": _average(ev1_values, 1),
        "moyenne_ev2_mpa": _average(ev2_values, 1),
        "moyenne_rapport_ev2_ev1": _average(ratio_values, 2),
        "valeur_min_mpa": _rnd(min(ev2_values), 1) if ev2_values else None,
        "valeur_max_mpa": _rnd(max(ev2_values), 1) if ev2_values else None,
        "taux_conformes_percent": taux,
        "nb_points": len(ev2_values),
        "points": points,
    }


def _pl_payload():
    payload = {
        "operateur": TECHNICIEN,
        "date_essai": "2099-06-15",
        "materiel": EQUIPEMENT,
        "partie_ouvrage": "Plateforme PST",
        "nature_materiau": "Grave non traitée 0/31.5",
        "diametre_plaque_mm": "600",
        "source_criteres": "CCTP affaire 2099-RA-9999",
        "critere_ev2_min_mpa": "80",
        "points": [
            {"id": 1, "point_no": "1", "localisation": "PK 12+100", "ev1_mpa": 45, "ev2_mpa": 80, "observation": ""},
            {"id": 2, "point_no": "2", "localisation": "PK 12+140", "ev1_mpa": 50, "ev2_mpa": 90, "observation": ""},
            {"id": 3, "point_no": "3", "localisation": "PK 12+180", "ev1_mpa": 40, "ev2_mpa": 70, "observation": "sous critère"},
        ],
        "conclusion": "",
    }
    payload.update(_independent_pl_resultats(payload))
    return payload


def _assert_tmp_database():
    name = _pg("SELECT current_database()")[0]
    assert str(name).startswith("ralab5_beta_tmp_"), name
    assert str(name) not in {"ralab5_beta", "ralab5_beta_test"}
    return str(name)


def _cleanup():
    with psycopg.connect(_url()) as connection:
        assert str(connection.execute("SELECT current_database()").fetchone()[0]).startswith("ralab5_beta_tmp_")
        affaire_ids = [
            row[0]
            for row in connection.execute("SELECT id FROM core.affaires_rst WHERE reference = %s", (AFFAIRE_REF,))
        ]
        demande_ids = [
            row[0]
            for row in connection.execute("SELECT id FROM core.demandes WHERE demandeur = %s", ("FASE7-PG",))
        ]
        if affaire_ids:
            extra = connection.execute(
                "SELECT id FROM core.demandes WHERE affaire_rst_id = ANY(%s)",
                (affaire_ids,),
            )
            demande_ids = list({*demande_ids, *[row[0] for row in extra]})
        if demande_ids:
            intervention_ids = [
                row[0]
                for row in connection.execute(
                    "SELECT id FROM core.interventions WHERE demande_id = ANY(%s)",
                    (demande_ids,),
                )
            ]
            if intervention_ids:
                connection.execute(
                    "DELETE FROM core.feuilles_terrain WHERE intervention_id = ANY(%s)",
                    (intervention_ids,),
                )
                connection.execute(
                    "DELETE FROM core.series_essais_terrain WHERE intervention_id = ANY(%s)",
                    (intervention_ids,),
                )
                connection.execute(
                    "DELETE FROM core.interventions WHERE id = ANY(%s)",
                    (intervention_ids,),
                )
            connection.execute("DELETE FROM core.campagnes WHERE demande_id = ANY(%s)", (demande_ids,))
            connection.execute("DELETE FROM core.demande_documents WHERE demande_id = ANY(%s)", (demande_ids,))
            connection.execute("DELETE FROM core.demande_prestations WHERE demande_id = ANY(%s)", (demande_ids,))
            connection.execute("DELETE FROM core.demande_enabled_modules WHERE demande_id = ANY(%s)", (demande_ids,))
            connection.execute("DELETE FROM core.demande_preparations WHERE demande_id = ANY(%s)", (demande_ids,))
            connection.execute("DELETE FROM core.demandes WHERE id = ANY(%s)", (demande_ids,))
        if affaire_ids:
            connection.execute("DELETE FROM core.affaires_rst WHERE id = ANY(%s)", (affaire_ids,))
        connection.commit()


def test_fase7_flow_persists_on_postgres_only(monkeypatch):
    _postgres(monkeypatch)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    database_name = _assert_tmp_database()
    _cleanup()

    def refuse_sqlite(*_args, **_kwargs):
        raise AssertionError("O fluxo Fase 7 abriu SQLite com o motor postgres.")

    monkeypatch.setattr(sqlite3, "connect", refuse_sqlite)

    headers = _login_headers()
    oracle = _independent_pl_resultats(_pl_payload())
    assert oracle["moyenne_ev2_mpa"] == 80.0
    assert oracle["taux_conformes_percent"] == 67.0

    status, affaire, raw = _post("/api/affaires", headers, {
        "reference": AFFAIRE_REF,
        "client": "FASE7 Client Isolé PG",
        "chantier": "Plateforme compactage FASE7",
        "site": "Aire d'essai FASE7",
        "adresse_ouvrage": "1 rue du Laboratoire, 69000 Lyon",
        "responsable": "Marco FASE7",
        "statut": "En cours",
    })
    assert status == 201, raw[:400]
    affaire_id = affaire["uid"]

    status, missing, raw = _post("/api/demandes_rst", headers, {"demandeur": "FASE7-PG"})
    assert status in {400, 422}, raw[:300]

    status, demande, raw = _post("/api/demandes_rst", headers, {
        "affaire_rst_id": affaire_id,
        "labo_code": "SP",
        "demandeur": "FASE7-PG",
        "nature": "Contrôle de compactage de plateforme",
        "description": "Campagne EV2 / essai à la plaque NF P 94-117-1",
        "type_mission": "Contrôle d'exécution",
        "observations": "PK 12+100 à 12+180",
    })
    assert status == 201, raw[:400]
    demande_id = demande["uid"]
    assert demande["affaire_ref"] == AFFAIRE_REF
    assert demande["chantier"] == "Plateforme compactage FASE7"

    status, updated, raw = _http(
        "PUT", f"/api/demandes_rst/{demande_id}", headers=headers,
        body=json.dumps({"observations": "PK 12+100 à 12+180 — plateforme PST", "priorite": "Haute"}).encode(),
        content_type="application/json",
    )
    assert status == 200 and updated["priorite"] == "Haute", raw[:300]

    status, _modules, raw = _http(
        "PUT", f"/api/demandes_rst/{demande_id}/enabled-modules", headers=headers,
        body=json.dumps({"modules": [
            {"module_code": "interventions", "is_enabled": True},
            {"module_code": "essais_terrain", "is_enabled": True},
        ]}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]

    status, catalog, raw = _http("GET", "/api/intervention-campaigns/catalog/types", headers=headers)
    assert status == 200, raw[:300]
    codes = {item.get("code") for item in catalog}
    assert "SUIV-PLAT" in codes
    assert "PLAQ" not in codes

    status, campagne, raw = _post("/api/intervention-campaigns", headers, {
        "demande_id": demande_id,
        "code": "SUIV-PLAT",
        "label": "Suivi plateforme FASE7",
        "designation": "Contrôle compactage / portance EV2",
        "zone_scope": "PK 12+100 à 12+180",
        "criteres_controle": "EV2 ≥ 80 MPa",
        "livrables_attendus": "Rapport PL NF P 94-117-1",
        "responsable_technique": TECHNICIEN,
        "labo_code": "SP",
    })
    assert status == 201, raw[:400]
    campagne_id = campagne["uid"]
    assert campagne.get("code") == "SUIV-PLAT" or campagne.get("type_campagne") == "SUIV-PLAT"

    status, blocked, raw = _post("/api/interventions", headers, {
        "demande_id": demande_id,
        "campagne_id": campagne_id,
        "type_intervention": "Essai de plaque",
        "sujet": "Contrôle EV2",
        "statut": "En cours",
        "technicien": "",
        "date_intervention": "2099-06-15",
        "labo_code": "SP",
    })
    assert status == 400, raw[:300]

    status, intervention, raw = _post("/api/interventions", headers, {
        "demande_id": demande_id,
        "campagne_id": campagne_id,
        "type_intervention": "Essai de plaque",
        "sujet": "Contrôle EV2 plateforme FASE7",
        "statut": "Planifiée",
        "technicien": TECHNICIEN,
        "date_intervention": "2099-06-15",
        "labo_code": "SP",
        "zone": "PK 12+100 à 12+180",
    })
    assert status == 201, raw[:400]
    intervention_id = intervention["uid"]
    assert int(intervention.get("campagne_id") or 0) == int(campagne_id)

    status, second, raw = _post("/api/interventions", headers, {
        "demande_id": demande_id,
        "campagne_id": campagne_id,
        "type_intervention": "Essai de plaque",
        "sujet": "Recontrôle EV2 FASE7",
        "statut": "Planifiée",
        "technicien": TECHNICIEN,
        "date_intervention": "2099-06-16",
        "labo_code": "SP",
        "zone": "PK 12+200",
    })
    assert status == 201, raw[:400]
    assert second["uid"] != intervention_id

    status, rescheduled, raw = _http(
        "PUT", f"/api/interventions/{intervention_id}", headers=headers,
        body=json.dumps({
            "date_intervention": "2099-06-17",
            "statut": "En cours",
            "technicien": TECHNICIEN,
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    assert str(rescheduled.get("date_intervention") or "").startswith("2099-06-17")

    from tests.norme_association_fixture import ensure_principal_association

    ensure_principal_association("PL")
    status, feuille, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention_id,
        "code_feuille": "PL",
        "label": "Essai à la plaque EV2 FASE7",
        "date_feuille": "2099-06-17",
        "operateur": TECHNICIEN,
    })
    assert status == 201, raw[:400]
    feuille_id = feuille["uid"]
    assert feuille["code_feuille"] == "PL"
    assert int(feuille["intervention_id"]) == intervention_id

    payload = _pl_payload()
    status, saved, raw = _http(
        "PUT", f"/api/feuilles-terrain/{feuille_id}", headers=headers,
        body=json.dumps({
            "label": "Essai à la plaque EV2 FASE7",
            "date_feuille": "2099-06-17",
            "operateur": TECHNICIEN,
            "payload": payload,
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    assert saved["payload"]["moyenne_ev2_mpa"] == oracle["moyenne_ev2_mpa"]
    assert saved["payload"]["taux_conformes_percent"] == oracle["taux_conformes_percent"]
    assert saved["payload"]["materiel"] == EQUIPEMENT

    # Nova ligação PostgreSQL — persistência real, não a transação HTTP anterior.
    with psycopg.connect(_url()) as connection:
        db = connection.execute("SELECT current_database()").fetchone()[0]
        assert str(db) == database_name
        stored = connection.execute(
            """
            SELECT f.code_feuille, f.operateur, f.intervention_id, f.demande_id, f.campagne_id,
                   f.resultats_json, i.technicien, i.campagne_id, d.affaire_rst_id, a.reference
            FROM core.feuilles_terrain f
            JOIN core.interventions i ON i.id = f.intervention_id
            JOIN core.demandes d ON d.id = f.demande_id
            JOIN core.affaires_rst a ON a.id = d.affaire_rst_id
            WHERE f.id = %s
            """,
            (feuille_id,),
        ).fetchone()
    assert stored is not None
    assert stored[0] == "PL"
    assert stored[1] == TECHNICIEN
    assert int(stored[2]) == intervention_id
    assert int(stored[3]) == demande_id
    assert int(stored[4]) == int(campagne_id)
    stored_payload = json.loads(stored[5] or "{}")
    assert stored_payload["moyenne_ev2_mpa"] == 80.0
    assert stored_payload["materiel"] == EQUIPEMENT
    assert stored[6] == TECHNICIEN
    assert int(stored[7]) == int(campagne_id)
    assert int(stored[8]) == affaire_id
    assert stored[9] == AFFAIRE_REF

    report_id = f"PL:{feuille_id}"
    status, inbox, raw = _http("GET", "/api/rapports/validation", headers=headers)
    assert status == 200, raw[:300]
    match = [item for item in inbox if str(item.get("uid") or "").upper() == report_id]
    assert match, f"{report_id} ausente da file: {str(inbox)[:400]}"
    assert match[0]["affair"] == AFFAIRE_REF

    status, validated, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
        "action": "validate",
        "status": "Validé technique",
        "comment": "Contrôle FASE7 PG — 2/3 points ≥ 80 MPa",
        "user": TECHNICIEN,
    })
    assert status == 200, raw[:400]
    assert validated.get("persisted") is True

    status, after, raw = _http("GET", f"/api/feuilles-terrain/{feuille_id}", headers=headers)
    assert status == 200, raw[:300]
    assert after["payload"].get("rapport_status") == "Validé technique"

    status, locked, raw = _http(
        "PUT", f"/api/feuilles-terrain/{feuille_id}", headers=headers,
        body=json.dumps({"payload": payload, "operateur": "Autre"}).encode(),
        content_type="application/json",
    )
    assert status == 409, raw[:300]

    status, correction, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
        "action": "revision_requested",
        "comment": "Recalcul point 3",
        "correction_reasons": ["error_after_validation"],
        "user": TECHNICIEN,
    })
    assert status == 200 and correction.get("persisted") is True, raw[:300]

    status, unlocked, raw = _http(
        "PUT", f"/api/feuilles-terrain/{feuille_id}", headers=headers,
        body=json.dumps({
            "label": "Essai à la plaque EV2 FASE7",
            "date_feuille": "2099-06-17",
            "operateur": TECHNICIEN,
            "payload": payload,
        }).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]
    assert unlocked["payload"]["moyenne_ev2_mpa"] == 80.0

    status, revalidated, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
        "action": "validate",
        "status": "Validé technique",
        "user": TECHNICIEN,
    })
    assert status == 200 and revalidated.get("persisted") is True, raw[:300]

    with psycopg.connect(_url()) as connection:
        row = connection.execute(
            "SELECT resultats_json FROM core.feuilles_terrain WHERE id = %s",
            (feuille_id,),
        ).fetchone()
        count_inter = connection.execute(
            "SELECT COUNT(*) FROM core.interventions WHERE campagne_id = %s",
            (campagne_id,),
        ).fetchone()[0]
    final_payload = json.loads(row[0] or "{}")
    assert final_payload.get("rapport_status") == "Validé technique"
    assert final_payload["moyenne_ev2_mpa"] == 80.0
    assert int(count_inter) == 2

    status, preview, raw = _post(f"/api/rapports/validation/{report_id}/preview", headers, {})
    assert status == 200 and preview.get("ok") is True, raw[:300]

    _cleanup()
    leftover = _pg("SELECT COUNT(*) FROM core.affaires_rst WHERE reference = %s", (AFFAIRE_REF,))[0]
    assert int(leftover) == 0
