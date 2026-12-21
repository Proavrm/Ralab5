import assert from 'node:assert/strict'
import test from 'node:test'
import { actorEditKey, actorKind, actorRoleLabel } from './actorRoles.js'
import { organisationRows } from './verificationSheet.js'

test('un laboratoire emetteur n est pas un site de production', () => {
  assert.equal(actorRoleLabel('laboratoire_emetteur'), 'Laboratoire émetteur')
  assert.equal(actorKind('laboratoire_emetteur'), 'laboratoire')
  assert.equal(actorRoleLabel('site'), 'Site de production')
  assert.equal(actorKind('fabricant'), 'organisation')
})

test('la cle d edition distingue deux acteurs de meme nom', () => {
  assert.notEqual(
    actorEditKey({ role: 'laboratoire_emetteur', nom: 'Lyon' }, 0),
    actorEditKey({ role: 'site', nom: 'Lyon' }, 1),
  )
})

test('chaque ligne d acteur garde son index et son role', () => {
  const rows = organisationRows({
    acteurs: [
      { role: 'laboratoire_emetteur', nom: 'Lyon' },
      { role: 'site', nom: 'Varennes-sur-Morge' },
    ],
  })
  const laboratory = rows.find((row) => row.role === 'laboratoire_emetteur')
  const site = rows.find((row) => row.role === 'site')
  assert.equal(laboratory.actorIndex, 0)
  assert.equal(site.actorIndex, 1)
  assert.equal(site.name, 'Varennes-sur-Morge')
})
