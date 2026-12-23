"""Recette PMT A54-A72 sur PostgreSQL isolé. Aucune écriture sur ralab5_beta."""
from __future__ import annotations

import json

from app.core.database import connect_domain
from app.services.temporal_socle import feuille_real_changed
from tests.postgres_isolation import activate_disposable_postgres
from tests.test_essai_lifecycle import _context
from tests.test_postgres_operational import _http
from tests.test_postgres_phase7c import _login_headers, _post

DATABASE = "ralab5_beta_tmp_pmt_final21_suite"


def _activate(monkeypatch):
    activate_disposable_postgres(monkeypatch, auth=True, database=DATABASE)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)


def _create_pmt(headers, intervention_id, **creation):
    body = {
        "intervention_id": intervention_id,
        "code_feuille": "PMT",
        "label": "PMT recette",
        "operateur": "ZZ-BETA",
    }
    if creation:
        body["creation"] = creation
    status, feuille, raw = _post("/api/feuilles-terrain", headers, body)
    assert status == 201, raw[:500]
    return feuille


def _put(headers, uid, payload, extra=None):
    body = {"payload": payload, "operateur": "ZZ-BETA"}
    if extra:
        body.update(extra)
    return _http(
        "PUT",
        f"/api/feuilles-terrain/{uid}",
        headers=headers,
        body=json.dumps(body).encode(),
        content_type="application/json",
    )


def _get(headers, uid):
    status, feuille, raw = _http("GET", f"/api/feuilles-terrain/{uid}", headers=headers)
    assert status == 200, raw[:400]
    return feuille


def test_feuille_real_changed_ignores_hydrated_empty_hours():
    row = {
        "date_debut_reelle": "2026-12-01",
        "heure_debut_reelle": None,
        "date_fin_reelle": None,
        "heure_fin_reelle": None,
    }
    incoming = {
        "date_feuille": "2026-12-01",
        "heure_debut_reelle": "",
        "date_fin_reelle": "",
        "heure_fin_reelle": "",
    }
    assert feuille_real_changed(row, incoming) is False
    incoming["date_feuille"] = "2026-12-02"
    assert feuille_real_changed(row, incoming) is True


