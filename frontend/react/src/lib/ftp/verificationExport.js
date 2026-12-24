import { characteristicTable, combinedAggregateLayout, documentaryClassification, documentedBounds, matrixTable, PERIOD_LABEL, periodKind } from './aggregateSheet.js'
import { documentaryIdentifiers } from './classificationProposal.js'
import { divergenceRecords } from './divergenceDecision.js'
import { documentedInterval, engagementStatus } from './documentaryValidity.js'
import { correspondenceOf, compositionTable, granulometryLayout, groupSheet, organisationRows, originalValue, parameterSuggestion, sampleDescriptions, sourceReport, visibleBinderColumns } from './verificationSheet.js'

const SECRET = /token|jeton|authorization|password|secret|cookie|api[_-]?key|prompt/i

export function exportSituation({ mode = 'verification', dirty = false } = {}) {
  if (dirty) return 'modifications_non_enregistrees'
  if (mode === 'consultation') return 'version_publiee'
  return 'brouillon'
}

export const EXPORT_LABEL = {
  brouillon: 'Brouillon de vérification',
  version_publiee: 'Version publiée',
  modifications_non_enregistrees: 'Modifications non enregistrées',
}

function actorName(contenu, role) {
  const actor = (contenu?.acteurs || []).find((item) => item?.role === role && item?.action !== 'ecarter' && String(item?.nom || '').trim())
  return actor ? String(actor.nom).trim() : ''
}

export function exportOrganisationIdentity(contenu, catalogueContext) {
  const emetteur = actorName(contenu, 'emetteur')
  const societe = documentedName(contenu, 'Société')
  const producteur = documentedName(contenu, 'Producteur')
  const fabricant = actorName(contenu, 'fabricant')
  const fournisseur = actorName(contenu, 'fournisseur')
  if (emetteur) return { nom: emetteur, role: 'Organisation émettrice' }
  if (societe) return { nom: societe, role: 'Société' }
  if (producteur) return { nom: producteur, role: 'Producteur' }
  if (fabricant) return { nom: fabricant, role: 'Fabricant' }
  if (fournisseur) return { nom: fournisseur, role: 'Fournisseur' }
  if (catalogueContext?.organisation) return { nom: catalogueContext.organisation, role: 'Organisation du catalogue' }
  return { nom: '', role: '' }
}

export function exportFileOrganisation(contenu, catalogueContext) {
  return exportOrganisationIdentity(contenu, catalogueContext).nom
}

