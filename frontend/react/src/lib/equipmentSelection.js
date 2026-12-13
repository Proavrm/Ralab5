function isoDate(value) {
  const match = String(value || '').match(/\d{4}-\d{2}-\d{2}/)
  return match ? match[0] : ''
}

export function evaluationContext({ dateEssai = '', datePrevue = '' } = {}) {
  const real = isoDate(dateEssai)
  if (real) return { onDate: real, evaluationScope: 'reelle' }
  const planned = isoDate(datePrevue)
  if (planned) return { onDate: planned, evaluationScope: 'previsionnelle' }
  return { onDate: '', evaluationScope: 'non_datee' }
}

export function recordedEquipment(stored) {
  if (!stored || typeof stored !== 'object') return []
  if (Array.isArray(stored.equipment_snapshots) && stored.equipment_snapshots.length) {
    return stored.equipment_snapshots.filter((item) => item && typeof item === 'object')
  }
  if (stored.equipment_snapshot && typeof stored.equipment_snapshot === 'object') {
    return [stored.equipment_snapshot]
  }
  if (stored.equipment_code || stored.materiel) {
    return [{
      equipment_id: stored.equipment_id || null,
      code: stored.equipment_code || '',
      label: stored.materiel || '',
    }]
  }
  return []
}

export function equipmentRecord(snapshots, { exterieur = '' } = {}) {
  const items = (Array.isArray(snapshots) ? snapshots : []).filter((item) => item && typeof item === 'object')
  const first = items[0] || null
  if (!first && !exterieur) return null
  if (!first) return { exterieur }
  return {
    equipment_id: first.equipment_id || null,
    equipment_code: first.code || '',
    materiel: items.map((item) => [item.code, item.label].filter(Boolean).join(' — ')).filter(Boolean).join(' ; '),
    exterieur,
    equipment_snapshot: first,
    equipment_snapshots: items,
  }
}

export function addEquipmentSnapshot(stored, snapshot) {
  if (!snapshot || typeof snapshot !== 'object') return stored || null
  const items = recordedEquipment(stored)
  if (items.some((item) => item.equipment_id && item.equipment_id === snapshot.equipment_id)) return stored
  return equipmentRecord([...items, snapshot], { exterieur: stored?.exterieur || '' })
}

export function removeEquipmentSnapshot(stored, equipmentId) {
  const items = recordedEquipment(stored).filter((item) => item.equipment_id !== equipmentId)
  return equipmentRecord(items, { exterieur: stored?.exterieur || '' })
}

export function applyEquipmentSelection(draft, stored) {
  const source = draft && typeof draft === 'object' ? draft : {}
  return {
    ...source,
    meta: {
      ...(source.meta || {}),
      equipement_utilise: stored,
    },
  }
}

function foldName(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
}

export function operatorIdentities(names, _users, previous = []) {
  const prior = new Map()
  ;(Array.isArray(previous) ? previous : []).forEach((item) => {
    const label = String(item?.display_name || '').trim()
    if (label && !prior.has(label)) prior.set(label, item)
  })
  return (Array.isArray(names) ? names : []).map((name) => {
    const label = String(name || '').trim()
    const kept = prior.get(label)
    const email = String(kept?.email || '').trim().toLowerCase()
    const source = ['officiel', 'externe', 'historique'].includes(kept?.source)
      ? kept.source
      : (email ? 'officiel' : 'historique')
    if (source === 'externe' || source === 'historique') {
      return { email: '', display_name: label, source }
    }
    return { email, display_name: kept?.display_name || label, source: 'officiel' }
  }).filter((item) => item.display_name || item.email)
}

export function combineOperatorEntries(names, identities = []) {
  const entries = []
  const seen = new Set()
  ;(Array.isArray(identities) ? identities : []).forEach((item) => {
    const label = String(item?.display_name || item?.label || '').trim()
    const email = String(item?.email || '').trim().toLowerCase()
    const source = ['officiel', 'externe', 'historique'].includes(item?.source)
      ? item.source
      : (email ? 'officiel' : 'historique')
    if (!label && !email) return
    const key = source === 'officiel' && email ? `officiel:${email}` : `${source}:${foldName(label)}`
    if (seen.has(key)) return
    seen.add(key)
    entries.push({
      key,
      label: label || email,
      email: source === 'externe' ? '' : email,
      source,
      hint: String(item?.hint || '').trim(),
    })
  })
  ;(Array.isArray(names) ? names : []).forEach((name) => {
    const label = String(name || '').trim()
    if (!label) return
    if (entries.some((item) => foldName(item.label) === foldName(label))) return
    const key = `historique:${foldName(label)}`
    if (seen.has(key)) return
    seen.add(key)
    entries.push({ key, label, email: '', source: 'historique', hint: '' })
  })
  return entries
}

export function identitiesFromEntries(entries) {
  return (Array.isArray(entries) ? entries : []).map((entry) => ({
    email: entry?.source === 'externe' ? '' : String(entry?.email || '').trim().toLowerCase(),
    display_name: String(entry?.label || entry?.display_name || '').trim(),
    source: ['officiel', 'externe', 'historique'].includes(entry?.source) ? entry.source : 'historique',
  })).filter((item) => item.display_name || item.email)
}

const NATURE_LABEL = {
  metrologique: 'Contrôle métrologique',
  dimensionnelle: 'Vérification dimensionnelle',
  etat: "Contrôle d'état",
  consommable: 'Consommable',
  verification: 'Vérification',
}

