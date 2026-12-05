import assert from 'node:assert/strict'
import test from 'node:test'
import { formatInformation, visibleActions } from './documentSituation.js'

test('un catalogue à importer ne propose pas la reprise FTP', () => {
  const actions = visibleActions({
    actions: ['original', 'reprendre_catalogue'],
  }).map((item) => item.label)
  assert.deepEqual(actions, ['Consulter le PDF original', "Reprendre l'importation"])
  assert.equal(actions.includes('Reprendre la vérification'), false)
})

test('une FTP publiée ouvre la fiche et pas un import de catalogue', () => {
  const actions = visibleActions({
    actions: ['original', 'ouvrir_ftp', 'ajouter_revision'],
  }).map((item) => item.id)
  assert.deepEqual(actions, ['original', 'ouvrir_ftp', 'ajouter_revision'])
  assert.equal(actions.includes('reprendre_catalogue'), false)
})

test('une FTP retirée ne propose que le PDF et l historique', () => {
  const actions = visibleActions({ actions: ['original', 'historique'] }).map((item) => item.label)
  assert.deepEqual(actions, ['Consulter le PDF original', 'Historique'])
})

test('une cellule vide reste distincte de la valeur', () => {
  assert.match(formatInformation({ intitule: 'Filler', etat: 'vide' }), /cellule vide/)
  assert.equal(formatInformation({ intitule: 'Compactage', valeur: 'x', etat: 'renseigne' }), 'Compactage : x')
})
