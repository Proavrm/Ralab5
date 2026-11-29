import { formatDate } from '@/lib/utils'

export const EQUIPMENT_STATUSES = ['En service', 'En maintenance', 'Hors service', 'Réformé', 'Non utilisé', 'Archivé']
export const MISSING_VALUE = '__missing__'
export const USAGE_SCOPES = [
  'Labo',
  'Terrain',
  'Mixte',
  'CBR CBRi Proctor',
  'CaO Liant',
  'Energie',
  'Enrobés',
  'Equipement',
  'Granulats',
  'Limite Atterberg',
  'Perméabilité',
  'Portances',
  'Réseaux',
  'Réseaux / Terrassement',
  'Tamis',
  'Terrassement',
  'Tranchées',
  'VBS MB',
  'Étalons de vérification',
  'BALANCES',
  'ETUVES',
  'ESSAI BLEU DE METHYLENE',
  'ESSAI A LA PLAQUE',
  'PROCTOR / IPI',
  'LABORATOIRE ENROBES',
  'PANDA / GAMMA / CAROTTEUSE',
  'TAMIS',
  'COMPARATEURS',
  'DIVERS',
]
export const HISTORY_FILTERS = ['Tous', 'Étalonnage', 'Vérification', 'Contrôle interne', 'Maintenance préventive']
export const CONTROL_RESULTS = ['Valide', 'Non conforme', 'En cours', 'Résultat non renseigné']
export const DOCUMENT_KINDS = [
  { id: 'certificat', label: 'Certificat' },
  { id: 'fiche', label: 'Fiche de vérification' },
  { id: 'constat', label: 'Constat de contrôle' },
]

export const EQUIPMENT_STATUS_CLS = {
  'En service': 'bg-[#eaf3de] text-[#3b6d11]',
  'En maintenance': 'bg-[#faeeda] text-[#854f0b]',
  'Hors service': 'bg-[#fcebeb] text-[#a32d2d]',
  'Réformé': 'bg-[#f1efe8] text-[#5f5e5a]',
  'Non utilisé': 'bg-[#f1efe8] text-[#5f5e5a]',
  'Archivé': 'bg-[#f1efe8] text-[#5f5e5a]',
  'Déplacé': 'bg-[#f1efe8] text-[#5f5e5a]',
}

export const SITUATION_CLS = {
  'Conforme': 'bg-[#eaf3de] text-[#3b6d11]',
  'À échéance': 'bg-[#faeeda] text-[#854f0b]',
  'À contrôler': 'bg-[#faeeda] text-[#854f0b]',
  'Dépassé': 'bg-[#fcebeb] text-[#a32d2d]',
  'Non conforme': 'bg-[#fcebeb] text-[#a32d2d]',
  'Résultat non renseigné': 'bg-[#faeeda] text-[#854f0b]',
  'Sans contrôle': 'bg-[#faeeda] text-[#854f0b]',
  'Plan à configurer': 'bg-[#faeeda] text-[#854f0b]',
  'Non applicable': 'bg-[#f1efe8] text-[#5f5e5a]',
}

export const RESULT_CLS = {
  'Valide': 'bg-[#eaf3de] text-[#3b6d11]',
  'Non conforme': 'bg-[#fcebeb] text-[#a32d2d]',
  'En cours': 'bg-[#faeeda] text-[#854f0b]',
  'Résultat non renseigné': 'bg-[#faeeda] text-[#854f0b]',
}

/** Ordre d'affichage. Le libellé vient du backend. */
export const SITUATION_RANK = {
  'Non conforme': 1,
  'Dépassé': 2,
  'Résultat non renseigné': 3,
  'Sans contrôle': 4,
  'Plan à configurer': 5,
  'À contrôler': 6,
  'À échéance': 7,
  'Conforme': 8,
  'Non applicable': 9,
}

const PROFILE_BY_TYPE = [
  [/comparateur/, 'comparateur'],
  [/anneau|dynamom|capteur/, 'anneau'],
  [/moule|proctor|\bcbr\b/, 'moule'],
  [/gamma|electrodens|densimetre/, 'gammadensimetre'],
]

