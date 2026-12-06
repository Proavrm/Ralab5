import assert from 'node:assert/strict'
import test from 'node:test'
import { distinctFormulation, documentaryNumber, joinFilled, productDesignation } from './designation.js'

test('la désignation française est restituée sans segments vides', () => {
  assert.equal(productDesignation({
    code: '100',
    nom: '100 - -',
    appellation_francaise: 'BB 0/10 Maigre Reprofilage - 10% AE',
  }), 'BB 0/10 Maigre Reprofilage - 10% AE')
  assert.equal(joinFilled(['100', '', '-', 'P2R']), '100 · P2R')
  assert.equal(distinctFormulation('FORMULE 060 P', '060 P', 'BB 6 Perrin'), '')
  assert.equal(distinctFormulation('BBDr 6 roul 50/70', '060 P'), 'BBDr 6 roul 50/70')
  assert.equal(documentaryNumber('FTP002.01'), '')
  assert.equal(documentaryNumber('24DTL'), '24DTL')
})
