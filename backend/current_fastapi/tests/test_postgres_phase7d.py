"""Percursos de ensaio e de folha ainda em aberto.

A igualdade aqui é informática: o mesmo código grava e resume os mesmos
valores nos dois motores. Não confirma uma norma nem um resultado de laboratório.
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import tempfile
from pathlib import Path

import psycopg

from api.essais import _compute_result_summary
from app.core.domain_connection import open_domain, use_bound_connection
from tests.test_postgres_operational import (
    MARKER,
    SQLITE,
    _cleanup_markers,
    _http,
    _postgres,
    _restore_sequences,
    _sequences,
    _signature,
)
from tests.test_postgres_phase7c import _cleanup_phase7c, _login_headers, _post, _same

FRONTEND_SRC = Path(__file__).resolve().parents[3] / "frontend" / "react" / "src"


def _forms() -> dict:
    directory = Path(tempfile.mkdtemp(prefix="ralab-form-7d-"))
    (directory / "num-stub.mjs").write_text(
        """
export function num(value) {
  const text = typeof value === "string" ? value.trim().replace(",", ".") : value
  const parsed = parseFloat(text)
  return Number.isNaN(parsed) ? null : parsed
}
export function rnd(value, digits = 2) {
  return value === null || value === undefined ? null : parseFloat(Number(value).toFixed(digits))
}
""".strip(),
        encoding="utf-8",
    )
    (directory / "hook.mjs").write_text(
        """
export async function resolve(specifier, context, nextResolve) {
  if (specifier === "@/components/essais/essaiFormUi") {
    return { url: process.env.RALAB_NUM_STUB, shortCircuit: true }
  }
  return nextResolve(specifier, context)
}
""".strip(),
        encoding="utf-8",
    )
    (directory / "run.mjs").write_text(
        """
