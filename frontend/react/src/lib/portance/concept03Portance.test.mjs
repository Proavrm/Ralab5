import assert from 'node:assert/strict'
import test from 'node:test'
import { concept03ReportPageHtml } from '../concept03Document.js'
import { conformityShareText, criterionEvaluationState, experimentalStdev, portanceMetaVisibility, portancePointCaption } from './commonSheet.js'
import { portanceCatalogPresentation, portanceConcept03Model, portanceSheetIdentity } from './concept03Model.js'
import { storedPointLabel } from '../portanceModeSwitch.js'
import { applyFtpTrial, ftpTrialSnapshot } from '../ftp/trialLink.js'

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
  assert.deepEqual(portanceMetaVisibility([{ statut_point: 'previsionnel' }], []), {
    showZone: false,
    showIdentification: false,
    showStatut: false,
  })
  assert.deepEqual(
    portanceMetaVisibility([{ zone_id: 'z1', statut_point: 'supplementaire' }], []),
    { showZone: true, showIdentification: false, showStatut: false },
  )
  assert.equal(portanceMetaVisibility([{ statut_point: 'non_realise' }], []).showStatut, true)
  assert.equal(portanceMetaVisibility([], [{ id: 'z1' }]).showZone, true)
})

test('PLD0002 restitue les identifiants enregistrés, le chantier et le critère effectif', () => {
  const points = [103, 109, 99, 100, 94, 95, 97, 101, 148].map((value, index) => ({
    point_no: String(index + 1),
    module_dyn_mpa: value,
    conformite: 'conforme',
    validite: 'validite_non_verifiee',
    statut_point: index < 2 ? null : 'supplementaire',
  }))
  assert.deepEqual(points.map((row) => storedPointLabel(row, 0)), ['1', '2', '3', '4', '5', '6', '7', '8', '9'])
  assert.equal(portancePointCaption(points[0], { method: 'PLD', interventionReference: '2026-SP-I0014' }), '1')
  assert.equal(portancePointCaption({ numero_permanent: 4, point_no: 'P04' }, { method: 'PLD', interventionReference: '2026-SP-I0014' }), 'PLD-I0014-P04')
  const identity = portanceSheetIdentity(
    { affaire_nge: 'RAP09A', affaire_reference: '2026-RA-005', affaire_chantier: 'EDF_ NUC Démolition bassins', demande_reference: 'D1' },
    {},
  )
  assert.equal(identity.affaire, 'RAP09A')
  assert.equal(identity.affaireRst, '2026-RA-005')
  assert.equal(identity.chantier, 'EDF_ NUC Démolition bassins')
  const criterion = { actif: true, designation: 'Module Dynaplaque minimal', seuil: '80', unite: 'MPa', source: 'CCTP', reference: '' }
  assert.equal(criterionEvaluationState(criterion, points), 'conforme')
  assert.equal(conformityShareText(points), '9/9, soit 100 %')
  const html = concept03ReportPageHtml(portanceConcept03Model({
    method: 'PLD',
    methodTitle: 'Portance Dynaplaque',
    reference: '2026-SP-PLD0002',
    revisionLabel: '01',
    ...identity,
    demande: identity.demande,
    plannedThickness: '12',
    actualThickness: '11',
    plateDiameter: '600',
    criteria: [{ ...criterion, state: criterionEvaluationState(criterion, points) }],
    conformityShare: '9/9, soit 100 %',
    technicalValidity: 'Validité technique : Validité non vérifiée',
    conclusionLabel: 'Conforme',
    summary: {
      count: 9,
      mean: 105.111,
      min: 94,
      max: 148,
      stdev: experimentalStdev(values),
      unit: 'MPa',
      digits: 1,
    },
    columns: [{ key: 'point', label: 'Point' }],
  }), points.map((row) => ({ point: row.point_no })), 0, 'final', 1, [])
  assert.match(html, /EDF_ NUC Démolition bassins/)
  assert.match(html, /RAP09A/)
  assert.match(html, /Affaire RST : 2026-RA-005/)
  assert.match(html, /ÉPAISSEUR PRÉVUE \(cm\)/)
  assert.match(html, /12 cm/)
  assert.match(html, /11 cm/)
  assert.match(html, /600 mm/)
  assert.match(html, />1</)
  assert.doesNotMatch(html, /PLD-I0014-P01/)
  assert.match(html, /stats-with-conformity/)
  assert.match(html, /<b>CONFORMITÉ<\/b><span>9\/9, soit 100 %<\/span>/)
  assert.equal(html.split('9/9, soit 100 %').length, 2)
  const conclusion = html.slice(html.indexOf('CONCLUSION ET OBSERVATIONS'))
  assert.equal(conclusion.includes('9/9, soit 100 %'), false)
  assert.match(html, /Validité technique : Validité non vérifiée/)
  assert.equal(html.includes('Validité non vérifiée'), true)
  assert.equal(html.split('Validité non vérifiée').length, 2)
  assert.match(html, /<td class="ok">Conforme<\/td>/)
})

