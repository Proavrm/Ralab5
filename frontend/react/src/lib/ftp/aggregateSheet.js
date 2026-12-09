// Restitution générique des FTP de granulats.
// Aucune référence produit n'est codée ici.
//
// Périodes documentaires.
// Le modèle actuel conserve la date d'émission, l'engagement du producteur
// et le contrôle de fabrication comme des résultats textuels distincts.
// Ces textes ne sont pas interchangeables et ne sont pas recalculés.
// Aucune colonne de validité structurée n'existe encore. Une FTP dont
// l'engagement est dépassé reste consultable et exploitable.
// Une évolution ultérieure, non créée et non appliquée ici, ajouterait
// sur la révision ou la version publiée des dates séparées :
// date_emission, engagement_debut, engagement_fin,
// controle_fabrication_debut, controle_fabrication_fin,
// controle_echeance.
// La date d'émission ne se déduit pas d'une période d'engagement
// ou de contrôle. Les périodes statistiques des autres caractéristiques
// resteraient portées par leur série. Une échéance dépassée ne retire
// pas la consultation historique.

function fold(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[°º]/g, ' ')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
}

function specifiedText(item) {
  const original = item?.original || {}
  if (original.presence === 'absente') return 'Absente'
  if (original.presence === 'inconnue') return 'Inconnue'
  const operator = {
    egal: '=',
    superieur: '>',
    superieur_egal: '≥',
    inferieur: '<',
    inferieur_egal: '≤',
    intervalle: '',
  }[original.operateur] || ''
  let value = ''
  if (original.type_donnee === 'intervalle' || original.operateur === 'intervalle') {
    value = `${original.valeur_min ?? ''} – ${original.valeur_max ?? ''}`.trim()
  } else if (original.valeur_texte) value = String(original.valeur_texte)
  else if (original.valeur !== undefined && original.valeur !== null && original.valeur !== '') value = String(original.valeur)
  if (!value) return ''
  const shown = operator && !value.startsWith(operator) ? `${operator} ${value}` : value
  const unit = String(original.unite_originale || '').trim()
  if (unit && unit !== '%' && !shown.endsWith(unit)) return `${shown} ${unit}`
  return shown
}

export function marker(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[≤≥]/g, ' ')
    .toLowerCase()
    .replace(/\s+/g, ' ')
    .trim()
}

export function documentaryPlacement(item) {
  const label = fold(item?.original?.libelle || item?.libelle || '')
  if (!label) return ''
  if (/^nature petrographique$|^origine du materiau$|^lieu de prelevement$/.test(label)) return 'identification'
  if (/^domaine d emploi$/.test(label)) return 'domaine'
  if (/^classification$|^code a ang|^article\b|^reference nf|^nf p\b|^granularite$/.test(label)) {
    return 'classification-documentaire'
  }
  if (/^date d emission$|^date emission$|engagement du producteur|controle de fabrication/.test(label)) return 'periode'
  if ((/^version\b|^indice\b/.test(label)) && !/formulation/.test(label)) return 'documentaire'
  return ''
}

export function periodKind(item) {
  const label = fold(item?.original?.libelle || item?.libelle || '')
  if (/emission/.test(label)) return 'emission'
  if (/engagement/.test(label)) return 'engagement'
  if (/controle/.test(label)) return 'controle'
  return 'statistique'
}

export const PERIOD_LABEL = {
  emission: "Date d'émission",
  engagement: 'Engagement du producteur',
  controle: 'Contrôle de fabrication',
  statistique: 'Période statistique',
}

const AGGREGATE_LABEL = {
  friabilite_sable: 'Friabilité des sables',
  module_finesse: 'Module de finesse',
  masse_volumique_presechee: 'Masse volumique préséchée',
  angularite: 'Angularité',
}

