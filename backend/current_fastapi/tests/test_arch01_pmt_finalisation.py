"""ARCH01 : finalisation relationnelle PMT, JSON opérationnel dépouillé."""
from __future__ import annotations

import json

import psycopg

from app.core.database import connect_domain
from tests.postgres_isolation import activate_disposable_postgres
from tests.test_essai_lifecycle import _context
from tests.test_postgres_operational import _http, _pg, _url
from tests.test_postgres_phase7c import _login_headers, _post

DATABASE = "ralab5_beta_tmp_arch01f"
FORBIDDEN_JSON = (
    "points_rows",
    "points",
    "resume",
    "preparation",
    "document_signatures",
    "redacteur",
    "rapport_status",
    "validation_status",
)
FORBIDDEN_META = (
    "date_essai",
    "operateur",
    "operateurs",
    "operateur_identites",
    "norme",
    "section_controlee",
    "criteres",
    "emplacement",
    "ftp_lien",
    "ftp_caracteristiques",
    "equipement_utilise",
    "demande_id",
    "intervention_id",
)


def _activate(monkeypatch):
    activate_disposable_postgres(monkeypatch, auth=True, database=DATABASE)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)


def _create_pmt(headers, intervention_id, **creation):
    body = {
        "intervention_id": intervention_id,
        "code_feuille": "PMT",
        "label": "PMT ARCH01F",
        "date_feuille": "",
        "operateur": "ZZ-BETA",
    }
    if creation:
        body["creation"] = creation
    status, feuille, raw = _post("/api/feuilles-terrain", headers, body)
    assert status == 201, raw[:500]
    return feuille


def _put(headers, uid, payload):
    return _http(
        "PUT",
        f"/api/feuilles-terrain/{uid}",
        headers=headers,
        body=json.dumps({"payload": payload, "operateur": payload.get("meta", {}).get("operateur") or "ZZ-BETA"}).encode(),
        content_type="application/json",
    )


def _get(headers, uid):
    status, feuille, raw = _http("GET", f"/api/feuilles-terrain/{uid}", headers=headers)
    assert status == 200, raw[:400]
    return feuille


def _assert_operational_json_stripped(uid):
    with connect_domain("core") as conn:
        feuille = conn.execute(
            "SELECT resultats_json, date_feuille, operateur, norme, serie_id FROM feuilles_terrain WHERE id = ?",
            (uid,),
        ).fetchone()
        stored = json.loads(feuille["resultats_json"] or "{}")
        series = None
        if feuille["serie_id"] is not None:
            series_row = conn.execute(
                "SELECT payload_json FROM series_essais_terrain WHERE id = ?",
                (int(feuille["serie_id"]),),
            ).fetchone()
            series = json.loads(series_row["payload_json"] or "{}") if series_row is not None else {}
        fiche = conn.execute("SELECT * FROM core.pmt_fiche WHERE feuille_id = ?", (uid,)).fetchone()
        points = conn.execute(
            "SELECT * FROM core.pmt WHERE feuille_id = ? ORDER BY ordre, id",
            (uid,),
        ).fetchall()
    for payload in (stored, series or {}):
        for key in FORBIDDEN_JSON:
            assert key not in payload, key
        meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
        for key in FORBIDDEN_META:
            assert key not in meta, key
        assert "points_rows" not in json.dumps(payload)
    return dict(feuille), dict(fiche) if fiche else None, [dict(item) for item in points], stored, series


