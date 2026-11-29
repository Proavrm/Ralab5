import assert from 'node:assert/strict'
import test from 'node:test'
import { feuilleHeaderIdentity } from './feuilleHeaderIdentity.js'

test('header identity keeps the linked chantier and references', () => {
  const identity = feuilleHeaderIdentity({
    affaire_chantier: 'Piste Cyclable VL4T7',
    affaire_reference: '2026-RA-008',
    demande_reference: '2026-SP-D0045',
    affaire_nge: 'NGE-14',
    numero_etude: 'ETU-3',
  })
  assert.equal(identity.chantier, 'Piste Cyclable VL4T7')
  assert.equal(identity.affaireRst, '2026-RA-008')
  assert.equal(identity.demande, '2026-SP-D0045')
  assert.equal(identity.affaireNge, 'NGE-14')
  assert.equal(identity.numeroEtude, 'ETU-3')
})

test('header identity omits empty NGE and study numbers', () => {
  const identity = feuilleHeaderIdentity({
    chantier: 'Chantier',
    affaire_ref: '2021-RA-002',
    demande_ref: '2025-SP-D0105',
    affaire_nge: '   ',
    numero_etude: '',
  })
  assert.equal(identity.affaireNge, '')
  assert.equal(identity.numeroEtude, '')
  assert.equal(feuilleHeaderIdentity(null), null)
  assert.equal(feuilleHeaderIdentity({}), null)
})
