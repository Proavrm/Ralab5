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
    from tests.norme_association_fixture import ensure_principal_association

    ensure_principal_association("PMT")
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
            "SELECT resultats_json, date_feuille, date_fin_reelle, operateur, norme, serie_id FROM feuilles_terrain WHERE id = ?",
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
    assert str(fiche["individuel_pmt_min_mm"]) in {"0.6", "0.60"}
    assert "criteres" not in fiche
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
    assert str(feuille["date_feuille"])[:10] == "2026-03-04"
    assert str(feuille["date_fin_reelle"] or "")[:10] == "2026-03-05"
    assert fiche["emplacement"] == "Carrefour nord"
    assert fiche["criteria_source"] == "CCTP"
    assert points[0]["pmt_mm"] is not None
    loaded = _get(headers, uid)
    assert str(loaded["payload"]["meta"]["date_essai"])[:10] == "2026-03-04"
    assert str(loaded["date_feuille"])[:10] == "2026-03-04"
    assert str(loaded["payload"]["meta"].get("date_fin_reelle") or "")[:10] == "2026-03-05"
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

    from tests.doc01_signature_fixture import signed_submit

    submitted = signed_submit(headers, f"PMT:{uid}")
    assert submitted.get("status") == "À valider"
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


def test_arch01_finalisation_operateurs_et_surface_unique(monkeypatch):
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
    operator = _pg("SELECT email, display_name FROM security.users WHERE email = %s", ("marco@nge.fr",))
    equipment = _pg("SELECT id, code, label FROM core.qualite_equipment ORDER BY id LIMIT 1")
    payload = _get(headers, uid)["payload"]
    payload["meta"]["date_essai"] = "2099-06-01"
    payload["meta"]["operateur"] = operator[1]
    payload["meta"]["operateurs"] = [operator[1]]
    payload["meta"]["operateur_identites"] = [
        {"email": operator[0], "display_name": operator[1], "source": "officiel"},
    ]
    payload["meta"]["equipement_utilise"] = {
        "equipment_id": equipment[0],
        "equipment_code": equipment[1],
        "materiel": equipment[2],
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
    status, _saved, raw = _put(headers, uid, payload)
    assert status == 200, raw[:400]
    _assert_operational_json_stripped(uid)
    with connect_domain("core") as conn:
        operators = conn.execute(
            "SELECT operateur_id, role, ordre FROM core.feuille_operateurs WHERE feuille_id = ? AND role = 'realisation'",
            (uid,),
        ).fetchall()
        stored_equipment = conn.execute(
            "SELECT equipment_id, role FROM core.feuille_equipements WHERE feuille_id = ? AND role = 'utilise'",
            (uid,),
        ).fetchall()
        fiche = conn.execute(
            """
            SELECT section_controlee, position_prevue_g, position_prevue_d, individuel_actif
            FROM core.pmt_fiche WHERE feuille_id = ?
            """,
            (uid,),
        ).fetchone()
        leftover = conn.execute(
            """
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'core' AND table_name IN ('pmt_surface', 'sujet_operateurs', 'sujet_equipements')
            """
        ).fetchall()
        jsonb = conn.execute(
            """
            SELECT column_name FROM information_schema.columns
            WHERE table_schema = 'core' AND table_name = 'pmt_fiche'
              AND column_name IN ('criteres', 'positions_prevues', 'statistiques_historiques', 'ftp_lien', 'ftp_caracteristiques')
            """
        ).fetchall()
        surface_key = conn.execute(
            """
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = 'core' AND table_name = 'pmt' AND column_name = 'surface_key'
            """
        ).fetchone()
    assert operators[0]["operateur_id"] == "marco@nge.fr"
    assert stored_equipment[0]["equipment_id"] == equipment[0]
    assert fiche["section_controlee"] == "Surface A"
    assert fiche["position_prevue_g"] is True
    assert leftover == []
    assert jsonb == []
    assert surface_key is None
    loaded = _get(headers, uid)
    assert loaded["payload"]["meta"]["operateur_identites"][0]["email"] == "marco@nge.fr"
    assert loaded["payload"]["meta"]["equipement_utilise"]["equipment_code"] == equipment[1]
    assert len(loaded["payload"]["preparation"]["surfaces"]) == 1
    assert loaded["payload"]["preparation"]["surfaces"][0]["identification"] == "Surface A"


def test_arch01_finalisation_decimal_comma_and_foreign_keys(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    created = _create_pmt(
        headers,
        intervention["uid"],
        date_prevue="2099-06-01",
        nb_points_prevus="1",
        identification="Rue Virgule",
        criteres={
            "individuel": {"actif": True, "pmt_min_mm": "0,4", "source": "CCTP", "reference": "A1"},
            "moyenne": {"actif": True, "pmt_moyenne_min_mm": "0,6", "source": "NORME", "reference": ""},
            "statistique": {"actif": True, "seuil_pmt_mm": "0,5", "proportion_min_pct": "90", "source": "CLIENT", "reference": ""},
        },
    )
    uid = created["uid"]
    _feuille, fiche, _points, _stored, _series = _assert_operational_json_stripped(uid)
    assert str(fiche["individuel_pmt_min_mm"]) in {"0.4", "0.40"}
    assert str(fiche["moyenne_pmt_moyenne_min_mm"]) in {"0.6", "0.60"}
    assert str(fiche["statistique_seuil_pmt_mm"]) in {"0.5", "0.50"}
    reopened = _get(headers, uid)
    assert reopened["payload"]["meta"]["criteres"]["individuel"]["pmt_min_mm"] == "0.4"
    payload = reopened["payload"]
    payload["meta"]["criteres"]["individuel"]["pmt_min_mm"] = "0,40"
    payload["meta"]["description_visuelle"] = "Homogène"
    status, _saved, raw = _put(headers, uid, payload)
    assert status == 200, raw[:400]
    _feuille, fiche, _points, _stored, _series = _assert_operational_json_stripped(uid)
    assert str(fiche["individuel_pmt_min_mm"]) in {"0.4", "0.40"}
    assert fiche["description_visuelle"] == "Homogène"
    with connect_domain("core") as conn:
        leftover = {
            row["column_name"]
            for row in conn.execute(
                """
                SELECT column_name FROM information_schema.columns
                WHERE table_schema = 'core' AND table_name = 'pmt_fiche'
                  AND column_name IN (
                    'criteria_pmt_min', 'hist_nombre_mesures', 'hist_pourcentage_conformes',
                    'hist_profondeur_moyenne_mm', 'hist_interpretation',
                    'constat_etat_apparent', 'constat_description', 'constat_anomalies'
                  )
                """
            ).fetchall()
        }
    assert leftover == set()
    with connect_domain("core") as conn:
        constraints = {
            row["conname"]
            for row in conn.execute(
                """
                SELECT conname FROM pg_constraint
                WHERE conrelid = 'core.pmt_fiche'::regclass AND contype = 'f'
                """
            ).fetchall()
        }
    assert "pmt_fiche_ftp_produit_id_fkey" in constraints
    assert "pmt_fiche_ftp_version_id_fkey" in constraints
    assert "pmt_fiche_representation_id_fkey" in constraints
    assert "pmt_fiche_revision_id_fkey" in constraints


def test_arch01_closure_merges_visual_and_keeps_inactive_historical_threshold(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    created = _create_pmt(
        headers,
        intervention["uid"],
        date_prevue="2099-07-01",
        nb_points_prevus="1",
        identification="Rue Cloture",
    )
    uid = created["uid"]
    reopened = _get(headers, uid)
    payload = reopened["payload"]
    payload["meta"]["description_visuelle"] = ""
    payload["meta"]["constat_visuel"] = {
        "etat_apparent": "Cole homogene",
        "description": "Uniforme",
        "anomalies": "RAS",
    }
    payload["meta"]["criteria_pmt_min"] = "0.4"
    payload["meta"]["criteres"] = {
        "individuel": {"actif": False, "pmt_min_mm": "", "source": "", "reference": ""},
        "moyenne": {"actif": False, "pmt_moyenne_min_mm": "", "source": "", "reference": ""},
        "statistique": {"actif": False, "seuil_pmt_mm": "", "proportion_min_pct": "", "source": "", "reference": ""},
    }
    payload["meta"]["statistiques_historiques"] = {
        "nombre_mesures": "8",
        "pmt_moyenne_mm": "0.72",
        "pmt_min_mm": "0.51",
        "pmt_max_mm": "0.91",
        "pmt_ecart_type_mm": "0.12",
        "interpretation": "Import historique",
    }
    status, _saved, raw = _put(headers, uid, payload)
    assert status == 200, raw[:400]
    _feuille, fiche, _points, stored, _series = _assert_operational_json_stripped(uid)
    assert "Uniforme" in fiche["description_visuelle"]
    assert "Cole homogene" in fiche["description_visuelle"]
    assert "RAS" in fiche["description_visuelle"]
    assert fiche["individuel_actif"] is False
    assert str(fiche["individuel_pmt_min_mm"]) in {"0.4", "0.40"}
    archive = stored.get("meta") if isinstance(stored.get("meta"), dict) else {}
    assert isinstance(archive.get("synthese_source"), dict)
    assert archive["synthese_source"]["pmt_moyenne_mm"] == "0.72"
    reopened = _get(headers, uid)
    assert reopened["payload"]["meta"]["criteria_pmt_min"] == "0.4"
    assert reopened["payload"]["meta"]["criteres"]["individuel"]["actif"] is False
    assert reopened["payload"]["meta"]["statistiques_historiques"]["pmt_moyenne_mm"] == "0.72"
    assert "Uniforme" in reopened["payload"]["meta"]["description_visuelle"]
