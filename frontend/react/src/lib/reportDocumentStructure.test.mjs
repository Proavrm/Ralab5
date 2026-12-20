import assert from 'node:assert/strict'
import test from 'node:test'
import { concept03ConclusionClass, concept03PmtLabels } from './reportDocumentStructure.js'
import { presentPmtReport } from './pmt/reportPresentation.js'

const labels = concept03PmtLabels()

test('an empty sheet keeps every Concept 03 label', () => {
  const report = presentPmtReport({ points_rows: [{ point: 1 }] }, {})
  assert.equal(report.rows.length, 0)
  assert.equal(concept03ConclusionClass(report), 'conclusion is-plain')
  assert.equal(report.affaireNge, '')
  assert.equal(report.affaireRst, '')
  assert.ok(labels.general.includes('AFFAIRE'))
  assert.ok(labels.visual.includes('DESCRIPTION VISUELLE, ÉTAT APPARENT ET ANOMALIES VISIBLES'))
  assert.equal(labels.statistics.length, 5)
  assert.ok(labels.sections.includes('CRITÈRES DE RÉCEPTION'))
  assert.ok(labels.sections.includes('CONCLUSION ET OBSERVATIONS'))
})

test('a partial sheet fills only the stored values', () => {
  const report = presentPmtReport({
    meta: { date_essai: '2026-11-26', couche: 'Roulement' },
    points_rows: [{ point: 1, profondeur_macrotexture_mm: 0.7 }],
  }, { affaire_nge: 'RAP67C' })
  assert.equal(report.affaireNge, 'RAP67C')
  assert.equal(report.affaireRst, '')
  assert.equal(report.general.layer, 'Roulement')
  assert.equal(report.general.controlledProduct, '')
  assert.equal(report.rows.length, 1)
  assert.equal(concept03ConclusionClass(report), 'conclusion is-plain')
})

test('a complete sheet keeps the NGE affaire distinct from the RST affaire', () => {
  const report = presentPmtReport({
    meta: {
      date_essai: '2026-03-04',
      operateurs: ['Claire'],
      couche: 'Roulement',
      produit_controle: 'BBSG',
      constat_visuel: { description: 'Homogène', etat_apparent: 'Sec', anomalies: 'Aucune' },
    },
    resume: { conformite: 'conforme', points: 1, profondeur_macrotexture_generale_mm: 0.7 },
    points_rows: [{ point: 1, profondeur_macrotexture_mm: 0.7, diametre_moyen_calcule_mm: 200, volume_utilise_mm3: 25000 }],
  }, {
    reference: '2026-SP-PMT0003',
    affaire_nge: 'RAP67C',
    affaire_reference: '2026-RA-008',
    demande_reference: '2026-SP-D0045',
    labo_code: 'SP',
    chantier: 'Piste cyclable',
  })
  assert.equal(report.affaireNge, 'RAP67C')
  assert.equal(report.affaireRst, '2026-RA-008')
  assert.equal(report.demande, '2026-SP-D0045')
  assert.equal(report.laboCode, 'SP')
  assert.equal(report.affaireNumber, '2026-RA-008')
  assert.equal(labels.footer.join(' · '), 'Affaire RST · Demande')
  assert.equal(concept03ConclusionClass(report), 'conclusion')
})
