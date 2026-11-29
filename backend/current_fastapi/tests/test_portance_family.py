"""Architecture de la famille portance. Pas de formule physique."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

from app.services.portance_family import CALCUL_VERSION, FAMILY, METHODS, method, preparation_document

FRONTEND_SRC = Path(__file__).resolve().parents[3] / "frontend" / "react" / "src"


def test_three_methods_stay_independent():
    codes = [item["code"] for item in METHODS]
    assert codes == ["PL", "PLD", "WES"]
    assert len({item["grandeur"] for item in METHODS}) == 3
    assert len({item["norme"] for item in METHODS}) == 3
    assert FAMILY
    assert CALCUL_VERSION == "portance-descriptif-1"


def test_dynaplaque_is_not_the_static_ev2():
    pld = method("PLD")
    pl = method("PL")
    assert pld["grandeur"] == "module_dynaplaque"
    assert pld["grandeur_label"] == "Module Dynaplaque"
    assert pld["norme"] == "NF P 94-117-2"
    assert pl["grandeur"] == "ev2"
    assert pl["norme"] == "NF P 94-117-1"
    assert "EV2" not in pld["grandeur_label"]


def test_westergaard_reuses_the_free_code():
    wes = method("WES")
    assert wes["norme"] == "NF P 94-117-3"
    assert wes["grandeur"] == "kw"
    assert wes["unite"] == "MPa/m"
    assert wes["feuille"] == "/modeles/wes"
    assert wes["rapport"] == "/rapports/wes/view"


def test_no_conversion_coefficient_is_declared():
    for item in METHODS:
        assert "facteur" not in item
        assert "coefficient" not in item


def _browser_payloads() -> dict:
    directory = Path(tempfile.mkdtemp(prefix="ralab-portance-"))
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
    return { url: pathToFileURL(process.env.RALAB_SRC + "/" + file).href, shortCircuit: true }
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
const wes = await import(pathToFileURL(src + "/lib/wesEssai.js").href)
const prep = await import(pathToFileURL(src + "/lib/portancePreparation.js").href)
const modeSwitch = await import(pathToFileURL(src + "/lib/portanceModeSwitch.js").href)
const plPayload = pl.serializePlPayload({
  critere_ev2_min_mpa: "50",
  points: [{ ev1_mpa: "20", ev2_mpa: "60" }, { ev1_mpa: "30", ev2_mpa: "40" }],
})
const pldPayload = pld.serializePldPayload({
  critere_ev2_min_mpa: "40",
  points: [{ ev2_mpa: "30" }, { ev2_mpa: "50" }],
})
const wesPayload = wes.serializeWesPayload({
  critere_kw_min: "25",
  points: [{ kw_mpa_m: "20" }, { kw_mpa_m: "40" }],
})
const intervention = {
  technicien: "Ada",
  observations: JSON.stringify({
    responsable_referent: "Val",
    portance_preparation: {
      criteres: { PL: { objectif_ev2: "80", reference: "CCTP" }, PLD: { objectif_module_dyn: "" }, WES: {} },
      zones: [
        { id: "a", methode: "PL", identification: "Zone A", objectif: "50", points: [{ code: "A1", statut: "previsionnel" }] },
        { id: "b", methode: "PL", identification: "Zone B", objectif: "90", points: [{ code: "B1", statut: "execute" }] },
        { id: "c", methode: "PLD", identification: "Dyn", objectif: "40", nb_points_prevus: "1", points: [] },
      ],
    },
  }),
}
const transmitted = prep.applyPortancePreparation({
  points: [{ ev2_mpa: "" }, { ev2_mpa: "" }],
  critere_ev2_min_mpa: "",
  taux_conformes_percent: 100,
}, intervention, "PL")
const frozen = prep.applyPortancePreparation({ ...transmitted, critere_ev2_min_mpa: "12" }, intervention, "PL")
const raw = pl.serializePlPayload({
  mode_acquisition: "mesures_brutes",
  diametre_plaque_mm: "600",
  critere_ev2_min_mpa: "50",
  points: [{
    z2_enfoncement_mm: "2",
    pression_cycle2_mpa: "0.20",
    stabilisation_atteinte: "oui",
    z1_enfoncement_mm: "2.5",
  }],
})
const high = pl.serializePlPayload({
  mode_acquisition: "mesures_brutes",
  diametre_plaque_mm: "600",
  points: [{ z2_enfoncement_mm: "0.2", pression_cycle2_mpa: "0.2", stabilisation_atteinte: "oui" }],
})
const otherDiameter = pl.serializePlPayload({
  mode_acquisition: "mesures_brutes",
  diametre_plaque_mm: "750",
  points: [{ z2_enfoncement_mm: "2", pression_cycle2_mpa: "0.2", stabilisation_atteinte: "oui" }],
})
const readingOnly = pl.serializePlPayload({
  mode_acquisition: "mesures_brutes",
  diametre_plaque_mm: "600",
  points: [{ lecture_cycle2_mm: "1", pression_cycle2_mpa: "0.2" }],
})
const doubled = pl.serializePlPayload({
  mode_acquisition: "mesures_brutes",
  diametre_plaque_mm: "600",
  points: [{ lecture_cycle2_mm: "1", coefficient_instrument: "2", pression_cycle2_mpa: "0.2", stabilisation_atteinte: "oui" }],
})
const entered = pl.serializePlPayload({
  mode_acquisition: "resultats_mesures",
  points: [{ ev1_mpa: "80", ev2_mpa: "40" }],
})
const pldOdd = pld.serializePldPayload({
  points: [
    { module_dyn_mpa: "-4" },
    { module_dyn_mpa: "abc" },
    { module_dyn_mpa: null },
    { module_dyn_mpa: "10" },
  ],
})
const pldZones = pld.serializePldPayload({
  critere_module_dyn_min_mpa: "",
  taux_conformes_percent: 100,
  points: [
    { module_dyn_mpa: "30", zone_objectif: "20" },
    { module_dyn_mpa: "50", zone_objectif: "60" },
  ],
})
const pldNoObjective = pld.serializePldPayload({
  points: [{ module_dyn_mpa: "30" }],
  taux_conformes_percent: 100,
})
const pldHigh = pld.serializePldPayload({ points: [{ module_dyn_mpa: "900" }] })
const pldMulti = pld.serializePldPayload({
  mode_acquisition: "mesures_brutes",
  points: [{
    sollicitations: [
      { retenue: true, module_dyn_mpa: "20", mesures: [{ grandeur: "lecture", valeur: "1,2", unite: "mm" }] },
      { retenue: true, module_dyn_mpa: "80", mesures: [{ grandeur: "lecture", valeur: "0.4", unite: "mm" }] },
    ],
  }],
})
const pldRaw = pld.serializePldPayload({
  mode_acquisition: "mesures_brutes",
  points: [{
    sollicitations: [
      { retenue: true, coefficients: "2", mesures: [{ grandeur: "lecture", valeur: "10", unite: "mm" }] },
      { retenue: false, module_dyn_mpa: "10", justification_non_retenue: "hors emprise", mesures: [{ grandeur: "lecture", valeur: "9", unite: "mm" }] },
    ],
  }],
})
const pldRetained = pld.serializePldPayload({
  mode_acquisition: "mesures_brutes",
  points: [{
    sollicitations: [
      { retenue: true, module_dyn_mpa: "42", mesures: [{ grandeur: "lecture", valeur: "0.4", unite: "mm" }] },
      { retenue: false, module_dyn_mpa: "10", justification_non_retenue: "hors emprise", mesures: [{ grandeur: "lecture", valeur: "9", unite: "mm" }] },
    ],
  }],
})
const storedRevision = {
  moyenne_module_dyn_mpa: 33,
  taux_conformes_percent: 100,
  mode_acquisition: "mesures_brutes",
  points: [{
    module_dyn_mpa: 33,
    sollicitations: [{ retenue: false, mesures: [{ grandeur: "lecture", valeur: "0.12", unite: "mm" }] }],
  }],
}
const pldRevision = pld.unwrapPldPayload(storedRevision)
const wesOdd = wes.serializeWesPayload({
  points: [
    { valeur_originale: "-4", unite_originale: "MPa/m" },
    { valeur_originale: "abc", unite_originale: "MPa/m" },
    { kw_mpa_m: null },
    { valeur_originale: "10", unite_originale: "MPa/m" },
  ],
})
const wesZones = wes.serializeWesPayload({
  critere_kw_min: "",
  taux_conformes_percent: 100,
  source_criteres: "CCTP lot 3",
  points: [
    { kw_mpa_m: "30", zone_objectif: "20" },
    { kw_mpa_m: "50", zone_objectif: "60" },
  ],
})
const wesNoObjective = wes.serializeWesPayload({
  points: [{ kw_mpa_m: "30" }],
  taux_conformes_percent: 100,
})
const wesHigh = wes.serializeWesPayload({ points: [{ kw_mpa_m: "900" }] })
const wesUnit = wes.serializeWesPayload({
  points: [{ valeur_originale: "50000", unite_originale: "kN/m³" }],
})
const wesNotModulus = wes.serializeWesPayload({
  points: [{ valeur_originale: "80", unite_originale: "MPa" }],
})
const wesRaw = wes.serializeWesPayload({
  mode_acquisition: "mesures_brutes",
  points: [{
    diametre_mm: "600",
    sequences: [{
      retenue: true,
      lecture: "1",
      lecture_unite: "mm",
      coefficient_instrument: "2",
      charge: "50",
      charge_unite: "kN",
      pression: "0.2",
      pression_unite: "MPa",
    }],
  }],
})
const wesConflict = wes.serializeWesPayload({
  mode_acquisition: "mesures_brutes",
  points: [{
    sequences: [{
      retenue: true,
      lecture: "1",
      lecture_unite: "mm",
      coefficient_instrument: "2",
      enfoncement: "3",
      enfoncement_unite: "mm",
    }],
  }],
})
const wesRetained = wes.serializeWesPayload({
  mode_acquisition: "mesures_brutes",
  points: [{
    sequences: [
      { retenue: true, valeur_originale: "2", unite_originale: "N/mm³", lecture: "4", lecture_unite: "mm" },
      { retenue: false, valeur_originale: "10", unite_originale: "MPa/m", justification_non_retenue: "hors emprise" },
    ],
  }],
})
const wesStored = {
  moyenne_kw: 12,
  taux_conformes_percent: 80,
  mode_acquisition: "mesures_brutes",
  points: [{
    kw_mpa_m: 12,
    sequences: [{ retenue: false, lecture: "1", lecture_unite: "mm" }],
  }],
}
const wesRevision = wes.unwrapWesPayload(wesStored)
const typed = pl.serializePlPayload({
  mode_acquisition: "resultats_mesures",
  diametre_plaque_mm: "600",
  points: [{ id: 7, ev2_mpa: "60", z2_enfoncement_mm: "2", pression_cycle2_mpa: "0.2", stabilisation_atteinte: "oui" }],
})
const toRaw = pl.serializePlPayload(modeSwitch.switchPortanceMode(typed, "PL", "mesures_brutes"))
const backToResults = pl.serializePlPayload(modeSwitch.switchPortanceMode(toRaw, "PL", "resultats_mesures"))
const conversions = {
  mpa: wes.expressKw("50", "MPa/m"),
  mpaBack: wes.restoreKw(wes.expressKw("50", "MPa/m"), "MPa/m"),
  mn: wes.expressKw("50", "MN/m³"),
  mnBack: wes.restoreKw(wes.expressKw("50", "MN/m3"), "MN/m³"),
  kn: wes.expressKw("50000", "kN/m3"),
  knBack: wes.restoreKw(wes.expressKw("50000", "kN/m³"), "kN/m³"),
  nmm: wes.expressKw("2", "N/mm³"),
  nmmBack: wes.restoreKw(wes.expressKw("2", "N/mm3"), "N/mm3"),
  notModulus: wes.expressKw("80", "MPa"),
}
console.log(JSON.stringify({
  pl: plPayload,
  plEmpty: pl.serializePlPayload({ points: [{ ev1_mpa: "", ev2_mpa: "" }] }),
  pld: pldPayload,
  pldEmpty: pld.serializePldPayload({ points: [{ module_dyn_mpa: "" }] }),
  wes: wesPayload,
  wesEmpty: wes.serializeWesPayload({ points: [{ kw_mpa_m: "" }] }),
  noCriterion: pl.serializePlPayload({ points: [{ ev2_mpa: "20" }], taux_conformes_percent: 100 }),
  transmitted,
  frozen,
  raw,
  high,
  otherDiameter,
  readingOnly,
  doubled,
  entered,
  pldOdd,
  pldZones,
  pldNoObjective,
  pldHigh,
  pldMulti,
  pldRaw,
  pldRetained,
  pldRevision,
  wesOdd,
  wesZones,
  wesNoObjective,
  wesHigh,
  wesUnit,
  wesNotModulus,
  wesRaw,
  wesConflict,
  wesRetained,
  wesRevision,
  conversions,
  toRaw,
  backToResults,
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


def test_descriptive_statistics_keep_the_three_magnitudes_apart():
    calculated = _browser_payloads()
    assert calculated["pl"]["grandeur"] == "ev2"
    assert calculated["pl"]["moyenne_ev2_mpa"] == 50
    assert calculated["pl"]["taux_conformes_percent"] == 50
    assert calculated["pl"]["calcul_version"] == "portance-descriptif-1"
    assert calculated["plEmpty"]["moyenne_ev2_mpa"] is None

    pld = calculated["pld"]
    assert pld["grandeur"] == "module_dynaplaque"
    assert pld["unite"] == "MPa"
    assert pld["norme"] == "NF P 94-117-2"
    assert pld["moyenne_module_dyn_mpa"] == 40
    assert pld["taux_conformes_percent"] == 50
    assert "moyenne_ev2_mpa" not in pld
    assert "ev2_mpa" not in pld["points"][0]
    assert pld["points"][0]["module_dyn_mpa"] == 30
    assert calculated["pldEmpty"]["moyenne_module_dyn_mpa"] is None

    wes = calculated["wes"]
    assert wes["grandeur"] == "kw"
    assert wes["unite"] == "MPa/m"
    assert wes["norme"] == "NF P 94-117-3"
    assert wes["moyenne_kw"] == 30
    assert wes["taux_conformes_percent"] == 50
    assert calculated["wesEmpty"]["moyenne_kw"] is None
    assert "ev2" not in wes["grandeur"]
    assert "module_dyn" not in wes["grandeur"]
    assert wes["mode_acquisition"] == "resultats_mesures"
    assert wes["moteur_wes"] == "wes-westergaard-1"
    assert wes["formule_kw"] == "non_implementee"
    assert wes["calcul_version"] == "portance-descriptif-1"
    assert wes["validite"] != "essai_valide"
    assert "ev2_mpa" not in wes["points"][0]
    assert "module_dyn_mpa" not in wes["points"][0]
    odd = calculated["wesOdd"]
    assert odd["moyenne_kw"] == 10
    assert odd["points"][0]["kw_mpa_m"] == -4
    assert odd["points"][0]["valeur_originale"] == "-4"
    assert odd["points"][0]["validite"] != "essai_valide"
    assert odd["points"][1]["valeur_originale"] == "abc"
    assert odd["points"][1]["kw_mpa_m"] in ("", None)
    assert odd["points"][2]["kw_mpa_m"] in ("", None)
    zones = calculated["wesZones"]
    assert zones["taux_conformes_percent"] == 50
    assert zones["source_criteres"] == "CCTP lot 3"
    assert zones["points"][0]["conformite"] == "conforme"
    assert zones["points"][1]["conformite"] == "non_conforme"
    assert calculated["wesNoObjective"]["taux_conformes_percent"] is None
    assert calculated["wesHigh"]["points"][0]["kw_mpa_m"] == 900
    assert calculated["wesHigh"]["validite"] != "hors_domaine"
    assert calculated["wesUnit"]["points"][0]["kw_mpa_m"] == 50
    assert calculated["wesUnit"]["points"][0]["valeur_originale"] == "50000"
    assert calculated["wesUnit"]["points"][0]["unite_originale"] == "kN/m3"
    assert calculated["wesNotModulus"]["points"][0]["kw_mpa_m"] in ("", None)
    assert calculated["wesNotModulus"]["points"][0]["valeur_originale"] == "80"
    assert calculated["wesNotModulus"]["moyenne_kw"] is None
    raw_measures = calculated["wesRaw"]
    assert raw_measures["points"][0]["kw_mpa_m"] in ("", None)
    assert raw_measures["points"][0]["sequences"][0]["lecture"] == "1"
    assert raw_measures["points"][0]["sequences"][0]["enfoncement_utilise"] == 2
    assert raw_measures["points"][0]["sequences"][0]["charge"] == "50"
    assert raw_measures["points"][0]["sequences"][0]["pression"] == "0.2"
    assert raw_measures["parametres_utilises"]["coefficients_appliques_au_kw"] is False
    assert raw_measures["parametres_utilises"]["formules_plaque_statique_appliquees"] is False
    assert "ev2_mpa" not in raw_measures["points"][0]
    conflict = calculated["wesConflict"]
    assert conflict["points"][0]["sequences"][0]["lecture"] == "1"
    assert conflict["points"][0]["sequences"][0]["enfoncement"] == "3"
    assert conflict["points"][0]["sequences"][0]["enfoncement_utilise"] is None
    assert conflict["points"][0]["sequences"][0]["enfoncement_conflit"] is True
    assert conflict["points"][0]["kw_mpa_m"] in ("", None)
    retained = calculated["wesRetained"]
    assert retained["points"][0]["kw_mpa_m"] == 2000
    assert retained["points"][0]["provenance_kw"] == "saisi"
    assert retained["points"][0]["sequences"][0]["lecture"] == "4"
    assert retained["points"][0]["sequences"][1]["valeur_originale"] == "10"
    assert retained["points"][0]["sequences"][1]["justification_non_retenue"] == "hors emprise"
    assert retained["validite"] != "essai_valide"
    assert retained["moyenne_kw"] == 2000
    revision = calculated["wesRevision"]
    assert revision["moyenne_kw"] == 12
    assert revision["points"][0]["kw_mpa_m"] == 12
    assert revision["points"][0]["sequences"][0]["lecture"] == "1"
    converted = calculated["conversions"]
    assert converted["mpa"] == 50
    assert converted["mpaBack"] == 50
    assert converted["mn"] == 50
    assert converted["mnBack"] == 50
    assert converted["kn"] == 50
    assert converted["knBack"] == 50000
    assert converted["nmm"] == 2000
    assert converted["nmmBack"] == 2
    assert converted["notModulus"] is None
    assert calculated["toRaw"]["points"][0]["ev2_mpa"] == 45
    assert calculated["toRaw"]["points"][0]["z2_enfoncement_mm"] in (2, "2")
    assert calculated["toRaw"]["saisies_par_mode"]["resultats_mesures"]["7"]["ev2_mpa"] == 60
    assert calculated["backToResults"]["points"][0]["ev2_mpa"] == 60
    assert calculated["backToResults"]["points"][0]["z2_enfoncement_mm"] in (2, "2")
    assert calculated["backToResults"]["mode_acquisition"] == "resultats_mesures"
    assert calculated["noCriterion"]["taux_conformes_percent"] is None
    transmitted = calculated["transmitted"]
    assert transmitted["preparation_applied"] is True
    assert transmitted["critere_ev2_min_mpa"] == ""
    assert [point["point_no"] for point in transmitted["points"]] == ["A1", "B1"]
    assert transmitted["points"][0]["zone_id"] == "a"
    assert transmitted["points"][1]["statut_point"] == "execute"
    assert "ev2_mpa" not in json.dumps(transmitted["preparation"]["zones"])
    assert calculated["frozen"]["critere_ev2_min_mpa"] == "12"
    raw = calculated["raw"]
    assert raw["moteur_pl"] == "pl-statique-1"
    assert raw["procedure_pl"] == "cerema-plaque-600-pression-0.20-constante-90"
    assert raw["points"][0]["ev2_mpa"] == 45
    assert raw["points"][0]["provenance_ev2"] == "calcule_ralab"
    assert raw["points"][0]["ev1_mpa"] in ("", None)
    assert raw["points"][0]["rapport_ev2_ev1"] in ("", None)
    assert raw["points"][0]["validite"] == "essai_valide"
    assert raw["taux_conformes_percent"] == 0
    assert calculated["high"]["points"][0]["ev2_mpa"] == 450
    assert calculated["high"]["points"][0]["validite"] == "hors_domaine"
    assert calculated["otherDiameter"]["points"][0]["ev2_mpa"] in ("", None)
    assert calculated["otherDiameter"]["points"][0]["validite"] == "validite_non_verifiee"
    assert calculated["readingOnly"]["points"][0]["ev2_mpa"] in ("", None)
    assert calculated["doubled"]["points"][0]["ev2_mpa"] == 45
    assert calculated["doubled"]["points"][0]["z2_utilise_mm"] == 2
    assert calculated["entered"]["points"][0]["provenance_ev2"] == "saisi"
    assert calculated["entered"]["points"][0]["z2_utilise_mm"] is None
    assert calculated["entered"]["points"][0]["rapport_ev2_ev1"] == 0.5
    assert calculated["entered"]["points"][0]["validite"] == "validite_non_verifiee"
    assert calculated["entered"]["validite"] != "essai_non_valide"
    assert pld["mode_acquisition"] == "resultats_mesures"
    assert pld["moteur_pld"] == "pld-dynaplaque-1"
    assert pld["formule_module"] == "non_implementee"
    assert pld["calcul_version"] == "portance-descriptif-1"
    assert pld["points"][0]["provenance_module"] == "saisi"
    assert pld["validite"] != "essai_valide"
    odd = calculated["pldOdd"]
    assert odd["moyenne_module_dyn_mpa"] == 10
    assert odd["points"][0]["module_dyn_mpa"] == -4
    assert odd["points"][0]["validite"] != "essai_valide"
    assert odd["points"][1]["module_dyn_mpa"] == "abc"
    assert odd["points"][2]["module_dyn_mpa"] in ("", None)
    zones = calculated["pldZones"]
    assert zones["taux_conformes_percent"] == 50
    assert zones["points"][0]["conformite"] == "conforme"
    assert zones["points"][1]["conformite"] == "non_conforme"
    assert zones["conformite_contractuelle"] == "non_conforme"
    assert calculated["pldNoObjective"]["taux_conformes_percent"] is None
    assert calculated["pldHigh"]["points"][0]["module_dyn_mpa"] == 900
    assert calculated["pldHigh"]["points"][0]["validite"] == "validite_non_verifiee"
    assert calculated["pldHigh"]["validite"] != "hors_domaine"
    multi = calculated["pldMulti"]
    assert multi["points"][0]["module_dyn_mpa"] in ("", None)
    assert multi["moyenne_module_dyn_mpa"] is None
    assert multi["points"][0]["selection_resultat"] == "plusieurs_retenues"
    assert multi["points"][0]["sollicitations"][0]["mesures"][0]["valeur"] == "1,2"
    assert multi["points"][0]["sollicitations"][1]["module_dyn_mpa"] in (80, "80")
    raw_measures = calculated["pldRaw"]
    assert raw_measures["points"][0]["module_dyn_mpa"] in ("", None)
    assert raw_measures["parametres_utilises"]["coefficients_appliques"] is False
    assert raw_measures["points"][0]["sollicitations"][0]["mesures"][0]["valeur"] == "10"
    assert raw_measures["points"][0]["sollicitations"][0]["coefficients"] == "2"
    assert raw_measures["points"][0]["sollicitations"][1]["justification_non_retenue"] == "hors emprise"
    retained = calculated["pldRetained"]
    assert retained["points"][0]["module_dyn_mpa"] == 42
    assert retained["points"][0]["provenance_module"] == "saisi"
    assert retained["moyenne_module_dyn_mpa"] == 42
    assert retained["points"][0]["sollicitations"][1]["mesures"][0]["valeur"] == "9"
    assert retained["validite"] != "essai_valide"
    revision = calculated["pldRevision"]
    assert revision["moyenne_module_dyn_mpa"] == 33
    assert revision["points"][0]["module_dyn_mpa"] == 33
    assert revision["points"][0]["sollicitations"][0]["mesures"][0]["valeur"] == "0.12"


def test_preparation_keeps_each_method_and_does_not_invent_a_threshold():
    document = preparation_document({
        "technicien": "Ada",
        "demande_reference": "DEM-1",
        "campagne_criteres_texte": "Voir CCTP",
        "observations": json.dumps({
            "responsable_referent": "Val",
            "portance_preparation": {
                "criteres": {"PLD": {"objectif_module_dyn": "", "reference": "CCTP"}},
                "zones": [
                    {"id": "dyn", "methode": "PLD", "identification": "Piste", "objectif": ""},
                    {"id": "plate", "methode": "PL", "objectif": "80"},
                ],
            },
        }),
    }, "PLD")
    assert document["norme"] == "NF P 94-117-2"
    assert document["grandeur"] == "module_dynaplaque"
    assert document["criteres"]["objectif_module_dyn"] == ""
    assert document["zones"][0]["objectif"] == ""
    assert document["zones"][0]["identification"] == "Piste"
    assert all(zone["methode"] == "PLD" for zone in document["zones"])
    assert document["technicien_prevu"] == "Ada"
    assert document["validateur_prevu"] == "Val"
    assert document["campagne_criteres_texte"] == "Voir CCTP"
    assert "facteur" not in document
