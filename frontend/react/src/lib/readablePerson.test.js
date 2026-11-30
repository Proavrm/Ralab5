import test from 'node:test'
import assert from 'node:assert/strict'
import { readablePerson } from './readablePerson.js'

test('le rédacteur objet devient un nom lisible', () => {
  assert.equal(readablePerson({ display_name: 'Marco', email: 'marco@nge.fr' }), 'Marco')
  assert.equal(readablePerson("{'email': 'marco@nge.fr', 'display_name': 'Marco'}"), 'Marco')
  assert.equal(readablePerson({ email: 'labo@nge.fr' }), 'labo@nge.fr')
  assert.equal(readablePerson(''), '')
})
