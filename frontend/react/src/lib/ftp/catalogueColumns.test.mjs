import assert from 'node:assert/strict'
import test from 'node:test'
import { catalogueCounters, referenceColumns } from './catalogueColumns.js'

test('les colonnes suivent le contenu et n imposent pas le liant', () => {
  const granulats = [
    { code: 'GNT 0/31,5', appellation_francaise: 'Grave', designation_commerciale: 'Grave', famille: 'granulats', site_nom: 'Carrière', groupe: 'GNT' },
    { code: 'GNT 0/20', appellation_francaise: 'Grave fine', designation_commerciale: 'Grave fine', famille: 'granulats', site_nom: 'Carrière', groupe: 'GNT' },
  ]
  const columns = referenceColumns(granulats)
  const keys = columns.map((column) => column.key)
  assert.deepEqual(keys, ['code', 'appellation_francaise', 'groupe', 'etat', 'identifiant'])
  assert.equal(columns.find((column) => column.key === 'appellation_francaise').label, 'Désignation du produit')
  assert.equal(keys.includes('liant'), false)
  assert.equal(keys.includes('site_nom'), false)
  assert.equal(keys.includes('famille'), false)
  assert.equal(keys.includes('designation_commerciale'), false)
})

test('un catalogue d enrobes montre ses caracteristiques et le numero FTP present', () => {
  const enrobes = [
    { code: '100 AA', appellation_francaise: 'BBSG', designation_commerciale: 'Nom commercial', famille: 'bitumineux', site_nom: 'SEG', groupe: 'BBSG', granularite: '0/10', classe: '3', liant: '35/50', taux_recyclage: '10 %', niveau_etude: '2', identifiant: '' },
    { code: '143 PA 30', appellation_francaise: 'BBSG', designation_commerciale: 'BBSG', famille: 'bitumineux', site_nom: 'SEG', groupe: 'BBSG', granularite: '0/10', liant: '35/50', identifiant: 'FTP001.01', version_id: 4 },
  ]
  const keys = referenceColumns(enrobes).map((column) => column.key)
  assert.deepEqual(keys, ['code', 'appellation_francaise', 'designation_commerciale', 'groupe', 'granularite', 'classe', 'liant', 'taux_recyclage', 'niveau_etude', 'etat', 'identifiant'])
  assert.deepEqual(catalogueCounters(enrobes), { total: 2, avecFtp: 1, sansFtp: 1 })
})