export function foldText(value) {
  return String(value || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
}

export function optionalText(value) {
  const text = String(value ?? '').trim()
  return text || null
}

export function optionalNumber(value) {
  if (value === '' || value == null) return null
  const parsed = Number(String(value).replace(',', '.'))
  return Number.isFinite(parsed) ? parsed : null
}

export function normalizeEquipmentStatus(value) {
  const raw = String(value || '').trim().toLowerCase()
  if (!raw) return 'En service'
  if (raw === 'hs' || raw === 'hors service' || raw === 'hors-service') return 'Hors service'
  if (raw === 'en service' || raw === 'active' || raw === 'actif') return 'En service'
  if (raw === 'maintenance' || raw === 'en maintenance') return 'En maintenance'
  if (raw === 'reforme' || raw === 'réformé' || raw === 'reformé') return 'Réformé'
  if (raw === 'non utilise' || raw === 'non utilisé') return 'Non utilisé'
  return String(value || '').trim()
}

function keywordProfile(item) {
  const text = foldText([item?.code, item?.label, item?.domain, item?.category, item?.notes].filter(Boolean).join(' '))
  if (text.includes('pqi') || text.includes('gamma') || text.includes('gammadens') || text.includes('electrodens') || text.includes('densimetre')) {
    return 'gammadensimetre'
  }
  if (text.includes('comparateur') && !text.includes('support')) return 'comparateur'
  if (text.includes('anneau') || text.includes('dynamom') || text.includes('capteur')) return 'anneau'
  if (text.includes('moule') || text.includes('corps de') || text.includes('cbr') || text.includes('proctor') || text.includes(' pn')) {
    return 'moule'
  }
  return 'generic'
}

/** equipment_type d'abord. Les mots-clés ne servent que si le type est encore vide. */
export function resolveEquipmentProfile(item) {
  const typed = foldText(item?.equipment_type)
  if (typed) {
    const match = PROFILE_BY_TYPE.find(([pattern]) => pattern.test(typed))
    return match ? match[1] : 'generic'
  }
  return keywordProfile(item)
}

const TECHNICAL_CATALOG = {
  comparateur: [
    ['division', 'Division'],
    ['precision', 'Précision'],
  ],
  moule: [
    ['m_tare', 'Masse à vide (g)'],
    ['volume_cm3', 'Volume (cm³)'],
  ],
  anneau: [
    ['capacite', 'Capacité (kN)'],
    ['sensibilite', 'Sensibilité (kN/div)'],
    ['facteur_k', 'Facteur k (kN/div)'],
  ],
  gammadensimetre: [],
  generic: [
    ['m_tare', 'Masse à vide (g)'],
    ['volume_cm3', 'Volume (cm³)'],
    ['division', 'Division'],
    ['precision', 'Précision'],
    ['capacite', 'Capacité (kN)'],
    ['sensibilite', 'Sensibilité (kN/div)'],
    ['facteur_k', 'Facteur k (kN/div)'],
  ],
}

export function sharedTechnicalFields(items) {
  if (!items?.length) return []
  const profiles = items.map((item) => resolveEquipmentProfile(item))
  const same = profiles.every((profile) => profile === profiles[0])
  if (!same) return []
  const fields = TECHNICAL_CATALOG[profiles[0]] || []
  if (profiles[0] === 'generic') {
    return fields.filter(([key]) => items.some((item) => item?.[key] != null && String(item[key]).trim() !== ''))
  }
  return fields
}

export function technicalFieldsFor(item) {
  const profile = resolveEquipmentProfile(item)
  const fields = TECHNICAL_CATALOG[profile] || TECHNICAL_CATALOG.generic
  if (profile === 'generic') {
    return fields.filter(([key]) => item?.[key] != null && item[key] !== '')
  }
  const known = new Set(fields.map(([key]) => key))
  const extras = TECHNICAL_CATALOG.generic.filter(([key]) => !known.has(key) && item?.[key] != null && item[key] !== '')
  return [...fields, ...extras]
}

export function buildEquipmentPayload(form, { creating = false, ownerReason = '' } = {}) {
  const profile = resolveEquipmentProfile(form)
  const usage = optionalText(form.usage_scope)
  const payload = {
    code: String(form.code || '').trim(),
    label: String(form.label || '').trim(),
    status: normalizeEquipmentStatus(form.status),
    labo_code: optionalText(form.labo_code) || '',
    commissioning_date: optionalText(form.commissioning_date),
    equipment_type: optionalText(form.equipment_type),
    usage_scope: usage,
    manufacturer: optionalText(form.manufacturer),
    model_name: optionalText(form.model_name),
    warranty_end_date: optionalText(form.warranty_end_date),
    lieu: optionalText(form.lieu),
    serial_number: optionalText(form.serial_number),
    supplier: optionalText(form.supplier),
    purchase_date: optionalText(form.purchase_date),
    notes: optionalText(form.notes),
    metrology_required: Boolean(form.metrology_required),
    domain: optionalText(form.domain),
  }
  if (!creating && String(ownerReason || '').trim()) payload.owner_lab_reason = String(ownerReason).trim()
  if (creating && (usage === 'Labo' || usage === 'Terrain')) payload.category = usage
  if (creating && usage === 'Mixte') payload.category = 'Autre'

  const values = {
    division: optionalText(form.division),
    precision: optionalText(form.precision),
    m_tare: optionalNumber(form.m_tare),
    volume_cm3: optionalNumber(form.volume_cm3),
    capacite: optionalNumber(form.capacite),
    sensibilite: optionalNumber(form.sensibilite),
    facteur_k: optionalNumber(form.facteur_k),
  }
  const keep = {
    comparateur: ['division', 'precision'],
    moule: ['m_tare', 'volume_cm3'],
    anneau: ['capacite', 'sensibilite', 'facteur_k'],
    gammadensimetre: [],
    generic: Object.keys(values),
  }[profile] || Object.keys(values)
  for (const key of Object.keys(values)) {
    payload[key] = keep.includes(key) ? values[key] : null
  }
  return payload
}

export function Pill({ children, className = '' }) {
  return (
    <span className={`inline-block px-2 py-0.5 rounded-full text-[11px] font-semibold whitespace-nowrap ${className || 'bg-[#f1efe8] text-[#5f5e5a]'}`}>
      {children}
    </span>
  )
}

export function EquipmentStatusBadge({ status }) {
  const label = normalizeEquipmentStatus(status)
  if (!status) return <span className="text-text-muted">—</span>
  return <Pill className={EQUIPMENT_STATUS_CLS[label] || 'bg-[#f1efe8] text-[#5f5e5a]'}>{label}</Pill>
}

export function SituationBadge({ situation }) {
  if (!situation) return <span className="text-text-muted">—</span>
  return <Pill className={SITUATION_CLS[situation] || 'bg-[#f1efe8] text-[#5f5e5a]'}>{situation}</Pill>
}

export function worstStatusRow(rows) {
  if (!rows?.length) return null
  return [...rows].sort((a, b) => {
    const rank = (SITUATION_RANK[a.metrology_situation] ?? 99) - (SITUATION_RANK[b.metrology_situation] ?? 99)
    if (rank !== 0) return rank
    if (a.days_until_due == null && b.days_until_due == null) return 0
    if (a.days_until_due == null) return 1
    if (b.days_until_due == null) return -1
    return a.days_until_due - b.days_until_due
  })[0]
}

export function sortBySituation(rows) {
  return [...rows].sort((a, b) => {
    const rank = (SITUATION_RANK[a.metrology_situation] ?? 99) - (SITUATION_RANK[b.metrology_situation] ?? 99)
    if (rank !== 0) return rank
    if (a.days_until_due == null && b.days_until_due == null) return String(a.equipment_code || '').localeCompare(String(b.equipment_code || ''), 'fr')
    if (a.days_until_due == null) return 1
    if (b.days_until_due == null) return -1
    return a.days_until_due - b.days_until_due
  })
}

export function formatDue(value) {
  return value ? formatDate(value) : '—'
}

export function formatDays(days) {
  if (days == null || days === '') return '—'
  const number = Number(days)
  if (!Number.isFinite(number)) return '—'
  if (number < 0) return `${number} j`
  return `${number} j`
}
