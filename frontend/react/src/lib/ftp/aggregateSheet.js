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
    egal: '',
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
  if (/^classification$|^code a ang|^code b\b|^article\b|^reference nf|^nf p\b|^granularite$|^designation normative$|^norme produit$/.test(label)) {
    return 'classification-documentaire'
  }
  if (/^agrement\b|^certification\b/.test(label)) return 'documentaire'
  if (/^signataire|^signe par|^redacteur|^redige par/.test(label)) return 'signataire'
  if (periodKind(item)) return 'periode'
  if ((/^version\b|^indice\b/.test(label)) && !/formulation/.test(label)) return 'documentaire'
  return ''
}

export function periodKind(item) {
  const label = fold(item?.original?.libelle || item?.libelle || '')
  if (!label) return ''
  if (/fin de validite|date de fin de validite|echeance de validite|validite jusqu/.test(label)) return 'validite'
  if (/date d emission|^date emission|date emission/.test(label)) return 'emission'
  if (/engagement du producteur|debut d engagement|fin d engagement/.test(label)) return 'engagement'
  if (/controle de fabrication|periode de controle/.test(label)) return 'controle'
  if (/periode de prelevement/.test(label)) return 'prelevement'
  if (/periode de constitution|constitution du stock/.test(label)) return 'constitution'
  return ''
}

export function documentedBounds(text) {
  const value = String(text || '').replace(/\s+/g, ' ').trim()
  const ranged = value.match(/^(?:du\s+)?(.+?)\s+au\s+(.+)$/i)
  if (!ranged) return { debut: '', fin: '' }
  return { debut: ranged[1].trim(), fin: ranged[2].trim() }
}

export const PERIOD_LABEL = {
  emission: "Date d'émission",
  engagement: 'Engagement du producteur',
  controle: 'Contrôle de fabrication',
  prelevement: 'Période de prélèvements',
  constitution: 'Période de constitution du stock',
  validite: 'Fin de validité indiquée',
}

const AGGREGATE_LABEL = {
  friabilite_sable: 'Friabilité des sables',
  module_finesse: 'Module de finesse',
  masse_volumique_presechee: 'Masse volumique préséchée',
  angularite: 'Angularité',
  los_angeles: 'Coefficient Los Angeles',
  micro_deval: 'Coefficient micro-Deval',
  los_angeles_micro_deval: 'LA + MDE',
  psv: 'Polished Stone Value',
  coefficient_aplatissement: "Coefficient d'aplatissement",
  absorption_eau: "Absorption d'eau",
  teneur_fines: 'Teneur en fines',
  bleu_methylene: 'Bleu de méthylène MB',
  bleu_methylene_fines: 'Bleu de méthylène des fines MBf',
  valeur_bleu: 'Valeur au bleu de méthylène',
  surfaces_cassees: 'Pourcentage de surfaces cassées',
  categorie_surfaces_cassees: 'Catégorie de surfaces cassées',
  granulometrie: 'Granulométrie',
}