def test_pmt_save_without_date_change_and_ftp_persist(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    created = _create_pmt(
        headers,
        intervention["uid"],
        date_prevue="2099-04-01",
        nb_points_prevus="1",
        identification="Section A",
        criteres={
            "individuel": {"actif": True, "pmt_min_mm": "0.40", "source": "CCTP", "reference": ""},
            "moyenne": {"actif": True, "pmt_moyenne_min_mm": "0.60", "source": "Norme ou référentiel", "reference": ""},
            "statistique": {
                "actif": True,
                "seuil_pmt_mm": "0.50",
                "proportion_min_pct": "90",
                "source": "Exigence client",
                "reference": "",
            },
        },
    )
    uid = created["uid"]
    payload = created["payload"]
    payload["meta"]["date_essai"] = "2099-04-02"
    payload["meta"]["heure_debut_reelle"] = ""
    payload["meta"]["heure_fin_reelle"] = ""
    payload["points_rows"][0].update({
        "acquisition": "pmt_directe",
        "pmt_saisie_mm": "0,72",
        "pmt_mm": "0,72",
        "profondeur_macrotexture_mm": "0,72",
        "provenance_pmt": "saisi",
    })
    status, saved, raw = _put(headers, uid, payload, extra={"date_feuille": "2099-04-02"})
    assert status == 200, raw[:500]
    first_number = saved["payload"]["points_rows"][0]["numero_permanent"]

    reopened = _get(headers, uid)
    unchanged = reopened["payload"]
    unchanged["meta"]["lieu_fabrication"] = "SEG — Chêne-en-Semine"
    unchanged["meta"]["lieu_fabrication_designation"] = "SEG — Chêne-en-Semine"
    unchanged["meta"]["produit_controle"] = "BB 6 Perrin 50/70 Roulement"
    unchanged["meta"]["numero_formule"] = "FORMULE 060 P"
    unchanged["meta"]["ftp_identifiant"] = "FTP002.01"
    status, persisted, raw = _put(
        headers,
        uid,
        unchanged,
        extra={
            "date_feuille": reopened.get("date_feuille") or unchanged["meta"].get("date_essai"),
            "heure_debut_reelle": "",
            "date_fin_reelle": "",
            "heure_fin_reelle": "",
        },
    )
    assert status == 200, raw[:600]
    status, finished, raw = _http(
        "POST",
        f"/api/rapports/validation/PMT:{uid}/status",
        headers=headers,
        body=json.dumps({"action": "submit", "status": "À valider"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:500]
    with connect_domain("core") as conn:
        conn.execute("UPDATE feuilles_terrain SET statut = ? WHERE id = ?", ("Terminé", uid))
        conn.commit()
    locked = _get(headers, uid)["payload"]
    locked["meta"]["lieu_fabrication"] = "SEG — modification refusée"
    status, _denied, raw = _put(
        headers,
        uid,
        locked,
        extra={"date_feuille": reopened.get("date_feuille") or locked["meta"].get("date_essai")},
    )
    assert status == 409, raw[:400]
    again = _get(headers, uid)
    meta = again["payload"]["meta"]
    assert meta["lieu_fabrication"] == "SEG — Chêne-en-Semine"
    assert meta["produit_controle"] == "BB 6 Perrin 50/70 Roulement"
    assert meta["numero_formule"] == "FORMULE 060 P"
    assert meta["ftp_identifiant"] == "FTP002.01"
    assert again["payload"]["points_rows"][0]["numero_permanent"] == first_number
    assert again.get("documentary", {}).get("essai_code") == "PMT"

    with connect_domain("core") as conn:
        fiche = conn.execute(
            "SELECT lieu_fabrication, produit_controle, numero_formule, ftp_identifiant FROM core.pmt_fiche WHERE feuille_id = ?",
            (uid,),
        ).fetchone()
        stored = json.loads(conn.execute("SELECT resultats_json FROM feuilles_terrain WHERE id = ?", (uid,)).fetchone()["resultats_json"] or "{}")
        hours = conn.execute(
            "SELECT heure_debut_reelle, heure_fin_reelle FROM feuilles_terrain WHERE id = ?",
            (uid,),
        ).fetchone()
    assert fiche["produit_controle"] == "BB 6 Perrin 50/70 Roulement"
    assert fiche["numero_formule"] == "FORMULE 060 P"
    assert fiche["ftp_identifiant"] == "FTP002.01"
    assert "points_rows" not in stored
    assert hours["heure_debut_reelle"] is None
    assert hours["heure_fin_reelle"] is None

    status, listed, raw = _http("GET", "/api/rapports/validation", headers=headers)
    assert status == 200, raw[:400]
    items = listed if isinstance(listed, list) else listed.get("items") or listed.get("reports") or []
    match = next(
        (
            item for item in items
            if str(item.get("source_uid") or "") == str(uid) or str(item.get("uid") or "") == f"PMT:{uid}"
        ),
        None,
    )
    assert match is not None
    assert match.get("criterion_sources") == ["CCTP", "Norme ou référentiel", "Exigence client"]
    assert match.get("missing_criterion_sources") == []

    withdrawn = again["payload"]
    withdrawn["meta"].update({
        "lieu_fabrication": "",
        "produit_controle": "",
        "numero_formule": "",
        "ftp_identifiant": "",
        "ftp_designation": "",
        "ftp_stored_path": "",
    })
    status, cleared, raw = _put(
        headers,
        uid,
        withdrawn,
        extra={"date_feuille": again.get("date_feuille") or withdrawn["meta"].get("date_essai")},
    )
    assert status == 409, raw[:500]
    cleared_meta = _get(headers, uid)["payload"]["meta"]
    assert cleared_meta["lieu_fabrication"] == "SEG — Chêne-en-Semine"
    assert cleared_meta["produit_controle"] == "BB 6 Perrin 50/70 Roulement"
    assert cleared_meta["numero_formule"] == "FORMULE 060 P"
    assert cleared_meta["ftp_identifiant"] == "FTP002.01"

    changed = again["payload"]
    changed["meta"]["date_essai"] = "2099-04-03"
    status, _blocked, raw = _put(headers, uid, changed, extra={"date_feuille": "2099-04-03"})
    assert status == 409, raw[:400]
