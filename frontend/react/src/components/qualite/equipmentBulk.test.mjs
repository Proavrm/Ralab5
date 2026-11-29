import test from 'node:test'
import assert from 'node:assert/strict'
import {
  changesFromDirty,
  collectivePlans,
  collectiveSituations,
  commonOperationTrace,
  commonPlanTrace,
  operationTraceText,
  fieldState,
  planTraceText,
  preservedStatus,
  selectionTitle,
  planRemovalChoice,
  sharedOperationPlans,
  shownText,
  visibleEquipment,
} from './equipmentBulk.js'

const sieves = [
  { uid: 1, code: 'TA-1', manufacturer: 'CONTROLS', supplier: 'A', model_name: '', notes: '' },
  { uid: 2, code: 'TA-2', manufacturer: 'CONTROLS', supplier: 'B', model_name: '', notes: '' },
  { uid: 3, code: 'TA-3', manufacturer: 'CONTROLS', supplier: 'A', model_name: '', notes: '' },
]

test('valeur commune et valeurs différentes', () => {
  assert.equal(fieldState(sieves, 'manufacturer').mixed, false)
  assert.equal(fieldState(sieves, 'manufacturer').value, 'CONTROLS')
  assert.equal(fieldState(sieves, 'supplier').mixed, true)
  assert.equal(fieldState(sieves, 'supplier').value, '')
})

test('vide contre renseigné est différent, et tout vide reste vide', () => {
  assert.equal(fieldState(sieves, 'notes').mixed, false)
  assert.equal(fieldState(sieves, 'notes').value, '')
  assert.equal(fieldState([{ notes: '' }, { notes: 'ouvert' }], 'notes').mixed, true)
})

test('seuls les champs modifiés partent, un effacement volontaire est null', () => {
  const one = changesFromDirty(
    { manufacturer: 'MATEST', supplier: 'A', serial_number: '1', code: 'TA-1' },
    new Set(['manufacturer']),
  )
  assert.deepEqual(one.fields, { manufacturer: 'MATEST' })
  const cleared = changesFromDirty({ supplier: '  ' }, new Set(['supplier', 'code', 'serial_number', 'status']))
  assert.deepEqual(cleared.fields, { supplier: null })
})

test('les matériels masqués par le filtre ne sont pas inclus', () => {
  const rows = [{ uid: 1, code: 'TA-1' }, { uid: 2, code: 'TA-2' }]
  const visible = visibleEquipment(rows, new Set([1, 2, 9]))
  assert.deepEqual(visible.map((row) => row.code), ['TA-1', 'TA-2'])
})

test('un état réel n est pas remplacé par En service', () => {
  const moved = Array.from({ length: 10 }, (_, index) => ({ status: 'Déplacé', code: `RA TA ${index}` }))
  assert.equal(shownText(moved.map((item) => item.status)), 'Déplacé')
  assert.equal(preservedStatus('Déplacé'), 'Déplacé')
  assert.equal(preservedStatus(''), '')
  assert.equal(shownText(['', '']), '')
  assert.equal(shownText(['Déplacé', 'En service']), 'Valeurs différentes')
})