export function aggregateSymbol(label) {
  const raw = String(label || '')
  const text = fold(raw)
  if (/gel/.test(text) && /wa\s*24|absorption/.test(text)) return ''
  if (/pré\s*séch|pre\s*sech|ρ\s*p|rhop|\brho\s*p\b/i.test(raw) || text.includes('presech')) {
    if (/\bmvrg\b|\bmva\b|masse volumique reelle|masse volumique apparente/.test(text)) return ''
    return 'masse_volumique_presechee'
  }
  if (/\bmvrg\b|\bmva\b|masse volumique reelle|masse volumique apparente/.test(text)) return ''
  if (/la\s*\+\s*mde|la\s+mde|lamde|los angeles\s*\+\s*micro/.test(text) || /LA\s*\+\s*MDE/.test(raw)) return 'los_angeles_micro_deval'
  if (/los angeles/.test(text) || text === 'la' || /\bLA\b/.test(raw)) return 'los_angeles'
  if (/micro[-\s]?deval/.test(text) || text === 'mde' || text === 'm de' || /\bMDE\b|\bM\s+DE\b/.test(raw)) return 'micro_deval'
  if (/polished stone|polissage accelere/.test(text) || text === 'psv' || /\bPSV\b/.test(raw)) return 'psv'
  if (/aplatissement/.test(text) || text === 'fi' || /\bFI\b/.test(raw)) return 'coefficient_aplatissement'
  if (/surfaces cassees/.test(text)) return 'surfaces_cassees'
  if (text === 'ctc' || text === 'cc' || text === 'ctr' || /\bCtc\b|\bCtr\b/.test(raw) || /\bCc\b/.test(raw)) return 'categorie_surfaces_cassees'
  if (/bleu de methylene des fines/.test(text) || text === 'mbf' || /\bMBf\b/.test(raw)) return 'bleu_methylene_fines'
  if ((/bleu de methylene/.test(text) && !/fines|vbs/.test(text)) || text === 'mb' || /\bMB\b/.test(raw)) return 'bleu_methylene'
  if (/valeur au bleu/.test(text) || text === 'vbs' || /\bVBS\b/.test(raw)) return 'valeur_bleu'
  if (/teneur en fines/.test(text) || text === 'fines' || text === 'f') return 'teneur_fines'
  if (/granulom/.test(text)) return 'granulometrie'
  if (/\bwa\s*24\b|absorption d.eau/.test(text)) return 'absorption_eau'
  if (/\bfriabil|\bfs\b/.test(text)) return 'friabilite_sable'
  if (/module de finesse|\bfm\b/.test(text)) return 'module_finesse'
  if (/\becs\b|ecoulement des sables|\bangularit/.test(text)) return 'angularite'
  return ''
}

export function isSeriesMetadata(label) {
  const text = fold(label)
  return /categorie|nb de resultats|nombre de resultats|nombre de valeurs|nombre de preparations|nombre de lames|\beffectif\b/.test(text)
}

export function characteristicSymbol(label) {
  const raw = String(label || '')
  const text = fold(raw)
  if (/categorie/.test(text)) return ''
  if (/\bmvrg\b/.test(text)) return 'masse_volumique_reelle'
  if (/\bmvre\b/.test(text)) return 'masse_volumique_reelle_enrobe'
  if (/\bmvr\b/.test(text)) return 'masse_volumique_reelle'
  if (/\bmva\b/.test(text)) return 'masse_volumique_apparente'
  if (/\btl\b|teneur en liant/.test(text) || /%\s*liant/i.test(raw)) return 'teneur_liant'
  if (/\bpene\b|penetrab/.test(text)) return 'penetrabilite'
  if (/\btba\b|bille et anneau/.test(text)) return 'temperature_ramollissement'
  if (/\bang\b/.test(text)) return 'angularite'
  return aggregateSymbol(raw)
}

function classificationValue(point) {
  const original = point?.original || {}
  const numeric = original.valeur
  if (numeric !== null && numeric !== undefined && numeric !== '' && Number.isFinite(Number(String(numeric).replace(',', '.')))) return false
  return /^(BNS|B\d+|TL\d*)$/i.test(String(original.valeur_texte || '').trim())
}

export function seriesParameter(point, series) {
  const original = point?.original || {}
  const coordinates = original.coordonnees || {}
  const context = [coordinates.caracteristique, coordinates.essai, coordinates.indicateur, coordinates.statistique, original.libelle].filter(Boolean).join(' ')
  if (classificationValue(point) || isSeriesMetadata(context)) return ''
  const symbol = characteristicSymbol([coordinates.caracteristique, coordinates.essai, original.libelle].filter(Boolean).join(' '))
  if (symbol) return symbol
  if (series?.original?.famille_serie === 'granulometrie') return 'granulometrie'
  return ''
}

export function aggregateSuggestion(label, parameters = []) {
  const code = aggregateSymbol(label)
  if (!code) return null
  const known = (parameters || []).find((parameter) => parameter.code === code)
  return { code, libelle: known?.libelle || AGGREGATE_LABEL[code], ambiguous: false }
}

