export const MIXED = '__mixed__'
export const DIFFERENT = 'Valeurs différentes'

export function shownText(values) {
  const texts = values.map((value) => String(value ?? '').trim())
  if (texts.every((value) => value === texts[0])) return texts[0]
  return DIFFERENT
}

export function preservedStatus(value) {
  return String(value ?? '').trim()
}

const TEXT_FIELDS = [
  'label',
  'equipment_type',
  'usage_scope',
  'manufacturer',
  'model_name',
  'supplier',
  'domain',
  'notes',
  'precision',
  'division',
  'purchase_date',
  'warranty_end_date',
]
const NUMBER_FIELDS = ['m_tare', 'volume_cm3', 'capacite', 'sensibilite', 'facteur_k']
const ALLOWED = new Set([...TEXT_FIELDS, ...NUMBER_FIELDS, 'metrology_required'])

export function normalizeField(value, kind = 'text') {
  if (kind === 'bool') return Boolean(value)
  if (kind === 'date') return String(value || '').slice(0, 10)
  if (value == null) return ''
  return String(value).trim()
}

export function fieldState(items, key, kind = 'text') {
  const values = items.map((item) => normalizeField(item?.[key], kind))
  const same = values.every((value) => Object.is(value, values[0]))
  if (!same) return { mixed: true, value: kind === 'bool' ? false : '' }
  return { mixed: false, value: values[0] }
}

export function visibleEquipment(rows, selectedIds) {
  const selected = selectedIds instanceof Set ? selectedIds : new Set(selectedIds)
  return rows.filter((row) => selected.has(row.uid))
}

export function selectionTitle(count) {
  const noun = count > 1 ? 'matériels' : 'matériel'
  const adjective = count > 1 ? 'sélectionnés' : 'sélectionné'
  return `Fiche matériel — ${count} ${noun} ${adjective}`
}

function calendarDay(value) {
  const text = String(value || '').trim().slice(0, 10)
  return /^\d{4}-\d{2}-\d{2}$/.test(text) ? text : ''
}

function formatFrenchDay(iso) {
  const match = String(iso || '').match(/^(\d{4})-(\d{2})-(\d{2})$/)
  return match ? `${match[3]}/${match[2]}/${match[1]}` : ''
}

function stampMillis(value) {
  const match = String(value || '').trim().match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2}):(\d{2})/)
  if (!match) return null
  const [, year, month, day, hour, minute, second] = match
  return Date.UTC(Number(year), Number(month) - 1, Number(day), Number(hour), Number(minute), Number(second))
}

function operationWasModified(created, updated) {
  const left = String(created || '').trim()
  const right = String(updated || '').trim()
  if (!right || right === left) return false
  const createdMs = stampMillis(left)
  const updatedMs = stampMillis(right)
  if (createdMs == null || updatedMs == null) return Boolean(calendarDay(right))
  const delta = Math.abs(updatedMs - createdMs)
  const closeTo = (target) => Math.abs(delta - target) <= 180000
  if (closeTo(0) || closeTo(3600000) || closeTo(7200000)) return false
  return true
}

export function operationTrace(row) {
  if (!row?.last_operation_id) return { recorded: '', modified: '' }
  const recorded = calendarDay(row.last_operation_created_at)
  const modified = operationWasModified(row.last_operation_created_at, row.last_operation_updated_at)
    ? calendarDay(row.last_operation_updated_at)
    : ''
  return { recorded, modified }
}

export function commonOperationTrace(rows) {
  const list = rows || []
  if (!list.length) return { recorded: '', modified: '' }
  const traces = list.map((row) => operationTrace(row))
  const recorded = traces.every((item) => item.recorded && item.recorded === traces[0].recorded) ? traces[0].recorded : ''
  const modified = traces.every((item) => item.modified && item.modified === traces[0].modified) ? traces[0].modified : ''
  return { recorded, modified }
}

export function operationTraceText(trace) {
  const parts = []
  if (trace?.recorded) parts.push(`Enregistrée le ${formatFrenchDay(trace.recorded)}`)
  if (trace?.modified) parts.push(`Modifiée le ${formatFrenchDay(trace.modified)}`)
  return parts.join(' · ')
}

