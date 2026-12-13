import assert from 'node:assert/strict'
import test from 'node:test'
import {
  confirmAllowed,
  facetValue,
  filtersFromPath,
  nextKey,
  preferenceKey,
  readPreference,
  rememberRecent,
  selectionFrom,
  suggestPath,
  writePreference,
} from './bibliotheque.js'

test('le parcours avance sans sauter une porte et la recherche directe l’efface', () => {
  assert.equal(nextKey('material', [], false), 'family')
  assert.equal(nextKey('material', [{ key: 'family' }], false), 'category')
  assert.equal(nextKey('material', [{ key: 'family' }, { key: 'category' }], false), 'type')
  assert.equal(nextKey('material', [{ key: 'family' }, { key: 'category' }, { key: 'type' }], false), null)
  assert.equal(nextKey('material', [{ key: 'family' }], true), null)
  assert.equal(nextKey(null, [], false), null)
})

test('la sélection n’accepte que la FTP en vigueur', () => {
  assert.equal(confirmAllowed({ statut: 'published', selectable: true }), true)
  assert.equal(confirmAllowed({ statut: 'revision', selectable: true }), true)
  assert.equal(confirmAllowed({ statut: 'pending', selectable: false }), false)
  assert.equal(confirmAllowed({ statut: 'catalogue', selectable: false }), false)
  assert.equal(confirmAllowed({ statut: 'archived', selectable: false }), false)
  assert.equal(confirmAllowed({ statut: 'published', selectable: true, validite: 'expiree' }), false)
  assert.equal(confirmAllowed(null), false)
})

test('une révision en cours transmet la version publiée', () => {
  const selection = selectionFrom({
    produit_id: 4,
    formulation_id: 9,
    version_id: 12,
    revision_id: 30,
    nom: 'BB 0/6',
    numero: '24DTL',
    code: '060 P',
    famille_code: 'bitumineux',
    statut: 'revision',
  })
  assert.equal(selection.technical_version_id, 12)
  assert.equal(selection.document_revision_id, 30)
  assert.equal(selection.status, 'publiee')
  assert.equal(selection.identifiant, '24DTL')
  assert.deepEqual(selection.captured_values, [])
})

test('le contexte proposé se quitte et les préférences restent individuelles', () => {
  const suggested = suggestPath({ famille: 'bitumineux', categorie: 'BB', familleLibelle: 'Matériaux bitumineux' })
  assert.equal(suggested.route, 'material')
  assert.deepEqual(filtersFromPath(suggested.path, '060', 'published'), {
    q: '060',
    statut: 'published',
    famille: 'bitumineux',
    categorie: 'BB',
  })
  assert.equal(suggestPath({ catalogueId: 2, catalogue: 'Catalogue SEG' }).route, 'catalogue')
  assert.deepEqual(rememberRecent(['a', 'b'], 'a'), ['a', 'b'])
  assert.equal(rememberRecent(['a', 'b', 'c', 'd', 'e'], 'f')[0], 'f')
  assert.equal(rememberRecent(['a', 'b', 'c', 'd', 'e'], 'f').length, 5)
  const memory = new Map()
  const storage = { getItem: (key) => memory.get(key) || null, setItem: (key, value) => memory.set(key, value) }
  writePreference(storage, 'Marco@nge.fr', { route: 'site', recent: ['reference:1'] })
  assert.equal(preferenceKey('Marco@nge.fr'), preferenceKey('marco@nge.fr'))
  assert.deepEqual(readPreference(storage, 'marco@nge.fr'), { route: 'site', recent: ['reference:1'] })
  assert.equal(facetValue('family', { code: 'bitumineux', id: null }), 'bitumineux')
  assert.equal(facetValue('site', { id: 18, code: '18' }), '18')
})
