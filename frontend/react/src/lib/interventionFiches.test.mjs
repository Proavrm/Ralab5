import assert from 'node:assert/strict'
import { formatFichePrevue, formatFicheRealisation, recordedStamp } from './interventionFiches.js'

assert.equal(formatFicheRealisation('2026-12-09', ''), '09-12-2026')
assert.equal(formatFicheRealisation('2026-12-09', '2026-12-09'), '09-12-2026')
assert.equal(formatFicheRealisation('2026-12-09', '2026-12-12'), 'Du 09 au 12-12-2026')
assert.equal(formatFicheRealisation('2026-12-12', '2026-12-09'), 'Du 09 au 12-12-2026')
assert.equal(formatFicheRealisation('', ''), '')
assert.deepEqual(recordedStamp('2026-11-28 14:06:10'), { label: '28-11-2026', title: '28-11-2026 à 14:06' })
assert.deepEqual(recordedStamp(''), { label: '', title: '' })
assert.equal(formatFichePrevue({
  programmation_explicite: false,
  date_realisee: '2026-12-09',
  date_realisee_fin: '2026-12-12',
}), 'Du 09 au 12-12-2026')
assert.equal(formatFichePrevue({
  programmation_explicite: true,
  date_prevue: '2026-12-09',
  heure_debut_prevue: '22:00',
  heure_fin_prevue: '06:00',
  date_realisee: '2026-12-11',
}), 'Nuit du 09 au 10-12-2026')
assert.equal(formatFichePrevue({}), '')

console.log('intervention fiches ok')