function curveMark(label) {
  const compact = marker(label).replace(/\./g, '')
  const parts = compact.split('·').map((item) => item.trim()).filter(Boolean)
  return parts.length ? parts[parts.length - 1] : compact
}

export function passingCurveRole(label) {
  const text = curveMark(label)
  if (!text) return ''
  if (/ecart[- ]type/.test(text) || text === 'u' || /nombre de valeurs|nb de valeurs|nb valeurs/.test(text)) return 'hors_courbe'
  if (/(^| )vss\+u$|(^| )vss$|(^| )vsi-u$|(^| )vsi$|valeurs specifiees|valeurs limites/.test(text)) return 'limite'
  if (/moyenne|^moy$|xf\+|xf-|maximum|^max$|minimum|^min$|^maxi$|^mini$/.test(text)) return 'statistique'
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
  const original = point.original || {}
  const presence = original.presence || point.presence || ''
  if (presence === 'absente' || presence === 'inconnue') return ''
  if (original.type_donnee === 'booleen' || original.valeur_bool === true || original.valeur_bool === false) {
    if (original.valeur_bool === true) return 'Oui'
    if (original.valeur_bool === false) return 'Non'
  }
  const text = original.valeur_texte ? String(original.valeur_texte) : ''
  if (/[<>≤≥]/.test(text)) return text
  const corrected = point.corrige && Object.prototype.hasOwnProperty.call(point.corrige, 'valeur') ? point.corrige.valeur : undefined
  const value = corrected !== undefined && corrected !== '' ? corrected : original.valeur
  let shown = ''
  if (value === 0 || value === '0') shown = '0'
  else if (value !== null && value !== undefined && value !== '') shown = String(value)
  else shown = text
  if (!shown) return ''
  const operator = {
    superieur: '>',
    superieur_egal: '≥',
    inferieur: '<',
    inferieur_egal: '≤',
  }[original.operateur] || ''
  if (operator && !shown.startsWith(operator)) shown = `${operator} ${shown}`
  const unit = String(original.unite_originale || '').trim()
  if (unit && unit !== '%' && !shown.endsWith(unit)) shown = `${shown} ${unit}`
  return shown
}

export function matrixTable(series) {
  const axes = series?.original?.axes || []
  if (axes.length < 2) return null
  const points = (series?.points || []).filter((point) => point?.resolution !== 'ecarte')
  if (!points.length) return null
  const rowAxis = axes[0].nom
  const columnAxis = axes[1].nom
  const extraAxes = axes.slice(2)
  const grouped = new Map()
  for (const point of points) {
    const groupKey = extraAxes.map((axis) => coordinate(point, axis.nom)).join('||')
    if (!grouped.has(groupKey)) {
      const title = extraAxes
        .map((axis) => {
          const value = coordinate(point, axis.nom)
          return value ? `${axis.nom} ${value}` : ''
        })
        .filter(Boolean)
        .join(' · ')
      grouped.set(groupKey, { titre: title, points: [] })
    }
    grouped.get(groupKey).points.push(point)
  }
  const groupes = [...grouped.values()].map((group) => ({ titre: group.titre, ...plane(group.points, rowAxis, columnAxis) }))
  const first = groupes[0]
  return {
    rowAxis: first.rowAxis,
    columnAxis: first.columnAxis,
    columns: first.columns,
    rows: first.rows,
    groupes,
  }
}