export function aggregateSymbol(label) {
  const raw = String(label || '')
  const text = fold(raw)
  if (/pré\s*séch|pre\s*sech|ρ\s*p|rhop|\brho\s*p\b/i.test(raw) || text.includes('presech')) {
    if (/\bmvrg\b|\bmva\b|masse volumique reelle|masse volumique apparente/.test(text)) return ''
    return 'masse_volumique_presechee'
  }
  if (/\bmvrg\b|\bmva\b|masse volumique reelle|masse volumique apparente/.test(text)) return ''
  if (/\bfriabil|\bfs\b/.test(text)) return 'friabilite_sable'
  if (/module de finesse|\bfm\b/.test(text)) return 'module_finesse'
  if (/\becs\b|ecoulement des sables|\bangularit/.test(text)) return 'angularite'
  return ''
}

export function aggregateSuggestion(label, parameters = []) {
  const code = aggregateSymbol(label)
  if (!code) return null
  const known = (parameters || []).find((parameter) => parameter.code === code)
  return { code, libelle: known?.libelle || AGGREGATE_LABEL[code], ambiguous: false }
}

export function passingCurveRole(label) {
  const text = marker(label)
  if (!text) return ''
  if (/ecart[- ]type/.test(text) || text === 'u' || /nombre de valeurs|nb de valeurs|nb valeurs/.test(text)) return 'hors_courbe'
  if (/(^| )vss\+u$|(^| )vss$|(^| )vsi-u$|(^| )vsi$|valeurs specifiees|valeurs limites/.test(text)) return 'limite'
  if (/moyenne|xf\+|xf-|maximum|minimum|^maxi$|^mini$/.test(text)) return 'statistique'
  return ''
}

const NORMATIVE_COLUMNS = [
  { label: 'Vss+u', test: (text) => /(^| )vss\+u$/.test(text) },
  { label: 'Vss', test: (text) => /(^| )vss$/.test(text) },
  { label: 'Vsi', test: (text) => /(^| )vsi$/.test(text) },
  { label: 'Vsi-u', test: (text) => /(^| )vsi-u$/.test(text) },
  { label: 'Écart-type maximal', test: (text) => /ecart[- ]type/.test(text) && /max/.test(text) },
  { label: 'U', test: (text) => text === 'u' },
]

const STATISTIC_COLUMNS = [
  { label: 'Maximum', test: (text) => text === 'maximum' || text === 'maxi' },
  { label: 'Xf+1,25sf', test: (text) => /xf\+/.test(text) },
  { label: 'Moyenne Xf', test: (text) => /moyenne/.test(text) },
  { label: 'Xf-1,25sf', test: (text) => /xf-/.test(text) },
  { label: 'Minimum', test: (text) => text === 'minimum' || text === 'mini' },
  { label: 'Écart-type sf', test: (text) => /ecart[- ]type/.test(text) },
  { label: 'Nombre de valeurs', test: (text) => /nombre de valeurs|nb de valeurs|nb valeurs/.test(text) },
]

function columnRank(label, vocabulary) {
  const text = marker(label)
  const index = vocabulary.findIndex((item) => item.test(text))
  return index === -1 ? vocabulary.length : index
}

function coordinate(point, axis) {
  const value = point?.corrige?.coordonnees?.[axis] ?? point?.original?.coordonnees?.[axis]
  return value === null || value === undefined ? '' : String(value).trim()
}

export function cellText(point) {
  if (!point || point.resolution === 'ecarte') return ''
  const presence = point.original?.presence || point.presence || ''
  if (presence === 'absente' || presence === 'inconnue') return ''
  const corrected = point.corrige && Object.prototype.hasOwnProperty.call(point.corrige, 'valeur') ? point.corrige.valeur : undefined
  const value = corrected !== undefined && corrected !== '' ? corrected : point.original?.valeur
  if (value === 0 || value === '0') return '0'
  if (value === null || value === undefined || value === '') {
    const text = point.original?.valeur_texte
    return text ? String(text) : ''
  }
  return String(value)
}

