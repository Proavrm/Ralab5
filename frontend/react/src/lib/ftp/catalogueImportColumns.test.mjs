import assert from 'node:assert/strict'
import test from 'node:test'
import { importColumns } from './catalogueImportColumns.js'

test('une codification europeenne reste distincte et le type repete est masque', () => {
  const columns = importColumns([
    {
      code: '160',
      appellation_francaise: 'GB 0/14 CL 4 - 30% AE',
      appellation_europeenne: 'EB 14 ASSISE 50/70 30% AE',
      designation_francaise_identifiee: true,
      famille: 'Matériaux bitumineux',
      categorie: 'Enrobés',
      type_produit: 'GB',
      libelle_documentaire: 'GB',
    },
  ]).map((column) => column.key)
  assert.equal(columns.includes('appellation_francaise'), true)
  assert.equal(columns.includes('appellation_europeenne'), true)
  assert.equal(columns.includes('designation_commerciale'), false)
  assert.equal(columns.includes('libelle_documentaire'), false)
  assert.equal(columns.includes('designation_produit'), false)
})

test('un granulat ne recoit pas de colonnes francaise et europeenne vides', () => {
  const columns = importColumns([
    { code: 'GNT', appellation_francaise: 'Grave', famille: 'granulats', libelle_documentaire: 'Grave bitume', type_produit: '' },
  ]).map((column) => column.key)
  assert.deepEqual(columns.slice(0, 2), ['code', 'appellation_francaise'])
  assert.equal(columns.includes('appellation_europeenne'), false)
  assert.equal(columns.includes('libelle_documentaire'), true)
})
