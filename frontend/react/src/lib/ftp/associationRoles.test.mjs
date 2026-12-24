import assert from 'node:assert/strict'
import test from 'node:test'
import { associationRows, confirmRoleAssociation, setRoleAssociation } from './associationRoles.js'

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

test('le contexte catalogue ne devient pas l organisation emettrice', () => {
  const rows = associationRows({
    acteurs: [
      { role: 'emetteur', nom: 'Direction Technique et Expertise C.E. - Laboratoire Principal de LYON', action: 'attente' },
      { role: 'site', nom: 'SEC', action: 'attente' },
    ],
  }, { organisation: 'Société des Enrobés Clermontois', site: 'Campagnac' }, [
    { id: 8, nom: 'Société des Enrobés Clermontois' },
  ])
  assert.equal(rows.find((row) => row.role === 'emetteur').name, 'Direction Technique et Expertise C.E. - Laboratoire Principal de LYON')
  assert.equal(rows.find((row) => row.role === 'emetteur').status, 'Extrait, non rattaché')
  assert.equal(rows.find((row) => row.role === 'fabricant').name, '')
  assert.equal(rows.find((row) => row.role === 'fabricant').status, 'Non renseigné')
})

test('un rattachement different ne remplace pas le nom documentaire', () => {
  const rows = associationRows({
    acteurs: [
      { role: 'emetteur', nom: 'Direction Technique et Expertise C.E. - Laboratoire Principal de LYON', organisation_id: 8, action: 'attente' },
    ],
  }, null, [{ id: 8, nom: 'Société des Enrobés Clermontois' }])
  const emitter = rows.find((row) => row.role === 'emetteur')
  assert.equal(emitter.name, 'Direction Technique et Expertise C.E. - Laboratoire Principal de LYON')
  assert.equal(emitter.status, 'Rattaché à Société des Enrobés Clermontois')
})

test('confirmer conserve le nom et distingue la validation du rattachement', () => {
  const contenu = {
    acteurs: [
      { role: 'emetteur', nom: 'Direction Technique et Expertise C.E. - Laboratoire Principal de LYON', action: 'attente' },
    ],
  }
  const confirmed = confirmRoleAssociation(contenu, 'emetteur', 'marco@nge.fr')
  const actor = confirmed.acteurs.find((item) => item.role === 'emetteur')
  assert.equal(actor.nom, 'Direction Technique et Expertise C.E. - Laboratoire Principal de LYON')
  assert.equal(actor.validation, 'confirmee')
  assert.equal(actor.organisation_id ?? null, null)
  const rows = associationRows(confirmed)
  assert.equal(rows.find((row) => row.role === 'emetteur').status, 'Confirmé, non rattaché')
  const kept = setRoleAssociation(confirmed, 'emetteur', { action: 'attente' }, 'systeme')
  assert.equal(kept.acteurs.find((item) => item.role === 'emetteur').nom, actor.nom)
  assert.equal(kept.acteurs.find((item) => item.role === 'emetteur').validation, 'confirmee')
})
