import assert from 'node:assert/strict'
import test from 'node:test'
import { mergeOfficialMethodRows } from './methodSearch.js'

test('une méthode officielle ne sort qu’une fois', () => {
  const rows = mergeOfficialMethodRows(
    [{ code: 'PMT', essai: 'Profondeur de macrotexture (PMT)', reference: '—', documentEntry: { code: 'PMT' }, selected: false }],
    [{ code: 'PMT', essai: 'Profondeur moyenne de texture', reference: 'NF EN 13036-1', groupTitle: 'Chaussée', catalogItem: { competency_id: 4, rst_code: 'PMT' }, selected: false }],
  )
  assert.equal(rows.length, 1)
  assert.equal(rows[0].code, 'PMT')
  assert.equal(rows[0].essai, 'Profondeur moyenne de texture')
  assert.equal(rows[0].reference, 'NF EN 13036-1')
  assert.equal(rows[0].groupTitle, 'Chaussée')
  assert.equal(rows[0].catalogItem.competency_id, 4)
})

test('deux codes différents restent deux méthodes', () => {
  const rows = mergeOfficialMethodRows(
    [{ code: 'PMT', essai: 'PMT', reference: '—' }, { code: 'PL', essai: 'Plaque', reference: 'NF P 94-117-1' }],
    [{ code: 'SC', essai: 'Carottage', reference: '—', groupTitle: 'Chaussée', catalogItem: { rst_code: 'SC' } }],
  )
  assert.deepEqual(rows.map((row) => row.code), ['PMT', 'PL', 'SC'])
})

test('une compétence sans code officiel n’est pas fusionnée', () => {
  const rows = mergeOfficialMethodRows(
    [{ code: 'PMT', essai: 'PMT', reference: '—' }],
    [{ code: '#12', essai: 'Méthode interne', reference: '—', catalogItem: { competency_id: 12 } }],
  )
  assert.equal(rows.length, 2)
  assert.equal(rows[1].code, '#12')
})
