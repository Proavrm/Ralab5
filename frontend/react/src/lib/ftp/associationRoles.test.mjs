import assert from 'node:assert/strict'
import test from 'node:test'
import { associationRows, setRoleAssociation } from './associationRoles.js'

test('le tableau unique retient une seule valeur par role', () => {
  const rows = associationRows({
    acteurs: [
      { role: 'fabricant', nom: 'Producteur' },
      { role: 'fabricant', nom: 'Autre fabricant' },
      { role: 'site', nom: 'Carrière', site_id: 4 },
    ],
    formulations: [{ laboratoire_formulateur: 'LC2' }],
  }, { organisation: 'Producteur', site: 'Autre site' }, [], [{ id: 4, nom: 'Carrière', organisations: [{ nom: 'Producteur' }] }])
  assert.deepEqual(rows.filter((row) => ['fabricant', 'site', 'laboratoire_formulateur'].includes(row.role)).map((row) => `${row.role}|${row.name}`), [
    'fabricant|Producteur',
    'site|Producteur — Carrière',
    'laboratoire_formulateur|LC2',
  ])
  assert.equal(rows.find((row) => row.role === 'site').status, 'Rattaché')
})

test('modifier un role ne change pas les autres associations', () => {
  const contenu = {
    acteurs: [
      { role: 'fabricant', nom: 'SEC', organisation_id: 1 },
      { role: 'site', nom: 'Varennes', site_id: 2 },
      { role: 'fournisseur', nom: 'NGE', organisation_id: 3 },
    ],
  }
  const next = setRoleAssociation(contenu, 'site', { nom: 'Pusignan', site_id: 9, action: 'rattacher' }, 'marco@nge.fr')
  assert.equal(next.acteurs.find((item) => item.role === 'fabricant').organisation_id, 1)
  assert.equal(next.acteurs.find((item) => item.role === 'fournisseur').organisation_id, 3)
  assert.equal(next.acteurs.find((item) => item.role === 'site').site_id, 9)
  const cleared = setRoleAssociation(next, 'fournisseur', { nom: 'NGE', action: 'ecarter', organisation_id: null }, 'marco@nge.fr')
  assert.equal(cleared.acteurs.find((item) => item.role === 'site').site_id, 9)
  assert.equal(cleared.acteurs.find((item) => item.role === 'fournisseur').action, 'ecarter')
})