function ruleWasModified(plan) {
  const created = String(plan?.created_at || '').trim()
  const updated = String(plan?.updated_at || '').trim()
  return Boolean(updated) && updated !== created
}

export function commonPlanTrace(plans) {
  const list = plans || []
  if (!list.length) return { created: '', modified: '' }
  const createdDays = list.map((plan) => calendarDay(plan?.created_at))
  const created = createdDays.every((day) => day && day === createdDays[0]) ? createdDays[0] : ''
  const modifiedDays = list.map((plan) => (ruleWasModified(plan) ? calendarDay(plan?.updated_at) : ''))
  const modified = modifiedDays.every((day) => day && day === modifiedDays[0]) ? modifiedDays[0] : ''
  return { created, modified }
}

export function planTraceText(trace) {
  const parts = []
  if (trace?.created) parts.push(`Créée le ${formatFrenchDay(trace.created)}`)
  if (trace?.modified) parts.push(`Modifiée le ${formatFrenchDay(trace.modified)}`)
  return parts.join(' · ')
}

export function planShape(plan) {
  return JSON.stringify({
    control_type: String(plan?.control_type || ''),
    periodicity_months: plan?.periodicity_months ?? '',
    mode: String(plan?.mode || ''),
    reference: String(plan?.reference || ''),
    default_provider: String(plan?.default_provider || ''),
    intermediate_check: Boolean(plan?.intermediate_check),
    intermediate_description: String(plan?.intermediate_description || ''),
    frequency_text: String(plan?.frequency_text || ''),
    frequency_mode: String(plan?.frequency_mode || ''),
    frequency_phase: String(plan?.frequency_phase || ''),
  })
}

function situationShape(row) {
  return [
    row?.metrology_situation || '',
    String(row?.last_performed_on || '').slice(0, 10),
    String(row?.last_valid_until || '').slice(0, 10),
    row?.periodicity_months ?? '',
    row?.mode || '',
    row?.days_until_due ?? '',
    row?.plan_reference || '',
    row?.due_origin || '',
  ].join('|')
}

export function planRemovalChoice({ operations = 0, sessions = 0, openSessions = 0, planCount = 1 } = {}) {
  const operationCount = Number(operations) || 0
  const sessionCount = Number(sessions) || 0
  const openCount = Number(openSessions) || 0
  const several = Number(planCount) > 1
  if (!operationCount && !sessionCount) {
    return { action: 'delete', label: 'Supprimer', confirm: '' }
  }
  const reasons = []
  if (operationCount) reasons.push(`${operationCount} opération(s) dans l'historique`)
  if (sessionCount) reasons.push(`${sessionCount} session(s) de vérification`)
  const subject = several ? 'Ces règles ont' : 'Cette règle a'
  let kept = "L'historique et les sessions sont conservés."
  if (operationCount && !sessionCount) kept = "L'historique est conservé."
  if (sessionCount && !operationCount) kept = several ? 'Les sessions sont conservées.' : 'La session est conservée.'
  const verb = several ? 'Désactiver les règles ?' : 'Désactiver la règle ?'
  const ongoing = openCount ? 'Une vérification est encore en cours. ' : ''
  return {
    action: 'deactivate',
    label: 'Désactiver',
    confirm: `${ongoing}${subject} ${reasons.join(' et ')}. ${kept} ${verb}`,
  }
}

export function collectivePlans(entries) {
  const lists = (entries || []).map((entry) => ({
    code: entry.code,
    plans: (entry.plans || []).filter((plan) => plan.active),
  }))
  const types = [...new Set(lists.flatMap((entry) => entry.plans.map((plan) => plan.control_type)))]
  return types.map((type) => {
    const groups = lists.map((entry) => entry.plans.filter((plan) => plan.control_type === type))
    const oneEach = groups.every((group) => group.length === 1)
    const plans = oneEach ? groups.map((group) => group[0]) : []
    const same = oneEach && plans.every((plan) => planShape(plan) === planShape(plans[0]))
    return {
      control_type: type,
      same,
      plan: same ? plans[0] : null,
      trace: same ? commonPlanTrace(plans) : { created: '', modified: '' },
      planIds: plans.map((plan) => plan.uid),
      details: lists.map((entry, index) => ({
        code: entry.code,
        summary: groups[index].length
          ? groups[index].map((plan) => [plan.periodicity_months ? `${plan.periodicity_months} mois` : 'Périodicité non définie', plan.mode].filter(Boolean).join(' · ')).join(' ; ')
          : 'Aucune règle',
      })),
    }
  })
}

