import test from 'node:test'
import assert from 'node:assert/strict'
import { classificationProposal } from './classificationProposal.js'
import { buildVerificationExport, verificationReportHtml } from './verificationExport.js'
import {
  compositionTable,
  contextConflicts,
  employmentReading,
  granulometryLayout,
  groupSheet,
  sourceReport,
} from './verificationSheet.js'

const sieves = [14, 12.5, 10, 8, 6.3, 5, 4, 3.15, 2, 1, 0.5, 0.25, 0.125, 0.08, 0.063, 16, 20, 0.09]

function secFixture() {
  return {
    produit: { nom: 'BB 0/10 clair' },
    famille: { extrait: 'bitumineux', famille_code: '', categorie_code: '', type_code: '', statut: 'attente' },
    acteurs: [
      { role: 'site', nom: 'SEC', action: 'attente' },
      { role: 'emetteur', nom: 'Direction Technique et Expertise', action: 'attente' },
    ],
    contradictions: [
      { sujet: 'Classification BBSG dans le nom du fichier et BB dans le document' },
      { sujet: "Grade nominal 35/50 et pénétrabilité du liant d'apport" },
    ],
    resultats: [
      { cle: 'norme', resolution: 'attente', original: { libelle: 'Désignation normative', valeur_texte: 'EB 10 roul ou liai 35/50', presence: 'connue', conditions: [] } },
      { cle: 'obs', resolution: 'attente', original: { libelle: 'Observations', nature: 'exigence', valeur_texte: "Cette formulation de niveau 0 ne peut pas être utilisée sans étude complémentaire.", presence: 'connue', conditions: [] } },
      { cle: 'ss', resolution: 'connu', parametre_code: 'surface_specifique', original: { libelle: 'Surface Spécifique', valeur: 12.3, unite_originale: 'm²/kg', presence: 'connue', conditions: [] } },
      { cle: 'tlmin', resolution: 'connu', parametre_code: 'teneur_liant', original: { libelle: 'TL min (corrigée par α)', nature: 'minimale', valeur: 5, presence: 'connue', conditions: [] } },
      { cle: 'mvrg', resolution: 'connu', parametre_code: 'masse_volumique_reelle', original: { libelle: 'MVRg', nature: 'information', valeur: 2.563, norme: 'NF EN 1097-6 et 7', emplacement: 'Caractéristiques de la formule', presence: 'connue', conditions: [] } },
      { cle: 'mvre', resolution: 'connu', parametre_code: 'masse_volumique_reelle_enrobe', original: { libelle: 'MVRe calculée', nature: 'information', valeur: 2.369, presence: 'connue', conditions: [] } },
      { cle: 'k', resolution: 'connu', original: { libelle: 'Module de richesse K', valeur: 3.41, presence: 'connue', conditions: [] } },
      { cle: 'total', resolution: 'connu', parametre_code: 'teneur_liant', original: { libelle: 'Liant total', nature: 'nominale', valeur: 5.5, presence: 'connue', conditions: [] } },
      { cle: 'grade', resolution: 'attente', original: { libelle: '35/50', nature: 'nominale', valeur_texte: '35/50', emplacement: 'Formulation - Constituants', presence: 'connue', conditions: [] } },
      { cle: 'pene', resolution: 'connu', parametre_code: 'penetrabilite', original: { libelle: 'Pénétrabilité', valeur: 66, emplacement: 'Caractéristiques des liants', presence: 'connue', conditions: [] } },
      { cle: 'tba', resolution: 'connu', parametre_code: 'temperature_ramollissement', original: { libelle: 'TBA', valeur: 47.6, unite_originale: '°C', emplacement: 'Caractéristiques des liants', presence: 'connue', conditions: [] } },
      { cle: 'rep', resolution: 'attente', original: { libelle: 'Répartition', valeur: 100, unite_originale: '%', emplacement: 'Caractéristiques des liants', presence: 'connue', conditions: [] } },
      { cle: 'itsd', resolution: 'connu', parametre_code: 'resistance_traction_indirecte', original: { libelle: 'ITSD', nature: 'mesure', valeur: null, valeur_texte: '', presence: 'connue', conditions: [] } },
      { cle: 'itsw', resolution: 'connu', parametre_code: 'resistance_traction_indirecte', original: { libelle: 'ITSW', nature: 'mesure', valeur: null, valeur_texte: '', presence: 'connue', conditions: [] } },
      { cle: 'lab', resolution: 'attente', original: { libelle: 'Agrément Laboroute', valeur_texte: 'n°00-59', presence: 'connue', conditions: [] } },
      { cle: 'afaq', resolution: 'attente', original: { libelle: 'Certification AFAQ', valeur_texte: '2008/31773.5', presence: 'connue', conditions: [] } },
      { cle: 'client', resolution: 'documentaire', original: { libelle: 'Poste / Client', valeur_texte: 'SEC', presence: 'connue', conditions: [] } },
    ],
    series: [
      {
        cle: 'comp',
        original: { libelle: 'Constituants - % int', famille_serie: 'composition', axes: [{ nom: 'constituant' }] },
        points: [
          { original: { libelle: '0/4c', valeur: 41, unite_originale: '%', coordonnees: { constituant: '0/4c' }, conditions: [{ libelle: 'Nature', valeur: 'Calcaire' }, { libelle: 'Provenance', valeur: 'Campagnac' }], presence: 'connue' } },
          { original: { libelle: '4/6c', valeur: 25, unite_originale: '%', coordonnees: { constituant: '4/6c' }, conditions: [{ libelle: 'Nature', valeur: 'Calcaire' }, { libelle: 'Provenance', valeur: 'Campagnac' }], presence: 'connue' } },
          { original: { libelle: '6/10c', valeur: 27, unite_originale: '%', coordonnees: { constituant: '6/10c' }, conditions: [{ libelle: 'Nature', valeur: 'Calcaire' }, { libelle: 'Provenance', valeur: 'Campagnac' }], presence: 'connue' } },
          { original: { libelle: 'Filler calcaire', valeur: 1.5, unite_originale: '%', coordonnees: { constituant: 'Filler' }, conditions: [], presence: 'connue' } },
          { original: { libelle: '35/50 - TOTAL', valeur: 5.5, unite_originale: '%', coordonnees: { constituant: '35/50' }, conditions: [], presence: 'connue' } },
        ],
      },
      {
        cle: 'gran',
        original: { libelle: 'Mélange (%)', famille_serie: 'granulometrie', axes: [{ nom: 'tamis' }] },
        points: sieves.map((sieve, index) => ({ original: { libelle: 'Mélange (%)', valeur: Math.max(2, 100 - index * 5), coordonnees: { tamis: sieve }, presence: 'connue' } })),
      },
      {
        cle: 'liants',
        original: { libelle: 'Caractéristiques des liants', famille_serie: 'autre', axes: [{ nom: 'liant' }, { nom: 'caracteristique' }] },
        points: [
          { original: { libelle: 'Pénétrabilité', valeur: 66, coordonnees: { liant: "Liant d'apport 1", caracteristique: 'Pénétrabilité' }, presence: 'connue' } },
          { original: { libelle: 'TBA', valeur: 47.6, unite_originale: '°C', coordonnees: { liant: "Liant d'apport 1", caracteristique: 'TBA' }, presence: 'connue' } },
          { original: { libelle: 'Répartition', valeur: 100, unite_originale: '%', coordonnees: { liant: "Liant d'apport 1", caracteristique: 'Répartition' }, presence: 'connue' } },
          { original: { libelle: 'Pénétrabilité', valeur: null, coordonnees: { liant: "Liant d'apport 2", caracteristique: 'Pénétrabilité' }, presence: 'connue' } },
        ],
      },
    ],
  }
}

