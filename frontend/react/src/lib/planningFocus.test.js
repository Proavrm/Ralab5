import test from 'node:test'
import assert from 'node:assert/strict'
import { resolvePlanningFocusDate } from './planningFocus.js'

const today = '2026-06-15'

test('sans opération, l’agenda s’ouvre sur la réception de la demande', () => {
  assert.equal(resolvePlanningFocusDate({
    demandeDate: '2026-03-02',
    affaireOpeningDate: '2025-11-01',
    today,
  }), '2026-03-02')
})

test('avec des opérations, la prochaine date prime sur aujourd’hui', () => {
  assert.equal(resolvePlanningFocusDate({
    campaigns: [{ date_debut_prevue: '2026-07-01', interventions: [{ date_intervention: '2026-05-01' }] }],
    demandeDate: '2026-03-02',
    today,
  }), '2026-07-01')
})

test('le contexte de navigation retient la date d’une opération connue', () => {
  assert.equal(resolvePlanningFocusDate({
    campaigns: [{ date_debut_prevue: '2026-07-01' }],
    interventions: [{ date_intervention: '2026-08-12' }],
    contextDate: '2026-08-12',
    today,
  }), '2026-08-12')
})
