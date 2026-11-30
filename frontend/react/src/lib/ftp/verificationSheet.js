const PERFORMANCE_GROUPS = [
  { id: 'pcg', label: 'PCG', pattern: /pcg|12697-31/ },
  { id: 'duriez', label: 'Duriez', pattern: /duriez|12697 12 b/ },
  { id: 'itsr', label: 'ITSR', pattern: /itsr|12697 12 a/ },
  { id: 'ornierage', label: "Résistance à l'orniérage", pattern: /ornier|12697-22/ },
  { id: 'module', label: 'Module de rigidité', pattern: /module de rigidite|12697-26/ },
  { id: 'fatigue', label: 'Résistance à la fatigue', pattern: /fatigue|12697-24/ },
]

const SERIES_GROUP = {
  pcg: 'pcg',
  ornierage: 'ornierage',
  module: 'module',
  fatigue: 'fatigue',
}

export function fold(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[°º]/g, ' ')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
}

export function isDocumentary(label) {
  const text = fold(label)
  return [
    /^date (d )?etude$/,
    /^norme produit$/,
    /^niveau$/,
    /^n(umero|o)? dossier$/,
    /^n(umero|o)? etude$/,
    /^poste client$/,
    /^n(umero|o)? automate$/,
  ].some((pattern) => pattern.test(text))
}

export function isRequirement(item) {
  const nature = item?.original?.nature || item?.nature || ''
  return nature === 'exigence' || nature === 'minimale' || nature === 'maximale'
}

export function isAbsent(item) {
  const presence = item?.original?.presence || item?.presence || ''
  return presence === 'absente' || presence === 'inconnue'
}

export function isConditionRow(item) {
  const text = fold(item?.original?.libelle || item?.libelle)
  return /^(t essai|temperature|frequence|epaisseur)\b/.test(text)
}

export function performanceGroup(item) {
  const original = item?.original || item || {}
  const blob = fold(`${original.methode || ''} ${original.norme || ''} ${original.libelle || ''}`)
  if (/richesse/.test(blob) && !/12697-26|rigidite/.test(blob)) return null
  return PERFORMANCE_GROUPS.find((group) => group.pattern.test(blob)) || null
}

export function visibleRow(item, showAbsent) {
  if (showAbsent || isRequirement(item)) return true
  return !isAbsent(item)
}

function namesOf(parameter) {
  return [
    parameter.code,
    parameter.libelle,
    ...(parameter.synonymes || []).map((item) => item.libelle || item),
  ].map(fold).filter(Boolean)
}

export function parameterSuggestion(item, parameters = []) {
  const code = String(item?.parametre_code || '').trim()
  const byCode = code ? parameters.find((parameter) => parameter.code === code) : null
  if (byCode) return { code: byCode.code, libelle: byCode.libelle, ambiguous: false }
  const proposals = (item?.propositions || []).filter((proposal) => proposal.code)
  if (proposals.length === 1) return { code: proposals[0].code, libelle: proposals[0].libelle, ambiguous: false }
  if (proposals.length > 1) return { code: '', libelle: '', ambiguous: true }
  const label = fold(item?.original?.libelle || '')
  if (!label) return { code: '', libelle: '', ambiguous: false }
  const matches = parameters.filter((parameter) => namesOf(parameter).includes(label))
  if (matches.length === 1) return { code: matches[0].code, libelle: matches[0].libelle, ambiguous: false }
  return { code: '', libelle: '', ambiguous: matches.length > 1 }
}

export function verificationStatus(item) {
  const resolution = item?.resolution || 'attente'
  if (resolution === 'attente') return 'a_verifier'
  if (resolution === 'ecarte') return 'ecarte'
  return 'valide'
}

export function validateRow(item, parameters = []) {
  if (isDocumentary(item?.original?.libelle) || isConditionRow(item)) {
    return { ...item, resolution: 'documentaire' }
  }
  const suggestion = parameterSuggestion(item, parameters)
  const code = suggestion.ambiguous ? String(item?.parametre_code || '').trim() : (item?.parametre_code || suggestion.code)
  if (!code) return item
  return { ...item, resolution: 'associe', parametre_code: code }
}

export function retainValue(item, raw) {
  const text = String(raw ?? '')
  const corrige = { ...(item.corrige || {}) }
  if (text.trim() === '') delete corrige.valeur
  else corrige.valeur = text
  return { ...item, corrige, resolution: 'attente' }
}

export function originalValue(item) {
  const original = item?.original || {}
  if (original.presence === 'absente') return 'Absente'
  if (original.presence === 'inconnue') return 'Inconnue'
  if (original.type_donnee === 'intervalle') return `${original.valeur_min ?? '—'} – ${original.valeur_max ?? '—'}`
  if (original.valeur_texte) return original.valeur_texte
  if (original.valeur !== undefined && original.valeur !== null && original.valeur !== '') return String(original.valeur)
  return '—'
}

export function retainedValue(item) {
  if (item?.corrige && Object.prototype.hasOwnProperty.call(item.corrige, 'valeur') && item.corrige.valeur !== undefined) {
    return String(item.corrige.valeur)
  }
  return originalValue(item)
}

function ensureGroup(groups, group) {
  if (!groups.has(group.id)) groups.set(group.id, { ...group, rows: [], conditions: [], series: [] })
  return groups.get(group.id)
}

export function groupSheet(contenu) {
  const groups = new Map(PERFORMANCE_GROUPS.map((group) => [group.id, { ...group, rows: [], conditions: [], series: [] }]))
  const documentary = []
  const mixture = []
  for (const item of contenu?.resultats || []) {
    if (isDocumentary(item?.original?.libelle)) {
      documentary.push(item)
      continue
    }
    const group = performanceGroup(item)
    if (group) {
      const bucket = ensureGroup(groups, group)
      if (isConditionRow(item)) bucket.conditions.push(item)
      else bucket.rows.push(item)
      continue
    }
    mixture.push(item)
  }
  const constituents = []
  const composition = []
  for (const series of contenu?.series || []) {
    const family = series?.original?.famille_serie
    if (family === 'composition') constituents.push(series)
    else if (family === 'granulometrie') composition.push(series)
    else if (SERIES_GROUP[family]) {
      const definition = PERFORMANCE_GROUPS.find((group) => group.id === SERIES_GROUP[family])
      ensureGroup(groups, definition).series.push(series)
    }
  }
  const performances = [...groups.values()].filter((group) => group.rows.length || group.conditions.length || group.series.length)
  return { documentary, mixture, constituents, composition, performances }
}

export function pendingLabels(contenu) {
  const labels = []
  for (const item of contenu?.resultats || []) {
    if ((item.resolution || 'attente') === 'attente') labels.push(item.original?.libelle || item.cle)
  }
  for (const series of contenu?.series || []) {
    for (const point of series.points || []) {
      if ((point.resolution || 'attente') === 'attente') {
        labels.push(`${series.original?.libelle || 'Série'} · ${point.original?.libelle || point.cle}`)
      }
    }
  }
  return labels
}
