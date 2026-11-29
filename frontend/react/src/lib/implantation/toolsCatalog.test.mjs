import assert from 'node:assert/strict'
import test from 'node:test'
import { IMPLANTATION_TOOLS } from './toolsCatalog.js'

test('le catalogue annonce huit familles et n’en développe aucune', () => {
  assert.equal(IMPLANTATION_TOOLS.length, 8)
  assert.equal(IMPLANTATION_TOOLS.filter((item) => item.availability === 'prevue').length, 1)
  assert.equal(IMPLANTATION_TOOLS.every((item) => item.availability !== 'disponible'), true)
  assert.equal(IMPLANTATION_TOOLS.every((item) => item.summary && item.uses.length > 0), true)
})
