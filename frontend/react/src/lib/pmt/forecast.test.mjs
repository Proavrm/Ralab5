import assert from 'node:assert/strict'
import { countPmtRealized, reconcileForecastRows } from './forecast.js'

const twenty = reconcileForecastRows([], 20)
assert.equal(twenty.length, 20)
assert.equal(countPmtRealized(twenty), 0)
assert.equal(twenty[0].point, 'P1')
assert.equal(twenty[19].profondeur_macrotexture_mm, '')

const measured = [{ point: 'P1', profondeur_macrotexture_mm: '0.70' }, ...twenty.slice(1)]
assert.equal(countPmtRealized(measured), 1)
const reduced = reconcileForecastRows(measured, 1)
assert.equal(reduced.length, 1)
assert.equal(reduced[0].profondeur_macrotexture_mm, '0.70')

const noted = [{ point: 'P1', observation: 'joint' }, { point: 'P2', photos: ['plan.pdf'] }, { point: 'P3' }]
const kept = reconcileForecastRows(noted, 0)
assert.equal(kept.length, 2)
assert.equal(kept[0].observation, 'joint')
assert.deepEqual(kept[1].photos, ['plan.pdf'])
