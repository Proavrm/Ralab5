import assert from 'node:assert/strict'
import test from 'node:test'
import { currentVersionSummary, dossierSummary, frenchDate } from './sheetChrome.js'

test('une date stockée s affiche en français sans être réécrite', () => {
  assert.equal(frenchDate('2026-12-07'), '07/12/2026')
  assert.equal(frenchDate('2026-12-07T17:20:41+01:00'), '07/12/2026 17:20')
  assert.equal(frenchDate('indice A'), 'indice A')
  assert.equal(frenchDate(''), '')
})

test('la synthèse documentaire compte les états réels du suivi', () => {
  assert.equal(dossierSummary([]), 'Aucune exigence documentaire')
  assert.equal(dossierSummary([
    { etat: 'a_demander' },
    { etat: 'demande' },
    { etat: 'recu' },
    { etat: 'a_demander' },
  ]), '2 À demander · 1 Demandé · 1 Reçu')
})

test('l en-tête historique nomme la version interne en vigueur', () => {
  assert.equal(currentVersionSummary([]), '')
  assert.equal(currentVersionSummary([{ statut: 'archivee', numero: 1 }]), '')
  assert.equal(currentVersionSummary([{ statut: 'publiee', numero: 2 }]), 'Version 2 en vigueur')
})