test('la situation distingue l enregistrement de la modification de l opération', () => {
  const fresh = operationTraceText({
    recorded: '2026-10-16',
    modified: '',
  })
  assert.equal(fresh, 'Enregistrée le 16/10/2026')
  const recorded = {
    last_operation_id: 4,
    last_operation_created_at: '2026-10-16 14:32:05',
    last_operation_updated_at: '2026-10-16T15:32:06',
    metrology_situation: 'Conforme',
  }
  assert.equal(operationTraceText(commonOperationTrace([recorded, {
    ...recorded,
    last_operation_created_at: '2026-10-16 14:40:00',
    last_operation_updated_at: '2026-10-16T15:40:01',
  }])), 'Enregistrée le 16/10/2026')
  const changed = commonOperationTrace([
    { ...recorded, last_operation_updated_at: '2026-10-20 09:00:00' },
    { ...recorded, last_operation_id: 8, last_operation_updated_at: '2026-10-20 18:00:00' },
  ])
  assert.equal(operationTraceText(changed), 'Enregistrée le 16/10/2026 · Modifiée le 20/10/2026')
  const different = commonOperationTrace([
    { ...recorded, last_operation_created_at: '2026-10-16 14:32:05' },
    { ...recorded, last_operation_created_at: '2026-09-01 08:00:00', last_operation_updated_at: '' },
  ])
  assert.equal(operationTraceText(different), '')
  assert.equal(operationTraceText(commonOperationTrace([{ metrology_situation: 'Sans contrôle' }])), '')
  const sameDayEdit = commonOperationTrace([{
    ...recorded,
    last_operation_updated_at: '2026-10-16 18:00:00',
  }])
  assert.equal(operationTraceText(sameDayEdit), 'Enregistrée le 16/10/2026 · Modifiée le 16/10/2026')
})

test('la trace n affiche une modification que si la règle a vraiment changé', () => {
  const untouched = commonPlanTrace([
    { created_at: '2025-09-15 10:00:00', updated_at: '2025-09-15 10:00:00' },
    { created_at: '2025-09-15 18:00:00', updated_at: '2025-09-15 18:00:00' },
  ])
  assert.equal(planTraceText(untouched), 'Créée le 15/09/2025')
  const modified = commonPlanTrace([
    { created_at: '2025-09-15 10:00:00', updated_at: '2026-11-25 08:00:00' },
    { created_at: '2025-09-15 18:00:00', updated_at: '2026-11-25 09:00:00' },
  ])
  assert.equal(planTraceText(modified), 'Créée le 15/09/2025 · Modifiée le 25/11/2026')
  const differentCreation = commonPlanTrace([
    { created_at: '2025-09-15 10:00:00', updated_at: '2026-11-25 08:00:00' },
    { created_at: '2024-01-02 10:00:00', updated_at: '2026-11-25 09:00:00' },
  ])
  assert.equal(planTraceText(differentCreation), 'Modifiée le 25/11/2026')
  const partialModification = commonPlanTrace([
    { created_at: '2025-09-15 10:00:00', updated_at: '2025-09-15 10:00:00' },
    { created_at: '2025-09-15 10:00:00', updated_at: '2026-11-25 09:00:00' },
  ])
  assert.equal(planTraceText(partialModification), 'Créée le 15/09/2025')
  assert.equal(planTraceText(commonPlanTrace([{ created_at: '', updated_at: '' }])), '')
  const sameDay = commonPlanTrace([{ created_at: '2026-11-25 08:00:00', updated_at: '2026-11-25 15:00:00' }])
  assert.equal(planTraceText(sameDay), 'Créée le 25/11/2026 · Modifiée le 25/11/2026')
})

test('des dates différentes laissent la règle commune et vident la trace', () => {
  const plan = { active: true, control_type: 'Étalonnage', periodicity_months: 12, mode: 'Externe' }
  const [card] = collectivePlans([
    { code: 'A', plans: [{ ...plan, created_at: '2025-09-15 10:00:00', updated_at: '2025-09-15 10:00:00' }] },
    { code: 'B', plans: [{ ...plan, created_at: '2024-01-02 10:00:00', updated_at: '2024-01-02 10:00:00' }] },
  ])
  assert.equal(card.same, true)
  assert.equal(planTraceText(card.trace), '')
})

test('les règles communes restent distinctes quand la périodicité diffère', () => {
  const left = { uid: 1, active: true, control_type: 'Vérification', periodicity_months: 12, mode: 'Interne' }
  const right = { uid: 2, active: true, control_type: 'Vérification', periodicity_months: 24, mode: 'Interne' }
  const [card] = collectivePlans([
    { code: 'RA TA 026', plans: [left] },
    { code: 'RA TA 027', plans: [right] },
  ])
  assert.equal(card.same, false)
  assert.equal(card.plan, null)
  assert.deepEqual(card.details.map((item) => item.summary), ['12 mois · Interne', '24 mois · Interne'])
})

