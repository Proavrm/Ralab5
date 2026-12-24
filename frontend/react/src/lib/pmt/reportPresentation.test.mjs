import assert from 'node:assert/strict'
import test from 'node:test'
import {
  depthBelowStoredCriterion,
  formatPmtReportNumber,
  formatStoredNumber,
  paginatePmtRows,
  pmtConclusion,
  presentPmtReport,
} from './reportPresentation.js'

function spaces(value) {
  return String(value).replace(/\u202f|\u00a0/g, ' ')
}

test('2026-SP-PMT0003 presents the linked affaire and the stored historical mean', () => {
  const report = presentPmtReport({
    meta: {
      date_essai: '04-05/03/2026',
      laboratoire: 'SP',
      provenance: {
        statistiques_historiques: {
          nombre_mesures: 25,
          profondeur_moyenne_mm: 0.72,
          pourcentage_valeurs_conformes: 100,
          interpretation: "Valeurs lues dans le fichier source. Le pourcentage historique n'est pas une conclusion de conformite verifiee par RaLab5.",
        },
      },
    },
    points_rows: Array.from({ length: 25 }, (_, index) => ({
      point: index + 1,
      diametre_moyen_tache_mm: 200,
      profondeur_macrotexture_mm: index === 0 ? 0.66 : 0.72,
    })),
  }, {
    reference: '2026-SP-PMT0003',
    affaire_reference: '2026-RA-008',
    demande_ref: '2026-SP-D0045',
    date_feuille: '04-05/03/2026',
  })

  assert.equal(report.affaireNumber, '2026-RA-008')
  assert.equal(report.editionDate, '')
  assert.equal(report.rows.length, 25)
  assert.equal(report.volumeMm3, '')
  assert.equal(spaces(formatStoredNumber(report.historical.meanMm)), '0,72')
  assert.equal(report.rows.some((row) => Number(row.depth) === 100), false)
  assert.equal(spaces(formatStoredNumber(report.storedSummary.meanMm)), '0,7176')
  assert.equal(report.criteria.minPmt, '')
  assert.equal(depthBelowStoredCriterion(report.rows[0].depth, report.criteria.minPmt), false)
})

test('2025-SP-PMT0001 keeps the historical mean and the stored volume', () => {
  const report = presentPmtReport({
    meta: {
      volume_materiau_mm3: 25000,
      volume_materiau_texte: '25 000 m3',
      criteria_pmt_min: 0.4,
      statistiques_historiques: {
        nombre_essais: 8,
        pmt_moyenne_mm: 0.6863,
        pourcentage_valeurs_conformes: 100,
      },
    },
    resume: {
      points: 8,
      profondeur_macrotexture_generale_mm: 0.69,
      pourcentage_valeurs_conformes: 100,
    },
    points_rows: Array.from({ length: 8 }, (_, index) => ({
      point: index + 1,
      profondeur_macrotexture_mm: 0.66,
    })),
  }, { affaire_reference: '2021-RA-002', demande_ref: '2025-SP-D0105' })

  assert.equal(report.affaireNumber, '2021-RA-002')
  assert.equal(report.rows.length, 8)
  assert.equal(spaces(formatStoredNumber(report.volumeMm3)), '25 000')
  assert.equal(spaces(formatStoredNumber(report.historical.meanMm)), '0,6863')
  assert.equal(report.storedSummary.meanMm, 0.66)
  assert.notEqual(String(report.historical.meanMm), String(report.storedSummary.meanMm))
})

test('an empty PMT sheet does not invent a depth from the diameter', () => {
  const report = presentPmtReport({
    meta: { laboratoire: 'SP', date_essai: '2026-11-26' },
    points_rows: [],
  }, { reference: '2026-SP-PMT0001', demande_ref: '2026-SP-D0045' })
  const ignored = presentPmtReport({
    meta: { volume_materiau_mm3: 25000 },
    points_rows: [{ point: 1, diametre_moyen_tache_mm: 200, profondeur_macrotexture_mm: null }],
  }, {})

  assert.equal(report.rows.length, 0)
  assert.equal(report.affaireNumber, '')
  assert.equal(report.volumeMm3, '')
  assert.equal(report.historical, null)
  assert.equal(report.editionDate, '')
  assert.equal(ignored.rows[0].depth, '')
  assert.equal(formatStoredNumber(ignored.rows[0].depth), '')
  assert.deepEqual(paginatePmtRows(report.rows), [{ rows: [], showStatistics: true }])
  assert.equal(paginatePmtRows(Array.from({ length: 25 }, (_, index) => index)).length, 2)
  assert.deepEqual(report.constats, [])
})

test('visual findings stay with the controlled surface and out of the conclusion', () => {
  const payload = {
    meta: {
      commentaires: 'Commentaire de conclusion',
      conclusion_courte: 'Conforme',
      conditions_meteo: 'Sec',
    },
    preparation: {
      surfaces: [
        { id: 's1', identification: 'A', constat_visuel: { description: 'Fermée', anomalies: 'Nids' } },
        { id: 's2', identification: 'B', constat_visuel: { etat_apparent: 'Ouvert' } },
      ],
    },
    points_rows: [{ point: 1, observations: 'Note de mesure', profondeur_macrotexture_mm: 0.7 }],
  }
  const report = presentPmtReport(payload, {})
  assert.deepEqual(report.constats, [
    { libelle: 'A', description: 'Fermée\nNids', etatApparent: '', anomalies: '' },
    { libelle: 'B', description: 'Ouvert', etatApparent: '', anomalies: '' },
  ])
  assert.equal(report.rows[0].observation, 'Note de mesure')
  assert.equal(report.general.weatherConditions, 'Sec')
  const conclusion = pmtConclusion(payload, {})
  assert.equal(conclusion.comments, 'Commentaire de conclusion')
  assert.equal(conclusion.controlLabel, 'Contrôle')
  assert.equal(conclusion.conformityLabel, 'Non évaluée')
  assert.equal(conclusion.comments.includes('Fermée'), false)
})

test('a historical fabrication code stays stored, and a frozen designation is kept', () => {
  const historical = presentPmtReport({ meta: { lieu_fabrication: 'CENTRALE_SP' } }, { historical: true })
  assert.equal(historical.general.manufacturingLocation, 'CENTRALE_SP')
  const frozen = presentPmtReport({
    meta: { lieu_fabrication: 'CENTRALE_SP', lieu_fabrication_designation: 'Centrale historique' },
  }, { historical: true })
  assert.equal(frozen.general.manufacturingLocation, 'Centrale historique')
  const dated = presentPmtReport({ meta: { date_essai: '' }, preparation: { date_prevue: '2026-12-01' } }, { date_feuille: '2026-12-01' })
  assert.equal(dated.general.testDate, '')
})

test('PMT results keep two decimals and French dates, including multi-day periods', () => {
  const report = presentPmtReport({
    meta: {
      date_essai: '2026-12-01',
      date_fin_reelle: '2026-12-02',
      heure_debut_reelle: '22:00',
      heure_fin_reelle: '01:30',
    },
    points_rows: [{ point: 'P36', profondeur_macrotexture_mm: 0.68861 }],
  }, {})
  assert.equal(report.rows[0].point, 'P36')
  assert.equal(spaces(formatPmtReportNumber(report.rows[0].depth)), '0,69')
  assert.equal(report.general.testDate, '01/12/2026 22:00 – 02/12/2026 01:30')
})