import { register } from "node:module"
import { pathToFileURL } from "node:url"
register(process.env.RALAB_HOOK, pathToFileURL(process.env.RALAB_RUNNER_DIR + "/"))
const src = process.env.RALAB_SRC
const ca = await import(pathToFileURL(src + "/lib/caEssai.js").href)
const mo = await import(pathToFileURL(src + "/lib/moEssai.js").href)
const ph = await import(pathToFileURL(src + "/lib/phEssai.js").href)
const tx = await import(pathToFileURL(src + "/lib/txEssai.js").href)
const es = await import(pathToFileURL(src + "/lib/esEssai.js").href)
const pn = await import(pathToFileURL(src + "/lib/pnEssai.js").href)
const cbr = await import(pathToFileURL(src + "/lib/cbrEssai.js").href)
const df = await import(pathToFileURL(src + "/lib/dfEssai.js").href)
const we = await import(pathToFileURL(src + "/lib/weEssai.js").href)
const pnInput = {
  m_moule: 1000, v_moule: 1000, type_proctor: "normal",
  points: [
    { id: 1, actif: true, w: 8, m_tot: 2800 },
    { id: 2, actif: true, w: 12, m_tot: 3000 },
    { id: 3, actif: true, w: 16, m_tot: 2900 },
  ],
}
const curve = pn.buildProctorCurve(pnInput)
const cbrPoint = cbr.calcCBRPoint(2.5, 4)
console.log(JSON.stringify({
  ca: ca.computeCaResultats({ prise_essai_g: "10", volume_titre_ml: "12,5", facteur_titre: "2", blanc_ml: "1" }),
  mo: mo.computeMoResultats({ m1: "10", m2: "20", m3: "18" }),
  ph: ph.computePhResultats({ ph_eau: "7,456", ph_kcl: "6,8" }),
  tx: tx.computeTxResultats({ argiles: "20", limons_fins: "20", limons_grossiers: "15", sables_fins: "25", sables_grossiers: "20" }),
  es: es.computeEsResultats({ determinations: [{ h1: 100, h2: 80, h2v: 70, actif: true }] }),
  pn: { ...pnInput, wOPN: curve.wOPN, rho_d_OPN: curve.rhoOPN },
  cbrPoint,
  df: df.computeDfResultats({ points: [{ gauche: 10, axe: 20, droite: 30 }, { gauche: 12, axe: 22, droite: 32 }], critere_deflexion_100e_mm: "15" }),
  we: we.serializeWeResultats({ determinations: [{ actif: true, m1: "10", m2: "20", m3: "18" }] }),
}))
""".strip(),
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["RALAB_SRC"] = str(FRONTEND_SRC)
    env["RALAB_NUM_STUB"] = (directory / "num-stub.mjs").resolve().as_uri()
    env["RALAB_HOOK"] = (directory / "hook.mjs").resolve().as_uri()
    env["RALAB_RUNNER_DIR"] = str(directory)
    completed = subprocess.run(
        ["node", str(directory / "run.mjs")],
        cwd=directory,
        env=env,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return json.loads(completed.stdout)


def _sqlite_summary(code: str, type_essai: str, payload: dict):
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute(
        "CREATE TABLE essais (id INTEGER PRIMARY KEY, echantillon_id INTEGER, essai_code TEXT, type_essai TEXT, resultats TEXT)"
    )
    connection.execute("CREATE TABLE echantillons (id INTEGER PRIMARY KEY, observations TEXT)")
    summary = _compute_result_summary(
        code, type_essai, json.dumps(payload), conn=connection, echantillon_id=1, essai_id=None,
    )
    connection.close()
    return summary


def _stored(essai: dict) -> dict:
    raw = essai.get("resultats")
    if isinstance(raw, str):
        return json.loads(raw or "{}")
    return raw or {}


def _assert_summary(essai: dict, code: str, type_essai: str, payload: dict, principal, unit: str, label: str):
    sqlite_summary = _sqlite_summary(code, type_essai, payload)
    assert sqlite_summary == (principal, unit, label), (code, sqlite_summary)
    assert essai["resultat_unite"] == unit, code
    assert essai["resultat_label"] == label, code
    assert _same(essai["resultat_principal"], principal), (code, essai["resultat_principal"], principal)


def test_remaining_essai_and_feuille_paths(monkeypatch):
    _postgres(monkeypatch)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    forms = _forms()
    assert forms["ca"]["ca_pct"] == 2.3
    assert forms["mo"]["mo_pct"] == 20
    assert forms["ph"]["resultat"] == 7.46
    assert forms["tx"]["limons_totaux"] == 35
    assert forms["tx"]["classe_texture"] == "Limon argilo-sableux"
    assert forms["es"]["es"] == 80
    assert forms["pn"]["wOPN"] == 11.78
    assert forms["pn"]["rho_d_OPN"] == 1.786
    assert forms["cbrPoint"]["cbr"] == 20
    assert forms["df"]["moyenne_axe"] == 21
    assert forms["df"]["taux_conformes_percent"] == 67
    assert forms["we"]["w_moyen"] == 25

    before = _sequences()
    tables = (
        "essais", "feuilles_terrain", "points_terrain", "series_essais_terrain",
        "sondage_couches", "echantillons", "prelevements",
        "interventions", "demandes", "campagnes", "affaires_rst",
    )
    signatures = {table: _signature(table) for table in tables}
    headers = _login_headers()
    core = open_domain("core", rollback=True)
    created = []
    try:
        with use_bound_connection(core):
            status, affaire, raw = _post("/api/affaires", headers, {
                "reference": MARKER, "client": "ZZ-BETA", "chantier": "ZZ-BETA", "responsable": "ZZ-BETA",
            })
            assert status == 201, raw[:300]
            status, demande, raw = _post("/api/demandes_rst", headers, {
                "affaire_rst_id": affaire["uid"], "demandeur": "ZZ-BETA",
                "date_reception": "2099-01-03", "labo_code": "ZZ",
            })
            assert status == 201, raw[:300]
            demande_id = demande["uid"]
            status, _modules, raw = _http(
                "PUT", f"/api/demandes_rst/{demande_id}/enabled-modules", headers=headers,
                body=json.dumps({"modules": [
                    {"module_code": "interventions", "is_enabled": True},
                    {"module_code": "echantillons", "is_enabled": True},
                    {"module_code": "essais_laboratoire", "is_enabled": True},
                ]}).encode(),
                content_type="application/json",
            )
            assert status == 200, raw[:300]
            status, campaign, raw = _post("/api/intervention-campaigns", headers, {
                "demande_id": demande_id, "label": "ZZ-BETA", "code": "ZZB", "labo_code": "SP",
            })
            assert status == 201, raw[:300]
            status, intervention, raw = _post("/api/interventions", headers, {
                "demande_id": demande_id, "campagne_id": campaign["uid"], "sujet": "ZZ-BETA",
                "date_intervention": "2099-01-04", "statut": "Planifiée", "type_intervention": "Visite de contrôle",
                "labo_code": "SP",
            })
            assert status == 201, raw[:400]
            status, prelevement, raw = _post(
                "/api/intervention-requalification/prelevements", headers,
                {"raw_ids": [intervention["uid"]], "notes": "ZZ-BETA"},
            )
            assert status == 201, raw[:300]
            status, sample, raw = _post("/api/essais/echantillons", headers, {
                "demande_id": demande_id, "prelevement_id": prelevement["uid"],
                "intervention_id": intervention["uid"],
                "designation": "ZZ-BETA", "localisation": "Zone beta", "statut": "Reçu",
            })
            assert status == 201, raw[:400]
            assert sample["prelevement_id"] == prelevement["uid"]
            assert sample["demande_id"] == demande_id

            server_cases = [
                ("WE", "Teneur en eau", forms["we"], 25, "%", "w = 25.00 %"),
                ("WE", "Teneur en eau", {"draft": {"w_moyen": 11.26}}, 11.26, "%", "w = 11.26 %"),
                ("MB", "Valeur au bleu", {"ms": 10, "v1": 5.5, "use_kaolinite": True, "v_prime": 0.5}, 5.0, "g/kg", "MB = 5.00 g/kg"),
                ("VBS", "Valeur de bleu", {"w": 25, "determinations": [{"v_bleu": 10, "m_humide": 50, "actif": True}]}, 0.25, "g/100g", "VBS = 0.25 g/100g"),
                ("IPI", "IPI", {"tests": [{"ipi": 4.2}, {"ipi": 9.876}]}, 9.88, "%", "IPI = 9.88 %"),
                ("CBR", "CBR", {"tests": [{"cbr": 40.1}, {"cbr": 70.04}]}, 70.04, "%", "CBR = 70.04 %"),
                ("CBRI", "CBRi — CBR immédiat", {"mode": "CBRi", "cbr": forms["cbrPoint"]["cbr"], "tests": [{"cbr": forms["cbrPoint"]["cbr"], "actif": True}]}, 20.0, "%", "CBRi = 20.00 %"),
                ("CFE", "Contrôle de fabrication enrobés", {"teneur_liant_percent": 5.55, "temperature_prelevement_c": 142.5}, 5.55, "%", "T = 142.5 °C · Liant = 5.55 %"),
            ]
            for code, type_essai, payload, principal, unit, label in server_cases:
                status, essai, raw = _post("/api/essais", headers, {
                    "echantillon_id": sample["uid"],
                    "essai_code": code,
                    "type_essai": type_essai,
                    "statut": "Programmé",
                    "resultats": json.dumps(payload),
                })
                assert status == 201, (code, raw[:400])
                _assert_summary(essai, code, type_essai, payload, principal, unit, label)
                assert essai["echantillon_id"] == sample["uid"]
                created.append(essai)

            client_cases = [
                ("CA", "Calcaire actif", forms["ca"], "ca_pct", 2.3),
                ("MO", "Matière organique", forms["mo"], "mo_pct", 20),
                ("PH", "pH", forms["ph"], "resultat", 7.46),
                ("PN", "Proctor Normal", forms["pn"], "wOPN", 11.78),
                ("TX", "Texture / granulométrie pédologique", forms["tx"], "classe_texture", "Limon argilo-sableux"),
                ("ES", "Équivalent de sable", forms["es"], "es", 80),
            ]
            for code, type_essai, payload, key, expected in client_cases:
                status, essai, raw = _post("/api/essais", headers, {
                    "echantillon_id": sample["uid"],
                    "essai_code": code,
                    "type_essai": type_essai,
                    "statut": "Programmé",
                    "resultats": json.dumps(payload),
                })
                assert status == 201, (code, raw[:400])
                _assert_summary(essai, code, type_essai, payload, None, "", "")
                assert _stored(essai)[key] == expected, code
                status, loaded, raw = _http("GET", f"/api/essais/{essai['uid']}", headers=headers)
                assert status == 200 and _stored(loaded)[key] == expected, (code, raw[:300])
                created.append(essai)

            status, refused, raw = _http(
                "PUT", f"/api/essais/{created[-1]['uid']}", headers=headers,
                body=json.dumps({"statut": "En cours"}).encode(),
                content_type="application/json",
            )
            assert status == 400, raw[:300]
            status, updated, raw = _http(
                "PUT", f"/api/essais/{next(item['uid'] for item in created if item['essai_code'] == 'CA')}", headers=headers,
                body=json.dumps({"statut": "En cours", "operateur": "ZZ-BETA"}).encode(),
                content_type="application/json",
            )
            assert status == 200 and updated["statut"] == "En cours", raw[:300]
            assert _stored(updated)["ca_pct"] == 2.3

            for code, type_essai, payload in (
                ("SO", "Coupe de sondage", {"notes": "ZZ-BETA"}),
                ("DF", "Déflexion", forms["df"]),
            ):
                status, essai, raw = _post("/api/essais", headers, {
                    "intervention_id": intervention["uid"],
                    "essai_code": code,
                    "type_essai": type_essai,
                    "statut": "Programmé",
                    "resultats": json.dumps(payload),
                })
                assert status == 201, (code, raw[:400])
                _assert_summary(essai, code, type_essai, payload, None, "", "")
                assert essai["intervention_id"] == intervention["uid"]
                created.append(essai)

            status, listed, raw = _http(
                "GET", "/api/essais", headers=headers,
                query={"q": "cbri", "limit": 300},
            )
            assert status == 200, raw[:300]
            status, listed_upper, raw = _http(
                "GET", "/api/essais", headers=headers,
                query={"q": "CBRI", "limit": 300},
            )
            assert {item["uid"] for item in listed} == {item["uid"] for item in listed_upper}
            assert any(item["uid"] == next(item["uid"] for item in created if item["essai_code"] == "CBRI") for item in listed_upper)

            feuilles = {}
            for code in ("PA", "PER", "DF"):
                status, feuille, raw = _post("/api/feuilles-terrain", headers, {
                    "intervention_id": intervention["uid"],
                    "code_feuille": code,
                    "date_feuille": "2099-01-04",
                    "observations": "ZZ-BETA",
                })
                assert status == 201, (code, raw[:400])
                assert feuille["label"] == ("Déflexions" if code == "DF" else code)
                assert feuille["intervention_id"] == intervention["uid"]
                assert feuille["demande_id"] == demande_id
                feuilles[code] = feuille

            status, saved, raw = _http(
                "PUT", f"/api/feuilles-terrain/{feuilles['DF']['uid']}", headers=headers,
                body=json.dumps({"payload": forms["df"], "operateur": "ZZ-BETA"}).encode(),
                content_type="application/json",
            )
            assert status == 200, raw[:400]
            assert saved["payload"]["moyenne_axe"] == 21
            assert saved["payload"]["taux_conformes_percent"] == 67
            assert saved["operateur"] == "ZZ-BETA"

            for code in ("PA", "PER"):
                status, found, raw = _http(
                    "GET", "/api/feuilles-terrain", headers=headers,
                    query={"q": code.lower(), "code_feuille": code, "limit": 20},
                )
                assert status == 200 and any(item["uid"] == feuilles[code]["uid"] for item in found), (code, raw[:300])
                status, found_upper, raw = _http(
                    "GET", "/api/feuilles-terrain", headers=headers,
                    query={"q": code, "code_feuille": code, "limit": 20},
                )
                assert any(item["uid"] == feuilles[code]["uid"] for item in found_upper), code
                status, renamed, raw = _http(
                    "PUT", f"/api/feuilles-terrain/{feuilles[code]['uid']}", headers=headers,
                    body=json.dumps({"label": f"ZZ-BETA {code}", "observations": "ZZ-BETA"}).encode(),
                    content_type="application/json",
                )
                assert status == 200 and renamed["label"] == f"ZZ-BETA {code}", raw[:300]

            for feuille in feuilles.values():
                status, _deleted, raw = _http("DELETE", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers)
                assert status == 200, raw[:300]
            for essai in created:
                status, _deleted, raw = _http("DELETE", f"/api/essais/{essai['uid']}", headers=headers)
                assert status == 204, raw[:200]
            status, _deleted, raw = _http("DELETE", f"/api/essais/echantillons/{sample['uid']}", headers=headers)
            assert status == 204, raw[:200]
            core.execute("DELETE FROM prelevements WHERE id = ?", (prelevement["uid"],))
            status, _deleted, raw = _http("DELETE", f"/api/interventions/{intervention['uid']}", headers=headers)
            assert status == 204, raw[:200]
            status, _deleted, raw = _http("DELETE", f"/api/intervention-campaigns/{campaign['uid']}", headers=headers)
            assert status == 200, raw[:200]
            status, _deleted, raw = _http("DELETE", f"/api/demandes_rst/{demande_id}", headers=headers)
            assert status == 204, raw[:200]
            status, _deleted, raw = _http("DELETE", f"/api/affaires/{affaire['uid']}", headers=headers)
            assert status == 204, raw[:200]
    finally:
        core.close()
        _cleanup_phase7c()
        _restore_sequences(before)
    for table, signature in signatures.items():
        assert _signature(table) == signature, table
