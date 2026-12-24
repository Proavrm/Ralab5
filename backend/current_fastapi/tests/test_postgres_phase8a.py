"""Calculadores de terreno PL, PLD, FWD, DE e PMT.

PL, PLD, FWD e DE não têm fórmula no servidor: o browser calcula e a folha
guarda o JSON. O PMT guarda os valores pela API própria. A igualdade é
informática, não uma validação normativa.
"""
from __future__ import annotations

import json
import math
import os
import sqlite3
import subprocess
import tempfile
from pathlib import Path

import psycopg

from app.core.domain_connection import open_domain, use_bound_connection
from tests.test_postgres_operational import (
    MARKER,
    SQLITE,
    _http,
    _pg,
    _postgres,
    _restore_sequences,
    _sequences,
    _signature,
    _url,
)
from tests.test_postgres_phase7b import PNG, _png_form
from tests.test_postgres_phase7c import _cleanup_phase7c, _login_headers, _post

FRONTEND_SRC = Path(__file__).resolve().parents[3] / "frontend" / "react" / "src"


def _calculators() -> dict:
    directory = Path(tempfile.mkdtemp(prefix="ralab-terrain-8a-"))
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
  if (specifier.startsWith("@/")) {
    const { pathToFileURL } = await import("node:url")
    const relative = specifier.slice(2)
    const file = relative.endsWith(".js") ? relative : relative + ".js"
    return {
      url: pathToFileURL(process.env.RALAB_SRC + "/" + file).href,
      shortCircuit: true,
    }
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
const pl = await import(pathToFileURL(src + "/lib/plEssai.js").href)
const pld = await import(pathToFileURL(src + "/lib/pldEssai.js").href)
const fwd = await import(pathToFileURL(src + "/lib/fwdEssai.js").href)
const de = await import(pathToFileURL(src + "/lib/de/compute.js").href)
const store = await import(pathToFileURL(src + "/services/modelWorkLocalStore.js").href)
const pmt = await import(pathToFileURL(src + "/lib/pmt/engine.js").href)
const plPayload = pl.serializePlPayload({
  critere_ev2_min_mpa: "50",
  points: [{ ev1_mpa: "20", ev2_mpa: "60" }, { ev1_mpa: "30", ev2_mpa: "40" }],
})
const pldPayload = pld.serializePldPayload({
  critere_ev2_min_mpa: "40",
  points: [{ ev2_mpa: "30" }, { ev2_mpa: "50" }],
})
const fwdPayload = fwd.serializeFwdPayload({
  values: { criteria_deflexion_mm: "0,50" },
  points: [{ deflexion_mm: "0,40" }, { deflexion_mm: "0,80" }],
})
const deRows = [
  { masse_volumique: "2,345", compacite_pct: "95", vides_pct: "5" },
  { masse_volumique: "2,355", compacite_pct: "97", vides_pct: "3" },
]
console.log(JSON.stringify({
  pl: plPayload,
  plEmpty: pl.serializePlPayload({ points: [{ ev1_mpa: "", ev2_mpa: "" }] }),
  pld: pldPayload,
  fwd: fwdPayload,
  de: store.computeDeSummary(deRows),
  deRows,
  deConform: de.computeDeConformiteValue(4, 2, 6),
  deIncomplete: de.computeDeConformiteValue(null, 2, 6),
  pmt: pmt.pmtFromVolumeAndMean("25000", "200"),
  pmtMissing: pmt.pmtFromVolumeAndMean("25000", ""),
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


def _ids(connection, sql: str) -> list[int]:
    return [int(row[0]) for row in connection.execute(sql).fetchall()]


def test_terrain_calculators_round_trip(monkeypatch, tmp_path):
    _postgres(monkeypatch)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    import api.photos as photos
    monkeypatch.setattr(photos, "STORAGE_ROOT", tmp_path)
    calculated = _calculators()
    assert calculated["deConform"] == "conforme"
    assert calculated["deIncomplete"] == "pour_info"
    assert calculated["de"]["points"] == 2
    assert calculated["de"]["moyenne_mv"] == 2.35
    assert calculated["de"]["moyenne_compacite_pct"] == 96
    assert calculated["de"]["moyenne_vides_pct"] == 4
    assert calculated["pl"]["moyenne_ev1_mpa"] == 25
    assert calculated["pl"]["moyenne_ev2_mpa"] == 50
    assert calculated["pl"]["moyenne_rapport_ev2_ev1"] == 2.17
    assert calculated["plEmpty"]["moyenne_ev2_mpa"] is None
    assert calculated["pld"]["moyenne_module_dyn_mpa"] == 40
    assert calculated["pld"]["valeur_min_mpa"] == 30
    assert calculated["pld"]["valeur_max_mpa"] == 50
    assert calculated["fwd"]["moyenne_deflexion_mm"] == 0.6
    assert calculated["fwd"]["taux_conformes_percent"] == 50
    # Volume 25 000 mm³, diamètre moyen 200 mm. L'ordre des arguments est inversé
    # par rapport à l'ancienne fonction : volume puis diamètre.
    expected_pmt = (4 * 25000) / (math.pi * 200 * 200)
    assert calculated["pmt"]["reason"] == ""
    assert abs(calculated["pmt"]["pmt"] - expected_pmt) < 1e-12
    assert calculated["pmtMissing"]["pmt"] is None
    assert calculated["pmtMissing"]["reason"] == "diametre_absent"

    before = _sequences()
    tables = (
        "feuilles_terrain", "series_essais_terrain",
        "echantillons", "prelevements", "interventions", "demandes", "campagnes", "affaires_rst",
    )
    signatures = {table: _signature(table) for table in tables}
    headers = _login_headers()
    core = open_domain("core", rollback=True)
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
                    {"module_code": "essais_terrain", "is_enabled": True},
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

            expected = {
                "PL": ("moyenne_ev2_mpa", calculated["pl"]["moyenne_ev2_mpa"]),
                "PLD": ("moyenne_module_dyn_mpa", calculated["pld"]["moyenne_module_dyn_mpa"]),
                "FWD": ("moyenne_deflexion_mm", calculated["fwd"]["moyenne_deflexion_mm"]),
            }
            payloads = {"PL": calculated["pl"], "PLD": calculated["pld"], "FWD": calculated["fwd"]}
            payloads["DE"] = {
                "meta": {"date_essai": "2099-01-04", "operateur": "ZZ-BETA"},
                "points_rows": calculated["deRows"],
                "resume": calculated["de"],
            }
            feuilles = {}
            for code, payload in payloads.items():
                status, feuille, raw = _post("/api/feuilles-terrain", headers, {
                    "intervention_id": intervention["uid"],
                    "code_feuille": code,
                    "date_feuille": "2099-01-04",
                    "observations": "ZZ-BETA",
                })
                assert status == 201, (code, raw[:400])
                assert feuille["intervention_id"] == intervention["uid"]
                assert feuille["demande_id"] == demande_id
                status, saved, raw = _http(
                    "PUT", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers,
                    body=json.dumps({"payload": payload, "operateur": "ZZ-BETA"}).encode(),
                    content_type="application/json",
                )
                assert status == 200, (code, raw[:400])
                status, loaded, raw = _http("GET", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers)
                assert status == 200, (code, raw[:300])
                if code == "DE":
                    assert loaded["payload"]["resume"]["moyenne_mv"] == calculated["de"]["moyenne_mv"]
                    assert loaded["payload"]["resume"]["points"] == 2
                else:
                    key, value = expected[code]
                    assert loaded["payload"][key] == value, (code, loaded["payload"].get(key), value)
                feuilles[code] = loaded

            status, incomplete, raw = _http(
                "PUT", f"/api/feuilles-terrain/{feuilles['PL']['uid']}", headers=headers,
                body=json.dumps({"payload": calculated["plEmpty"]}).encode(),
                content_type="application/json",
            )
            assert status == 200 and incomplete["payload"]["moyenne_ev2_mpa"] is None, raw[:300]
            status, missing, raw = _http(
                "PUT", "/api/feuilles-terrain/999999999", headers=headers,
                body=json.dumps({"label": "ZZ-BETA"}).encode(),
                content_type="application/json",
            )
            assert status == 404, raw[:200]

            upload, upload_type = _png_form("pl-zz.png", MARKER)
            status, photo, raw = _http(
                "POST", f"/api/photos/feuille/{feuilles['PL']['uid']}", headers=headers,
                body=upload, content_type=upload_type,
            )
            assert status == 200 and photo["affaire"] == MARKER, raw[:400]
            status, _body, raw = _http(
                "GET", f"/api/photos/feuille/{feuilles['PL']['uid']}/files/{photo['filename']}",
                headers=headers,
            )
            assert status == 200 and raw == PNG, raw[:80]

            for feuille in feuilles.values():
                status, _deleted, raw = _http("DELETE", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers)
                assert status == 200, raw[:200]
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