export function matrixTable(series) {
  const axes = series?.original?.axes || []
  if (axes.length < 2) return null
  const rowAxis = axes[0].nom
  const columnAxis = axes[1].nom
  const points = (series?.points || []).filter((point) => point?.resolution !== 'ecarte')
  if (!points.length) return null
  const columnLabels = []
  const rowLabels = []
  const cells = new Map()
  for (const point of points) {
    const row = coordinate(point, rowAxis)
    const column = coordinate(point, columnAxis) || point.original?.libelle || ''
    if (!columnLabels.includes(column)) columnLabels.push(column)
    if (!rowLabels.includes(row)) rowLabels.push(row)
    const key = `${row}||${column}`
    if (!cells.has(key)) cells.set(key, point)
  }
  const vocabulary = columnLabels.some((label) => NORMATIVE_COLUMNS.some((item) => item.test(marker(label))))
    ? NORMATIVE_COLUMNS
    : columnLabels.some((label) => STATISTIC_COLUMNS.some((item) => item.test(marker(label))))
      ? STATISTIC_COLUMNS
      : null
  const columns = vocabulary
    ? [...columnLabels].sort((left, right) => columnRank(left, vocabulary) - columnRank(right, vocabulary) || columnLabels.indexOf(left) - columnLabels.indexOf(right))
    : columnLabels
  return {
    rowAxis: rowAxis || 'Ligne',
    columnAxis: columnAxis || 'Colonne',
    columns,
    rows: rowLabels.map((label) => ({
      label,
      cells: Object.fromEntries(columns.map((column) => [column, cellText(cells.get(`${label}||${column}`))])),
    })),
  }
}

function statisticKey(label) {
  const text = marker(label)
  if (/moyenne/.test(text)) return 'moyenne'
  if (text === 'maximum' || text === 'maxi') return 'maximum'
  if (text === 'minimum' || text === 'mini') return 'minimum'
  if (/nombre de valeurs|nb de valeurs|nb valeurs/.test(text)) return 'effectif'
  return ''
}

function samplingDate(point) {
  const conditions = point?.original?.conditions || []
  const found = conditions.find((condition) => /date|prlvt|prelev/.test(fold(condition?.libelle)))
  return found ? String(found.valeur || '').trim() : ''
}

export function characteristicTable(series, resultats = []) {
  const axes = series?.original?.axes || []
  const names = axes.map((axis) => fold(axis.nom))
  if (!names.includes('essai') || !names.some((name) => name.includes('statistique'))) return null
  const essaiAxis = axes.find((axis) => fold(axis.nom) === 'essai')?.nom || 'essai'
  const statAxis = axes.find((axis) => fold(axis.nom).includes('statistique'))?.nom || 'statistique'
  const rows = new Map()
  for (const point of series.points || []) {
    if (point?.resolution === 'ecarte') continue
    const symbol = coordinate(point, essaiAxis) || point.original?.libelle || ''
    if (!symbol) continue
    const row = rows.get(symbol) || {
      caracteristique: point.original?.methode || point.original?.libelle || symbol,
      symbole: symbol,
      specifiee: '',
      moyenne: '',
      maximum: '',
      minimum: '',
      effectif: '',
      unite: '',
      date: '',
      contexte: series.original?.libelle || '',
    }
    const key = statisticKey(coordinate(point, statAxis) || point.original?.libelle)
    const text = cellText(point)
    if (key && row[key] === '') row[key] = text
    if (!row.unite && point.original?.unite_originale) row.unite = point.original.unite_originale
    if (!row.date) row.date = samplingDate(point)
    rows.set(symbol, row)
  }
  for (const row of rows.values()) {
    const specified = (resultats || []).find((item) => {
      const nature = item?.original?.nature || item?.nature
      if (nature !== 'exigence' && nature !== 'minimale' && nature !== 'maximale') return false
      const label = `${item?.original?.libelle || ''} ${item?.libelle || ''}`
      return marker(label).split(' ').includes(marker(row.symbole))
    })
    if (specified) row.specifiee = specifiedText(specified)
  }
  if (!rows.size) return null
  return {
    contexte: series.original?.libelle || '',
    rows: [...rows.values()],
  }
}

