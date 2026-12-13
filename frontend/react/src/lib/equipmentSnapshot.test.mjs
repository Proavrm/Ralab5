import assert from 'node:assert/strict'
import test from 'node:test'
import {
  addEquipmentSnapshot,
  equipmentSituationLines,
  recordedEquipment,
  equipmentContextChanged,
  commitSignedEquipment,
  refreshEquipmentSnapshots,
  signedEquipmentReady,
  signedEquipmentRecord,
} from './equipmentSelection.js'

const undated = addEquipmentSnapshot(null, {
  equipment_id: 36,
  code: '2008536',
  label: 'Dynaplaque',
  verdict: 'Utilisable',
  metrology_situation: 'Conforme',
  evaluation_scope: 'non_datee',
  assessed_on: '2026-12-10',
})

const dated = {
  equipment_id: 36,
  code: '2008536',
  label: 'Dynaplaque',
  verdict: 'Utilisable',
  metrology_situation: 'Conforme',
  evaluation_scope: 'reelle',
  assessed_on: '2026-02-12',
}

test('la date reelle remplace l instantane non date, sans reecrire un document verrouille', () => {
  assert.deepEqual(equipmentSituationLines(recordedEquipment(undated)[0]), [
    "Situation non rattachée à une date d'essai. La conformité métrologique n'est pas établie.",
  ])
  const refreshed = refreshEquipmentSnapshots(undated, [{ equipment_id: 36, snapshot: dated }], {
    onDate: '2026-02-12',
    evaluationScope: 'reelle',
  })
  const line = equipmentSituationLines(recordedEquipment(refreshed)[0])
  assert.equal(line.length, 1)
  assert.match(line[0], /2026-02-12/)
  assert.doesNotMatch(line[0], /Contrôle métrologique/)
  assert.equal(refreshEquipmentSnapshots(undated, [{ equipment_id: 36, snapshot: dated }], { locked: true }), undated)
})

test('la signature enregistre l instantane de la date reelle sans le faire a l ouverture', async () => {
  const opened = { onDate: '2026-02-12', evaluationScope: 'reelle' }
  assert.equal(equipmentContextChanged(opened, { ...opened }), false)
  assert.equal(signedEquipmentRecord(undated, [{ equipment_id: 36, snapshot: dated }], {
    onDate: '2026-02-12',
    evaluationScope: 'previsionnelle',
  }), undated)
  const signed = signedEquipmentRecord(undated, [{ equipment_id: 36, snapshot: dated }], {
    onDate: '2026-02-12',
    evaluationScope: 'reelle',
  })
  assert.equal(recordedEquipment(signed)[0].evaluation_scope, 'reelle')
  assert.equal(recordedEquipment(signed)[0].assessed_on, '2026-02-12')
  assert.equal(signedEquipmentRecord(signed, [{ equipment_id: 36, snapshot: dated }], {
    onDate: '2026-02-12',
    evaluationScope: 'reelle',
  }), signed)
  assert.equal(signedEquipmentReady(undated, { onDate: '2026-02-12', evaluationScope: 'reelle' }), false)
  assert.equal(signedEquipmentReady(signed, { onDate: '2026-02-12', evaluationScope: 'reelle' }), true)
  const writes = []
  const saved = await commitSignedEquipment(undated, [{ equipment_id: 36, snapshot: dated }], {
    onDate: '2026-02-12',
    evaluationScope: 'reelle',
  }, async (record) => {
    writes.push(record)
    return true
  })
  assert.equal(saved, 'saved')
  assert.equal(writes.length, 1)
  assert.equal(recordedEquipment(writes[0])[0].assessed_on, '2026-02-12')
  const blocked = await commitSignedEquipment(undated, [], {
    onDate: '2026-02-12',
    evaluationScope: 'reelle',
  }, async () => true)
  assert.equal(blocked, false)
})

test('ouvrir la feuille ne change pas le contexte déjà affiché', () => {
  const opened = { onDate: '2026-02-12', evaluationScope: 'reelle' }
  assert.equal(equipmentContextChanged(opened, { ...opened }), false)
  assert.equal(equipmentContextChanged(opened, { onDate: '2026-02-13', evaluationScope: 'reelle' }), true)
})

test('PMT, PL, PLD et WES utilisent le meme recalcul d instantane', () => {
  for (const method of ['PMT', 'PL', 'PLD', 'WES']) {
    const stored = addEquipmentSnapshot(null, { ...recordedEquipment(undated)[0], method })
    const next = refreshEquipmentSnapshots(stored, [{ equipment_id: 36, snapshot: { ...dated, method } }])
    assert.equal(recordedEquipment(next)[0].evaluation_scope, 'reelle', method)
    assert.equal(recordedEquipment(next)[0].assessed_on, '2026-02-12', method)
  }
})
