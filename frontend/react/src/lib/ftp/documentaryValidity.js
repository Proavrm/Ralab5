export const DEFAULT_ALERT_DAYS = 90

const PERIOD_NATURE = {
  engagement: 'engagement',
  validite: 'validite',
  emission: 'emission',
  controle: 'controle',
  prelevement: 'prelevement',
  constitution: 'constitution',
}

const NOT_VALIDITY = new Set(['emission', 'controle', 'prelevement', 'constitution'])

export function parseDocumentaryDate(value) {
  const text = String(value || '').trim()
  const french = text.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/)
  if (french) return `${french[3]}-${french[2].padStart(2, '0')}-${french[1].padStart(2, '0')}`
  if (/^\d{4}-\d{2}-\d{2}$/.test(text)) return text
  return ''
}

export function documentedInterval(text) {
  const value = String(text || '').replace(/\s+/g, ' ').trim()
  const ranged = value.match(/^(?:du\s+)?(\d{1,2}\/\d{1,2}\/\d{4})\s+au\s+(\d{1,2}\/\d{1,2}\/\d{4})$/i)
  if (!ranged) return { debut: '', fin: '' }
  return { debut: parseDocumentaryDate(ranged[1]), fin: parseDocumentaryDate(ranged[2]) }
}

export function validityState({ fin = '', today = '', alertDays = DEFAULT_ALERT_DAYS, applicable = true } = {}) {
  if (!applicable) return 'non_applicable'
  if (!fin) return 'non_renseignee'
  if (!today) return 'non_renseignee'
  if (fin < today) return 'expiree'
  const limit = shiftDays(today, Number(alertDays) || 0)
  if (fin <= limit) return 'echeance_proche'
  return 'valide'
}

export function engagementWording(state) {
  return {
    valide: 'Engagement valide',
    echeance_proche: 'Échéance proche',
    expiree: 'Engagement expiré',
    non_renseignee: 'Non renseignée',
    non_applicable: 'Non applicable',
  }[state] || 'Non renseignée'
}

export function selectableForNewStudy({ validite = '', disponibilite = 'disponible' } = {}) {
  if (disponibilite === 'retiree' || disponibilite === 'suspendue') return false
  return validite !== 'expiree'
}

function shiftDays(iso, days) {
  const date = new Date(`${iso}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}

function resultText(item) {
  const original = item?.original || item || {}
  return String(original.valeur_texte || original.valeur || item?.texte || '').trim()
}

export function documentaryDeadlines(contenu, { today = '', alertDays = DEFAULT_ALERT_DAYS } = {}) {
  const found = []
  for (const item of contenu?.resultats || []) {
    const label = String(item?.original?.libelle || item?.libelle || '')
    const kind = periodKindOf(label)
    if (!kind) continue
    const texte = resultText(item)
    const bounds = documentedInterval(texte)
    const applicable = !NOT_VALIDITY.has(kind)
    const fin = kind === 'validite' ? (bounds.fin || parseDocumentaryDate(texte)) : bounds.fin
    found.push({
      nature: PERIOD_NATURE[kind],
      provenance: 'document',
      libelle: label,
      texte,
      debut: bounds.debut,
      fin: applicable ? fin : bounds.fin,
      applicable,
      etat: validityState({ fin: applicable ? fin : '', today, alertDays, applicable }),
    })
  }
  for (const item of contenu?.echeances_manuelles || []) {
    const fin = parseDocumentaryDate(item?.fin)
    found.push({
      nature: item?.nature || 'validite',
      provenance: 'saisie_manuelle',
      libelle: item?.libelle || 'Échéance saisie',
      texte: item?.texte || '',
      debut: parseDocumentaryDate(item?.debut),
      fin,
      applicable: true,
      etat: validityState({ fin, today, alertDays }),
      auteur: item?.auteur || '',
      enregistre_le: item?.enregistre_le || '',
    })
  }
  return found
}

export function engagementStatus(contenu, options = {}) {
  const deadlines = documentaryDeadlines(contenu, options)
  const engagement = deadlines.find((item) => item.nature === 'engagement')
  if (!engagement) return { etat: 'non_renseignee', libelle: engagementWording('non_renseignee'), echeance: null }
  return { etat: engagement.etat, libelle: engagementWording(engagement.etat), echeance: engagement }
}

function periodKindOf(label) {
  const text = String(label || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
  if (/fin de validite|echeance de validite|validite jusqu/.test(text)) return 'validite'
  if (/date d emission|date emission/.test(text)) return 'emission'
  if (/engagement du producteur|debut d engagement|fin d engagement/.test(text)) return 'engagement'
  if (/controle de fabrication|periode de controle/.test(text)) return 'controle'
  if (/periode de prelevement/.test(text)) return 'prelevement'
  if (/periode de constitution|constitution du stock/.test(text)) return 'constitution'
  return ''
}

export function documentaryAgenda(entries = []) {
  const groups = { expires: [], proches: [], renouvellements: [], relances: [], receptions: [] }
  for (const entry of entries) {
    if (entry.validite === 'expiree' || entry.engagement === 'expiree') groups.expires.push(entry)
    if (entry.validite === 'echeance_proche' || entry.engagement === 'echeance_proche') groups.proches.push(entry)
    const suivi = entry.suivi || ''
    if (suivi === 'renouvellement' || suivi === 'a_renouveler') groups.renouvellements.push(entry)
    if (suivi === 'relance' || suivi === 'relance_en_attente') groups.relances.push(entry)
    if (suivi === 'recu' || entry.nouvelle_revision) groups.receptions.push(entry)
  }
  return groups
}
