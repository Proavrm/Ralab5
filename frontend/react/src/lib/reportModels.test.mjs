import assert from 'node:assert/strict'
import test from 'node:test'
import { normalizeReportModel, reportModelChoices } from './reportModels.js'
import { paginateByHeight } from './paginateByHeight.js'
import { pmtConclusion, presentPmtReport } from './pmt/reportPresentation.js'

test('PMT propose les trois modèles, la famille Portance conserve Concept 03, les autres restent sur le modèle actuel', () => {
  assert.deepEqual(reportModelChoices('PMT').map((item) => item.id), ['actuel', 'concept03', 'concept04'])
  assert.deepEqual(reportModelChoices('PL').map((item) => item.id), ['actuel', 'concept03'])
  assert.deepEqual(reportModelChoices('PLD').map((item) => item.id), ['actuel', 'concept03'])
  assert.deepEqual(reportModelChoices('WES').map((item) => item.id), ['actuel', 'concept03'])
  assert.deepEqual(reportModelChoices('DE').map((item) => item.id), ['actuel'])
  assert.equal(normalizeReportModel('concept03', 'DE'), 'actuel')
  assert.equal(normalizeReportModel('concept03', 'PL'), 'concept03')
  assert.equal(normalizeReportModel('Concept 03', 'PMT'), 'concept03')
  assert.equal(normalizeReportModel('concept04', 'PMT'), 'concept04')
  assert.equal(normalizeReportModel('Concept 04', 'PMT'), 'concept04')
  assert.equal(normalizeReportModel('concept04', 'PL'), 'actuel')
  assert.equal(normalizeReportModel('', 'PMT'), 'actuel')
})

test('pagination follows measured height and keeps the signature with the results', () => {
  const short = paginateByHeight({
    rowCount: 5, pageHeight: 1000, firstChrome: 200, nextChrome: 80, lastExtra: 120, rowHeight: 10,
  })
  assert.equal(short.length, 1)
  assert.equal(short[0].length, 5)
  const many = paginateByHeight({
    rowCount: 200, pageHeight: 300, firstChrome: 120, nextChrome: 60, lastExtra: 80, rowHeight: 12,
  })
  assert.ok(many.length > 1)
  assert.equal(many.flat().length, 200)
  assert.ok(many.every((chunk) => chunk.length > 0))
  const border = paginateByHeight({
    rowCount: 21, pageHeight: 200, firstChrome: 40, nextChrome: 20, lastExtra: 30, rowHeight: 10,
  })
  assert.equal(border.flat().length, 21)
})

test('the report reads official sheet data and does not promote a provisional conclusion', () => {
  const report = presentPmtReport({
    meta: {
      date_essai: '',
      operateurs: ['Claire', 'Paul'],
      criteres: {
        individuel: { actif: true, pmt_min_mm: '0.6', source: 'CCTP', reference: '§4' },
        moyenne: { actif: false, pmt_moyenne_min_mm: '0.8', source: 'CCTP', reference: '§4' },
      },
      criteria_pmt_min: '0.4',
      conclusion_courte: 'Complément',
      commentaires: 'Commentaire',
      constat_visuel: { description: 'Fermée', anomalies: 'Nids' },
    },
    resume: {
      conformite: 'provisoire',
      portee: 'provisoire',
      par_surface: [{ id: 's1', mesures: 2, moyenne: 0.7, minimum: 0.6, maximum: 0.8, ecart_type: 0.1, criteres: { etat: 'conforme' } }],
      evaluation: { individuel: { etat: 'conforme' } },
    },
    preparation: { surfaces: [{ id: 's1', identification: 'Voie droite' }] },
    points_rows: [
      { point: 1, profondeur_macrotexture_mm: 0.7, diametre_moyen_calcule_mm: 200, volume_utilise_mm3: 25000 },
      { point: 2 },
    ],
  }, { date_feuille: '2099-01-01', chantier: 'RD 999', affaire_reference: '2026-RA-001', demande_ref: '2026-SP-D0001' })

  assert.equal(report.general.testDate, '')
  assert.equal(report.general.operators, 'Claire, Paul')
  assert.equal(report.chantier, 'RD 999')
  assert.equal(report.rows.length, 1)
  assert.equal(report.rows[0].diameter, 200)
  assert.equal(report.rows[0].volume, '25000')
  assert.equal(report.criteria.active.length, 1)
  assert.equal(report.criteria.active[0].reference, '§4')
  assert.equal(report.conclusionLabel, 'Synthèse provisoire')
  assert.equal(report.surfaceSummaries[0].libelle, 'Voie droite')
  assert.equal(report.constats[0].description, 'Fermée\nNids')
  const conclusion = pmtConclusion({
    meta: report && { conclusion_courte: 'Complément', commentaires: 'Commentaire' },
    resume: { conformite: 'provisoire', portee: 'provisoire' },
  })
  assert.equal(conclusion.controlLabel, 'Synthèse provisoire')
  assert.equal(conclusion.comments, 'Commentaire')
  assert.equal(conclusion.name, '')
})