test('une situation commune est conservée, une situation différente ne crée pas de synthèse', () => {
  const row = { plan_id: 4, last_operation_id: 8, control_type: 'Vérification', metrology_situation: 'Conforme', periodicity_months: 12 }
  const same = collectiveSituations([
    { code: 'A', required: true, rows: [row] },
    { code: 'B', required: true, rows: [{ ...row, plan_id: 5 }] },
  ])
  assert.equal(same.aligned, true)
  assert.equal(same.cards[0].row.metrology_situation, 'Conforme')
  const different = collectiveSituations([
    { code: 'A', required: true, rows: [row] },
    { code: 'B', required: true, rows: [{ ...row, plan_id: 5, metrology_situation: 'Dépassé' }] },
  ])
  assert.equal(different.aligned, false)
  assert.equal(different.cards[0].same, false)
  const planOnly = collectiveSituations([
    { code: 'A', required: true, rows: [{ plan_id: 1, control_type: 'Étalonnage', metrology_situation: 'Sans contrôle' }] },
  ])
  assert.equal(planOnly.cards.length, 0)
})

test('une opération collective ne retient que le type de contrôle présent une fois partout', () => {
  const plans = sharedOperationPlans([
    { plans: [{ uid: 1, active: true, control_type: 'Vérification', mode: 'Interne', periodicity_months: 12 }] },
    { plans: [
      { uid: 2, active: true, control_type: 'Vérification', mode: 'Interne', periodicity_months: 12 },
      { uid: 3, active: true, control_type: 'Étalonnage', mode: 'Externe', periodicity_months: 24 },
    ] },
  ])
  assert.deepEqual(plans.map((plan) => plan.control_type), ['Vérification'])
  assert.equal(plans[0].periodicity_months, 12)
})

test('deux vérifications différentes restent sélectionnables sans être confondues', () => {
  const plans = sharedOperationPlans([
    { plans: [
      { uid: 1, active: true, control_type: 'Vérification', mode: 'Interne', frequency_mode: 'before_use', frequency_text: 'avant utilisation' },
      { uid: 2, active: true, control_type: 'Vérification', mode: 'Interne', periodicity_months: 24, frequency_mode: 'calendar' },
    ] },
    { plans: [
      { uid: 3, active: true, control_type: 'Vérification', mode: 'Interne', frequency_mode: 'before_use', frequency_text: 'avant utilisation' },
      { uid: 4, active: true, control_type: 'Vérification', mode: 'Interne', periodicity_months: 24, frequency_mode: 'calendar' },
    ] },
  ])
  assert.equal(plans[0].periodicity_months ?? null, null)
  assert.equal(plans[1].periodicity_months, 24)
  assert.equal(plans[0].plan_signature.includes('before_use'), true)
  assert.notEqual(plans[0].plan_signature, plans[1].plan_signature)
})

test('une règle liée à une opération ou à une session se désactive', () => {
  assert.equal(planRemovalChoice().action, 'delete')
  assert.equal(planRemovalChoice().label, 'Supprimer')
  const operation = planRemovalChoice({ operations: 2 })
  assert.equal(operation.action, 'deactivate')
  assert.equal(operation.label, 'Désactiver')
  assert.match(operation.confirm, /2 opération/)
  assert.match(operation.confirm, /historique est conservé/)
  const draft = planRemovalChoice({ sessions: 1, openSessions: 1 })
  assert.equal(draft.action, 'deactivate')
  assert.match(draft.confirm, /encore en cours/)
  assert.match(draft.confirm, /session est conservée/)
  const both = planRemovalChoice({ operations: 1, sessions: 1, planCount: 2 })
  assert.match(both.confirm, /Ces règles/)
  assert.match(both.confirm, /Désactiver les règles/)
})

test('titre de la fiche collective', () => {
  assert.equal(selectionTitle(1), 'Fiche matériel — 1 matériel sélectionné')
  assert.equal(selectionTitle(12), 'Fiche matériel — 12 matériels sélectionnés')
})