export function situationPhrase(snapshot) {
  if (!snapshot) return ''
  const date = snapshot.assessed_on || ''
  if (snapshot.evaluation_scope === 'previsionnelle') return `Situation prévisionnelle au ${date}`.trim()
  if (snapshot.evaluation_scope === 'non_datee') return "Situation non rattachée à une date d'essai"
  if (snapshot.evaluation_scope === 'reelle') return date ? `Situation à la date d'essai (${date})` : "Situation à la date d'essai"
  const bits = [snapshot.verdict, snapshot.metrology_situation, snapshot.assessed_on].filter(Boolean)
  return bits.length ? `Situation lors de l'essai : ${bits.join(' · ')}` : ''
}

export function controlNatureLine(snapshot) {
  const rules = (Array.isArray(snapshot?.rules) ? snapshot.rules : []).filter((rule) => String(rule?.control_type || '').trim())
  const lines = []
  rules.forEach((rule) => {
    const label = NATURE_LABEL[rule.nature] || ''
    if (!label) return
    const text = rule.situation ? `${label} : ${rule.situation}` : label
    if (!lines.includes(text)) lines.push(text)
  })
  return lines.join(' · ')
}

export function competenceLines(situation, identities) {
  const lines = []
  if (situation?.reason) lines.push(situation.reason)
  if (situation?.evaluation_scope === 'previsionnelle' && situation.on_date) {
    lines.push(`Lecture prévisionnelle des compétences au ${situation.on_date}.`)
  }
  const byEmail = new Map((situation?.operators || []).map((item) => [String(item.email || '').toLowerCase(), item]))
  ;(Array.isArray(identities) ? identities : []).forEach((identity) => {
    const name = identity.display_name || identity.email
    if (!identity.email) {
      lines.push(`${name} — Identité officielle non enregistrée.`)
      return
    }
    const row = byEmail.get(String(identity.email).toLowerCase())
    lines.push(`${name} — ${row?.texte || 'Compétence non évaluée.'}`)
  })
  if ((situation?.operators || []).some((item) => item.assessor_name)) {
    lines.push("L'évaluateur de la compétence est distinct du validateur technique.")
  }
  return lines
}

export function equipmentContextChanged(previous = {}, next = {}) {
  return String(previous?.onDate || '') !== String(next?.onDate || '')
    || String(previous?.evaluationScope || '') !== String(next?.evaluationScope || '')
}

export function refreshEquipmentSnapshots(stored, candidates, { onDate = '', evaluationScope = '', locked = false } = {}) {
  if (locked || !stored) return stored
  const items = recordedEquipment(stored)
  if (!items.length) return stored
  let changed = false
  const next = items.map((item) => {
    const live = (Array.isArray(candidates) ? candidates : []).find((candidate) => candidate?.equipment_id === item.equipment_id)
    const snapshot = live?.snapshot
    if (!snapshot) return item
    const sameScope = String(item.evaluation_scope || '') === String(snapshot.evaluation_scope || evaluationScope || '')
    const sameDate = String(item.assessed_on || '') === String(snapshot.assessed_on || onDate || '')
    if (sameScope && sameDate && item.evaluation_scope) return item
    changed = true
    return snapshot
  })
  if (!changed) return stored
  return equipmentRecord(next, { exterieur: stored?.exterieur || '' })
}

export function signedEquipmentRecord(stored, candidates, { onDate = '', evaluationScope = '' } = {}) {
  if (evaluationScope !== 'reelle' || !String(onDate || '').trim()) return stored
  return refreshEquipmentSnapshots(stored, candidates, { onDate, evaluationScope })
}

export function signedEquipmentReady(stored, { onDate = '', evaluationScope = '' } = {}) {
  if (evaluationScope !== 'reelle' || !String(onDate || '').trim()) return true
  return recordedEquipment(stored).every((item) => (
    String(item.evaluation_scope || '') === 'reelle'
    && String(item.assessed_on || '') === String(onDate)
  ))
}

export async function commitSignedEquipment(stored, candidates, context, write) {
  const next = signedEquipmentRecord(stored, candidates, context)
  if (!signedEquipmentReady(next, context)) return false
  if (next === stored) return 'unchanged'
  if (typeof write !== 'function') return false
  return (await write(next)) ? 'saved' : false
}

export function equipmentSituationLines(snapshot) {
  if (!snapshot || typeof snapshot !== 'object') return []
  if (!snapshot.evaluation_scope || snapshot.evaluation_scope === 'non_datee') {
    return ["Situation non rattachée à une date d'essai. La conformité métrologique n'est pas établie."]
  }
  const parts = [situationPhrase(snapshot), snapshot.verdict, snapshot.metrology_situation].filter(Boolean)
  return parts.length ? [parts.join(' · ')] : []
}

export function equipmentWarningLines(stored, candidates = []) {
  const lines = []
  recordedEquipment(stored).forEach((item) => {
    const name = item.code || item.label || 'Matériel'
    if (item.evaluation_scope === 'previsionnelle') {
      lines.push(`${name} — évaluation prévisionnelle au ${item.assessed_on || ''}.`.trim())
    }
    if (item.verdict && item.verdict !== 'Utilisable') lines.push(`${name} — ${item.verdict}.`)
    const live = (candidates || []).find((candidate) => candidate.equipment_id === item.equipment_id)
    if (live && item.verdict !== 'Non utilisable' && live.verdict === 'Non utilisable') {
      lines.push(`${name} — n'est plus utilisable actuellement. La situation enregistrée est conservée.`)
    }
  })
  return lines
}

export function submissionWarnings(stored, candidates, situation, identities) {
  return [...equipmentWarningLines(stored, candidates), ...competenceLines(situation, identities)]
}
