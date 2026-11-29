import assert from 'node:assert/strict'
import test from 'node:test'
import {
  displayStoredPointType,
  formatReadingNumber,
  historicalEntryTitle,
  readHistoricalCanvases,
} from './historicalCanvas.js'

test('l’ancien canevas est identifié sans fiabilité attribuée', () => {
  const read = readHistoricalCanvases({
    payload: {
      canvas: { image_path: 'Plans/AFFAIRE/plan.png', points: [{ code: 'P1', x: 10, y: 20 }] },
      canvas_by_feuille: {
        7: { image_path: 'Plans/AFFAIRE/plan.png', points: [{ code: 'P2', x: 1, y: 2 }] },
      },
    },
  })
  assert.equal(read.provenance, 'ancien_canevas')
  assert.equal(read.reliability, null)
  assert.equal(read.entries.length, 2)
  assert.equal(read.entries[0].pointCount, 1)
  assert.equal(read.entries[1].slot, 'canvas_by_feuille:7')
  assert.equal(historicalEntryTitle(read.entries[0]), 'Points du plan')
  assert.equal(historicalEntryTitle(read.entries[1]), 'Points associés à une feuille')
  assert.equal(displayStoredPointType('SONDAGE_CAROTTE'), 'Sondage carotté')
  assert.equal(displayStoredPointType(''), '')
  const stored = 12.3456
  assert.equal(formatReadingNumber(stored), new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 2 }).format(stored))
  assert.equal(stored, 12.3456)
})
