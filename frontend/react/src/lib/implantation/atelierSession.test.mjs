import assert from 'node:assert/strict'
import test from 'node:test'
import {
  calageLayerChrome,
  chooseTool,
  escapeOperation,
  finishCalage,
  framingOnSplitChange,
  toggleSplit,
} from './atelierSession.js'

function session(patch = {}) {
  return {
    tool: 'select',
    rightTab: 'proprietes',
    splitCalage: false,
    isolateCalage: false,
    ...patch,
  }
}

test('l’outil actif se désactive et le panneau suit l’outil', () => {
  let current = chooseTool(session(), 'repere')
  assert.equal(current.tool, 'repere')
  assert.equal(current.rightTab, 'calage')
  current = chooseTool(current, 'repere')
  assert.equal(current.tool, 'select')
  assert.equal(current.rightTab, 'proprietes')
  assert.equal(current.splitCalage, false)
})

test('quitter les repères ferme côte à côte sans le rouvrir au retour', () => {
  let current = chooseTool(session(), 'repere')
  current = toggleSplit(current)
  current = { ...current, isolateCalage: true }
  assert.equal(current.splitCalage, true)
  current = chooseTool(current, 'mesure')
  assert.equal(current.tool, 'mesure')
  assert.equal(current.rightTab, 'calage')
  assert.equal(current.splitCalage, false)
  assert.equal(current.isolateCalage, false)
  current = chooseTool(current, 'repere')
  assert.equal(current.splitCalage, false)
  assert.equal(current.isolateCalage, false)
})

test('côte à côte ne reste pas actif hors des repères', () => {
  const current = toggleSplit(session({ tool: 'mesure', splitCalage: true }))
  assert.equal(current.splitCalage, false)
})

test('la validation du calage revient à la consultation', () => {
  const current = finishCalage()
  assert.deepEqual(current, {
    tool: 'select',
    rightTab: 'proprietes',
    splitCalage: false,
    isolateCalage: false,
  })
})

test('échap abandonne l’opération en cours', () => {
  const measure = escapeOperation(session({ tool: 'mesure', rightTab: 'calage', splitCalage: true }))
  assert.equal(measure.tool, 'select')
  assert.equal(measure.abandon, 'mesure')
  assert.equal(measure.splitCalage, false)
  const idle = escapeOperation(session({ rightTab: 'informations' }))
  assert.equal(idle.abandon, null)
  assert.equal(idle.rightTab, 'informations')
})

test('les bordures de calage disparaissent hors de l’opération', () => {
  const membership = { reference: true, mobile: true }
  assert.equal(calageLayerChrome(membership, false).frame, '')
  assert.equal(calageLayerChrome(membership, false).roleLabel, '')
  const active = calageLayerChrome({ reference: false, mobile: true }, true)
  assert.equal(active.frame, 'mobile')
  assert.equal(active.roleLabel, 'Mobile')
})

test('quitter côte à côte restaure le cadrage au lieu d’ajuster', () => {
  const during = framingOnSplitChange({ split: true, held: { scale: 2.5, x: 40, y: -12 } })
  assert.equal(during.action, 'hold')
  const after = framingOnSplitChange({ split: false, held: { scale: 2.5, x: 40, y: -12 } })
  assert.equal(after.action, 'restore')
  assert.equal(after.view.scale, 2.5)
  assert.equal(after.view.x, 40)
  assert.equal(framingOnSplitChange({ split: false, held: null }).action, 'settle')
})