export function dedupeOrganisations(rows) {
  const source = rows || []
  const seen = new Set()
  const kept = []
  for (const row of source) {
    const name = fold(row?.name)
    const role = fold(row?.role)
    if (!name) continue
    const key = `${role}|${name}`
    if (seen.has(key)) continue
    const repeatedByDocument = row?.provenance === 'Catalogue de production'
      && source.some((other) => other?.provenance === 'FTP originale' && fold(other.name) === name)
    if (repeatedByDocument) continue
    seen.add(key)
    kept.push(row)
  }
  return kept
}

export const AGGREGATE_TYPES = {
  sables: [
    { code: 'roule', libelle: 'Roulé' },
    { code: 'concasse', libelle: 'Concassé' },
    { code: 'mixte', libelle: 'Mixte' },
  ],
  gravillons: [
    { code: 'roule', libelle: 'Roulé' },
    { code: 'concasse', libelle: 'Concassé' },
    { code: 'mixte', libelle: 'Mixte' },
  ],
  graves: [
    { code: 'naturelle', libelle: 'Naturelle' },
    { code: 'concasse', libelle: 'Concassée' },
    { code: 'recomposee', libelle: 'Recomposée' },
  ],
  fillers: [
    { code: 'calcaire', libelle: 'Calcaire' },
    { code: 'siliceux', libelle: 'Siliceux' },
  ],
}

export function suggestedAggregateType(designation, category) {
  const types = AGGREGATE_TYPES[category] || []
  const tokens = new Set(fold(designation).split(' ').filter(Boolean))
  const hits = types.filter((type) => tokens.has(fold(type.libelle)))
  return hits.length === 1 ? hits[0].code : ''
}

export function plainValue(item) {
  const original = item?.original || {}
  if (original.valeur_texte) return String(original.valeur_texte)
  if (original.valeur !== undefined && original.valeur !== null && original.valeur !== '') return String(original.valeur)
  return ''
}

export function documentaryClassification(items = [], series = []) {
  const facts = {
    norme: '',
    article: '',
    code: '',
    angularite: '',
    granularite: '',
    libelle_original: '',
  }
  for (const item of items || []) {
    const label = fold(item?.original?.libelle || item?.libelle)
    const value = plainValue(item)
    if (label === 'classification' || label.startsWith('code ')) {
      facts.libelle_original = value
      const match = value.match(/^code\s+([a-z0-9]+)\s+ang\s*(\d+)\b/i)
      if (match) {
        facts.code = match[1]
        facts.angularite = `Ang ${match[2]}`
      }
    }
    if (label === 'article' || label.startsWith('article ')) {
      const number = value.match(/(\d+)/)
      facts.article = number ? number[1] : value
    }
    if (label === 'granularite') facts.granularite = value
    if (label.startsWith('reference nf') || label.startsWith('nf p')) facts.norme = value
  }
  if (!facts.norme) {
    const norms = new Set()
    for (const entry of series || []) {
      const own = String(entry?.original?.norme || '').trim()
      if (own) norms.add(own)
      for (const point of entry?.points || []) {
        const norme = String(point?.original?.norme || '').trim()
        if (norme) norms.add(norme)
      }
    }
    if (norms.size === 1) facts.norme = [...norms][0]
  }
  return facts
}

export function fuseauGroup(label) {
  const text = marker(label)
  if (!text) return ''
  if (/vss\+u|vsi-u/.test(text)) return 'tolerance'
  if (/(^| )vss$|(^| )vsi$/.test(text)) return 'specification'
  if (/xf\+|xf-/.test(text)) return 'fabrication'
  if (/moyenne/.test(text)) return 'moyenne'
  if (text === 'maximum' || text === 'minimum' || text === 'maxi' || text === 'mini') return 'enveloppe'
  return ''
}