export function collectiveSituations(entries) {
  const source = entries || []
  const required = shownText(source.map((entry) => (entry.required ? 'oui' : 'non')))
  const active = source.map((entry) => ({
    code: entry.code,
    rows: (entry.rows || []).filter((row) => row.last_operation_id),
  }))
  const types = [...new Set(active.flatMap((entry) => entry.rows.map((row) => row.control_type)))]
  const cards = types.map((type) => {
    const picked = active.map((entry) => {
      const matches = entry.rows.filter((row) => row.control_type === type)
      return { code: entry.code, count: matches.length, row: matches.length === 1 ? matches[0] : null }
    })
    const same = picked.every((item) => item.count === 1)
      && picked.every((item) => situationShape(item.row) === situationShape(picked[0].row))
    return {
      type,
      same,
      row: same ? picked[0].row : null,
      trace: same ? commonOperationTrace(picked.map((item) => item.row)) : { recorded: '', modified: '' },
      picked,
    }
  })
  const aligned = required !== DIFFERENT
    && cards.every((card) => card.same)
    && active.every((entry) => entry.rows.length === cards.length)
  return { required, aligned, cards }
}

export function operationPlanSignature(plan) {
  return [
    plan?.control_type || '',
    plan?.mode || '',
    plan?.periodicity_months ?? '',
    plan?.frequency_mode || '',
    plan?.frequency_text || '',
  ].join('|')
}

export function sharedOperationPlans(entries) {
  const lists = (entries || []).map((entry) => (entry.plans || []).filter((plan) => plan.active))
  if (!lists.length) return []
  const signatures = [...new Set(lists[0].map((plan) => operationPlanSignature(plan)))]
  const usable = []
  for (const signature of signatures) {
    const chosen = lists.map((plans) => plans.filter((plan) => operationPlanSignature(plan) === signature))
    if (chosen.some((group) => group.length !== 1)) continue
    const plans = chosen.map((group) => group[0])
    const mode = shownText(plans.map((plan) => plan.mode || ''))
    const period = shownText(plans.map((plan) => (plan.periodicity_months ?? '')))
    const provider = shownText(plans.map((plan) => plan.default_provider || ''))
    const reference = shownText(plans.map((plan) => plan.reference || ''))
    usable.push({
      uid: `shared:${signature}`,
      plan_signature: signature,
      active: true,
      control_type: plans[0].control_type,
      mode: mode === DIFFERENT ? '' : (plans[0].mode || ''),
      periodicity_months: period === DIFFERENT ? null : plans[0].periodicity_months,
      frequency_mode: plans[0].frequency_mode || '',
      frequency_text: plans[0].frequency_text || '',
      default_provider: provider === DIFFERENT ? '' : (plans[0].default_provider || ''),
      reference: reference === DIFFERENT ? '' : (plans[0].reference || ''),
    })
  }
  return usable
}

export function changesFromDirty(form, dirty) {
  const payload = {}
  for (const key of dirty) {
    if (!ALLOWED.has(key)) continue
    if (key === 'metrology_required') {
      payload[key] = Boolean(form[key])
      continue
    }
    if (NUMBER_FIELDS.includes(key)) {
      if (form[key] === '' || form[key] == null) {
        payload[key] = null
        continue
      }
      const parsed = Number(String(form[key]).replace(',', '.'))
      if (!Number.isFinite(parsed)) return { error: 'Valeur numérique invalide.', fields: null }
      payload[key] = parsed
      continue
    }
    const text = String(form[key] ?? '').trim()
    payload[key] = text || null
  }
  return { error: '', fields: payload }
}
