import test from 'node:test'
import assert from 'node:assert/strict'
import { applyBeforeUseCheck, sieveFinalizationBlock } from './sieveBeforeUse.js'

const cloth = {
  equipment_id: 1,
  code: 'RA TA 003',
  verdict: 'Utilisable',
  warnings: ['Utilisable - étalonnage à échéance'],
  required_before_use_checks: [{ plan_id: 10, reference_rule_id: 2, description: 'Contrôle visuel du tamis requis avant utilisation' }],
}
const plate = {
  equipment_id: 2,
  code: 'RA TA 024',
  verdict: 'Utilisable',
  warnings: [],
  required_before_use_checks: [{ plan_id: 11, reference_rule_id: 3 }],
}

test('un contrôle conforme reste dans le snapshot et ne copie pas un autre tamis', () => {
  const checked = applyBeforeUseCheck([cloth, plate], 1, {
    result: 'Conforme',
    actor: { email: 'marcovrm@gmail.com', display_name: 'Marco' },
    trialId: 1019,
    checkedAt: '2026-10-10T21:00:00',
  })
  assert.equal(checked[0].before_use_check.result, 'Conforme')
  assert.equal(checked[0].before_use_check.plan_id, 10)
  assert.equal(checked[0].before_use_check.reference_rule_id, 2)
  assert.equal(checked[0].before_use_check.trial_id, 1019)
  assert.equal(checked[0].before_use_check.checked_by.email, 'marcovrm@gmail.com')
  assert.equal(checked[0].warnings[0], 'Utilisable - étalonnage à échéance')
  assert.equal(checked[1].before_use_check, undefined)
  assert.equal(
    sieveFinalizationBlock({ equipment_snapshots: { tamis: [checked[0]] } }),
    '',
  )
  assert.match(
    sieveFinalizationBlock({ equipment_snapshots: { tamis: checked } }),
    /RA TA 024 : contrôle visuel avant utilisation à effectuer/,
  )
})

test('non conforme bloque cet essai et exige une observation', () => {
  const refused = applyBeforeUseCheck([cloth], 1, {
    result: 'Non conforme',
    actor: { email: 'marcovrm@gmail.com', display_name: 'Marco' },
    trialId: 1019,
    checkedAt: '2026-10-10T21:00:00',
  })
  assert.match(sieveFinalizationBlock({ equipment_snapshots: { tamis: refused } }), /observation obligatoire/)
  const explained = applyBeforeUseCheck(refused, 1, {
    result: 'Non conforme',
    observation: 'toile déchirée',
    actor: { email: 'marcovrm@gmail.com', display_name: 'Marco' },
    trialId: 1019,
    checkedAt: '2026-10-10T21:01:00',
  })
  assert.match(sieveFinalizationBlock({ equipment_snapshots: { tamis: explained } }), /non utilisable pour cet essai/)
  const kept = explained.filter((item) => item.equipment_id !== 2)
  assert.equal(kept[0].before_use_check.observation, 'toile déchirée')
})

test('un autre essai ne réutilise pas le contrôle', () => {
  const first = applyBeforeUseCheck([cloth], 1, {
    result: 'Conforme', actor: { email: 'a@b.c', display_name: 'A' }, trialId: 1, checkedAt: '2026-10-10T21:00:00',
  })
  const second = applyBeforeUseCheck([{ ...cloth }], 1, {
    result: 'Conforme', actor: { email: 'a@b.c', display_name: 'A' }, trialId: 2, checkedAt: '2026-10-10T22:00:00',
  })
  assert.notEqual(first[0].before_use_check.trial_id, second[0].before_use_check.trial_id)
  assert.equal(
    sieveFinalizationBlock({ equipment_snapshots: { tamis: [{ ...cloth }] } }),
    'RA TA 003 : contrôle visuel avant utilisation à effectuer',
  )
})
