import assert from "node:assert/strict"
import test from "node:test"
import { applyFtpTrial, ftpTrialSnapshot } from "./trialLink.js"

const published = {
  id: 42,
  nom: "BBSG 0/10",
  famille_libelle: "Enrobes",
  categorie_libelle: "Beton bitumineux semi-grenu",
  reference: "FTP-BBSG-010",
  numero_document: "FTP-BBSG-010",
  identifiant: "FTP-0042-03",
  version: { id: 7, numero: 3, statut: "publiee" },
  sites: [{ id: 1, nom: "Centrale de Saint-Priest" }],
  formulations: [{ id: 9, nom: "F12" }],
  representation: { identification: { appellation_europeenne: "BBSG 0/10", granularite: "0/10" } },
  resultats: [{ id: 1, libelle: "Masse volumique", valeur: "2,35", unite: "Mg/m3", methode: "NF EN 12697-5", norme: "" }],
  series: [],
}

test("catalogue publie pour PMT PL PLD et WES", () => {
  const snapshot = ftpTrialSnapshot(published)
  assert.equal(snapshot.identifiant, "FTP-0042-03")
  assert.equal(snapshot.version, 3)
  assert.equal(snapshot.granularite, "0/10")
  assert.equal(snapshot.caracteristiques[0].valeur, "2,35")
  for (const profile of ["pmt", "pl", "pld", "wes"]) {
    const patch = applyFtpTrial(profile, {}, snapshot)
    assert.equal(patch.ftp_identifiant, "FTP-0042-03")
    assert.equal(patch.ftp_version, "3")
    assert.equal(patch.produit_controle, "BBSG 0/10")
    assert.equal(Object.keys(patch).some((key) => /critere|criteria|seuil/i.test(key)), false)
  }
  const pmt = applyFtpTrial("pmt", {}, snapshot)
  assert.equal(pmt.lieu_fabrication, "Centrale de Saint-Priest")
  assert.equal(pmt.numero_formule, "F12")
  assert.equal(pmt.designation_enrobe, "BBSG 0/10")
  const pld = applyFtpTrial("pld", {}, snapshot)
  assert.equal(pld.lieu_production, "Centrale de Saint-Priest")
  assert.equal(pld.nature_materiau, "Beton bitumineux semi-grenu")
  assert.equal(pld.formulation_produit, "F12")
})

test("sans FTP la saisie reste", () => {
  const current = { lieu_production: "Carriere", critere_ev2_min_mpa: "80", source_criteres: "CCTP" }
  for (const profile of ["pl", "pld", "wes"]) {
    assert.deepEqual(applyFtpTrial(profile, current, null), { ftp_lien: null, ftp_caracteristiques: [] })
  }
  assert.equal(current.critere_ev2_min_mpa, "80")
  assert.equal(applyFtpTrial("pmt", { lieu_fabrication: "Deja note" }, null).lieu_fabrication, undefined)
})

test("une valeur deja renseignee n est pas ecrasee", () => {
  const snapshot = ftpTrialSnapshot(published)
  const current = { lieu_fabrication: "Deja note", produit_controle: "Deja note", granularite: "", criteria_pmt_min: "0,8" }
  const patch = applyFtpTrial("pmt", current, snapshot)
  assert.equal(patch.lieu_fabrication, undefined)
  assert.equal(patch.produit_controle, undefined)
  assert.equal(patch.granularite, "0/10")
  const kept = { ...current, ...patch }
  const later = ftpTrialSnapshot({
    ...published,
    version: { id: 8, numero: 4, statut: "publiee" },
    resultats: [{ id: 2, libelle: "Masse volumique", valeur: "2,40", unite: "Mg/m3", methode: "", norme: "" }],
  })
  const evolved = applyFtpTrial("pmt", kept, later)
  assert.equal(evolved.produit_controle, undefined)
  assert.equal(evolved.ftp_version, "4")
  assert.equal(evolved.ftp_caracteristiques[0].valeur, "2,40")
  assert.equal(kept.ftp_caracteristiques[0].valeur, "2,35")
})

test("une version non publiee est ignoree", () => {
  assert.equal(ftpTrialSnapshot({ ...published, version: { numero: 1, statut: "brouillon" } }), null)
})
