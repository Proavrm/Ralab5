import assert from 'node:assert/strict'
import {
  addEquipmentSnapshot,
  applyEquipmentSelection,
  competenceLines,
  evaluationContext,
  operatorIdentities,
  recordedEquipment,
  removeEquipmentSnapshot,
} from './equipmentSelection.js'

const historical = {
  equipment_id: 22,
  code: 'SVV-INS-022',
  verdict: 'Utilisable',
  assessed_on: '2024-05-01',
  metrology_situation: 'Conforme',
}

const current = {
  equipment_id: 22,
  code: 'SVV-INS-022',
  label: 'PMT Andy',
  verdict: 'Non utilisable',
  assessed_on: '2026-11-29',
  evaluation_scope: 'reelle',
  technical: { volume_cm3: 25000 },
}

const stored = addEquipmentSnapshot(null, historical)
assert.equal(recordedEquipment(stored)[0].assessed_on, '2024-05-01')
const again = addEquipmentSnapshot(stored, current)
assert.equal(again, stored)
assert.equal(recordedEquipment(again)[0].verdict, 'Utilisable')

const second = addEquipmentSnapshot(stored, { equipment_id: 23, code: 'SVV-INS-023', label: 'PMT Gaëlle', verdict: 'Utilisable' })
assert.equal(recordedEquipment(second).length, 2)
assert.equal(recordedEquipment(second)[0].assessed_on, '2024-05-01')
assert.equal(removeEquipmentSnapshot(second, 23).equipment_snapshots.length, 1)

const draft = applyEquipmentSelection({
  meta: { volume_materiau_mm3: '25000' },
  points_rows: [{ volume_specifique_mm3: '25000', profondeur_macrotexture_mm: '0.80' }],
}, second)
assert.equal(draft.meta.volume_materiau_mm3, '25000')
assert.equal(draft.points_rows[0].volume_specifique_mm3, '25000')
assert.equal(draft.points_rows[0].profondeur_macrotexture_mm, '0.80')

assert.deepEqual(evaluationContext({ dateEssai: '04-05/03/2026', datePrevue: '2026-03-01' }), {
  onDate: '2026-03-01',
  evaluationScope: 'previsionnelle',
})
assert.deepEqual(evaluationContext({ dateEssai: '2026-03-04', datePrevue: '2026-03-01' }), {
  onDate: '2026-03-04',
  evaluationScope: 'reelle',
})

const users = [
  { email: 'Ada@Labo.fr', display_name: 'Ada' },
  { email: 'bea@labo.fr', display_name: 'Bea' },
  { email: 'cam@labo.fr', display_name: 'Ada' },
]
assert.deepEqual(operatorIdentities(['Ada', 'Bea', 'Sylvain'], users), [
  { email: '', display_name: 'Ada' },
  { email: 'bea@labo.fr', display_name: 'Bea' },
  { email: '', display_name: 'Sylvain' },
])
assert.deepEqual(
  operatorIdentities(['Ada'], users, [{ email: 'ada@labo.fr', display_name: 'Ada' }]),
  [{ email: 'ada@labo.fr', display_name: 'Ada' }],
)

const lines = competenceLines({
  reason: '2 compétences actives portent le code PMT.',
  evaluation_scope: 'reelle',
  operators: [{ email: 'bea@labo.fr', texte: 'Compétence non évaluée.', assessor_name: '' }],
}, [
  { email: 'bea@labo.fr', display_name: 'Bea' },
  { email: '', display_name: 'Sylvain' },
])
assert.equal(lines[0], '2 compétences actives portent le code PMT.')
assert.equal(lines[1], 'Bea — Compétence non évaluée.')
assert.equal(lines[2], 'Sylvain — Identité officielle non enregistrée.')

console.log('equipmentSelection.test.mjs ok')
