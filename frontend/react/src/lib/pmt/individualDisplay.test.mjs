import assert from 'node:assert/strict'
import { individualPmtForDisplay } from './compute.js'

const expected = (4 * 25000) / (Math.PI * 200 * 200)

const pending = {
  acquisition: 'diametres_individuels',
  diametres_mm: ['200', '198', '202', '200'],
  profondeur_macrotexture_mm: '',
}

assert.equal(individualPmtForDisplay(pending, '25000'), expected)
assert.equal(pending.profondeur_macrotexture_mm, '')

const stored = {
  acquisition: 'historique_importe',
  profondeur_macrotexture_mm: '0.72',
}
assert.equal(individualPmtForDisplay(stored, ''), 0.72)
