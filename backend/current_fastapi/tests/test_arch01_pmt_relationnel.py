"""ARCH01 : persistance relationnelle PMT sur base PostgreSQL isolée."""
from __future__ import annotations

import json
import subprocess
import threading
from pathlib import Path

from app.core.database import connect_domain
from tests.postgres_isolation import activate_disposable_postgres
from tests.test_essai_lifecycle import _context
from tests.test_postgres_operational import _http, _pg
from tests.test_postgres_phase7c import _login_headers, _post

DATABASE = "ralab5_beta_tmp_arch01"
FRONTEND = Path(__file__).resolve().parents[3] / "frontend" / "react"


def _activate(monkeypatch):
    activate_disposable_postgres(monkeypatch, auth=True, database=DATABASE)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)


def _create_pmt(headers, intervention_id, **creation):
    from tests.norme_association_fixture import ensure_principal_association

    ensure_principal_association("PMT")
    body = {
        "intervention_id": intervention_id,
        "code_feuille": "PMT",
        "label": "PMT ARCH01",
        "date_feuille": "2099-03-01",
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
        body=json.dumps({"payload": payload, "operateur": "ZZ-BETA"}).encode(),
        content_type="application/json",
    )


def _get(headers, uid):
    status, feuille, raw = _http("GET", f"/api/feuilles-terrain/{uid}", headers=headers)
    assert status == 200, raw[:400]
    return feuille


def _stored(uid):
    with connect_domain("core") as conn:
        row = conn.execute(
            "SELECT resultats_json FROM feuilles_terrain WHERE id = ?",
            (uid,),
        ).fetchone()
        fiche = conn.execute("SELECT * FROM core.pmt_fiche WHERE feuille_id = ?", (uid,)).fetchone()
        points = conn.execute(
            "SELECT * FROM core.pmt WHERE feuille_id = ? ORDER BY ordre, id",
            (uid,),
        ).fetchall()
    return json.loads(row["resultats_json"] or "{}"), dict(fiche) if fiche else None, [dict(item) for item in points]


