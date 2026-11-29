import assert from 'node:assert/strict'
import test from 'node:test'
import {
  CONSTAT_PROFILES,
  constatHasContent,
  identifiedPmtSurfaces,
  pmtConstatTargets,
  readConstat,
  storedPmtConstats,
  writeConstat,
} from './constatVisuel.js'

test('a missing visual record stays empty and is not stored', () => {
  const read = readConstat({})
  assert.deepEqual(read, { description: '', etat_apparent: '', anomalies: '' })
  assert.equal(constatHasContent(read), false)
  const cleared = writeConstat({ conditions_meteo: 'Sec', constat_visuel: { description: '   ' } }, {
    description: '',
    etat_apparent: '',
    anomalies: '',
  })
  assert.equal(Object.hasOwn(cleared, 'constat_visuel'), false)
  assert.equal(cleared.conditions_meteo, 'Sec')
})

test('PMT keeps measurement notes and writes only the filled visual slots', () => {
  const source = {
    conditions_meteo: 'Sec',
    commentaires: 'Conclusion',
    points_rows: [{ observations: 'Note de mesure' }],
  }
  const next = writeConstat(source, { description: 'Surface fermée', anomalies: 'Nids' })
  assert.deepEqual(next.constat_visuel, { description: 'Surface fermée', anomalies: 'Nids' })
  assert.equal(next.points_rows[0].observations, 'Note de mesure')
  assert.equal(next.commentaires, 'Conclusion')
  assert.equal(next.constat_visuel.etat_apparent, undefined)
})

test('several identified surfaces stay separate from the sheet record', () => {
  const payload = {
    meta: { constat_visuel: { description: 'Fiche' } },
    preparation: {
      surfaces: [
        { id: 's1', identification: 'Section A', constat_visuel: { description: 'A' } },
        { id: 's2', partie_ouvrage: 'Section B', constat_visuel: { etat_apparent: 'Ouvert' } },
        { id: 's3', couche: 'Roulement' },
      ],
    },
  }
  assert.equal(identifiedPmtSurfaces(payload.preparation.surfaces).length, 2)
  const targets = pmtConstatTargets(payload)
  assert.deepEqual(targets.map((item) => item.libelle), ['Section A', 'Section B'])
  assert.equal(targets.some((item) => item.constat.description === 'Fiche'), false)
  assert.equal(storedPmtConstats({
    meta: {},
    preparation: { surfaces: [{ id: 's1', identification: 'Seule' }] },
  }).length, 0)
})

test('every catalogued method has a profile and only PMT imposes slots', () => {
  const codes = Object.keys(CONSTAT_PROFILES)
  assert.ok(codes.includes('PMT'))
  assert.ok(codes.includes('ARR'))
  assert.ok(codes.includes('ID'))
  assert.deepEqual([...CONSTAT_PROFILES.PMT.slots], ['description', 'etat_apparent', 'anomalies'])
  const others = codes.filter((code) => code !== 'PMT')
  assert.ok(others.every((code) => CONSTAT_PROFILES[code].slots.length === 0))
  assert.ok(others.every((code) => CONSTAT_PROFILES[code].statut === 'reprise'))
})