test('SEC affecte chaque information à sa section fonctionnelle', () => {
  const contenu = secFixture()
  const sheet = groupSheet(contenu)
  assert.equal(sheet.normative.some((item) => item.cle === 'norme'), true)
  assert.equal(sheet.formule.map((item) => item.cle).sort().join(','), 'k,mvre,mvrg,ss,tlmin,total')
  assert.equal(sheet.constituentRows.some((item) => item.cle === 'mvrg'), false)
  assert.equal(sheet.binderIdentity.some((item) => item.cle === 'grade'), true)
  assert.equal(sheet.binderSeries[0].cle, 'liants')
  assert.equal(sheet.binder.some((item) => item.cle === 'pene'), false)
  assert.equal(sheet.autres.some((series) => series.cle === 'liants'), false)
  assert.equal(sheet.restrictions.some((item) => item.cle === 'obs'), true)
  assert.equal(sheet.documentary.some((item) => item.cle === 'lab' || item.cle === 'afaq'), true)
  assert.equal(sheet.unassigned.some((item) => ['norme', 'ss', 'tlmin', 'grade', 'tba', 'rep', 'obs', 'lab', 'afaq'].includes(item.cle)), false)
  assert.equal(employmentReading('EB 10 roul ou liai 35/50'), 'Couche de roulement ou couche de liaison')
  const composition = compositionTable(contenu.series[0])
  assert.deepEqual(composition.filter((row) => !row.calculated).map((row) => [row.name, row.nature, row.origin, row.value]), [
    ['0/4c', 'Calcaire', 'Campagnac', composition[0].value],
    ['4/6c', 'Calcaire', 'Campagnac', composition[1].value],
    ['6/10c', 'Calcaire', 'Campagnac', composition[2].value],
    ['Filler', 'calcaire', '', composition[3].value],
    ['35/50', '', '', composition[4].value],
  ])
  assert.equal(composition.at(-1).name, 'Total calculé par RaLab5')
  assert.equal(composition.at(-1).calculated, true)
  const layout = granulometryLayout(contenu.series[1].points)
  assert.equal(layout.curves[0].samples.length, 18)
  assert.equal(layout.curves[0].label, 'Courbe de formulation')
  assert.equal(layout.principalId, 'Mélange (%)')
  assert.equal(contextConflicts(contenu).length, 0)
  const proposal = classificationProposal({ designation: 'BB 0/10 clair', fileName: '22DTL0330-07-BBSG-010-Clair-Campagnac-F14.pdf' })
  assert.equal(proposal.famille, 'bitumineux')
  assert.equal(proposal.categorie, 'enrobes')
  assert.equal(proposal.type, 'BB')
  assert.equal(proposal.bbsg, false)
  assert.equal(sourceReport(contenu, []).bloquants.includes('Classification à valider'), true)
  contenu.famille = { ...contenu.famille, famille_code: 'bitumineux', categorie_code: 'enrobes', type_code: 'BB', statut: 'valide' }
  assert.equal(sourceReport(contenu, []).bloquants.includes('Classification à valider'), false)
  const payload = buildVerificationExport({ contenu, mode: 'verification' })
  assert.equal(payload.formule.some((item) => item.libelle === 'MVRg'), true)
  assert.equal(payload.non_rattachees.some((item) => item.libelle === 'TBA'), false)
  const html = verificationReportHtml(payload, contenu)
  assert.match(html, /Courbe de formulation/)
  assert.match(html, /Total calculé par RaLab5/)
  assert.match(html, /Liant d(?:'|&#39;)apport 1/)
  assert.equal(html.includes('Liant d&#39;apport 2'), false)
})

test('les corpus de référence gardent leurs règles de courbe', () => {
  const constituent = granulometryLayout([
    { original: { libelle: '0/4', valeur: 100, coordonnees: { tamis: 4, constituant: '0/4' } } },
    { original: { libelle: '0/4', valeur: 40, coordonnees: { tamis: 0.063, constituant: '0/4' } } },
    { original: { libelle: 'Formule', valeur: 100, coordonnees: { tamis: 4, constituant: 'Formule' } } },
    { original: { libelle: 'Formule', valeur: 8, coordonnees: { tamis: 0.063, constituant: 'Formule' } } },
  ])
  assert.equal(constituent.curves.some((curve) => curve.label === 'Courbe de formulation' || /formule/i.test(curve.label)), true)
  assert.equal(constituent.curves.some((curve) => curve.id === '0/4'), true)
})
