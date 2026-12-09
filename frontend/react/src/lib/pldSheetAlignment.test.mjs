import assert from 'node:assert/strict'
import test from 'node:test'
import {
  applyPldCriterion,
  pldContractCriteria,
  pldCriteriaRecords,
  pldEquipmentPatch,
  pldEquipmentValue,
  pldSignedRealisation,
} from './pldSheetAlignment.js'

test('les critères Dynaplaque transmis restent distincts et vides quand ils ne sont pas prescrits', () => {
  const criteria = pldContractCriteria({
    critere_module_dyn_min_mpa: '45',
    source_criteres: 'CCTP',
  })
  assert.deepEqual(criteria, { moduleDynMin: '45', source: 'CCTP' })
  assert.deepEqual(pldContractCriteria({}), { moduleDynMin: '', source: '' })
})

test('un critère Dynaplaque figé conserve activation, seuil et référence', () => {
  const records = pldCriteriaRecords({ critere_module_dyn_min_mpa: '45', source_criteres: 'CCTP' })
  assert.equal(records.length, 1)
  assert.equal(records[0].id, 'module_dyn')
  assert.equal(records[0].actif, true)
  assert.equal(records[0].unite, 'MPa')
  const next = applyPldCriterion({}, 'module_dyn', {
    seuil: '50',
    actif: true,
    source: 'CCTP',
    reference: '§4',
  })
  assert.equal(next.critere_module_dyn_min_mpa, '50')
  assert.equal(next.criteres_activation.module_dyn, true)
  assert.equal(next.criteres_figes[0].reference, '§4')
})

test('la sélection du parc conserve l’équipement déjà enregistré', () => {
  const stored = pldEquipmentValue({
    equipment_id: 7,
    equipment_code: 'PLD-07',
    materiel: 'PLD-07 — Dynaplaque',
    equipment_snapshot: { equipment_id: 7, code: 'PLD-07' },
  })
  assert.equal(stored.equipment_id, 7)
  assert.equal(pldEquipmentPatch(stored).materiel, 'PLD-07 — Dynaplaque')
  assert.equal(pldEquipmentPatch(null).equipment_id, null)
})

test('les signatures de réalisation déjà présentes sont relues', () => {
  const names = pldSignedRealisation({
    document_signatures: {
      applicable: { realisation: [{ signature_display_name: 'Ada' }, { email: 'bia@nge.fr' }] },
    },
  })
  assert.equal(names, 'Ada, bia@nge.fr')
  assert.equal(pldSignedRealisation({}), '')
})
