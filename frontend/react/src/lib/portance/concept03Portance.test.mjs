import assert from 'node:assert/strict'
import test from 'node:test'
import { concept03ReportPageHtml } from '../concept03Document.js'
import { experimentalStdev, portanceMetaVisibility } from './commonSheet.js'
import { portanceConcept03Model } from './concept03Model.js'

const values = [103, 109, 99, 100, 94, 95, 97, 101, 148]

function page(method, methodTitle, unit) {
  return concept03ReportPageHtml(portanceConcept03Model({
    method,
    methodTitle,
    norm: 'NF',
    reference: `2026-SP-${method}0001`,
    revisionLabel: '01',
    affaire: '2026-RA-001',
    affaireRst: '2026-RA-001',
    demande: '2026-SP-D0001',
    chantier: 'Chantier',
    testDate: '2026-02-12',
    laboratoryName: 'LABORATOIRE SAINT-PRIEST',
    laboratoryAddress: '1 rue du Laboratoire',
    equipment: '2008536 — Dynaplaque',
    plannedThickness: '12',
    criteria: [{ actif: true, designation: 'Seuil', seuil: '80', unite: unit, source: 'CCTP', reference: '§3', state: 'conforme' }],
    summary: {
      count: values.length,
      mean: values.reduce((sum, value) => sum + value, 0) / values.length,
      min: Math.min(...values),
      max: Math.max(...values),
      stdev: experimentalStdev(values),
      unit,
      digits: 1,
    },
    conclusionLabel: 'Conforme',
    comments: 'Observation',
    columns: [{ key: 'point', label: 'Point' }, { key: 'value', label: `Valeur (${unit})`, align: 'center' }],
  }), [{ point: 'P01', value: '103' }], 0, 'final', 1, [])
}

test('PL, PLD, WES et la PMT appellent le même générateur Concept03', () => {
  const pmt = concept03ReportPageHtml({
    reference: '2026-SP-PMT0004',
    revisionLabel: '01',
    norm: 'NF EN 13036-1:2010',
    laboratoryName: 'LABORATOIRE',
    laboratoryAddress: 'Adresse',
    criteria: [],
    conclusionLabel: '',
  }, [{ point: 'P1', depth: 0.6 }], 0, true, 1, [])
  const pages = {
    PMT: pmt,
    PL: page('PL', 'Portance à la plaque', 'MPa'),
    PLD: page('PLD', 'Portance Dynaplaque', 'MPa'),
    WES: page('WES', 'Coefficient de Westergaard', 'MPa/m'),
  }
  for (const html of Object.values(pages)) {
    assert.equal(html.includes('class="logo"') && html.includes('/assets/logos/nge-logo.png'), true)
    assert.match(html, /lab-address/)
    assert.match(html, /RENSEIGNEMENTS GÉNÉRAUX/)
    assert.match(html, /<th>Critère<\/th><th>Exigence<\/th><th>Référence<\/th><th>Évaluation<\/th>/)
    assert.match(html, /class="stats"/)
    assert.match(html, /CONCLUSION ET OBSERVATIONS/)
    assert.match(html, /VISAS ET VALIDATION/)
    assert.match(html, /Page 1 \/ 1/)
    assert.match(html, /class="footer"/)
    assert.match(html, /plan d’implantation compris/)
  }
  assert.match(pages.PMT, /RAPPORT D’ESSAI • PMT/)
  assert.match(pages.PMT, /Mesurage de la profondeur de macrotexture/)
  assert.match(pages.PL, /RAPPORT D’ESSAI • PL/)
  assert.match(pages.PLD, /12\/02\/2026/)
  assert.match(pages.PLD, /12 cm/)
  assert.match(pages.PLD, /105,1 MPa/)
  assert.match(pages.PLD, /16,7 MPa/)
  assert.match(pages.PLD, /94 MPa/)
  assert.match(pages.PLD, /148 MPa/)
  assert.doesNotMatch(pages.PLD, /pages d’implantation seront ajoutées/)
  assert.doesNotMatch(pages.PLD, /\{/)
})

test('la zone et le statut restent masqués tant qu’ils ne portent pas une valeur', () => {
  assert.deepEqual(portanceMetaVisibility([{ statut_point: 'previsionnel' }], []), { showZone: false, showStatut: false })
  assert.deepEqual(
    portanceMetaVisibility([{ zone_id: 'z1', statut_point: 'supplementaire' }], []),
    { showZone: true, showStatut: true },
  )
  assert.equal(portanceMetaVisibility([], [{ id: 'z1' }]).showZone, true)
})