const FUSEAUX = [
  { id: 'specification', label: 'Fuseau de spécification', detail: 'Vsi et Vss' },
  { id: 'tolerance', label: 'Fuseau de tolérance', detail: 'Vsi-u et Vss+u' },
  { id: 'fabrication', label: 'Fuseau de fabrication', detail: 'Xf-1,25sf et Xf+1,25sf' },
  { id: 'moyenne', label: 'Moyenne Xf', detail: 'Courbe moyenne' },
  { id: 'enveloppe', label: 'Minimum et maximum observés', detail: 'Enveloppe des valeurs observées' },
]

function partKey(label) {
  const text = fold(label)
  if (text.includes('normative')) return 'normative'
  if (text.includes('informative')) return 'informative'
  return ''
}

function columnOf(point) {
  const coordinates = point?.original?.coordonnees || {}
  return String(coordinates.indicateur || coordinates.statistique || coordinates.colonne || '').trim()
}

function isFines(point) {
  const coordinates = point?.original?.coordonnees || {}
  const characteristic = fold(coordinates.caracteristique || coordinates.essai)
  const label = fold(point?.original?.libelle)
  return characteristic === 'f' || label === 'fines' || label.startsWith('fines ')
}

export function combinedAggregateLayout(seriesList = [], layoutOf) {
  if (typeof layoutOf !== 'function') return null
  const granulometry = (seriesList || []).filter((series) => series?.original?.famille_serie === 'granulometrie')
  if (!granulometry.length) return null
  const points = []
  for (const series of granulometry) {
    points.push(...(series.points || []))
    const part = partKey(series?.original?.libelle)
    if (!part) continue
    for (const companion of seriesList) {
      if (companion === series || partKey(companion?.original?.libelle) !== part) continue
      for (const point of companion.points || []) {
        if (!isFines(point) || point?.resolution === 'ecarte') continue
        const column = columnOf(point)
        if (!column || passingCurveRole(column) === 'hors_courbe' || !fuseauGroup(column)) continue
        const present = (series.points || []).some((item) => {
          const sieve = Number(String(item?.original?.coordonnees?.tamis ?? '').replace(',', '.'))
          return sieve === 0.063 && columnOf(item) === column
        })
        if (present) continue
        const value = point?.original?.valeur
        if (value === null || value === undefined || value === '' || point?.original?.presence === 'absente') continue
        points.push({
          cle: `fines-${part}-${column}`,
          resolution: point.resolution || 'attente',
          original: {
            ...point.original,
            rattachement: 'fines',
            coordonnees: { tamis: 0.063, [point.original?.coordonnees?.statistique ? 'statistique' : 'indicateur']: column },
          },
        })
      }
    }
  }
  if (!points.some((point) => fuseauGroup(columnOf(point)))) return null
  const layout = layoutOf(points, 'tamis')
  if (!layout) return null
  const curves = (layout.curves || []).map((curve) => {
    const groupe = fuseauGroup(curve.label)
    const text = marker(curve.label)
    const continu = /fuseau/.test(text)
    const trace = !continu && (groupe === 'specification' || groupe === 'tolerance') ? 'marqueur' : 'courbe'
    return { ...curve, groupe, trace }
  }).filter((curve) => curve.groupe)
  return {
    ...layout,
    mode: 'granulats',
    principalId: '',
    uncertain: false,
    curves,
    table: null,
    groupes: FUSEAUX.filter((group) => curves.some((curve) => curve.groupe === group.id)),
  }
}

export function exportBaseName({ organisation = '', reference = '', now = new Date() } = {}) {
  const token = (value, fallback) => {
    const text = String(value || '')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/[^a-zA-Z0-9]+/g, '_')
      .replace(/^_+|_+$/g, '')
    return text || fallback
  }
  const pad = (value) => String(value).padStart(2, '0')
  const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`
  return `RaLab5_FTP_Verification_${token(organisation, 'Document')}_${token(reference, 'SansReference')}_${stamp}`
}