function plane(points, rowAxis, columnAxis) {
  const columnLabels = []
  const rowLabels = []
  const cells = new Map()
  for (const point of points) {
    const row = coordinate(point, rowAxis)
    const column = coordinate(point, columnAxis) || point.original?.libelle || ''
    if (!columnLabels.includes(column)) columnLabels.push(column)
    if (!rowLabels.includes(row)) rowLabels.push(row)
    const key = `${row}||${column}`
    const shown = cellText(point)
    const previous = cells.get(key)
    if (previous === undefined) cells.set(key, shown)
    else if (shown && previous !== shown && !String(previous).split(' · ').includes(shown)) cells.set(key, `${previous} · ${shown}`)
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
      cells: Object.fromEntries(columns.map((column) => [column, cells.get(`${label}||${column}`) || ''])),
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
    code_b: '',
    libelle_original: '',
  }
  for (const item of items || []) {
    const label = fold(item?.original?.libelle || item?.libelle)
    const value = plainValue(item)
    if (label === 'classification' || label.startsWith('code ')) {
      facts.libelle_original = facts.libelle_original ? `${facts.libelle_original} · ${value}` : value
      const match = value.match(/^code\s+([a-z0-9]+)\s+ang\s*(\d+)\b/i)
      if (match) {
        facts.code = match[1]
        facts.angularite = `Ang ${match[2]}`
      }
      if (/^code b\b/i.test(value)) facts.code_b = value
    }
    if (label === 'code b' || label.startsWith('code b ')) facts.code_b = value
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
  const text = curveMark(label)
  if (!text) return ''
  if (/vss\+u|vsi-u/.test(text)) return 'tolerance'
  if (/(^| )vss$|(^| )vsi$/.test(text)) return 'specification'
  if (/xf\+|xf-/.test(text)) return 'fabrication'
  if (/moyenne|^moy$/.test(text)) return 'moyenne'
  if (text === 'maximum' || text === 'minimum' || text === 'maxi' || text === 'mini' || text === 'max' || text === 'min') return 'enveloppe'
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

function fractionLabel(label) {
  return /^\d+\s*\/\s*\d+/.test(String(label || '').trim())
}

export function combinedAggregateLayout(seriesList = [], layoutOf) {
  if (typeof layoutOf !== 'function') return null
  const granulometry = (seriesList || []).filter((series) => series?.original?.famille_serie === 'granulometrie')
  if (!granulometry.length) return null
  const columns = granulometry.flatMap((series) => (series.points || []).map((point) => columnOf(point)))
  if (columns.some(fractionLabel)) return null
  const points = []
  const several = granulometry.length > 1
  for (const series of granulometry) {
    const provenance = String(series?.original?.libelle || '').trim()
    const owned = (series.points || []).map((point) => {
      if (!several || !provenance) return point
      const column = columnOf(point)
      if (!column) return point
      return {
        ...point,
        original: {
          ...(point.original || {}),
          coordonnees: { ...(point.original?.coordonnees || {}), colonne: `${provenance} · ${column}` },
        },
      }
    })
    points.push(...owned)
    for (const companion of seriesList) {
      if (companion === series || companion?.original?.famille_serie === 'granulometrie') continue
      const companionPart = partKey(companion?.original?.libelle)
      const seriesPart = partKey(series?.original?.libelle)
      if (seriesPart && companionPart && seriesPart !== companionPart) continue
      for (const point of companion.points || []) {
        if (!isFines(point) || point?.resolution === 'ecarte') continue
        const column = columnOf(point)
        if (!column || passingCurveRole(column) === 'hors_courbe' || !fuseauGroup(column)) continue
        const owners = granulometry.filter((item) => (item.points || []).some((candidate) => columnOf(candidate) === column))
        if (owners.length !== 1 || owners[0] !== series) continue
        const present = (series.points || []).some((item) => {
          const sieve = Number(String(item?.original?.coordonnees?.tamis ?? '').replace(',', '.'))
          return sieve === 0.063 && columnOf(item) === column
        })
        if (present) continue
        const value = point?.original?.valeur
        if (value === null || value === undefined || value === '' || point?.original?.presence === 'absente') continue
        const joined = several && provenance ? `${provenance} · ${column}` : ''
        points.push({
          cle: `fines-${seriesPart || provenance}-${column}`,
          resolution: point.resolution || 'attente',
          original: {
            ...point.original,
            rattachement: 'fines',
            coordonnees: {
              tamis: 0.063,
              ...(joined ? { colonne: joined } : {}),
              [point.original?.coordonnees?.statistique ? 'statistique' : 'indicateur']: column,
            },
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
