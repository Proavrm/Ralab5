import { aggregateSuggestion, aggregateSymbol, characteristicSymbol, documentaryPlacement, passingCurveRole, periodKind, seriesParameter } from './aggregateSheet.js'
import { associationRows } from './associationRoles.js'
import { untreatedContradictions } from './divergenceDecision.js'

const PERFORMANCE_GROUPS = [
  { id: 'pcg', label: 'PCG', pattern: /pcg|12697 31/ },
  { id: 'duriez', label: 'Duriez', pattern: /duriez|12697 12 b/ },
  { id: 'itsr', label: 'ITSR', pattern: /itsr|12697 12 a/ },
  { id: 'sensibilite', label: "Sensibilité à l'eau", pattern: /sensibilite a l eau|12697 12/ },
  { id: 'ornierage', label: "Résistance à l'orniérage", pattern: /ornier|12697 22/ },
  { id: 'masses', label: 'Masses volumiques', pattern: /12697 5\b|\bmvr\b/ },
  { id: 'module', label: 'Module de rigidité', pattern: /module de rigidite|12697 26/ },
  { id: 'fatigue', label: 'Résistance à la fatigue', pattern: /fatigue|12697 24|\be6\b/ },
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
    /^date$/,
    /^nom du fichier source$/,
    /^fichier source$/,
    /^etude\b/,
    /^norme produit$/,
    /^niveau$/,
    /^n(umero|o)? dossier$/,
    /^n(umero|o)? etude$/,
    /^poste client$/,
    /^n(umero|o)? automate$/,
    /^protection\b/,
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

export function technicalRole(item) {
  const label = fold(item?.original?.libelle || item?.libelle)
  const method = fold(`${item?.original?.methode || ''} ${item?.original?.norme || ''} ${item?.original?.emplacement || ''}`)
  const nature = item?.original?.nature || item?.nature || ''
  if (/vides/.test(label) && /ornier/.test(`${method} ${label}`) && (nature === 'information' || nature === '')) return 'condition-ornierage'
  if (/restriction/.test(label)) return 'restriction'
  const observation = fold(`${item?.original?.valeur_texte || ''} ${item?.original?.emplacement || ''}`)
  if (/^observations?$/.test(label) && (nature === 'exigence' || /ne peut pas|restriction|mise en oeuvre/.test(observation))) return 'restriction'
  if (/etude de formulation de niveau|niveau de formulation/.test(label)) return 'formulation'
  if (/^(type de produit|classe|codification europeenne)$/.test(label)) return 'classification'
  if (/^(tel|telephone|fax)$/.test(label)) return 'contact'
  const value = item?.original?.valeur
  const withoutValue = value === null || value === undefined || value === ''
  if (/^bitume\b/.test(label) && nature === 'information' && withoutValue) return 'liant-grade'
  if (/penetrab|bille|ramoll|\btba\b|repartition/.test(label)) return 'liant'
  if (/^densite\b/.test(label) && !/1097/.test(method)) return 'liant'
  if (/^\d+ \d+$/.test(label) && /constituant|formulation|liant/.test(fold(item?.original?.emplacement || ''))) return 'liant-grade'
  const inTest = /itsr|duriez|pcg|ornier|fatigue|12697 12|12697 22|12697 24|12697 26|12697 31/.test(method)
  const constituentBound = (item?.original?.conditions || []).some((condition) => fold(condition?.libelle) === 'constituant' && String(condition?.valeur || '').trim())
  if (!inTest && !constituentBound && (/\bmvrg\b|\bmvre\b|surface specifique|module de richesse|\bmodule k\b|teneur minimale|tl min|teneur totale|liant total/.test(label))) return 'formule'
  if ((/\bmvrg\b/.test(label) || /1097/.test(method)) && !/12697 12|sensibilite a l eau/.test(method)) return 'constituant'
  if (/teneur en liant|teneur liant|bitume total|apport liant/.test(label)) return 'constituant'
  if (/^bitume\b/.test(label)) return 'constituant'
  return ''
}

export function isConditionRow(item) {
  if (technicalRole(item) === 'condition-ornierage') return true
  const text = fold(item?.original?.libelle || item?.libelle)
  return /^(t essai|temperature|frequence|epaisseur)\b/.test(text)
}

export function performanceGroup(item) {
  const original = item?.original || item || {}
  const blob = fold(`${original.methode || ''} ${original.norme || ''} ${original.libelle || ''} ${original.emplacement || ''}`)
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

export function labelKeys(label) {
  const text = String(label || '').trim()
  const stripped = text.replace(/\s+à\s+-?\d+(?:[.,]\d+)?\s*°?\s*c\s*$/i, '')
  return [fold(text), fold(stripped)].filter((value, index, all) => value && all.indexOf(value) === index)
}

function suggestionLabel(item) {
  const original = item?.original || {}
  const coordinates = original.coordonnees || {}
  return [original.libelle || item?.libelle || '', coordinates.essai, coordinates.caracteristique].filter(Boolean).join(' ')
}

export function parameterSuggestion(item, parameters = []) {
  const code = String(item?.parametre_code || '').trim()
  const aggregate = aggregateSuggestion(suggestionLabel(item), parameters)
  const storedDensity = ['masse_volumique', 'masse_volumique_reelle', 'masse_volumique_reelle_enrobe', 'masse_volumique_apparente', 'masse_volumique_proctor_normal', 'masse_volumique_proctor_modifie']
  if (aggregate?.code === 'masse_volumique_presechee' && storedDensity.includes(code)) {
    return { ...aggregate, stocke: code }
  }
  const byCode = code ? parameters.find((parameter) => parameter.code === code) : null
  if (byCode) return { code: byCode.code, libelle: byCode.libelle, ambiguous: false }
  const proposals = (item?.propositions || []).filter((proposal) => proposal.code)
  if (proposals.length === 1) return { code: proposals[0].code, libelle: proposals[0].libelle, ambiguous: false }
  if (aggregate) return aggregate
  if (proposals.length > 1) return { code: '', libelle: '', ambiguous: true }
  const keys = labelKeys(item?.original?.libelle || '')
  if (!keys.length) return { code: '', libelle: '', ambiguous: false }
  const matches = parameters.filter((parameter) => namesOf(parameter).some((name) => keys.includes(name)))
  if (matches.length === 1) return { code: matches[0].code, libelle: matches[0].libelle, ambiguous: false }
  return { code: '', libelle: '', ambiguous: matches.length > 1 }
}

export function correspondenceOf(item, series) {
  const resolution = item?.resolution || 'attente'
  const suggestion = parameterSuggestion(item)
  const category = /^(BNS|B\d+|TL\d*)$/i.test(String(item?.original?.valeur_texte || '').trim())
    && !(item?.original?.valeur !== null && item?.original?.valeur !== undefined && item?.original?.valeur !== '' && Number.isFinite(Number(String(item.original.valeur).replace(',', '.'))))
  if (category && !['connu', 'cree', 'synonyme'].includes(resolution)) return { code: '', correspondance: '' }
  if (['connu', 'associe', 'synonyme', 'cree'].includes(resolution)) {
    return { code: item?.parametre_code || suggestion.code || '', correspondance: 'confirmee' }
  }
  if (['documentaire', 'ecarte'].includes(resolution)) return { code: '', correspondance: '' }
  const label = item?.original?.libelle || item?.libelle || ''
  if (item?.original?.nature === 'information' && characteristicSymbol(label) === 'psv' && Number(item?.original?.valeur) === 0) {
    return { code: '', correspondance: '' }
  }
  const technical = seriesParameter(item, series) || aggregateSymbol(label)
  if (!technical) return { code: '', correspondance: '' }
  return { code: technical, correspondance: 'reconnue' }
}

export const NATURE_LABEL = {
  mesure: 'Résultat mesuré',
  exigence: 'Exigence figurant dans le document',
  minimale: 'Valeur minimale',
  maximale: 'Valeur maximale',
  nominale: 'Valeur nominale',
  information: 'Information',
  valeur_declaree: 'Valeur déclarée',
  caracteristique: 'Caractéristique descriptive',
  condition_essai: "Condition d'essai",
  en_tete: 'En-tête de tableau',
  absente: 'Information absente',
}

export const NATURE_CHOICES = [
  ['mesure', NATURE_LABEL.mesure],
  ['nominale', NATURE_LABEL.nominale],
  ['valeur_declaree', NATURE_LABEL.valeur_declaree],
  ['information', NATURE_LABEL.information],
  ['caracteristique', NATURE_LABEL.caracteristique],
  ['condition_essai', NATURE_LABEL.condition_essai],
  ['exigence', NATURE_LABEL.exigence],
  ['en_tete', NATURE_LABEL.en_tete],
  ['absente', NATURE_LABEL.absente],
]

export const OPERATOR_LABEL = {
  egal: '=',
  superieur: '>',
  superieur_egal: '≥',
  inferieur: '<',
  inferieur_egal: '≤',
  intervalle: 'intervalle',
}

export function valueNature(item) {
  const nature = item?.corrige?.nature || item?.original?.nature || ''
  const operator = retainedOperator(item)
  return {
    nature,
    natureLabel: NATURE_LABEL[nature] || '',
    operator,
    operatorLabel: OPERATOR_LABEL[operator] || '',
  }
}

export function blocksVerification(item) {
  const role = technicalRole(item)
  if (role === 'condition-ornierage' || role === 'formulation' || role === 'liant-grade' || isConditionRow(item)) return false
  if (item?.section === 'documentaire' || item?.section === 'condition' || item?.section === 'applicabilite') return false
  return false
}

const SERIES_PARAMETER = {
  granulometrie: 'granulometrie',
  pcg: 'vides_pcg',
  ornierage: 'resistance_ornierage',
  module: 'module_rigidite',
  fatigue: 'deformation_fatigue_e6',
}

export function validateSeriesPoint(point, family) {
  if (isAbsent(point) && !isRequirement(point)) return point
  if (family === 'composition') return { ...point, resolution: 'documentaire' }
  const code = SERIES_PARAMETER[family]
  if (!code) return point
  return { ...point, resolution: 'associe', parametre_code: code }
}

export function verificationStatus(item) {
  const resolution = item?.resolution || 'attente'
  if (resolution === 'attente') return 'a_verifier'
  if (resolution === 'ecarte') return 'ecarte'
  return 'valide'
}

export function decisionText(item, suggestion = null) {
  const resolution = item?.resolution || 'attente'
  if (resolution === 'ecarte') return 'Retirée de la fiche'
  if (resolution === 'documentaire' || item?.section === 'condition' || technicalRole(item) === 'condition-ornierage') return "Condition d'essai"
  if (item?.confirme) return 'Vérifié'
  if (resolution === 'attente') {
    return suggestion?.code && !suggestion.ambiguous ? `Reconnu : ${suggestion.libelle}` : 'Libellé d’origine'
  }
  if (resolution === 'connu' || resolution === 'synonyme' || resolution === 'associe' || resolution === 'cree') return 'Reconnu'
  return 'Reconnu'
}

export function validateRow(item, parameters = []) {
  if (item?.section === 'documentaire' || item?.section === 'condition' || item?.section === 'applicabilite' || isDocumentary(item?.original?.libelle) || documentaryPlacement(item) || isConditionRow(item)) {
    return { ...item, resolution: 'documentaire' }
  }
  const suggestion = parameterSuggestion(item, parameters)
  const code = suggestion.ambiguous ? String(item?.parametre_code || '').trim() : (item?.parametre_code || suggestion.code)
  if (!code) return item
  return { ...item, resolution: 'associe', parametre_code: code }
}

export function retainValue(item, raw) {
  const text = String(raw ?? '')
  const corrige = { ...(item.corrige || {}), valeur: text }
  return { ...item, corrige, resolution: 'attente' }
}

export function retainField(item, key, raw) {
  const corrige = { ...(item.corrige || {}), [key]: raw }
  return { ...item, corrige, resolution: item?.resolution === 'ecarte' ? 'ecarte' : 'attente' }
}

export function retainedUnit(item) {
  if (item?.corrige && Object.prototype.hasOwnProperty.call(item.corrige, 'unite_originale')) {
    return String(item.corrige.unite_originale || '')
  }
  return String(item?.original?.unite_originale || '')
}

export function retainedOperator(item) {
  if (item?.corrige && Object.prototype.hasOwnProperty.call(item.corrige, 'operateur')) {
    return String(item.corrige.operateur || '')
  }
  return String(item?.original?.operateur || '')
}

export function retainedMethod(item) {
  if (item?.corrige && Object.prototype.hasOwnProperty.call(item.corrige, 'methode')) {
    return String(item.corrige.methode || '')
  }
  return String(item?.original?.methode || '')
}

export function originalValue(item) {
  const original = item?.original || {}
  if (original.presence === 'absente') return 'Absente'
  if (original.presence === 'inconnue') return 'Inconnue'
  if (original.type_donnee === 'booleen' || original.valeur_bool === true || original.valeur_bool === false) {
    if (original.valeur_bool === true) return 'Oui'
    if (original.valeur_bool === false) return 'Non'
  }
  if (original.type_donnee === 'intervalle') return `${original.valeur_min ?? '—'} – ${original.valeur_max ?? '—'}`
  const text = original.valeur_texte
    ? String(original.valeur_texte)
    : (original.valeur !== undefined && original.valeur !== null && original.valeur !== '' ? String(original.valeur) : '')
  if (!text) return '—'
  const operator = OPERATOR_LABEL[original.operateur] || ''
  if (!operator || operator === '=' || operator === 'intervalle' || text.startsWith(operator)) return text
  return `${operator} ${text}`
}

export function retainedValue(item) {
  if (item?.corrige && Object.prototype.hasOwnProperty.call(item.corrige, 'valeur') && item.corrige.valeur !== undefined) {
    if (item.corrige.valeur === null || item.corrige.valeur === '') return ''
    return String(item.corrige.valeur)
  }
  return originalValue(item)
}

export function formulationLevel(item) {
  const label = String(item?.original?.libelle || item?.libelle || '')
  const match = label.match(/niveau\s+([0-9]+)/i)
  return match ? Number(match[1]) : null
}

export function correctNature(item, nature) {
  const next = { ...item, corrige: { ...(item.corrige || {}), nature } }
  if (nature === 'condition_essai' || nature === 'en_tete') {
    next.section = 'condition'
    next.parametre_code = ''
    next.resolution = 'documentaire'
  }
  if (nature === 'absente') {
    next.corrige = { ...next.corrige, presence: 'absente', valeur: null }
    next.resolution = 'documentaire'
  }
  return next
}

export function performanceHasResult(group, showAbsent = false) {
  const rows = (group?.rows || []).some((item) => visibleRow(item, showAbsent) && technicalRole(item) !== 'condition-ornierage')
  const series = (group?.series || []).some((serie) => (serie.points || []).some((point) => {
    if (!visibleRow(point, showAbsent)) return false
    const value = point?.original?.valeur ?? point?.corrige?.valeur ?? point?.valeur
    return value !== null && value !== undefined && value !== ''
  }))
  return rows || series
}

function ensureGroup(groups, group) {
  if (!groups.has(group.id)) groups.set(group.id, { ...group, rows: [], conditions: [], applicability: [], series: [] })
  return groups.get(group.id)
}

function originGroup(item) {
  if (item?.groupe) return item.groupe
  return performanceGroup(item)?.id || ''
}

export function manualIdentity(author, source = '') {
  return {
    cle: `manuel-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`,
    origine_saisie: 'manuelle',
    saisie: {
      auteur: author || '',
      saisi_le: new Date().toISOString(),
      source: source || '',
    },
  }
}

export function addManualResult(contenu, fields) {
  const entry = {
    ...manualIdentity(fields.author, fields.source),
    section: fields.section || 'melange',
    groupe: fields.groupe || '',
    resolution: 'attente',
    parametre_code: '',
    propositions: [],
    motif: '',
    corrige: {},
    original: {
      libelle: fields.libelle || '',
      nature: fields.nature || 'information',
      presence: fields.valeur === undefined || fields.valeur === '' ? 'inconnue' : 'connue',
      valeur: fields.valeur === undefined || fields.valeur === '' ? null : fields.valeur,
      unite_originale: fields.unite || '',
      operateur: fields.nature === 'exigence' ? 'superieur_egal' : 'egal',
      methode: fields.methode || '',
      norme: '',
    },
  }
  return { ...contenu, resultats: [...(contenu?.resultats || []), entry] }
}

export function reclassify(item, section, groupe) {
  const keepsOrigin = section === 'condition' || section === 'applicabilite'
  const next = {
    ...item,
    section,
    groupe: groupe || (keepsOrigin ? originGroup(item) : ''),
    section_precedente: item?.section || '',
    groupe_precedent: item?.groupe || '',
    resolution_avant_reclassement: item?.resolution || 'attente',
  }
  if (section === 'documentaire' || keepsOrigin) {
    return { ...next, resolution: 'documentaire' }
  }
  if ((item?.resolution || '') === 'documentaire') {
    return { ...next, resolution: 'attente' }
  }
  return next
}

export function cancelReclassify(item) {
  if (!item) return item
  if (Object.prototype.hasOwnProperty.call(item, 'section_precedente') || Object.prototype.hasOwnProperty.call(item, 'resolution_avant_reclassement')) {
    const next = {
      ...item,
      section: item.section_precedente || '',
      groupe: item.groupe_precedent || '',
      resolution: item.resolution_avant_reclassement || 'attente',
    }
    delete next.section_precedente
    delete next.groupe_precedent
    delete next.resolution_avant_reclassement
    return next
  }
  const kept = ['associe', 'connu', 'synonyme', 'cree', 'ecarte'].includes(item.resolution) ? item.resolution : 'attente'
  return { ...item, section: '', groupe: '', resolution: kept }
}

export function rowEditors(action) {
  return {
    modifier: action === 'modifier',
    nature: action === 'nature',
    reclasser: action === 'reclasser',
    ecarter: action === 'ecarter' || action === 'retirer',
    source: action === 'source',
    conditions: action === 'conditions',
  }
}

export function retainedConditions(item) {
  if (Array.isArray(item?.corrige?.conditions)) return item.corrige.conditions
  return item?.original?.conditions || []
}

export function conditionProposal(item) {
  const label = String(item?.original?.libelle || '')
  const state = label.match(/ITS[_ -]?([DW])\b/i)
  if (!state) return []
  const proposal = [{ libelle: 'Conditionnement', valeur: state[1].toUpperCase() === 'D' ? 'sec' : 'humide', unite: '' }]
  const temperature = label.match(/à\s*([0-9]+(?:[.,][0-9]+)?)\s*°C/i)
  if (temperature) proposal.push({ libelle: 'Température', valeur: temperature[1].replace(',', '.'), unite: '°C' })
  return proposal
}

export function formatConditions(conditions) {
  return (conditions || []).map((condition) => [condition.libelle, condition.valeur, condition.unite].filter((part) => part !== undefined && part !== null && String(part) !== '').join(' ')).join(', ')
}

function sameConditions(left, right) {
  const norm = (conditions) => (conditions || []).map((condition) => ({
    libelle: condition.libelle || '',
    valeur: String(condition.valeur ?? ''),
    unite: condition.unite || '',
  }))
  return JSON.stringify(norm(left)) === JSON.stringify(norm(right))
}

export function proposalPending(item) {
  const proposal = conditionProposal(item)
  return proposal.length > 0 && !sameConditions(retainedConditions(item), proposal)
}

export function updateConditions(item, conditions) {
  return {
    ...item,
    corrige: {
      ...(item?.corrige || {}),
      conditions: (conditions || []).map((condition) => ({
        libelle: condition.libelle || '',
        valeur: condition.valeur ?? '',
        unite: condition.unite || '',
      })),
    },
  }
}

function canonical(value) {
  if (Array.isArray(value)) return `[${value.map(canonical).join(', ')}]`
  if (value && typeof value === 'object') {
    return `{${Object.keys(value).sort().map((key) => `${JSON.stringify(key)}: ${canonical(value[key])}`).join(', ')}}`
  }
  return JSON.stringify(value)
}

function plainIdentity(value) {
  return String(value || '').trim().toLocaleLowerCase('fr').replace(/\s+/g, ' ')
}

function contextKey(value) {
  const identity = {}
  if ((value?.conditions || []).length) identity.conditions = value.conditions
  const coordinates = value?.coordonnees || {}
  if (Object.keys(coordinates).length) {
    identity.coordonnees = coordinates
    const label = String(value?.libelle || '').trim()
    if (label) identity.libelle = label
  }
  for (const key of ['methode', 'norme']) {
    const text = plainIdentity(value?.[key])
    if (text) identity[key] = text
  }
  const role = statisticRole(value)
  if (role) identity.role_statistique = role
  if (!Object.keys(identity).length) return ''
  return canonical(identity)
}

function statisticRole(value) {
  const coordinates = value?.coordonnees || {}
  const raw = [value?.libelle, coordinates.statistique, coordinates.indicateur, coordinates.role].filter(Boolean).join(' ')
  const text = fold(raw).replace(/\./g, '')
  if (raw.includes('Δ')) return 'etendue'
  if (/ecart[- ]type/.test(text)) return 'ecart_type'
  if (/etendue/.test(text)) return 'etendue'
  if (/nombre de valeurs|nb de valeurs|nb valeurs|nb de resultats|nombre de resultats|effectif/.test(text)) return 'effectif'
  if (/\bmoyenne\b|\bmoy\b/.test(text)) return 'moyenne'
  if (/\bminimum\b|\bmini\b|\bmin\b/.test(text)) return 'minimum'
  if (/\bmaximum\b|\bmaxi\b|\bmax\b/.test(text)) return 'maximum'
  return ''
}

function hasMeasuredValue(value) {
  if (value?.valeur_bool === true || value?.valeur_bool === false) return true
  return [value?.valeur, value?.valeur_texte, value?.valeur_min, value?.valeur_max].some((item) => item !== null && item !== undefined && String(item).trim() !== '')
}

function measuredSignature(value) {
  return canonical({
    operateur: value?.operateur || '',
    valeur: value?.valeur ?? null,
    valeur_texte: value?.valeur_texte ?? null,
    valeur_min: value?.valeur_min ?? null,
    valeur_max: value?.valeur_max ?? null,
  })
}

function collisionMessages(items) {
  const grouped = new Map()
  for (const item of items || []) {
    const resolution = item?.resolution || 'attente'
    if (['documentaire', 'condition', 'applicabilite'].includes(item?.section) || resolution === 'attente' || resolution === 'documentaire') continue
    let code = String(item?.parametre_code || '').trim()
    if (resolution === 'ecarte' && !code) continue
    if (resolution === 'cree') code = String(item?.nouveau_parametre?.code || code).trim()
    if (!code) continue
    const value = { ...(item.original || {}), ...(item.corrige || {}) }
    if (!hasMeasuredValue(value)) continue
    const key = `${code}\n${value.nature || 'information'}\n${contextKey(value)}`
    const entry = { label: item.original?.libelle || item.cle || 'Information', signature: measuredSignature(value) }
    grouped.set(key, [...(grouped.get(key) || []), entry])
  }
  const messages = []
  for (const [key, entries] of grouped) {
    if (entries.length < 2) continue
    const code = key.split('\n')[0]
    const shown = entries.map((entry) => `« ${entry.label} »`).join(' et ')
    if (new Set(entries.map((entry) => entry.signature)).size > 1) {
      messages.push(`${shown} se contredisent pour le paramètre ${code} : même méthode, même norme et mêmes conditions, mais des valeurs différentes.`)
    } else {
      messages.push(`${shown} sont le même résultat pour le paramètre ${code} : même méthode, même norme et mêmes conditions.`)
    }
  }
  return messages
}

export function contextConflicts(contenu) {
  const messages = collisionMessages(contenu?.resultats || [])
  for (const series of contenu?.series || []) messages.push(...collisionMessages(series.points || []))
  return messages
}

export function discardEntry(item, motif = 'Écarté par l’opérateur') {
  if (item?.resolution === 'ecarte') return { ...item, motif }
  return { ...item, resolution_avant_ecart: item?.resolution || 'attente', resolution: 'ecarte', motif }
}

export function restoreEntry(item) {
  const resolution = item?.resolution_avant_ecart && item.resolution_avant_ecart !== 'ecarte' ? item.resolution_avant_ecart : 'attente'
  const next = { ...item, resolution, motif: '' }
  delete next.resolution_avant_ecart
  return next
}

function axesFor(family) {
  if (family === 'granulometrie') return [{ nom: 'tamis', unite: 'mm' }]
  if (family === 'composition') return [{ nom: 'constituant', unite: '' }, { nom: 'origine', unite: '' }]
  if (family === 'pcg') return [{ nom: 'nombre_girations', unite: '' }]
  if (family === 'ornierage') return [{ nom: 'nombre_cycles', unite: '' }]
  if (family === 'module') return [{ nom: 'temperature', unite: '°C' }]
  if (family === 'fatigue') return [{ nom: 'cycle', unite: '' }]
  return [{ nom: 'x', unite: '' }]
}

export function addSeries(contenu, fields) {
  const family = fields.famille || 'autre'
  const series = {
    ...manualIdentity(fields.author, fields.source),
    resolution: 'attente',
    original: {
      famille_serie: family,
      libelle: fields.libelle || 'Série',
      methode: '',
      norme: '',
      axes: axesFor(family),
    },
    points: [],
  }
  return { ...contenu, series: [...(contenu?.series || []), series] }
}

export function addSeriesPoint(series, fields) {
  const axis = series?.original?.axes?.[0]?.nom || 'x'
  const point = {
    ...manualIdentity(fields.author, fields.source),
    resolution: 'attente',
    parametre_code: '',
    propositions: [],
    motif: '',
    corrige: {},
    original: {
      libelle: fields.libelle || series?.original?.libelle || 'Point',
      nature: 'mesure',
      presence: 'connue',
      valeur: fields.valeur,
      unite_originale: fields.unite || '',
      operateur: 'egal',
      coordonnees: { [axis]: fields.x ?? fields.libelle ?? '' },
    },
  }
  return { ...series, points: [...(series?.points || []), point] }
}

export function removeSeriesPoint(series, cle, motif = 'Point retiré') {
  return {
    ...series,
    points: (series?.points || []).flatMap((point) => {
      if (point.cle !== cle) return [point]
      if (point.origine_saisie === 'manuelle') return []
      return [discardEntry(point, motif || 'Point retiré')]
    }),
  }
}

export function addConstituent(contenu, fields) {
  const existing = (contenu?.series || []).find((series) => series?.original?.famille_serie === 'composition')
  if (!existing) {
    const created = addSeries(contenu, { ...fields, libelle: 'Constituants', famille: 'composition' })
    const series = created.series[created.series.length - 1]
    const withPoint = addSeriesPoint(series, { ...fields, x: fields.libelle })
    return { ...created, series: created.series.map((item) => (item.cle === series.cle ? withPoint : item)) }
  }
  return {
    ...contenu,
    series: contenu.series.map((series) => (
      series.cle === existing.cle ? addSeriesPoint(series, { ...fields, x: fields.libelle }) : series
    )),
  }
}

export function addActor(contenu, fields) {
  return {
    ...contenu,
    acteurs: [...(contenu?.acteurs || []), {
      ...manualIdentity(fields.author, fields.source),
      role: fields.role || 'laboratoire_essais',
      nom: fields.nom || fields.libelle || '',
      action: 'attente',
    }],
  }
}

export function displayValue(value) {
  if (typeof value === 'number') return value.toLocaleString('fr-FR')
  if (value === null || value === undefined || value === '') return ''
  return String(value)
}

function specificationText(original = {}) {
  const value = original.valeur ?? original.valeur_texte
  const empty = value === null || value === undefined || value === ''
  const operator = OPERATOR_LABEL[original.operateur] || ''
  if (empty && !operator) return ''
  return `${operator} ${displayValue(value)}`.trim()
}

function axisHeading(name, family) {
  const text = fold(name)
  if (family === 'pcg' || text.includes('giration')) return 'Girations'
  if (family === 'ornierage' || text.includes('cycle')) return 'Cycles'
  if (text.startsWith('t') && text.includes('c')) return 'Température (°C)'
  return name || 'Repère'
}

function measureHeading(label, unit) {
  const clean = String(unit || '').trim()
  const shown = String(label || 'Valeur')
  if (!clean) return shown
  if (clean === '%') return shown.includes('%') ? shown : `${shown} (%)`
  if (fold(shown).includes(fold(clean))) return shown
  return `${shown} (${clean})`
}

export function seriesTable(series) {
  const family = series?.original?.famille_serie
  if (!['pcg', 'ornierage', 'module', 'fatigue'].includes(family)) return null
  const axis = (series?.original?.axes || [])[0]?.nom
  if (!axis) return null
  const rows = new Map()
  const measures = []
  let hasSpecification = false
  let hasDetails = false
  for (const point of series.points || []) {
    const original = point?.original || {}
    const coord = point?.corrige?.coordonnees?.[axis] ?? original.coordonnees?.[axis]
    if (coord === undefined || coord === null || coord === '') continue
    const key = String(coord)
    if (!rows.has(key)) rows.set(key, { key, coord, measures: {}, specification: '', details: '' })
    const row = rows.get(key)
    const nature = original.nature || ''
    if (nature === 'exigence' || nature === 'minimale' || nature === 'maximale' || fold(original.libelle).startsWith('spec')) {
      const specification = specificationText(original)
      if (specification) {
        row.specification = specification
        hasSpecification = true
      }
      continue
    }
    const value = point?.corrige?.valeur ?? original.valeur ?? original.valeur_texte
    if (value === null || value === undefined || value === '') continue
    const label = measureHeading(original.libelle || 'Valeur', original.unite_originale)
    if (!measures.includes(label)) measures.push(label)
    row.measures[label] = displayValue(value)
    const details = formatConditions(original.conditions)
    if (details) {
      row.details = details
      hasDetails = true
    }
  }
  const ordered = [...rows.values()].filter((row) => Object.keys(row.measures).length)
  ordered.sort((left, right) => Number(left.coord) - Number(right.coord))
  if (ordered.length < 2 || !measures.length) return null
  return {
    axis: axisHeading(axis, family),
    measures,
    specification: hasSpecification,
    details: hasDetails,
    rows: ordered,
  }
}

function featureHeading(label) {
  const text = fold(label)
  if (!text) return ''
  if (text === 'mvrg' || text.includes('masse volumique')) return 'MVRG'
  return String(label || '').trim()
}

export function compositionTable(series, characteristics = []) {
  if (series?.original?.famille_serie !== 'composition') return null
  const rows = []
  for (const point of series.points || []) {
    if (isAbsent(point) && !isRequirement(point)) continue
    const original = point?.original || {}
    const name = original.coordonnees?.constituant || original.libelle || ''
    if (!name || original.valeur === null || original.valeur === undefined || original.valeur === '') continue
    const origin = (original.conditions || []).find((condition) => /origine|provenance|carriere/.test(fold(condition.libelle)))
    const nature = (original.conditions || []).find((condition) => fold(condition.libelle) === 'nature')
    const libelle = String(original.libelle || '')
    const remainder = !nature && fold(libelle).startsWith(`${fold(name)} `) ? libelle.slice(String(name).length).trim() : ''
    const inferred = remainder && !/total/i.test(remainder) && !remainder.startsWith('-') ? remainder : ''
    rows.push({
      name,
      nature: nature?.valeur || inferred,
      value: displayValue(original.valeur),
      numeric: Number(String(original.valeur).replace(',', '.')),
      unit: original.unite_originale || '',
      origin: origin?.valeur || '',
      base: series?.original?.libelle || '',
      features: {},
      matched: [],
    })
  }
  for (const item of characteristics || []) {
    const original = item?.original || {}
    const named = (original.conditions || []).find((condition) => fold(condition.libelle) === 'constituant' && String(condition.valeur || '').trim())
    if (!named) continue
    const row = rows.find((entry) => fold(entry.name) === fold(named.valeur))
    if (!row) continue
    const heading = featureHeading(original.libelle)
    const shown = displayValue(original.valeur ?? original.valeur_texte)
    if (!heading || shown === '') continue
    row.features[heading] = shown
    if (item.cle) row.matched.push(item.cle)
  }
  if (!rows.length) return null
  const units = new Set(rows.map((row) => row.unit || '%'))
  const numbers = rows.map((row) => row.numeric)
  if (units.size === 1 && numbers.every((value) => Number.isFinite(value))) {
    const total = numbers.reduce((sum, value) => sum + value, 0)
    rows.push({
      name: 'Total calculé par RaLab5',
      nature: '',
      value: displayValue(total),
      unit: [...units][0],
      origin: '',
      base: series?.original?.libelle || '',
      features: {},
      matched: [],
      calculated: true,
    })
  }
  return rows
}

export function absorbedCharacteristics(seriesList, rows) {
  const keys = new Set()
  for (const series of seriesList || []) {
    const table = compositionTable(series, rows)
    for (const row of table || []) {
      for (const cle of row.matched || []) keys.add(cle)
    }
  }
  return keys
}

function explicitRate(value) {
  if (value === null || value === undefined) return null
  const text = String(value).trim()
  return text ? text : null
}

function percentText(value) {
  const text = explicitRate(value)
  if (text === null) return ''
  if (text.includes('%')) return text
  const numeric = Number(text.replace(',', '.').replace(/\s/g, ''))
  if (!Number.isFinite(numeric)) return text
  return `${displayValue(numeric)} %`
}

function aggregateConstituent(contenu) {
  for (const series of contenu?.series || []) {
    if (series?.original?.famille_serie !== 'composition') continue
    for (const point of series.points || []) {
      const original = point?.original || {}
      const name = original.coordonnees?.constituant || original.libelle || ''
      const key = fold(name)
      const aggregate = key === 'ae' || key.includes('fraisat') || (key.includes('agregat') && key.includes('enrobe'))
      if (!aggregate) continue
      if (original.valeur === null || original.valeur === undefined || original.valeur === '') continue
      return { rate: original.valeur, unit: original.unite_originale || '' }
    }
  }
  return null
}

function designationRate(name) {
  const text = String(name || '')
  const folded = fold(text)
  if (!/\bae\b|\bfraisat\b|agregat/.test(folded)) return null
  const match = text.match(/(\d+(?:[.,]\d+)?)\s*%/)
  if (!match) return null
  return `${match[1].replace('.', ',')} %`
}

export function recycledAggregate(contenu, context = null) {
  const product = contenu?.produit || {}
  if (product.agregats_enrobes_presence === 'absente') {
    return { label: 'Absents, indiqué par la source', provenance: 'Fiche' }
  }
  const stated = explicitRate(product.taux_agregats_enrobes)
  if (stated) return { label: percentText(stated), provenance: 'Fiche' }
  const composed = aggregateConstituent(contenu)
  if (composed) {
    const unit = String(composed.unit || '').trim()
    const label = !unit || unit === '%' ? percentText(composed.rate) : `${displayValue(composed.rate)} ${unit}`
    return { label, provenance: 'Composition extraite' }
  }
  const catalogue = context?.tauxRecyclage ?? context?.taux_recyclage
  if (explicitRate(catalogue)) return { label: percentText(catalogue), provenance: 'Catalogue de production' }
  const named = designationRate(product.nom)
  if (named) return { label: named, provenance: 'Désignation' }
  if (product.agregats_enrobes_presence === 'presente') return { label: 'Présents, taux non indiqué', provenance: 'Fiche' }
  return { label: 'Non indiquée', provenance: '' }
}

export function visibleClassification(rows, typeLabel = '', typeCode = '') {
  const type = fold(typeLabel)
  const code = fold(typeCode)
  return (rows || []).filter((item) => {
    const label = fold(item?.original?.libelle)
    if (label !== 'type' && label !== 'type de produit') return true
    const value = fold(originalValue(item))
    if (!value || (!type && !code)) return true
    return value !== type && value !== code
  })
}

export function organisationRows(contenu, context = null, organisations = [], sites = [], laboratories = []) {
  return associationRows(contenu, context, organisations, sites, laboratories)
}

export function contactTable(rows) {
  const found = { telephone: '', fax: '' }
  for (const item of rows || []) {
    const label = fold(item?.original?.libelle)
    const value = originalValue(item)
    if (!value) continue
    if (label === 'tel' || label === 'telephone') found.telephone = value
    if (label === 'fax') found.fax = value
  }
  if (!found.telephone && !found.fax) return null
  return found
}

export function sharedReference(items) {
  const methods = []
  const norms = []
  let missingMethod = false
  let missingNorm = false
  let seen = 0
  for (const item of items || []) {
    if (!item) continue
    seen += 1
    const original = item.original || item
    const method = String(original.methode || '').trim()
    const norm = String(original.norme || '').trim()
    if (method) {
      if (!methods.includes(method)) methods.push(method)
    } else missingMethod = true
    if (norm) {
      if (!norms.includes(norm)) norms.push(norm)
    } else missingNorm = true
  }
  return {
    method: seen && methods.length === 1 && !missingMethod ? methods[0] : '',
    methods,
    norm: seen && norms.length === 1 && !missingNorm ? norms[0] : '',
    norms,
  }
}

export function referenceHeading(items) {
  const reference = sharedReference(items)
  return [reference.norm, reference.method].filter(Boolean).join(' · ')
}

export function binderGrid(rows) {
  const columns = []
  const lines = []
  for (const item of rows || []) {
    const original = item?.original || {}
    const binder = (original.conditions || []).find((condition) => fold(condition.libelle) === 'liant')
    const column = binder ? String(binder.valeur || '').trim() : ''
    if (!column) return null
    if (!columns.includes(column)) columns.push(column)
    const label = original.libelle || item.cle || 'Caractéristique'
    let line = lines.find((entry) => entry.label === label)
    if (!line) {
      line = { label, unit: original.unite_originale || '', cells: {} }
      lines.push(line)
    }
    const value = original.valeur ?? original.valeur_texte
    line.cells[column] = value === null || value === undefined || value === '' ? '' : displayValue(value)
  }
  if (!columns.length || !lines.length) return null
  return { columns, lines }
}

export function binderColumnLabel(raw, { recycled = false, populated = 1 } = {}) {
  const source = String(raw || '').trim()
  const label = fold(source)
  if (!label) return ''
  if (/agregat|enrobe recycl|\bae\b|issu/.test(label)) return "Liant issu des agrégats d'enrobés"
  if (/total/.test(label)) return 'Liant total'
  if (/apport/.test(label)) return !recycled && populated <= 1 ? 'Liant' : "Liant d'apport"
  if (label === 'liant' || /^liant \d+$/.test(label)) return !recycled && populated <= 1 ? 'Liant' : source
  return source
}

export function visibleBinderColumns(points, { recycled = false } = {}) {
  const raw = [...new Set((points || []).map((point) => point?.original?.coordonnees?.liant).filter(Boolean))]
  const populated = raw.filter((binder) => (points || []).some((point) => point?.original?.coordonnees?.liant === binder && String(point?.original?.valeur ?? point?.original?.valeur_texte ?? '').trim() !== ''))
  const visible = recycled ? raw : (populated.length ? populated : raw.slice(0, 1))
  const labels = visible.map((binder) => binderColumnLabel(binder, { recycled, populated: populated.length || (visible.length ? 1 : 0) }))
  if (recycled) {
    for (const label of ["Liant d'apport", "Liant issu des agrégats d'enrobés", 'Liant total']) {
      if (!labels.includes(label)) labels.push(label)
    }
  }
  return visible.map((binder, index) => ({ raw: binder, label: labels[index] }))
}

export function groupSheet(contenu) {
  const groups = new Map(PERFORMANCE_GROUPS.map((group) => [group.id, { ...group, rows: [], conditions: [], applicability: [], series: [] }]))
  const documentary = []
  const mixture = []
  const formulation = []
  const restrictions = []
  const binder = []
  const binderSeries = []
  const formule = []
  const binderIdentity = []
  const classification = []
  const identification = []
  const employment = []
  const normative = []
  const periods = []
  const signatories = []
  const contacts = []
  const constituentRows = []
  const unassigned = []
  const ftae = {
    identification: [], constitution: [], emploi: [], classification: [], etrangers: [],
    liant: [], liantCaracteristiques: [], granulats: [], masses: [], environnement: [], mesures: [], echantillon: [],
  }
  for (const item of contenu?.resultats || []) {
    const placement = documentaryPlacement(item)
    if (placement === 'identification') {
      identification.push(item)
      continue
    }
    if (placement === 'domaine') {
      employment.push(item)
      continue
    }
    if (placement === 'classification-documentaire') {
      normative.push(item)
      continue
    }
    if (placement === 'signataire') {
      signatories.push(item)
      continue
    }
    if (placement === 'periode') {
      periods.push(item)
      const kind = periodKind(item)
      if (contenu?.famille?.categorie_code === 'agregats_enrobes' && (kind === 'constitution' || kind === 'prelevement')) {
        ftae.constitution.push(item)
      }
      continue
    }
    if (placement === 'documentaire') {
      documentary.push(item)
      continue
    }
    if (contenu?.famille?.categorie_code === 'agregats_enrobes') {
      const placed = ftaePlace(item)
      if (placed) {
        ftae[placed].push(item)
        continue
      }
    }
    const role = technicalRole(item)
    if (role === 'restriction') {
      restrictions.push(item)
      continue
    }
    if (role === 'formulation') {
      formulation.push(item)
      continue
    }
    if (role === 'liant-grade') {
      binderIdentity.push(item)
      continue
    }
    if (role === 'liant') {
      binder.push(item)
      continue
    }
    if (role === 'formule') {
      formule.push(item)
      continue
    }
    if (role === 'classification') {
      classification.push(item)
      continue
    }
    if (role === 'contact') {
      contacts.push(item)
      continue
    }
    if (role === 'constituant') {
      constituentRows.push(item)
      continue
    }
    if (role === 'melange') {
      mixture.push(item)
      continue
    }
    if (role === 'condition-ornierage') {
      ensureGroup(groups, PERFORMANCE_GROUPS.find((group) => group.id === 'ornierage')).conditions.push(item)
      continue
    }
    const section = item?.section || ''
    if (section === 'documentaire' || (!section && isDocumentary(item?.original?.libelle))) {
      documentary.push(item)
      continue
    }
    if (section === 'melange') {
      mixture.push(item)
      continue
    }
    if (section === 'condition' || section === 'applicabilite') {
      const forced = PERFORMANCE_GROUPS.find((group) => group.id === item.groupe) || performanceGroup(item)
      const bucket = forced || { id: 'conditions', label: section === 'applicabilite' ? "Informations d'applicabilité" : "Conditions d'essai" }
      const target = ensureGroup(groups, bucket)
      if (section === 'applicabilite') target.applicability.push(item)
      else target.conditions.push(item)
      continue
    }
    const forcedGroup = PERFORMANCE_GROUPS.find((group) => group.id === section)
    if (forcedGroup) {
      ensureGroup(groups, forcedGroup).rows.push(item)
      continue
    }
    const group = section ? null : performanceGroup(item)
    if (group) {
      const bucket = ensureGroup(groups, group)
      if (isConditionRow(item)) bucket.conditions.push(item)
      else bucket.rows.push(item)
      continue
    }
    unassigned.push(item)
  }
  const constituents = []
  const composition = []
  const fractions = []
  const autres = []
  for (const series of contenu?.series || []) {
    const family = series?.original?.famille_serie
    const axes = series?.original?.axes || []
    if (family === 'composition') constituents.push(series)
    else if (family === 'granulometrie') composition.push(series)
    else if (axes.some((axis) => fold(axis.nom) === 'fraction')) fractions.push(series)
    else if (SERIES_GROUP[family]) {
      const definition = PERFORMANCE_GROUPS.find((group) => group.id === SERIES_GROUP[family])
      ensureGroup(groups, definition).series.push(series)
    } else if (binderSeriesOf(series)) binderSeries.push(series)
    else autres.push(series)
  }
  const performances = [...groups.values()].filter((group) => group.rows.length || group.conditions.length || group.applicability.length || group.series.length)
  const hosted = new Set()
  for (const series of [...constituents, ...composition, ...fractions, ...autres, ...performances.flatMap((group) => group.series)]) {
    const axis = (series?.original?.axes || []).find((item) => fold(item.nom) === 'essai')
    if (!axis) continue
    for (const point of series.points || []) {
      const symbol = fold(point?.original?.coordonnees?.[axis.nom] || point?.corrige?.coordonnees?.[axis.nom])
      if (symbol) hosted.add(symbol)
    }
  }
  const techniques = []
  const remaining = []
  for (const item of unassigned) {
    const tokens = fold(item?.original?.libelle).split(' ').filter(Boolean)
    const symbol = aggregateSuggestion(item?.original?.libelle || '')
    if (symbol || tokens.some((token) => hosted.has(token))) techniques.push(item)
    else remaining.push(item)
  }
  const hostedBinder = new Set()
  for (const series of binderSeries) {
    for (const point of series.points || []) {
      const value = point?.original?.valeur ?? point?.original?.valeur_texte
      if (value !== null && value !== undefined && value !== '') hostedBinder.add(binderValueKey(point?.original?.coordonnees?.caracteristique || point?.original?.libelle, value))
    }
  }
  const binderRows = binder.filter((item) => !hostedBinder.has(binderValueKey(item?.original?.libelle, item?.original?.valeur ?? item?.original?.valeur_texte)))
  return { documentary, mixture, constituents, composition, performances, autres, formulation, restrictions, binder: binderRows, binderSeries, formule, binderIdentity, fractions, classification, identification, employment, normative, periods, signatories, contacts, constituentRows, techniques, ftae, unassigned: remaining }
}

function binderValueKey(label, value) {
  const symbol = characteristicSymbol(label)
  const text = symbol || fold(label).replace(/\bc\b/g, '').replace(/\s+/g, ' ').trim()
  return `${text}|${value}`
}

export function binderSeriesOf(series) {
  const axes = series?.original?.axes || []
  const label = fold(series?.original?.libelle)
  return axes.some((axis) => fold(axis.nom) === 'liant') || /caracteristiques des liants|liants?\b/.test(label) && axes.some((axis) => /caracteristique|liant/.test(fold(axis.nom)))
}

export function employmentReading(text) {
  const original = String(text || '').trim()
  if (!original) return ''
  const folded = fold(original)
  if (/\broul\b/.test(folded) && /\bliai/.test(folded)) return 'Couche de roulement ou couche de liaison'
  return ''
}

function sampleCondition(item) {
  return ((item?.original || item)?.conditions || []).find((condition) => fold(condition?.libelle) === 'echantillon')
}

export function sampleDescriptions(items = []) {
  const groups = new Map()
  for (const item of items || []) {
    const label = fold(item?.original?.libelle || item?.libelle)
    if (!['matrice', 'apparence', 'couleur'].includes(label)) continue
    const sample = sampleCondition(item)
    const identifier = String(sample?.valeur || '').trim()
    if (!identifier) continue
    const current = groups.get(identifier) || { echantillon: identifier, rapport: '', laboratoire: '', matrice: '', apparence: '', couleur: '' }
    const report = (item.original?.conditions || []).find((condition) => fold(condition?.libelle) === 'date du rapport')
    const laboratory = (item.original?.conditions || []).find((condition) => /laboratoire/.test(fold(condition?.libelle)))
    if (report?.valeur) current.rapport = String(report.valeur)
    if (laboratory?.valeur) current.laboratoire = String(laboratory.valeur)
    current[label] = originalValue(item)
    groups.set(identifier, current)
  }
  return [...groups.values()]
}

function ftaePlace(item) {
  const label = fold(item?.original?.libelle || item?.libelle || '')
  const value = fold(item?.original?.valeur_texte || '')
  if (!label) return ''
  if (['matrice', 'apparence', 'couleur'].includes(label) && sampleCondition(item)) return 'echantillon'
  if (/amiante|hap\b|hydrocarbure/.test(label)) return 'environnement'
  if (/element etranger|elements etrangers/.test(label)) return 'etrangers'
  if (/penetrabil|bille et anneau|\btba\b|^pene\b/.test(label)) return 'liantCaracteristiques'
  if (/categorie/.test(label) || /^f\d|^tl\d|^b\d|^g\d|^r\d|code a\b|code b\b|ang \d|granularite/.test(label) || /^(f|tl|b|g|r)\d/.test(value)) return 'classification'
  if (/teneur en liant|^tl\b|^tl%/.test(label)) return 'liant'
  if (/masse volumique|\bmvr|\bmva\b|\brhop\b/.test(label)) return 'masses'
  if (/\bla\b|\bmde\b|\bm de\b|\bpsv\b|angularit|aplatissement|surfaces casse|ecoulement des sables|\becs\b/.test(label)) return 'granulats'
  if (/couche de roulement|couche de liaison|couche d.assise|taux d.incorporation/.test(label)) return 'emploi'
  if (/periode de constitution|periode de prelevement|mode d.elaboration|presence de polymere|presence d.additif|^protection\b/.test(label)) return 'constitution'
  if (/codification|societe|^producteur$|^client$|site de stockage|quantite|type de stock|caractere recycle/.test(label)) return 'identification'
  if (/^prelevement$|^echantillon$|tonnage/.test(label)) return 'mesures'
  return ''
}

export function pendingLabels(contenu) {
  const labels = []
  for (const item of contenu?.resultats || []) {
    if (blocksVerification(item)) labels.push(item.original?.libelle || item.cle)
  }
  for (const series of contenu?.series || []) {
    if ((series.points || []).some((point) => blocksVerification(point))) {
      labels.push(series.original?.libelle || 'Série')
    }
  }
  labels.push(...contextConflicts(contenu))
  return labels
}

function sieveValue(point, axis) {
  const raw = point?.corrige?.coordonnees?.[axis] ?? point?.original?.coordonnees?.[axis]
  const value = Number(String(raw ?? '').replace(',', '.'))
  return value > 0 ? value : null
}

function passingValue(point) {
  if (isAbsent(point)) return null
  const corrected = point?.corrige && Object.prototype.hasOwnProperty.call(point.corrige, 'valeur') ? point.corrige.valeur : undefined
  const raw = corrected !== undefined && corrected !== '' ? corrected : point?.original?.valeur
  if (raw === null || raw === undefined || raw === '') return null
  const value = Number(String(raw).replace(',', '.'))
  return Number.isFinite(value) ? value : null
}

function columnName(point, axis) {
  const coordinates = { ...(point?.original?.coordonnees || {}), ...(point?.corrige?.coordonnees || {}) }
  if (coordinates.colonne != null && String(coordinates.colonne).trim() !== '') return String(coordinates.colonne).trim()
  const extra = Object.keys(coordinates).find((key) => key !== axis && fold(key) !== 'tamis')
  if (extra && coordinates[extra] != null && String(coordinates[extra]).trim() !== '') return String(coordinates[extra]).trim()
  const label = String(point?.original?.libelle || '').trim()
  if (label && !/^\d+([.,]\d+)?$/.test(label)) return label
  return ''
}

function columnKind(label) {
  const raw = String(label || '').trim()
  if (raw === '%' || raw === '% passant') return 'principale'
  const text = fold(label)
  if (text === 'formule' || text === 'melange' || text === 'formule finale' || text.includes('passant')) return 'principale'
  if (/^\d+\s*\/\s*\d+$/.test(String(label || '').trim())) return 'constituant'
  return 'inconnu'
}

export function granulometryModel(points, axis = 'tamis', chosen = '') {
  const groups = new Map()
  for (const point of points || []) {
    const x = sieveValue(point, axis)
    if (!x) continue
    const label = columnName(point, axis)
    const bucket = groups.get(label) || { id: label, label: label || 'Courbe', kind: columnKind(label), curveRole: passingCurveRole(label), cells: [] }
    bucket.cells.push({ point, x, y: passingValue(point) })
    groups.set(label, bucket)
  }
  const columns = [...groups.values()]
  const aggregate = columns.some((column) => column.curveRole)
  const valued = columns.filter((column) => column.cells.some((cell) => cell.y != null) && (!aggregate || column.curveRole !== 'hors_courbe'))
  const named = valued.filter((column) => column.kind === 'principale')
  const mean = aggregate ? valued.find((column) => column.curveRole === 'statistique' && markerIncludesMean(column.label)) : null
  let principalId = ''
  let uncertain = false
  if (chosen && valued.some((column) => column.id === chosen)) principalId = chosen
  else if (mean) principalId = mean.id
  else if (named.length === 1) principalId = named[0].id
  else if (valued.length === 1) principalId = valued[0].id
  else if (valued.length > 1) uncertain = true
  return { columns, valued, principalId, uncertain, aggregate }
}

function curveSemanticRole(column, principalId) {
  if (column.curveRole === 'hors_courbe') return 'hors_courbe'
  if (column.curveRole === 'limite') return 'limite'
  if (column.curveRole === 'statistique') return 'statistique'
  if (column.id === principalId) return 'principale'
  return 'constituant'
}

function markerIncludesMean(label) {
  return passingCurveRole(label) === 'statistique' && /moyenne/i.test(String(label || '').normalize('NFD').replace(/[\u0300-\u036f]/g, ''))
}

function readableTicks(ticks) {
  const kept = []
  for (const tick of ticks) {
    if (!kept.length || tick.px - kept[kept.length - 1].px >= 36) kept.push(tick)
  }
  const last = ticks[ticks.length - 1]
  if (last && kept[kept.length - 1] !== last && last.px - kept[kept.length - 1].px >= 18) kept.push(last)
  return kept
}

export function granulometryLayout(points, axis = 'tamis', chosen = '') {
  const model = granulometryModel(points, axis, chosen)
  const known = model.valued.flatMap((column) => column.cells.filter((cell) => cell.y != null).map((cell) => ({ ...cell, id: column.id })))
  if (known.length < 2) return null
  const minX = Math.min(...known.map((item) => item.x))
  const maxX = Math.max(...known.map((item) => item.x))
  const width = 760
  const height = 420
  const left = 58
  const right = 28
  const top = 24
  const bottom = 54
  const plotW = width - left - right
  const plotH = height - top - bottom
  const logMin = Math.log10(minX)
  const logMax = Math.log10(maxX)
  const px = (value) => left + ((Math.log10(value) - logMin) / (logMax - logMin || 1)) * plotW
  const py = (value) => top + ((100 - value) / 100) * plotH
  const place = (cells) => cells
    .filter((cell) => cell.y != null)
    .map((cell) => ({ x: cell.x, y: Math.min(100, Math.max(0, cell.y)), px: px(cell.x), py: py(cell.y) }))
    .sort((leftItem, rightItem) => leftItem.x - rightItem.x)
  const curves = model.valued.map((column) => ({
    id: column.id,
    label: displayCurveLabel(column, model.principalId),
    role: curveSemanticRole(column, model.principalId),
    family: column.curveRole === 'limite' || column.curveRole === 'statistique' ? column.curveRole : '',
    samples: place(column.cells),
  }))
  const principal = curves.find((curve) => curve.id === model.principalId) || null
  const ticksX = [0.063, 0.125, 0.25, 0.5, 1, 2, 4, 6.3, 8, 10, 12.5, 14, 16, 20, 31.5, 40, 50, 63, 80]
    .filter((value) => value >= minX * 0.999 && value <= maxX * 1.001)
  const sieves = [...new Set(model.columns.flatMap((column) => column.cells.map((cell) => cell.x)))].sort((leftItem, rightItem) => rightItem - leftItem)
  return {
    logarithmic: true,
    width,
    height,
    principalId: model.principalId,
    uncertain: model.uncertain,
    samples: principal ? principal.samples : [],
    curves,
    table: {
      sieves,
      columns: model.columns.map((column) => ({
        id: column.id,
        label: displayCurveLabel(column, model.principalId),
        role: curveSemanticRole(column, model.principalId),
        family: column.curveRole === 'limite' || column.curveRole === 'statistique' ? column.curveRole : '',
      })),
      rows: sieves.map((sieve) => ({
        sieve,
        cells: Object.fromEntries(model.columns.map((column) => {
          const cell = column.cells.find((item) => item.x === sieve)
          return [column.id, { cle: cell?.point?.cle || '', y: cell ? cell.y : null, absent: !cell || cell.y == null }]
        })),
      })),
    },
    left,
    right,
    top,
    bottom,
    ticksX: readableTicks(ticksX.map((value) => ({ value, px: px(value) }))),
    ticksY: [0, 20, 40, 60, 80, 100].map((value) => ({ value, py: py(value) })),
    ticksYMinor: [10, 30, 50, 70, 90].map((value) => ({ value, py: py(value) })),
  }
}

function displayCurveLabel(column, principalId) {
  if (column.id !== principalId || column.curveRole === 'limite' || column.curveRole === 'statistique') return column.label
  const text = fold(column.label)
  if (!text || text === 'courbe' || /melange|formule|passant/.test(text)) return 'Courbe de formulation'
  return column.label
}

export function unitRecognized(symbol) {
  const key = String(symbol || '').trim().toLowerCase().replace(/²/g, '2').replace(/³/g, '3').replace(/[µμ]/g, 'u').replace(/\s+/g, '')
  if (!key || key === '-' || key === '—') return true
  const known = new Set(['%', 'mg/m3', 't/m3', 'tm3', 'm2/kg', 'kpa', 'mpa', '°c', 'c', 'cm', 'udef', 'g/cm3', 's'])
  if (known.has(key) || known.has(key.replace('°', ''))) return true
  return key.startsWith('%')
}

function warningSubject(warning) {
  const parameter = String(warning).match(/^Paramètre non catalogué : (.+)\.$/)
  if (parameter) return { kind: 'parametre', label: parameter[1] }
  const unit = String(warning).match(/^Unité non cataloguée : (.+)\.$/)
  if (unit) return { kind: 'unite', label: unit[1] }
  const family = String(warning).match(/^Famille non cataloguée : (.+)\.$/)
  if (family) return { kind: 'famille', label: family[1] }
  return null
}

export function sourceReport(contenu, parameters = []) {
  const correspondances = []
  const exigences = []
  const absentes = []
  for (const item of contenu?.resultats || []) {
    const label = item.original?.libelle || item.cle
    if (item.section === 'documentaire' || item.section === 'condition' || item.section === 'applicabilite' || isDocumentary(item.original?.libelle) || documentaryPlacement(item)) continue
    if ((item.resolution || 'attente') !== 'attente') continue
    if (isAbsent(item) && !isRequirement(item)) {
      absentes.push(label)
      continue
    }
    if (isRequirement(item)) {
      exigences.push(label)
      continue
    }
    if (isConditionRow(item)) continue
    correspondances.push(label)
  }
  const counts = new Map()
  let retired = 0
  for (const warning of contenu?.avertissements || []) {
    const subject = warningSubject(warning)
    const recognized = subject?.kind === 'parametre' && (
      isDocumentary(subject.label)
      || (contenu?.resultats || []).some((item) => item.original?.libelle === subject.label && (item.resolution || 'attente') !== 'attente')
      || (contenu?.resultats || []).some((item) => item.original?.libelle === subject.label && parameterSuggestion(item, parameters).code)
      || (contenu?.resultats || []).some((item) => item.original?.libelle === subject.label && (documentaryPlacement(item) || aggregateSuggestion(subject.label)))
      || (contenu?.resultats || []).some((item) => item.original?.libelle === subject.label && ['classification', 'contact', 'formulation', 'liant-grade', 'liant', 'formule', 'restriction'].includes(technicalRole(item)))
      || (contenu?.resultats || []).some((item) => item.original?.libelle === subject.label && item.section === 'documentaire')
      || !(contenu?.resultats || []).some((item) => item.original?.libelle === subject.label)
    )
    const unit = subject?.kind === 'unite' && unitRecognized(subject.label)
    const family = subject?.kind === 'famille' && contenu?.famille?.statut === 'valide'
    if (recognized || unit || family) {
      retired += 1
      continue
    }
    counts.set(warning, (counts.get(warning) || 0) + 1)
  }
  const blocking = []
  if (contenu?.famille?.statut !== 'valide') blocking.push('Classification à valider')
  const situation = contenu?._situation || {}
  const confirmation = contenu?.produit?.confirmation || ''
  if (situation.type === 'identique' && confirmation !== 'identique') blocking.push('Document déjà publié à confirmer')
  if (situation.type === 'revision' && !['revision', 'distincte'].includes(confirmation)) blocking.push('Révision potentielle à confirmer')
  for (const item of untreatedContradictions(contenu)) {
    blocking.push(item.sujet ? `${item.sujet}${item.detail ? ` — ${item.detail}` : ''}` : 'Divergence documentaire à traiter')
  }
  return {
    correspondances,
    exigences,
    absentes,
    contradictions: contenu?.contradictions || [],
    historiques: [...counts.entries()].map(([message, count]) => ({ message, count })),
    historiquesConserves: (contenu?.avertissements || []).length,
    historiquesRetires: retired,
    bloquants: blocking,
  }
}

function foldedName(value) {
  return String(value || '').toLowerCase().replace(/\s+/g, ' ').trim()
}

export function certainPair(name, organisations = [], sites = []) {
  const key = foldedName(name)
  if (!key) return null
  const candidates = []
  for (const org of organisations) {
    const orgKey = foldedName(org.nom || org.libelle)
    if (orgKey && (key === orgKey || key.startsWith(`${orgKey} `))) {
      candidates.push({ length: orgKey.length, org, remainder: key.slice(orgKey.length).trim() })
    }
  }
  if (!candidates.length) return null
  const best = Math.max(...candidates.map((item) => item.length))
  const same = candidates.filter((item) => item.length === best)
  if (same.length !== 1) return null
  const { org, remainder } = same[0]
  if (!remainder) return { organisation: org, site: null }
  const siteMatches = sites.filter((site) => foldedName(site.nom) === remainder)
  if (siteMatches.length !== 1) return { organisation: org, site: null }
  return { organisation: org, site: siteMatches[0] }
}

export function attachmentIssues(contenu, organisations = [], sites = []) {
  const issues = []
  for (const actor of contenu?.acteurs || []) {
    const name = String(actor?.nom || '').trim()
    const action = actor?.action || 'attente'
    if (!name || action === 'ecarter') continue
    if (actor.role === 'site') {
      if (actor.site_id) continue
      if (certainPair(name, organisations, sites)?.site) continue
      const count = sites.filter((site) => foldedName(site.nom) === foldedName(name)).length
      if (count === 1) continue
      issues.push(count > 1
        ? `Le site « ${name} » correspond à plusieurs sites. Choisissez-le. Aucun doublon n'est créé.`
        : `Le site « ${name} » n'est pas rattaché. Sélectionnez un site existant ou créez-le.`)
    } else if (actor.role === 'fabricant' || actor.role === 'fournisseur') {
      if (actor.organisation_id) continue
      if (action === 'creer') continue
      if (certainPair(name, organisations, sites)?.organisation) continue
      const count = organisations.filter((item) => foldedName(item.nom || item.libelle) === foldedName(name)).length
      if (count === 1) continue
      issues.push(count > 1
        ? `Le ${actor.role} « ${name} » correspond à plusieurs organisations. Choisissez l'organisation. Aucun doublon n'est créé.`
        : `Le ${actor.role} « ${name} » n'est pas rattaché à une organisation. Sélectionnez-la ou créez-la. Le site n'est pas une organisation.`)
    }
  }
  return issues
}

export function activeProblems(contenu) {
  const report = sourceReport(contenu)
  return [...report.bloquants, ...contextConflicts(contenu)]
}