function documentedName(contenu, label) {
  const wanted = label.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
  const found = (contenu?.resultats || []).find((item) => String(item?.original?.libelle || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase() === wanted)
  return found ? originalValue(found) : ''
}

function scrub(value) {
  if (Array.isArray(value)) return value.map(scrub)
  if (!value || typeof value !== 'object') return value
  const copy = {}
  for (const [key, item] of Object.entries(value)) {
    if (SECRET.test(key)) continue
    copy[key] = scrub(item)
  }
  return copy
}

function typed(value) {
  if (typeof value === 'number' || typeof value === 'boolean') return value
  return value === undefined ? null : value
}

function storedCodes(item, recorded = '') {
  const brouillon = item?.parametre_code || ''
  const enregistre = recorded || ''
  const stocke = enregistre || brouillon
  return {
    code_brouillon: brouillon,
    code_enregistre: enregistre,
    code_stocke: stocke,
    correspondance_stockee: stocke,
  }
}

function measureKey(label, point) {
  const original = point?.original || point || {}
  const coordinates = original.coordonnees || point?.coordonnees || {}
  return [
    label || '',
    original.libelle || point?.libelle || '',
    coordinates.tamis ?? '',
    coordinates.statistique || coordinates.indicateur || coordinates.colonne || '',
    original.valeur ?? point?.valeur ?? '',
  ].join('\u001f')
}

function rememberCode(map, key, code) {
  if (!key || !code) return
  if (!map.has(key)) map.set(key, code)
  else if (map.get(key) !== code) map.set(key, '')
}

function publishedCodes(series = [], results = []) {
  const points = new Map()
  const rows = new Map()
  for (const entry of series || []) {
    for (const point of entry.points || []) {
      const code = point.parametre_code_fige || point.parametre_code || ''
      rememberCode(points, measureKey(entry.libelle, point), code)
      rememberCode(points, `${entry.libelle || ''}\u001f${point.libelle || ''}\u001f${point.valeur ?? ''}`, code)
    }
  }
  for (const item of results || []) {
    const code = item.parametre_code_fige || item.parametre_code || ''
    rememberCode(rows, `${item.libelle || ''}\u001f${item.valeur ?? ''}`, code)
  }
  return { points, rows }
}

function recordedPoint(index, series, point) {
  if (!index) return ''
  return index.points.get(measureKey(series?.original?.libelle, point))
    || index.points.get(`${series?.original?.libelle || ''}\u001f${point?.original?.libelle || ''}\u001f${point?.original?.valeur ?? ''}`)
    || ''
}

function recordedResult(index, item) {
  if (!index) return ''
  return index.rows.get(`${item?.original?.libelle || ''}\u001f${item?.original?.valeur ?? ''}`) || ''
}

function rowValue(item, parameters = [], recorded = '') {
  const original = item?.original || {}
  const suggestion = parameterSuggestion(item, parameters)
  return {
    libelle: original.libelle || '',
    nature: original.nature || '',
    presence: original.presence || '',
    type_donnee: original.type_donnee || null,
    operateur: original.operateur || null,
    valeur: typed(original.valeur),
    valeur_bool: original.valeur_bool === true || original.valeur_bool === false ? original.valeur_bool : null,
    valeur_texte: original.valeur_texte ?? null,
    valeur_min: typed(original.valeur_min),
    valeur_max: typed(original.valeur_max),
    affichage: originalValue(item),
    unite: original.unite_originale || '',
    methode: original.methode || '',
    norme: original.norme || '',
    emplacement: original.emplacement || '',
    resolution: item?.resolution || 'attente',
    parametre_code: suggestion.code || item?.parametre_code || '',
    ...storedCodes(item, recorded),
    code_documentaire: original.libelle || '',
    code_anterieur: item?.code_anterieur || suggestion.stocke || '',
  }
}

function seriesPayload(series, resultats, index = null) {
  const axes = series?.original?.axes || []
  const chart = series?.original?.famille_serie === 'granulometrie'
    ? granulometryLayout(series.points || [], axes[0]?.nom || 'tamis', series.courbe_principale || '')
    : null
  return {
    libelle: series?.original?.libelle || '',
    famille: series?.original?.famille_serie || '',
    axes: axes.map((axis) => ({ nom: axis.nom, unite: axis.unite || '' })),
    matrice: matrixTable(series),
    caracteristiques: characteristicTable(series, resultats),
    courbes: chart ? chart.curves.map((curve) => ({
      libelle: curve.label,
      role: curve.role,
      famille: curve.family || '',
      points: curve.samples.map((sample) => ({ tamis: sample.x, passant: sample.y })),
    })) : [],
    points: (series?.points || []).filter((point) => point?.resolution !== 'ecarte').map((point) => ({
      libelle: point.original?.libelle || '',
      nature: point.original?.nature || '',
      presence: point.original?.presence || '',
      valeur: typed(point.original?.valeur),
      valeur_texte: point.original?.valeur_texte ?? null,
      type_donnee: point.original?.type_donnee || null,
      operateur: point.original?.operateur || null,
      unite: point.original?.unite_originale || '',
      coordonnees: point.original?.coordonnees || {},
      conditions: point.original?.conditions || [],
      methode: point.original?.methode || '',
      norme: point.original?.norme || '',
      resolution: point.resolution || 'attente',
      parametre_code: correspondenceOf(point, series).code,
      correspondance: correspondenceOf(point, series).correspondance,
      ...storedCodes(point, recordedPoint(index, series, point)),
      code_documentaire: point.original?.libelle || '',
      code_anterieur: point?.code_anterieur || parameterSuggestion(point).stocke || '',
    })),
  }
}

export function buildVerificationExport({
  contenu = {},
  dossier = null,
  catalogueContext = null,
  mode = 'verification',
  dirty = false,
  parameters = [],
  productId = null,
  extractionId = null,
  publishedSeries = null,
  publishedResults = null,
} = {}) {
  const sheet = groupSheet(contenu || {})
  const recorded = publishedSeries || publishedResults ? publishedCodes(publishedSeries, publishedResults) : null
  const report = sourceReport(contenu || {}, parameters)
  const product = contenu?.produits?.[0] || {}
  const situation = contenu?._situation || {}
  const payload = {
    export: {
      nature: exportSituation({ mode, dirty }),
      representation: 'ralab5',
      genere_le: new Date().toISOString(),
      enregistrement: false,
      publication: false,
    },
    identification: {
      produit_id: productId || contenu?.produit?.id || null,
      revision_id: dossier?.revision?.id || null,
      revision_numero: dossier?.revision?.numero || null,
      document: dossier?.revision?.nom_original || dossier?.document?.nom_original || '',
      extraction_id: extractionId || dossier?.extraction_id || dossier?.revision?.extraction_id || null,
      reference: product.reference || contenu?.identification?.reference || '',
      designation: contenu?.produit?.nom || product.designation || '',
      organisation: exportFileOrganisation(contenu, catalogueContext),
      organisation_role: exportOrganisationIdentity(contenu, catalogueContext).role,
      ...documentaryIdentifiers(contenu?.resultats || []),
      site: organisationRows(contenu, catalogueContext).filter((item) => /site/i.test(item.role)).map((item) => item.name),
      date_emission: (sheet.periods || []).filter((item) => periodKind(item) === 'emission').map((item) => originalValue(item)).filter(Boolean),
      signataire: (sheet.signatories || []).map((item) => originalValue(item)).filter(Boolean),
      empreinte: dossier?.revision?.empreinte_sha256 || dossier?.revision?.empreinte || dossier?.empreinte_sha256 || '',
      origine_geographique: (sheet.identification || []).filter((item) => /prelevement|origine du materiau/.test(String(item?.original?.libelle || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase())).map((item) => originalValue(item)),
      nature_petrographique: (sheet.identification || []).filter((item) => /petrographique/.test(String(item?.original?.libelle || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase())).map((item) => originalValue(item)),
    },
    produit: scrub(contenu?.produit || {}),
    formulation: scrub((contenu?.formulations || [])[0] || null),
    classification_interne: {
      extrait: contenu?.famille?.extrait || product.categorie || '',
      famille: contenu?.famille?.famille_code || '',
      categorie: contenu?.famille?.categorie_code || '',
      type: contenu?.famille?.type_code || '',
      statut: contenu?.famille?.statut || '',
    },
    domaines_emploi: [...(contenu?.domaines_emploi || []), ...(sheet.employment || []).map((item) => originalValue(item))].filter(Boolean),
    classification_documentaire: {
      ...documentaryClassification(sheet.normative, contenu?.series || []),
      lignes: (sheet.normative || []).map((item) => rowValue(item, parameters, recordedResult(recorded, item))),
      categories: (sheet.ftae?.classification || []).map((item) => ({
        libelle: item.original?.libelle || '',
        texte: originalValue(item),
      })),
      identification_stock: (sheet.ftae?.identification || []).map((item) => ({
        libelle: item.original?.libelle || '',
        texte: originalValue(item),
      })),
    },
    granulometrie: chartSummary(combinedAggregateLayout([...(sheet.composition || []), ...(sheet.autres || [])], granulometryLayout)),
    periodes: (sheet.periods || []).map((item) => {
      const texte = originalValue(item)
      const bounds = documentedBounds(texte)
      const iso = documentedInterval(texte)
      return {
        role: periodKind(item),
        libelle: PERIOD_LABEL[periodKind(item)] || item.original?.libelle || '',
        texte,
        ...bounds,
        debut_iso: iso.debut,
        fin_iso: iso.fin,
      }
    }),
    organisations: organisationRows(contenu, catalogueContext),
    echantillons: sampleDescriptions(sheet.ftae?.echantillon || []),
    engagement: engagementStatus(contenu, { today: new Date().toISOString().slice(0, 10) }),
    documentaire: (sheet.documentary || []).map((item) => rowValue(item, parameters, recordedResult(recorded, item))),
    resultats: (contenu?.resultats || []).map((item) => ({ ...rowValue(item, parameters, recordedResult(recorded, item)), ...correspondenceOf(item) })),
    series: (contenu?.series || []).map((series) => seriesPayload(series, contenu?.resultats || [], recorded)),
    formule: (sheet.formule || []).map((item) => rowValue(item, parameters, recordedResult(recorded, item))),
    restrictions: (sheet.restrictions || []).map((item) => rowValue(item, parameters, recordedResult(recorded, item))),
    liants: {
      grade: (sheet.binderIdentity || []).map((item) => rowValue(item, parameters, recordedResult(recorded, item))),
      resultats: (sheet.binder || []).map((item) => rowValue(item, parameters, recordedResult(recorded, item))),
      series: (sheet.binderSeries || []).map((series) => series.cle),
    },
    non_rattachees: (sheet.unassigned || []).map((item) => rowValue(item, parameters, recordedResult(recorded, item))),
    divergences: divergenceRecords(contenu).map((item) => ({
      sujet: item.sujet || '',
      detail: item.detail || '',
      valeurs: item.valeurs || [],
      page: item.page || '',
      emplacement: item.emplacement || '',
      provenance: item.provenance || '',
      nature: item.nature || '',
      etat: item.etat || '',
      decision: item.decision || null,
    })),
    problemes: report.bloquants || [],
    avertissements: (report.historiques || []).filter((item) => !/Paramètre hors famille : (los_angeles|micro_deval|psv|surfaces_cassees|coefficient_aplatissement|angularite|friabilite_sable)\b/.test(String(item?.message || item || ''))),
    contradictions: report.contradictions || [],
    relations: scrub({
      type: situation.type || '',
      confirmation: contenu?.produit?.confirmation || '',
    }),
  }
  return scrub(payload)
}

function chartSummary(layout) {
  if (!layout) return null
  return {
    mode: layout.mode || '',
    logarithmique: Boolean(layout.logarithmic),
    groupes: layout.groupes || [],
    courbes: (layout.curves || []).map((curve) => ({
      libelle: curve.label,
      groupe: curve.groupe || '',
      role: curve.role || '',
      points: (curve.samples || []).map((sample) => ({ tamis: sample.x, passant: sample.y })),
    })),
  }
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (character) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[character]))
}

function cellText(value) {
  if (Array.isArray(value)) return value.filter((item) => item !== null && item !== undefined && item !== '').join(' · ')
  if (value && typeof value === 'object') return value.message || value.sujet || ''
  return value ?? ''
}

function filledRows(rows) {
  return (rows || []).filter((row) => row.some((cell) => String(cellText(cell)).trim()))
}

function uniqueRows(rows) {
  const seen = new Set()
  return filledRows(rows).filter((row) => {
    const key = row.map((cell) => String(cellText(cell)).trim()).join('|')
    if (seen.has(key)) return false
    seen.add(key)
    return true
  })
}

function compactPeriods(periods) {
  return (periods || []).filter((item, index, list) => {
    const text = String(item.texte || '').trim()
    if (!text) return false
    return !list.some((other, otherIndex) => otherIndex !== index && String(other.texte || '').includes(text) && String(other.texte).trim().length > text.length)
  })
}

function table(headers, rows) {
  const body = filledRows(rows)
  if (!body.length) return ''
  const dateLike = (value) => {
    const text = String(cellText(value))
    return text.length > 0 && text.length < 48 && /\d{1,2}[\/.\-]\d{1,2}[\/.\-]\d{2,4}|\b\d{4}\b/.test(text) && !/\s{2,}/.test(text) && text.split(' ').length < 6
  }
  return `<table><thead><tr>${headers.map((header) => `<th>${escapeHtml(header)}</th>`).join('')}</tr></thead><tbody>${
    body.map((row) => `<tr>${row.map((cell) => `<td${dateLike(cell) ? ' class="nowrap"' : ''}>${escapeHtml(cellText(cell))}</td>`).join('')}</tr>`).join('')
  }</tbody></table>`
}

const GROUP_PAINT = {
  specification: { color: '#003170', dash: '', fill: 'rgba(0,49,112,0.12)' },
  tolerance: { color: '#8a6a2f', dash: '7 4', fill: 'rgba(138,106,47,0.12)' },
  fabrication: { color: '#1f6b4a', dash: '2 3', fill: 'rgba(31,107,74,0.12)' },
  moyenne: { color: '#003170', dash: '', fill: 'transparent' },
  enveloppe: { color: '#5c6b7a', dash: '1 3', fill: 'rgba(92,107,122,0.10)' },
}

function plainMark(value) {
  return String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
}

function bandPoints(curves, lowerTest, upperTest) {
  const lower = curves.find(lowerTest)
  const upper = curves.find(upperTest)
  if (!lower || !upper) return ''
  const shared = lower.samples.filter((sample) => upper.samples.some((item) => item.x === sample.x))
  if (shared.length < 2) return ''
  const forward = shared.map((sample) => `${sample.px},${sample.py}`)
  const backward = [...shared].reverse().map((sample) => {
    const other = upper.samples.find((item) => item.x === sample.x)
    return `${other.px},${other.py}`
  })
  return [...forward, ...backward].join(' ')
}

function layoutSvg(layout) {
  if (!layout?.width || !(layout.curves || []).length) return ''
  const curves = (layout.curves || []).filter((curve) => curve.samples.length > 1 || curve.trace === 'marqueur')
  const bands = [
    ['fabrication', (curve) => curve.trace !== 'marqueur' && curve.groupe === 'fabrication' && /xf-/i.test(plainMark(curve.label)), (curve) => curve.trace !== 'marqueur' && curve.groupe === 'fabrication' && /xf\+/i.test(plainMark(curve.label))],
    ['enveloppe', (curve) => curve.trace !== 'marqueur' && curve.groupe === 'enveloppe' && /min/i.test(plainMark(curve.label)), (curve) => curve.trace !== 'marqueur' && curve.groupe === 'enveloppe' && /max/i.test(plainMark(curve.label))],
  ].map(([id, lower, upper]) => {
    const points = bandPoints(curves, lower, upper)
    return points ? `<polygon points="${points}" fill="${GROUP_PAINT[id].fill}" stroke="none" />` : ''
  }).join('')
  const lines = curves.map((curve) => {
    const paint = curve.groupe && GROUP_PAINT[curve.groupe]
      ? GROUP_PAINT[curve.groupe]
      : { color: curve.family === 'limite' ? '#8a6a2f' : '#003170', dash: curve.family === 'limite' ? '7 4' : '' }
    const width = curve.groupe === 'moyenne' || curve.role === 'principale' ? 2.6 : 1.6
    const points = curve.samples.map((sample) => `${sample.px},${sample.py}`).join(' ')
    const marks = curve.samples.map((sample) => `<circle cx="${sample.px}" cy="${sample.py}" r="${curve.trace === 'marqueur' ? 4.5 : 3}" fill="${paint.color}"><title>${escapeHtml(`${curve.label} · tamis ${sample.x} mm · passant ${sample.y} %`)}</title></circle>`).join('')
    const line = curve.trace === 'marqueur' ? '' : `<polyline fill="none" stroke="${paint.color}" stroke-width="${width}" ${paint.dash ? `stroke-dasharray="${paint.dash}"` : ''} points="${points}" />`
    return `${line}${marks}`
  }).join('')
  const gridX = (layout.ticksX || []).map((tick) => `<line x1="${tick.px}" x2="${tick.px}" y1="${layout.top || 18}" y2="${layout.height - (layout.bottom || 36)}" stroke="#c5ced8" />`).join('')
  const gridYMinor = (layout.ticksYMinor || []).map((tick) => `<line x1="${layout.left || 46}" x2="${layout.width - (layout.right || 18)}" y1="${tick.py}" y2="${tick.py}" stroke="#e4e9ef" />`).join('')
  const gridY = (layout.ticksY || []).map((tick) => `<line x1="${layout.left || 46}" x2="${layout.width - (layout.right || 18)}" y1="${tick.py}" y2="${tick.py}" stroke="#9aa6b4" />`).join('')
  const ticksX = (layout.ticksX || []).map((tick) => `<text x="${tick.px}" y="${layout.height - 16}" text-anchor="middle" font-size="12" fill="#243044">${escapeHtml(tick.value)}</text>`).join('')
  const ticksY = (layout.ticksY || []).map((tick) => `<text x="${(layout.left || 46) - 6}" y="${tick.py + 3}" text-anchor="end" font-size="12" fill="#243044">${escapeHtml(tick.value)}</text>`).join('')
  const legend = (layout.groupes || []).map((group) => `<span style="color:${GROUP_PAINT[group.id]?.color || '#003170'}">${escapeHtml(group.label)}</span> ${escapeHtml(group.detail || '')}`).join(' · ')
  const curveLegend = curves.map((curve) => {
    const paint = curve.groupe && GROUP_PAINT[curve.groupe] ? GROUP_PAINT[curve.groupe] : { color: '#003170', dash: '' }
    return `<span style="color:${paint.color}">${paint.dash ? '– – ' : '—— '}${curve.trace === 'marqueur' ? '● ' : ''}${escapeHtml(curve.label)}</span>`
  }).join(' · ')
  return `<svg viewBox="0 0 ${layout.width} ${layout.height}" width="100%" role="img" aria-label="Courbe granulométrique">${gridX}${gridYMinor}${gridY}${bands}${lines}${ticksX}${ticksY}<text x="${layout.left || 46}" y="${layout.height - 28}" font-size="11" fill="#243044">Tamis (mm), échelle logarithmique</text><text x="16" y="${(layout.top || 18) + 70}" font-size="11" fill="#243044" transform="rotate(-90 16 ${(layout.top || 18) + 70})">Passant (%)</text></svg><p>${curveLegend || legend || 'Courbe granulométrique'}. L'écart-type, U et le nombre de valeurs restent dans les tableaux.</p>`
}

function chartSvg(series) {
  const axes = series?.original?.axes || []
  if (series?.original?.famille_serie !== 'granulometrie') return ''
  const layout = granulometryLayout(series.points || [], axes[0]?.nom || 'tamis', series.courbe_principale || '')
  if (!layout || layout.mode === 'granulats') return ''
  return layoutSvg(layout)
}

function wideTables(rowAxis, columns, rows) {
  const list = columns || []
  const chunks = []
  const size = 6
  if (list.length <= size) chunks.push(list)
  else for (let index = 0; index < list.length; index += size) chunks.push(list.slice(index, index + size))
  return chunks.map((chunk) => table(
    [rowAxis, ...chunk],
    (rows || []).map((row) => [row.label, ...chunk.map((column) => row.cells[column] || '')]),
  )).join('')
}

function messageOf(item) {
  if (typeof item === 'string') return item
  return item?.message || item?.sujet || ''
}

export function verificationReportHtml(payload, contenu = {}, title = 'Export de vérification') {
  const sheet = groupSheet(contenu || {})
  const nature = EXPORT_LABEL[payload?.export?.nature] || payload?.export?.nature || ''
  const identity = payload.identification || {}
  const facts = payload.classification_documentaire || {}
  const factRows = Array.isArray(facts) ? [] : [
    ['Norme', facts.norme],
    ['Article', facts.article],
    ['Code', facts.code],
    ['Angularité', facts.angularite],
    ['Granularité', facts.granularite],
    ['Code B', facts.code_b],
    ['Libellé original', facts.libelle_original],
  ].filter(([, value]) => value)
  const factLines = Array.isArray(facts) ? facts : (facts.lignes || [])
  const aggregate = combinedAggregateLayout([...(sheet.composition || []), ...(sheet.autres || [])], granulometryLayout)
  const sections = []
  sections.push(`<header><p class="brand">RaLab5 · Référentiel FTP</p><h1>${escapeHtml(identity.designation || 'Fiche technique produit')}</h1><p>${escapeHtml(identity.reference || 'Référence non indiquée')} · ${escapeHtml(identity.organisation || 'Organisation non indiquée')}</p><p>${escapeHtml(nature)}. Représentation interprétée. Cet export n'enregistre pas et ne publie pas la fiche.</p><div class="mark"></div></header>`)
  sections.push(`<h2>Identification</h2>${table(['Champ', 'Valeur'], Object.entries(identity).map(([key, value]) => [key, value ?? '']))}`)
  sections.push(`<h2>Classification interne</h2>${table(['Champ', 'Valeur'], Object.entries(payload.classification_interne || {}).map(([key, value]) => [key, value ?? '']))}`)
  const categories = Array.isArray(facts.categories) ? facts.categories : []
  sections.push(`<h2>Classification documentaire</h2>${table(['Champ', 'Valeur'], factRows)}${table(['Libellé', 'Affichage', 'Unité', 'Méthode', 'Norme'], factLines.map((item) => [item.libelle, item.affichage || item.valeur, item.unite, item.methode, item.norme]))}${categories.length ? table(['Catégorie documentaire', 'Texte'], categories.map((item) => [item.libelle, item.texte])) : ''}`)
  const organisationLine = identity.organisation
    ? `${identity.organisation}${identity.organisation_role ? ` · ${identity.organisation_role}` : ''}`
    : 'Organisation non renseignée'
  sections[0] = `<header><p class="brand">RaLab5 · Référentiel FTP</p><h1>${escapeHtml(identity.designation || 'Fiche technique produit')}</h1><p>${escapeHtml(identity.reference || 'Référence non indiquée')} · ${escapeHtml(organisationLine)}</p><p>${escapeHtml(nature)}. Représentation interprétée. Cet export n'enregistre pas et ne publie pas la fiche.</p><div class="mark"></div></header>`
  sections.push(`<h2>Domaine d'emploi</h2>${(payload.domaines_emploi || []).length ? (payload.domaines_emploi || []).map((item) => `<p>${escapeHtml(item)}</p>`).join('') : '<p>Non indiqué</p>'}`)
  const restrictionRows = (sheet.restrictions || []).map((item) => [item.original?.libelle || '', originalValue(item), item.original?.emplacement || '', item.original?.page || ''])
  if (restrictionRows.length) sections.push(`<h2>Restrictions et conditions d'emploi</h2>${table(['Intitulé', 'Texte', 'Emplacement', 'Page'], restrictionRows)}`)
  const compositionRows = (sheet.constituents || []).flatMap((series) => compositionTable(series) || [])
  if (compositionRows.length) sections.push(`<h2>Composition et constituants</h2>${table(['Constituant', 'Nature', 'Provenance', 'Dosage', 'Unité', 'Base'], compositionRows.map((row) => [row.name, row.nature || '', row.origin || '', row.value, row.unit, row.calculated ? 'Calcul RaLab5' : (row.base || '')]))}`)
  const formulationRows = sheet.formule || []
  if (formulationRows.length) sections.push(`<h2>Caractéristiques générales de la formule</h2>${table(['Libellé', 'Nature', 'Affichage', 'Unité'], formulationRows.map((item) => [item.original?.libelle || '', item.original?.nature || '', originalValue(item), item.original?.unite_originale || '']))}`)
  if ((sheet.binderSeries || []).length || (sheet.binder || []).length || (sheet.binderIdentity || []).length) {
    const binderLines = [
      ...(sheet.binderIdentity || []).map((item) => ['Grade nominal', originalValue(item) || item.original?.libelle || '']),
      ...(sheet.binder || []).map((item) => [item.original?.libelle || '', originalValue(item)]),
    ]
    const binderSeriesHtml = (sheet.binderSeries || []).map((series) => {
      const columns = visibleBinderColumns(series.points || [], { recycled: contenu?.produit?.agregats_enrobes_presence === 'presente' })
      const labelOf = new Map(columns.map((column) => [column.raw, column.label]))
      const points = (series.points || []).filter((point) => labelOf.has(point?.original?.coordonnees?.liant))
      const characteristics = [...new Set(points.map((point) => point?.original?.coordonnees?.caracteristique || point?.original?.libelle).filter(Boolean))]
      const headers = [...new Set(columns.map((column) => column.label))]
      return table(['Caractéristique', ...headers], characteristics.map((characteristic) => [
        characteristic,
        ...headers.map((header) => {
          const point = points.find((item) => labelOf.get(item?.original?.coordonnees?.liant) === header && (item?.original?.coordonnees?.caracteristique || item?.original?.libelle) === characteristic)
          return point ? originalValue(point) : ''
        }),
      ]))
    }).join('')
    sections.push(`<h2>Caractéristiques des liants</h2>${table(['Libellé', 'Affichage'], binderLines)}${binderSeriesHtml}`)
  }
  const engagement = payload.engagement
  if (engagement?.echeance?.debut || engagement?.echeance?.fin) {
    sections.push(`<h2>Validité documentaire</h2><p>${escapeHtml(engagement.libelle || '')}. Début ${escapeHtml(engagement.echeance.debut || '')}, fin ${escapeHtml(engagement.echeance.fin || '')}. Texte original : ${escapeHtml(engagement.echeance.texte || '')}. La fiche publiée reste consultable.</p>`)
  }
  sections.push(`<h2>Périodes documentaires</h2>${table(['Rôle', 'Texte du document', 'Début', 'Fin'], compactPeriods(payload.periodes || []).map((item) => [item.libelle, item.texte, item.debut_iso || item.debut, item.fin_iso || item.fin]))}`)
  sections.push(`<h2>Organisations</h2>${table(['Rôle', 'Nom', 'Provenance'], uniqueRows((payload.organisations || []).map((item) => [item.role, item.name, item.provenance])))}`)
  const stock = payload.classification_documentaire?.identification_stock || []
  if (stock.length) sections.push(`<h2>Identification du stock</h2>${table(['Libellé', 'Texte'], stock.map((item) => [item.libelle, item.texte]))}`)
  if ((payload.echantillons || []).length) sections.push(`<h2>Description des échantillons</h2>${table(['Échantillon', 'Rapport', 'Laboratoire', 'Matrice', 'Apparence', 'Couleur'], payload.echantillons.map((item) => [item.echantillon, item.rapport, item.laboratoire, item.matrice, item.apparence, item.couleur]))}`)
  sections.push(`<h2>Informations documentaires</h2>${table(['Libellé', 'Affichage'], (payload.documentaire || []).map((item) => [item.libelle, item.affichage || item.valeur]))}`)
  if (aggregate) sections.push(`<h2>Granulométrie</h2>${layoutSvg(aggregate)}`)
  const seriesHtml = (contenu?.series || []).filter((series) => !(sheet.binderSeries || []).some((item) => item.cle === series.cle)).map((series) => {
    const matrix = matrixTable(series)
    const compact = characteristicTable(series, contenu?.resultats || [])
    const heading = series?.original?.libelle || series?.original?.famille_serie || 'Série'
    let body = aggregate && series?.original?.famille_serie === 'granulometrie' ? '' : chartSvg(series)
    if (compact) {
      body += table(
        ['Caractéristique', 'Symbole', 'Valeur spécifiée', 'Moyenne', 'Maximum', 'Minimum', 'Nombre de valeurs', 'Unité', 'Date de prélèvement', 'Contexte'],
        compact.rows.map((row) => [row.caracteristique, row.symbole, row.specifiee, row.moyenne, row.maximum, row.minimum, row.effectif, row.unite, row.date, row.contexte]),
      )
    } else if (matrix) {
      const groups = matrix.groupes?.length ? matrix.groupes : [matrix]
      body += groups.map((group) => `${group.titre ? `<p>${escapeHtml(group.titre)}</p>` : ''}${wideTables(group.rowAxis || matrix.rowAxis, group.columns, group.rows)}`).join('')
    }
    return `<h2>${escapeHtml(heading)}</h2>${body}`
  }).join('')
  sections.push(seriesHtml)
  sections.push(`<h2>Caractéristiques</h2>${table(['Libellé', 'Type', 'Opérateur', 'Valeur', 'Minimum', 'Maximum', 'Affichage', 'Unité', 'Méthode', 'Norme', 'Correspondance', 'Correspondance stockée'], (payload.resultats || []).map((item) => [item.libelle, item.type_donnee, item.operateur, item.valeur, item.valeur_min, item.valeur_max, item.affichage, item.unite, item.methode, item.norme, item.parametre_code, item.correspondance_stockee]))}`)
  sections.push(`<h2>Informations non rattachées</h2>${table(['Libellé', 'Affichage'], (payload.non_rattachees || []).map((item) => [item.libelle, item.affichage || item.valeur]))}`)
  sections.push(`<h2>Problèmes et avertissements</h2>${table(['Message'], [...(payload.problemes || []).map(messageOf), ...(payload.avertissements || []).map(messageOf)].map((item) => [item]))}`)
  sections.push(`<h2>Divergences</h2>${table(
    ['Intitulé', 'Valeurs', 'Page', 'Provenance', 'Nature', 'État', 'Décision', 'Auteur', 'Date', 'Commentaire'],
    (payload.divergences || []).map((item) => [
      item.sujet, (item.valeurs || []).join(' · '), item.page, [item.emplacement, item.provenance].filter(Boolean).join(' · '),
      item.nature, item.etat, item.decision?.decision || '', item.decision?.auteur || '', item.decision?.date || '', item.decision?.commentaire || '',
    ]),
  )}`)
  sections.push(`<h2>Relations documentaires</h2>${table(['Champ', 'Valeur'], Object.entries(payload.relations || {}).map(([key, value]) => [key, value ?? '']))}`)
  const performances = (sheet.performances || []).map((group) => `<h2>${escapeHtml(group.label)}</h2>${table(['Libellé', 'Valeur'], (group.rows || []).map((item) => [item.original?.libelle, originalValue(item)]))}`).join('')
  return `<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>${escapeHtml(title)}</title><style>
    @page { size: A4 portrait; margin: 0; }
    html, body { margin: 0; }
    body { padding: 12mm 10mm 14mm; font-family: "Segoe UI", Georgia, sans-serif; color: #172033; }
    header { background: #003170; color: #fff; padding: 14px 16px 0; margin: -12mm -10mm 14px; }
    header h1 { margin: 0 0 6px; font-size: 18pt; font-weight: 650; color: #fff; }
    header p { margin: 0 0 4px; color: #f4f7fb; font-size: 11pt; }
    .brand { letter-spacing: 0.04em; font-size: 9pt; }
    .mark { height: 4px; background: #ffcc00; margin: 10px -16px 0; }
    h2 { break-after: avoid; color: #003170; }
    table { width: 100%; border-collapse: collapse; margin: 0 0 12px; }
    thead { display: table-header-group; }
    th, td { border: 1px solid #9aa6b4; padding: 4px 6px; font-size: 9pt; text-align: left; white-space: normal; vertical-align: top; color: #172033; }
    th { background: #e7eef6; color: #003170; font-weight: 650; }
    td.nowrap { white-space: nowrap; }
    tbody tr, svg { break-inside: avoid; }
  </style></head><body>${sections.join('')}${performances}</body></html>`
}

export function downloadJson(payload, name = 'verification-ftp.json') {
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  URL.revokeObjectURL(url)
}

export function printVerificationReport(html, title = 'Export de vérification') {
  const previousTitle = document.title
  document.title = title || previousTitle
  const frame = document.createElement('iframe')
  frame.setAttribute('title', title)
  frame.style.position = 'fixed'
  frame.style.right = '0'
  frame.style.bottom = '0'
  frame.style.width = '0'
  frame.style.height = '0'
  frame.style.border = '0'
  const blob = new Blob([html], { type: 'text/html;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  let restored = false
  const restore = () => {
    if (restored) return
    restored = true
    document.title = previousTitle
    URL.revokeObjectURL(url)
    frame.remove()
  }
  frame.onload = () => {
    frame.contentWindow.focus()
    frame.contentWindow.addEventListener('afterprint', restore, { once: true })
    frame.contentWindow.print()
  }
  frame.src = url
  document.body.appendChild(frame)
  window.addEventListener('afterprint', restore, { once: true })
}
