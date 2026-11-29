import assert from 'node:assert/strict'
import {
  crossesMidnight,
  formatInterventionCreneau,
  interventionCreneauFromRecord,
  interventionCreneauPayload,
  officialInterventionHours,
  omitOperationalHours,
  programmationOutside,
} from './interventionCreneau.js'

assert.equal(formatInterventionCreneau({ date_intervention: '2026-12-09' }), '09-12-2026')
assert.equal(
  formatInterventionCreneau({ date_intervention: '2026-12-09', heure_debut: '22:00', heure_fin: '06:00' }),
  'Nuit du 09 au 10-12-2026',
)
assert.equal(
  formatInterventionCreneau({ date_intervention: '2026-12-09', date_fin: '2026-12-12' }),
  'Du 09 au 12-12-2026',
)
assert.equal(
  formatInterventionCreneau({ date_intervention: '2026-12-09', heure_debut: '08:00', heure_fin: '17:00' }),
  '09-12-2026',
)
assert.equal(
  formatInterventionCreneau({ date_intervention: '2026-12-31', heure_debut: '22:00', heure_fin: '05:00' }),
  'Nuit du 31-12-2026 au 01-01-2027',
)
assert.equal(crossesMidnight('08:00', '08:00'), false)
assert.equal(crossesMidnight('22:00', ''), false)

const loaded = interventionCreneauFromRecord(
  { date_intervention: '2026-12-09', date_fin: '', heure_debut: '', heure_fin: '' },
  { heure_debut: '21:30', heure_fin: '04:15', notes_terrain: 'historique' },
)
assert.equal(loaded.heure_debut, '21:30')
assert.equal(loaded.plusieurs_jours, false)
assert.deepEqual(
  officialInterventionHours({ heure_debut: '08:00', heure_fin: '' }, { heure_debut: '21:00', heure_fin: '06:00' }),
  { heure_debut: '08:00', heure_fin: '06:00' },
)

const day = interventionCreneauPayload({
  date_intervention: '2026-12-09',
  plusieurs_jours: false,
  date_fin: '2026-12-12',
  heure_debut: '08:00',
  heure_fin: '17:00',
})
assert.equal(day.date_fin, null)
assert.equal(day.heure_debut, '08:00')

const span = interventionCreneauPayload({
  date_intervention: '2026-12-09',
  plusieurs_jours: true,
  date_fin: '2026-12-12',
  heure_debut: '',
  heure_fin: '',
})
assert.equal(span.date_fin, '2026-12-12')
assert.equal(span.heure_debut, '')

assert.deepEqual(omitOperationalHours({ heure_debut: '21:30', heure_fin: '04:15', notes_terrain: 'historique' }), {
  notes_terrain: 'historique',
})

assert.equal(programmationOutside(
  { date_prevue: '2026-12-09', heure_debut: '22:00', heure_fin: '06:00' },
  { date_intervention: '2026-12-09', heure_debut: '08:00', heure_fin: '17:00' },
), 'Cette programmation sort de la période de l\'intervention (09-12-2026).')
assert.equal(programmationOutside(
  { date_prevue: '2026-12-10', plusieurs_jours: true, date_fin_prevue: '2026-12-11' },
  { date_intervention: '2026-12-09', plusieurs_jours: true, date_fin: '2026-12-12' },
), '')

console.log('intervention creneau ok')
