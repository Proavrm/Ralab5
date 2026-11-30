import assert from 'node:assert/strict'
import test from 'node:test'
import {
  affaireAvailability,
  affaireAvailabilityLabel,
  calageInstruction,
  calageMembership,
  lockMessage,
  mobileLock,
  readViewPreference,
  shortLayerName,
  viewPreferenceKey,
  writeViewPreference,
} from './atelierDisplay.js'

test('le sélecteur distingue un plan, un brouillon et une affaire vide', () => {
  assert.equal(affaireAvailability({ plan: true, brouillon: true }), 'plan')
  assert.equal(affaireAvailability({ plan: false, brouillon: true }), 'brouillon')
  assert.equal(affaireAvailability({}), 'aucune')
  assert.match(affaireAvailabilityLabel('plan'), /Plan d'implantation existant/)
  assert.match(affaireAvailabilityLabel('brouillon'), /brouillon/)
  assert.match(affaireAvailabilityLabel('aucune'), /Aucun plan/)
})

test('le nom court reste lisible', () => {
  assert.equal(shortLayerName('Plans/2026-RA-023/PL1.png'), 'PL1')
  assert.equal(shortLayerName('a'.repeat(40)), `${'a'.repeat(27)}…`)
})

test('la vue mémorisée ne contient que le cadrage', () => {
  const storage = new Map()
  const memory = {
    getItem: (key) => storage.get(key) || null,
    setItem: (key, value) => storage.set(key, value),
  }
  writeViewPreference(memory, 'Marco@nge.fr', 12, { scale: 1.5, x: 10, y: -4, layers: [{ tx: 9 }] })
  assert.equal(viewPreferenceKey('marco@nge.fr', 12), 'ralab.implantation.vue.marco@nge.fr.12')
  assert.deepEqual(readViewPreference(memory, 'marco@nge.fr', 12), { scale: 1.5, x: 10, y: -4 })
  assert.equal(JSON.parse(storage.values().next().value).layers, undefined)
})

test('le verrou du groupe est distingué de celui du calque', () => {
  const layerLock = mobileLock({
    calage: { mobileKind: 'layer', mobileId: 'a' },
    layers: [{ id: 'a', name: 'PL2', locked: true }],
    groups: [],
  })
  assert.match(lockMessage(layerLock), /calque « PL2 »/)
  const groupLock = mobileLock({
    calage: { mobileKind: 'layer', mobileId: 'a' },
    layers: [{ id: 'a', name: 'PL2', locked: false, groupId: 'g' }],
    groups: [{ id: 'g', name: 'EXE', locked: true }],
  })
  assert.match(lockMessage(groupLock), /groupe « EXE »/)
  assert.equal(mobileLock({
    calage: { mobileKind: 'layer', mobileId: 'a' },
    layers: [{ id: 'a', name: 'PL2', locked: false }],
    groups: [],
  }), null)
})

test('l’instruction et les rôles de calage suivent la sélection', () => {
  assert.match(calageInstruction(false), /source/)
  assert.match(calageInstruction(true), /cible/)
  const layer = { id: 'mobile', groupId: 'g' }
  assert.deepEqual(calageMembership(layer, { referenceLayerId: 'ref', mobileKind: 'layer', mobileId: 'mobile' }), {
    reference: false,
    mobile: true,
  })
  assert.equal(calageMembership(layer, { referenceLayerId: 'ref', mobileKind: 'group', mobileId: 'g' }).mobile, true)
})