def test_arch01_finalisation_write_paths_keep_relational_store(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    created = _create_pmt(
        headers,
        intervention["uid"],
        date_prevue="2099-05-01",
        nb_points_prevus="2",
        identification="Rue Finale",
        couche="Roulement",
        nature_revetement="BBSG",
        criteres={
            "individuel": {"actif": True, "pmt_min_mm": "0.6", "source": "CCTP", "reference": "A1"},
            "moyenne": {"actif": False, "pmt_moyenne_min_mm": "", "source": "", "reference": ""},
            "statistique": {"actif": False, "seuil_pmt_mm": "", "proportion_min_pct": "", "source": "", "reference": ""},
        },
    )
    uid = created["uid"]
    feuille, fiche, points, stored, series = _assert_operational_json_stripped(uid)
    assert fiche is not None
    assert fiche["section_controlee"] == "Rue Finale"
    assert fiche["individuel_pmt_min_mm"] == "0.6"
    assert fiche["criteres"] in ({}, "{}", None) or fiche["criteres"] == {}
    assert len(points) == 2
    reopened = _get(headers, uid)
    assert reopened["payload"]["meta"]["section_controlee"] == "Rue Finale"
    assert reopened["payload"]["meta"]["criteres"]["individuel"]["pmt_min_mm"] == "0.6"
    assert len(reopened["payload"]["points_rows"]) == 2
    assert "resume" not in (stored or {})

    payload = reopened["payload"]
    payload["meta"]["date_essai"] = "04-05/03/2026"
    payload["meta"]["norme"] = "NF EN 13036-1:2010"
    payload["meta"]["operateur"] = "ZZ-BETA"
    payload["meta"]["emplacement"] = "Carrefour nord"
    payload["meta"]["criteria_source"] = "CCTP"
    payload["meta"]["description_visuelle"] = "Homogène"
    payload["points_rows"][0].update({
        "acquisition": "pmt_directe",
        "pmt_saisie_mm": "0.82",
        "pmt_mm": "0.82",
        "profondeur_macrotexture_mm": "0.82",
        "surface_id": "s1",
    })
    status, saved, raw = _put(headers, uid, payload)
    assert status == 200, raw[:500]
    feuille, fiche, points, _stored, _series = _assert_operational_json_stripped(uid)
    assert feuille["date_feuille"] == "04-05/03/2026"
    assert fiche["emplacement"] == "Carrefour nord"
    assert fiche["criteria_source"] == "CCTP"
    assert points[0]["pmt_mm"] is not None
    loaded = _get(headers, uid)
    assert loaded["payload"]["meta"]["date_essai"] == "04-05/03/2026"
    assert loaded["date_feuille"] == "04-05/03/2026"
    assert loaded["payload"]["meta"]["emplacement"] == "Carrefour nord"

    payload = loaded["payload"]
    payload["meta"]["date_essai"] = "2099-05-02"
    status, _saved, raw = _put(headers, uid, payload)
    assert status == 200, raw[:300]
    feuille, _fiche, _points, _stored, _series = _assert_operational_json_stripped(uid)
    assert feuille["date_feuille"] == "2099-05-02"
    assert _get(headers, uid)["payload"]["meta"]["date_essai"] == "2099-05-02"

    payload = _get(headers, uid)["payload"]
    payload["meta"]["date_essai"] = ""
    status, _saved, raw = _put(headers, uid, payload)
    assert status == 200, raw[:300]
    feuille, _fiche, _points, _stored, _series = _assert_operational_json_stripped(uid)
    assert (feuille["date_feuille"] or "") == ""
    assert (_get(headers, uid)["payload"]["meta"].get("date_essai") or "") == ""

    payload = _get(headers, uid)["payload"]
    payload["meta"]["date_essai"] = "2099-05-03"
    status, _saved, raw = _put(headers, uid, payload)
    assert status == 200, raw[:300]

    redacteur_email = _pg(
        """
        SELECT u.email FROM security.users u
        JOIN core.laboratoires l ON upper(u.service_code) = upper(l.code)
        WHERE u.is_active = 1
          AND u.employment_level_code IN ('chef_section_laboratoire', 'chef_section_laboratoire_principal')
        ORDER BY CASE WHEN upper(u.service_code) = 'SP' THEN 0 ELSE 1 END, u.email
        LIMIT 1
        """
    )[0]
    status, designated, raw = _http(
        "PUT",
        f"/api/rapports/validation/PMT:{uid}/redacteur",
        headers=headers,
        body=json.dumps({"email": redacteur_email}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:500]
    feuille, _fiche, points, stored, series = _assert_operational_json_stripped(uid)
    with connect_domain("core") as conn:
        redacteur = conn.execute(
            "SELECT redacteur_email, redacteur_display_name FROM feuilles_terrain WHERE id = ?",
            (uid,),
        ).fetchone()
    assert redacteur["redacteur_email"]
    loaded = _get(headers, uid)
    assert loaded["payload"]["redacteur"]["email"] == redacteur["redacteur_email"]
    assert len(points) == 2

    status, submitted, raw = _post(
        f"/api/rapports/validation/PMT:{uid}/status",
        headers,
        {"action": "submit", "status": "À valider"},
    )
    assert status == 200, raw[:400]
    _assert_operational_json_stripped(uid)
    assert _pg("SELECT lifecycle_status FROM core.feuilles_terrain WHERE id = %s", (uid,))[0] == "À valider"

    status, validated, raw = _post(
        f"/api/rapports/validation/PMT:{uid}/validate",
        headers,
        {"comment": "ARCH01F"},
    )
    assert status == 200, raw[:400]
    _assert_operational_json_stripped(uid)
    status, revisions, raw = _http("GET", f"/api/rapports/validation/PMT:{uid}/revisions", headers=headers)
    assert status == 200, raw[:300]
    revision_no = revisions["revisions"][0]["revision_no"]
    status, frozen, raw = _http(
        "GET",
        f"/api/rapports/validation/PMT:{uid}/revisions/{revision_no}",
        headers=headers,
    )
    assert status == 200, raw[:300]
    snapshot = frozen.get("payload") if isinstance(frozen.get("payload"), dict) else frozen
    frozen_payload = snapshot.get("payload") if isinstance(snapshot.get("payload"), dict) else snapshot
    assert frozen_payload.get("points_rows")

    status, unlocked, raw = _post(
        f"/api/rapports/validation/PMT:{uid}/unlock",
        headers,
        {"reason": "Correction contrôlée ARCH01F", "correction_reasons": ["data_entry_error"]},
    )
    assert status == 200, raw[:400]
    _feuille, _fiche, _points, stored, _series = _assert_operational_json_stripped(uid)
    loaded = _get(headers, uid)
    assert loaded["lifecycle_status"]
    corrected = loaded["payload"]
    corrected["points_rows"][0]["observation"] = "corrigé"
    status, _saved, raw = _put(headers, uid, corrected)
    assert status == 200, raw[:400]
    _assert_operational_json_stripped(uid)
    assert _get(headers, uid)["payload"]["points_rows"][0]["observation"] == "corrigé"

    with psycopg.connect(_url()) as connection:
        connection.execute(
            "UPDATE core.feuilles_terrain SET resultats_json = %s WHERE id = %s",
            (json.dumps({"meta": {"provenance": "archive"}}, ensure_ascii=False), uid),
        )
        connection.execute(
            """
            UPDATE core.series_essais_terrain
            SET payload_json = %s
            WHERE id = (SELECT serie_id FROM core.feuilles_terrain WHERE id = %s)
            """,
            (json.dumps({"transfert": {"lot": "archive"}}, ensure_ascii=False), uid),
        )
        connection.commit()
    stripped_read = _get(headers, uid)
    assert stripped_read["payload"]["meta"]["section_controlee"] == "Rue Finale"
    assert stripped_read["payload"]["meta"]["date_essai"] == "2099-05-03"
    assert len(stripped_read["payload"]["points_rows"]) == 2
    assert stripped_read["payload"]["points_rows"][0]["observation"] == "corrigé"
    _assert_operational_json_stripped(uid)


def test_arch01_finalisation_operateurs_et_surfaces(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    created = _create_pmt(
        headers,
        intervention["uid"],
        nb_points_prevus="1",
        identification="Surface A",
    )
    uid = created["uid"]
    payload = _get(headers, uid)["payload"]
    payload["meta"]["date_essai"] = "2099-06-01"
    payload["meta"]["operateur"] = "Opérateur A"
    payload["meta"]["operateurs"] = ["Opérateur A"]
    payload["meta"]["operateur_identites"] = [
        {"email": "zz-operateur@nge.fr", "display_name": "Opérateur A", "source": "officiel"},
    ]
    payload["meta"]["equipement_utilise"] = {
        "equipment_code": "PMT-1",
        "materiel": "Macrotexture",
        "exterieur": "",
    }
    payload["preparation"]["surfaces"] = [
        {
            **payload["preparation"]["surfaces"][0],
            "id": "s1",
            "identification": "Surface A",
            "positions_prevues": ["G", "D"],
        },
        {
            "id": "s2",
            "identification": "Surface B",
            "partie_ouvrage": "BAU",
            "couche": "Roulement",
            "positions_prevues": ["A"],
            "criteres": payload["meta"]["criteres"],
        },
    ]
    payload["points_rows"][0]["surface_id"] = "s1"
    status, _saved, raw = _put(headers, uid, payload)
    assert status == 200, raw[:400]
    _assert_operational_json_stripped(uid)
    with connect_domain("core") as conn:
        operators = conn.execute(
            "SELECT display_name, email FROM core.sujet_operateurs WHERE subject_kind = 'feuille' AND subject_id = ? AND role = 'realisation'",
            (uid,),
        ).fetchall()
        equipment = conn.execute(
            "SELECT code, label FROM core.sujet_equipements WHERE subject_kind = 'feuille' AND subject_id = ? AND role = 'utilise'",
            (uid,),
        ).fetchall()
        surfaces = conn.execute(
            "SELECT surface_key, identification FROM core.pmt_surface WHERE feuille_id = ? ORDER BY ordre",
            (uid,),
        ).fetchall()
        point = conn.execute(
            "SELECT surface_key FROM core.pmt WHERE feuille_id = ?",
            (uid,),
        ).fetchone()
        fiche = conn.execute(
            "SELECT position_prevue_g, position_prevue_d, criteres FROM core.pmt_fiche WHERE feuille_id = ?",
            (uid,),
        ).fetchone()
    assert operators[0]["email"] == "zz-operateur@nge.fr"
    assert equipment[0]["code"] == "PMT-1"
    assert [row["surface_key"] for row in surfaces] == ["s1", "s2"]
    assert point["surface_key"] == "s1"
    assert fiche["position_prevue_g"] is True
    loaded = _get(headers, uid)
    assert loaded["payload"]["meta"]["operateur_identites"][0]["email"] == "zz-operateur@nge.fr"
    assert len(loaded["payload"]["preparation"]["surfaces"]) == 2
    assert loaded["payload"]["preparation"]["surfaces"][1]["identification"] == "Surface B"
