import assert from 'node:assert/strict'
import test from 'node:test'
import {
  applyWesCriterion,
  wesContractCriteria,
  wesCriteriaRecords,
  wesEquipmentPatch,
  wesEquipmentValue,
  wesSignedRealisation,
} from './wesSheetAlignment.js'

test('les critères transmis restent distincts et vides quand ils ne sont pas prescrits', () => {
  const criteria = wesContractCriteria({
    critere_kw_min: '45',
    source_criteres: 'CCTP',
  })
  assert.deepEqual(criteria, { kwMin: '45', source: 'CCTP' })
  assert.deepEqual(wesContractCriteria({}), { kwMin: '', source: '' })
})

test('les critères figés WES portent uniquement sur Kw', () => {
  const records = wesCriteriaRecords({ critere_kw_min: '40', source_criteres: 'CCTP' })
  assert.equal(records.length, 1)
  assert.equal(records[0].id, 'kw')
  assert.equal(records[0].actif, true)
  assert.equal(records[0].unite, 'MPa/m')
  const next = applyWesCriterion({ critere_kw_min: '40' }, 'kw', { seuil: '50', actif: true, source: 'CCTP', reference: '§2' })
  assert.equal(next.critere_kw_min, '50')
  assert.equal(next.criteres_activation.kw, true)
  assert.equal(next.criteres_figes[0].reference, '§2')
  const off = applyWesCriterion(next, 'kw', { actif: false })
  assert.equal(off.criteres_activation.kw, false)
})

test('la sélection du parc conserve l’équipement déjà enregistré', () => {
  const stored = wesEquipmentValue({
    equipment_id: 7,
    equipment_code: 'WES-07',
    materiel: 'WES-07 — Westergaard',
    equipment_snapshot: { equipment_id: 7, code: 'WES-07' },
  })
  assert.equal(stored.equipment_id, 7)
  assert.equal(wesEquipmentPatch(stored).materiel, 'WES-07 — Westergaard')
  assert.equal(wesEquipmentPatch(null).equipment_id, null)
})

test('les signatures de réalisation déjà présentes sont relues', () => {
  const names = wesSignedRealisation({
    document_signatures: {
      applicable: { realisation: [{ signature_display_name: 'Ada' }, { email: 'bia@nge.fr' }] },
    },
  })
  assert.equal(names, 'Ada, bia@nge.fr')
  assert.equal(wesSignedRealisation({}), '')
})
