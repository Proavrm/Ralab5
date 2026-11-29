import assert from 'node:assert/strict'
import { normalizePmtRuntimeValues } from './normalize.js'

const stored = {
  meta: {
    volume_materiau_mm3: 25000,
    volume_materiau_texte: '25 000 m3',
    criteria_pmt_min: 0.4,
  },
  points_rows: [
    { diametre_moyen_tache_mm: 220, profondeur_macrotexture_mm: 0.6563 },
    { diametre_moyen_tache_mm: '', profondeur_macrotexture_mm: 100 },
  ],
  resume: {
    profondeur_macrotexture_generale_mm: 0.6863,
    origine: 'historique',
  },
}

const normalized = normalizePmtRuntimeValues(stored)
assert.equal(normalized.points_rows[0].profondeur_macrotexture_mm, 0.6563)
assert.equal(normalized.points_rows[1].profondeur_macrotexture_mm, 100)
assert.equal(normalized.points_rows[0].diametre_moyen_tache_mm, 220)
assert.equal(normalized.meta.volume_materiau_mm3, '25000')
assert.equal(normalized.meta.volume_materiau_texte, '25 000 m3')

const hydrated = { ...normalized, resume: stored.resume }
const opened = JSON.stringify({ reference: '2025-SP-PMT0001', draft: hydrated })
assert.equal(JSON.stringify({ reference: '2025-SP-PMT0001', draft: hydrated }), opened)
assert.equal(hydrated.resume.profondeur_macrotexture_generale_mm, 0.6863)

console.log('historical pmt volume open ok')