def test_arch01_pmt_relational_lifecycle(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)

    empty = _create_pmt(headers, intervention["uid"])
    stored_json, fiche, points = _stored(empty["uid"])
    assert fiche is not None
    assert points == []
    assert "points_rows" not in stored_json
    reopened = _get(headers, empty["uid"])
    assert reopened["payload"].get("points_rows") == []

    created = _create_pmt(
        headers,
        intervention["uid"],
        date_prevue="2099-03-01",
        nb_points_prevus="2",
        identification="Rue des Lilas",
        couche="Roulement",
        nature_revetement="BBSG",
        ftp_stored_path="ftp/demo",
        criteres={
            "individuel": {"actif": True, "pmt_min_mm": "0.6", "source": "CCTP", "reference": "A1"},
            "moyenne": {"actif": True, "pmt_moyenne_min_mm": "0.7", "source": "FTP", "reference": "F1"},
            "statistique": {
                "actif": True,
                "seuil_pmt_mm": "0.6",
                "proportion_min_pct": "80",
                "source": "CLIENT",
                "reference": "C1",
            },
        },
    )
    uid = created["uid"]
    payload = created["payload"]
    assert payload["meta"]["section_controlee"] == "Rue des Lilas"
    assert payload["meta"]["ftp_stored_path"] == "ftp/demo"
    assert len(payload["points_rows"]) == 2
    first_numbers = [row["numero_permanent"] for row in payload["points_rows"]]
    assert first_numbers[0] != first_numbers[1]

    payload["meta"].update({
        "partie_ouvrage": "Chaussée",
        "description_visuelle": "Surface homogène",
        "conditions_meteo": "Sec",
        "fabricant": "Centrale",
        "lieu_fabrication": "SP",
        "numero_formule": "F-12",
        "epaisseur_couche_cm": "6",
        "date_mise_en_oeuvre": "2099-02-20",
        "atelier_mise_en_oeuvre": "Atelier 1",
        "volume_materiau_mm3": "25000",
        "acquisition_pmt": "diametres_individuels",
        "conclusion_courte": "Conforme",
        "commentaires": "RAS",
        "ftp_lien": {},
        "ftp_identifiant": "FTP-1",
        "ftp_version": "2",
    })
    payload["points_rows"][0].update({
        "profil": "P10",
        "position_codes": ["G"],
        "acquisition": "diametres_individuels",
        "diametres_mm": ["200", "198", "202", "200"],
        "diametre_moyen_mm": "200",
        "volume_utilise_mm3": "25000",
        "pmt_mm": str((4 * 25000) / (3.141592653589793 * 200 * 200)),
        "profondeur_macrotexture_mm": str((4 * 25000) / (3.141592653589793 * 200 * 200)),
        "provenance_pmt": "calcule_ralab",
        "moteur_version": "1",
    })
    payload["points_rows"][1].update({
        "profil": "P20",
        "position_codes": ["A", "D"],
        "acquisition": "diametre_moyen",
        "diametre_moyen_saisi_mm": "180",
        "diametre_moyen_mm": "180",
        "volume_specifique_mm3": "24000",
        "volume_utilise_mm3": "24000",
        "pmt_mm": str((4 * 24000) / (3.141592653589793 * 180 * 180)),
        "profondeur_macrotexture_mm": str((4 * 24000) / (3.141592653589793 * 180 * 180)),
        "provenance_pmt": "calcule_ralab",
        "moteur_version": "1",
    })
    status, saved, raw = _put(headers, uid, payload)
    assert status == 200, raw[:500]
    again = _get(headers, uid)
    rows = again["payload"]["points_rows"]
    assert rows[0]["diametres_mm"][:4] == ["200", "198", "202", "200"]
    assert rows[1]["diametre_moyen_saisi_mm"] == "180"
    assert rows[1]["volume_specifique_mm3"] == "24000"
    assert again["payload"]["meta"]["volume_materiau_mm3"] == "25000"
    assert again["payload"]["meta"]["criteres"]["individuel"]["pmt_min_mm"] == "0.6"
    stored_json, fiche, points = _stored(uid)
    assert "points_rows" not in stored_json
    assert fiche["section_controlee"] == "Rue des Lilas"
    assert fiche["ftp_stored_path"] == "ftp/demo"
    assert points[0]["d1_mm"] is not None
    assert points[0]["d5_mm"] is None
    assert points[1]["pmt_saisie_mm"] is None

    rows.append({
        "point": "",
        "acquisition": "pmt_directe",
        "pmt_saisie_mm": "0.91",
        "pmt_mm": "0.91",
        "profondeur_macrotexture_mm": "0.91",
        "provenance_pmt": "saisi",
        "observation": "direct",
    })
    status, added, raw = _put(headers, uid, {**again["payload"], "points_rows": rows})
    assert status == 200, raw[:400]
    added_rows = added["payload"]["points_rows"]
    assert len(added_rows) == 3
    assert added_rows[2]["pmt_saisie_mm"] == "0.91"
    kept = [added_rows[0], added_rows[2]]
    status, trimmed, raw = _put(headers, uid, {**added["payload"], "points_rows": kept})
    assert status == 200, raw[:400]
    assert len(trimmed["payload"]["points_rows"]) == 2
    deleted_number = added_rows[1]["numero_permanent"]

    other = _create_pmt(
        headers,
        intervention["uid"],
        date_prevue="2099-03-02",
        nb_points_prevus="1",
        identification="Rue Haute",
    )
    other_number = other["payload"]["points_rows"][0]["numero_permanent"]
    assert other_number not in first_numbers
    assert other_number != deleted_number
    assert other["payload"]["meta"]["section_controlee"] == "Rue Haute"

    status, allocated, raw = _post(f"/api/feuilles-terrain/{uid}/numero-metier", headers, {})
    assert status in {200, 201}, raw[:300]
    concurrent = []

    def worker():
        status, body, raw = _post(f"/api/feuilles-terrain/{uid}/numero-metier", headers, {})
        concurrent.append((status, body, raw))

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    numbers = [item[1].get("numero_permanent") or item[1].get("numero") for item in concurrent if item[0] in {200, 201}]
    assert len(numbers) == 2
    assert numbers[0] != numbers[1]

    engine = subprocess.run(
        [
            "node",
            "--input-type=module",
            "-e",
            (
                "import { summarizePmtSheet } from './src/lib/pmt/engine.js';"
                "import { presentPmtReport } from './src/lib/pmt/reportPresentation.js';"
                "import { concept03PmtLabels } from './src/lib/reportDocumentStructure.js';"
                f"const payload = {json.dumps(trimmed['payload'])};"
                "const summary = summarizePmtSheet(payload.points_rows, { criteres: payload.meta.criteres, commonVolume: payload.meta.volume_materiau_mm3, surfaces: payload.preparation?.surfaces });"
                "const report = presentPmtReport(payload, { intervention_reference: 'INT0001' });"
                "if (!summary || summary.mesures < 1 || !report.rows.length) process.exit(2);"
                "if (!concept03PmtLabels()) process.exit(3);"
                "console.log(JSON.stringify({ mesures: summary.mesures, rows: report.rows.length, conformite: summary.conformite }));"
            ),
        ],
        cwd=str(FRONTEND),
        capture_output=True,
        text=True,
        check=False,
    )
    assert engine.returncode == 0, engine.stdout + engine.stderr

    dated = dict(trimmed["payload"])
    dated["meta"] = {**(dated.get("meta") or {}), "date_essai": "2099-03-01"}
    status, _dated, raw = _put(headers, uid, dated)
    assert status == 200, raw[:400]
    status, validated, raw = _post(f"/api/rapports/validation/PMT:{uid}/validate", headers, {"comment": "ARCH01"})
    assert status == 200, raw[:400]
    status, locked, raw = _put(headers, uid, trimmed["payload"])
    assert status == 409, raw[:300]
    status, unlocked, raw = _post(f"/api/rapports/validation/PMT:{uid}/unlock", headers, {
        "reason": "Correction contrôlée ARCH01",
        "correction_reasons": ["data_entry_error"],
    })
    assert status == 200, raw[:400]
    corrected = _get(headers, uid)
    corrected["payload"]["points_rows"][0]["observation"] = "corrigé"
    status, _saved, raw = _put(headers, uid, corrected["payload"])
    assert status == 200, raw[:400]
    status, revisions, raw = _http("GET", f"/api/rapports/validation/PMT:{uid}/revisions", headers=headers)
    assert status == 200, raw[:300]
    assert revisions["revisions"]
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

    stored_json, _fiche, _points = _stored(uid)
    assert "points_rows" not in stored_json
    assert _pg("SELECT to_regclass('core.pmt_essais')")[0] is None

    status, pl, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention["uid"],
        "code_feuille": "PL",
        "label": "PL témoin",
        "date_feuille": "2099-03-01",
        "operateur": "ZZ-BETA",
    })
    assert status == 201, raw[:400]
    status, _saved_pl, raw = _put(headers, pl["uid"], {"points_rows": [{"point": "1", "ev2": "80"}], "meta": {"note": "pl"}})
    assert status == 200, raw[:300]
    with connect_domain("core") as conn:
        pl_json = json.loads(conn.execute("SELECT resultats_json FROM feuilles_terrain WHERE id = ?", (pl["uid"],)).fetchone()[0])
        pmt_table = conn.execute("SELECT count(*) AS n FROM core.pmt WHERE feuille_id = ?", (pl["uid"],)).fetchone()
    assert pl_json["points_rows"][0]["ev2"] == "80"
    assert int(pmt_table["n"]) == 0


def test_arch01_null_measure_is_not_zero(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    feuille = _create_pmt(headers, intervention["uid"], nb_points_prevus="1", identification="Rue Vide")
    _stored_json, _fiche, points = _stored(feuille["uid"])
    assert points[0]["d1_mm"] is None
    assert points[0]["pmt_mm"] is None
    assert points[0]["volume_utilise_mm3"] is None
