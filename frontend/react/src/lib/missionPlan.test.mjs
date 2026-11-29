import assert from 'node:assert/strict'
import { countFichesByMethodCode, syncMissionPlanByMethodCode } from './missionPlan.js'
import { buildInterventionFicheList, parseFicheIdentity } from './interventionFiches.js'

const plan = syncMissionPlanByMethodCode(
  [
    { code: 'PMT', label: 'Profondeur de macrotexture (PMT)', norme: '' },
    { code: 'PMT', label: 'Mesure de la profondeur de macrotexture', norme: 'NF EN 13036-1' },
  ],
  [
    { code_feuille: 'PMT', label: 'Profondeur de macrotexture (PMT)' },
    { code_feuille: 'PMT', label: 'Autre libellé' },
  ],
  [
    { essai_code: 'PMT', type_essai: 'Mesure de la profondeur de macrotexture' },
  ],
)

assert.equal(plan.length, 1)
assert.equal(plan[0].code, 'PMT')
assert.equal(plan[0].label, 'Profondeur de macrotexture (PMT)')

const again = syncMissionPlanByMethodCode(plan, [
  { code_feuille: 'PMT', label: 'Troisième feuille' },
  { code_feuille: 'PL', label: 'Plaque' },
], [])
assert.deepEqual(again.map((item) => item.code), ['PMT', 'PL'])

const counts = countFichesByMethodCode(
  [{ code_feuille: 'PMT' }, { code_feuille: 'PMT' }, { code_feuille: 'SC' }],
  [{ essai_code: 'PMT' }, { essai_code: 'IPI' }],
)
assert.equal(counts.PMT, 3)
assert.equal(counts.SC, 1)
assert.equal(counts.IPI, 1)

const fiches = buildInterventionFicheList(
  [
    { uid: 85, code_feuille: 'PMT', reference: '2026-SP-PMT0001', label: 'PMT', mesures_count: 4 },
    { uid: 85, identity: 'feuille:85', code_feuille: 'PMT' },
  ],
  [
    { uid: 85, essai_code: 'PMT', type_essai: 'Mesure', source_label: '04_050326 Car. Péri Philip', statut: 'Programmé' },
  ],
)
assert.deepEqual(fiches.map((item) => item.identity), ['feuille:85', 'essai:85'])
assert.equal(parseFicheIdentity(fiches[0].identity).kind, 'feuille')
assert.equal(parseFicheIdentity(fiches[1].identity).kind, 'essai')
assert.equal(parseFicheIdentity(fiches[0].identity).id, parseFicheIdentity(fiches[1].identity).id)
assert.notEqual(fiches[0].subject_kind, fiches[1].subject_kind)
assert.equal(fiches[1].chrono, '')
assert.equal(fiches[1].source, '04_050326 Car. Péri Philip')

console.log('mission plan and fiche identity ok')
