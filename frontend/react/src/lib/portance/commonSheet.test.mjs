import assert from 'node:assert/strict'
import test from 'node:test'
import {
  applyPlCriterion,
  experimentalStdev,
  plCriteriaRecords,
  portanceDateHint,
  portanceReportStats,
  portanceZoneStats,
  rawAcquisitionOffered,
  usablePortanceValues,
} from './commonSheet.js'

test('une date prévisionnelle n est pas présentée comme une date d essai', () => {
  assert.equal(portanceDateHint('2026-12-09', '2026-12-01'), '')
  assert.match(portanceDateHint('', '2026-12-01'), /prévisionnelle 01\/12\/2026/)
  assert.match(portanceDateHint('', '2026-12-01'), /n'est pas la date d'essai/)
})

test('les critères PL restent distincts et un seuil vide n est pas activé', () => {
  const records = plCriteriaRecords({ critere_ev2_min_mpa: '50', critere_rapport_ev2_ev1_max: '', source_criteres: 'CCTP' })
  assert.equal(records[0].actif, true)
  assert.equal(records[0].seuil, '50')
  assert.equal(records[0].unite, 'MPa')
  assert.equal(records[1].actif, false)
  assert.equal(records[1].seuil, '')
  const next = applyPlCriterion({ critere_ev2_min_mpa: '50' }, 'ratio', { seuil: '2', actif: true, source: 'CCTP', reference: '§3' })
  assert.equal(next.critere_rapport_ev2_ev1_max, '2')
  assert.equal(next.criteres_activation.ratio, true)
  assert.equal(next.criteres_figes.length, 2)
})

test('les statistiques ne mélangent pas deux zones et l écart-type est expérimental', () => {
  const stdev = experimentalStdev([10, 12])
  assert.ok(Math.abs(stdev - Math.SQRT2) < 1e-9)
  assert.equal(experimentalStdev([10]), null)
  const stats = portanceZoneStats([
    { zone_id: 'a', ev2_mpa: 40 },
    { zone_id: 'a', ev2_mpa: 60 },
    { zone_id: 'b', ev2_mpa: 100 },
  ], (row) => Number(row.ev2_mpa))
  assert.equal(stats.mixed, true)
  assert.equal(stats.rows.length, 2)
  assert.equal(stats.rows[0].mean, 50)
  assert.equal(stats.rows[1].mean, 100)
})

test('les lignes vides ne sont pas des résultats exploitables', () => {
  const values = usablePortanceValues([
    { module_dyn_mpa: '' },
    { module_dyn_mpa: null },
    { module_dyn_mpa: 80 },
    { module_dyn_mpa: 0 },
  ], (row) => row.module_dyn_mpa)
  assert.deepEqual(values, [80, 0])
  const empty = portanceReportStats([{ module_dyn_mpa: '' }, { module_dyn_mpa: null }], (row) => row.module_dyn_mpa, 'MPa')
  assert.equal(empty.summary.count, 0)
  assert.equal(empty.summary.mean, undefined)
})

test('le mode mesures brutes n est proposé que lorsque le moteur PL peut calculer EV2', () => {
  assert.equal(rawAcquisitionOffered('PL'), true)
  assert.equal(rawAcquisitionOffered('PLD'), false)
  assert.equal(rawAcquisitionOffered('WES'), false)
  assert.equal(rawAcquisitionOffered('PMT'), false)
})