test('la conformite individuelle reprend la marque graphique Concept03', () => {
  const html = concept03ReportPageHtml(portanceConcept03Model({
    method: 'PLD',
    methodTitle: 'Portance Dynaplaque',
    reference: '2026-SP-PLD0002',
    columns: [{ key: 'conformity', label: 'Conformité', evaluation: true }],
    criteria: [],
    summary: { count: 2, mean: 100, min: 94, max: 148, stdev: 1, unit: 'MPa', digits: 1 },
  }), [{ conformity: 'conforme' }, { conformity: 'non_conforme' }], 0, 'final', 1, [])
  assert.match(html, /<td class="center ok">Conforme<\/td>/)
  assert.match(html, /<td class="center">Non conforme<\/td>/)
  assert.equal(html.includes('stats-with-conformity'), false)
})

test('Concept03 restitue le catalogue FTP et conserve la saisie manuelle', () => {
  const snapshot = ftpTrialSnapshot({
    id: 42,
    nom: 'BBSG 0/10',
    famille_libelle: 'Enrobes',
    categorie_libelle: 'Beton bitumineux semi-grenu',
    reference: 'FTP-BBSG-010',
    identifiant: 'FTP-0042-03',
    version: { id: 7, numero: 3, statut: 'publiee' },
    sites: [{ id: 1, nom: 'Centrale de Saint-Priest' }],
    formulations: [{ id: 9, nom: 'F12' }],
    representation: { identification: { appellation_europeenne: 'BBSG 0/10', granularite: '0/10' } },
    resultats: [],
    series: [],
  })
  const linked = { ...applyFtpTrial('pld', {}, snapshot) }
  const catalog = portanceCatalogPresentation(linked)
  assert.equal(catalog.ftp, 'FTP-0042-03')
  assert.equal(catalog.ftpVersion, '3')
  assert.equal(catalog.product, 'BBSG 0/10')
  assert.equal(catalog.formula, 'F12')
  assert.equal(catalog.productionSite, 'Centrale de Saint-Priest')
  assert.equal(catalog.grading, '0/10')
  const linkedHtml = concept03ReportPageHtml(portanceConcept03Model({
    method: 'PLD',
    methodTitle: 'Portance Dynaplaque',
    reference: '2026-SP-PLD0002',
    ...catalog,
    columns: [{ key: 'point', label: 'Point' }],
    criteria: [],
    summary: { count: 1, unit: 'MPa', digits: 1 },
  }), [{ point: '1' }], 0, 'final', 1, [])
  assert.match(linkedHtml, /FTP-0042-03/)
  assert.match(linkedHtml, />3</)
  assert.match(linkedHtml, /BBSG 0\/10/)
  assert.match(linkedHtml, /F12/)
  assert.match(linkedHtml, /Centrale de Saint-Priest/)
  assert.match(linkedHtml, /0\/10/)
  const manual = portanceCatalogPresentation({
    lieu_production: 'Carriere du site',
    produit_controle: 'Grave non traitee',
    formulation_produit: 'Saisie manuelle',
  })
  assert.equal(manual.ftp, '')
  assert.equal(manual.ftpVersion, '')
  const manualHtml = concept03ReportPageHtml(portanceConcept03Model({
    method: 'PL',
    methodTitle: 'Portance à la plaque',
    reference: '2026-SP-PL0001',
    ...manual,
    columns: [{ key: 'point', label: 'Point' }],
    criteria: [],
    summary: { count: 1, unit: 'MPa', digits: 1 },
  }), [{ point: '1' }], 0, 'final', 1, [])
  assert.match(manualHtml, /Carriere du site/)
  assert.match(manualHtml, /Grave non traitee/)
  assert.match(manualHtml, /Saisie manuelle/)
  assert.equal(manualHtml.includes('FTP-0042-03'), false)
  assert.equal(manualHtml.includes('BBSG 0/10'), false)
})
