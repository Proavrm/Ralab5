import { characteristicTable, matrixTable, PERIOD_LABEL, periodKind } from './aggregateSheet.js'
import { granulometryLayout, groupSheet, organisationRows, originalValue, sourceReport } from './verificationSheet.js'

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

function rowValue(item) {
  return {
    libelle: item?.original?.libelle || '',
    nature: item?.original?.nature || '',
    presence: item?.original?.presence || '',
    valeur: originalValue(item),
    unite: item?.original?.unite_originale || '',
    methode: item?.original?.methode || '',
    norme: item?.original?.norme || '',
    emplacement: item?.original?.emplacement || '',
    resolution: item?.resolution || 'attente',
    parametre_code: item?.parametre_code || '',
  }
}

function seriesPayload(series, resultats) {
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
      valeur: point.original?.valeur ?? point.original?.valeur_texte ?? null,
      unite: point.original?.unite_originale || '',
      coordonnees: point.original?.coordonnees || {},
      conditions: point.original?.conditions || [],
      methode: point.original?.methode || '',
      norme: point.original?.norme || '',
      resolution: point.resolution || 'attente',
      parametre_code: point.parametre_code || '',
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
} = {}) {
  const sheet = groupSheet(contenu || {})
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
      extraction_id: extractionId || null,
      empreinte: dossier?.revision?.empreinte || '',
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
    classification_documentaire: (sheet.normative || []).map(rowValue),
    periodes: (sheet.periods || []).map((item) => ({
      role: periodKind(item),
      libelle: PERIOD_LABEL[periodKind(item)] || item.original?.libelle || '',
      texte: originalValue(item),
    })),
    organisations: organisationRows(contenu, catalogueContext),
    documentaire: (sheet.documentary || []).map(rowValue),
    resultats: (contenu?.resultats || []).map(rowValue),
    series: (contenu?.series || []).map((series) => seriesPayload(series, contenu?.resultats || [])),
    non_rattachees: (sheet.unassigned || []).map(rowValue),
    problemes: report.bloquants || [],
    avertissements: report.historiques || [],
    contradictions: report.contradictions || [],
    relations: scrub({
      type: situation.type || '',
      confirmation: contenu?.produit?.confirmation || '',
    }),
  }
  return scrub(payload)
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (character) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[character]))
}

function table(headers, rows) {
  return `<table><thead><tr>${headers.map((header) => `<th>${escapeHtml(header)}</th>`).join('')}</tr></thead><tbody>${
    rows.map((row) => `<tr>${row.map((cell) => `<td>${escapeHtml(cell)}</td>`).join('')}</tr>`).join('')
  }</tbody></table>`
}

function chartSvg(series) {
  const axes = series?.original?.axes || []
  if (series?.original?.famille_serie !== 'granulometrie') return ''
  const layout = granulometryLayout(series.points || [], axes[0]?.nom || 'tamis', series.courbe_principale || '')
  if (!layout) return ''
  const curves = (layout.curves || []).filter((curve) => curve.samples.length > 1).map((curve) => {
    const color = curve.family === 'limite' ? '#8a6a2f' : curve.family === 'statistique' ? (curve.role === 'principale' ? '#003170' : '#1f6b4a') : '#003170'
    const dash = curve.family === 'limite' || (curve.family === 'statistique' && curve.role !== 'principale') ? '7 4' : ''
    const points = curve.samples.map((sample) => `${sample.px},${sample.py}`).join(' ')
    return `<polyline fill="none" stroke="${color}" stroke-width="2" ${dash ? `stroke-dasharray="${dash}"` : ''} points="${points}" />`
  }).join('')
  return `<svg viewBox="0 0 ${layout.width} ${layout.height}" width="680" height="360" role="img">${curves}</svg><p>Limites normatives en ocre. Courbes statistiques en vert. La moyenne est le trait continu bleu. L'écart-type, U et le nombre de valeurs restent dans le tableau.</p>`
}

export function verificationReportHtml(payload, contenu = {}) {
  const sheet = groupSheet(contenu || {})
  const nature = EXPORT_LABEL[payload?.export?.nature] || payload?.export?.nature || ''
  const sections = []
  sections.push(`<h1>Export de vérification</h1><p>${escapeHtml(nature)}. Représentation interprétée par RaLab5. Cet export n'enregistre pas et ne publie pas la fiche.</p>`)
  sections.push(`<h2>Identification</h2>${table(['Champ', 'Valeur'], Object.entries(payload.identification || {}).map(([key, value]) => [key, value ?? '']))}`)
  sections.push(`<h2>Classification interne</h2>${table(['Champ', 'Valeur'], Object.entries(payload.classification_interne || {}).map(([key, value]) => [key, value ?? '']))}`)
  sections.push(`<h2>Classification documentaire</h2>${table(['Libellé', 'Valeur', 'Unité'], (payload.classification_documentaire || []).map((item) => [item.libelle, item.valeur, item.unite]))}`)
  sections.push(`<h2>Périodes documentaires</h2>${table(['Rôle', 'Texte du document'], (payload.periodes || []).map((item) => [item.libelle, item.texte]))}`)
  sections.push(`<h2>Organisations</h2>${table(['Rôle', 'Nom', 'Provenance'], (payload.organisations || []).map((item) => [item.role, item.name, item.provenance]))}`)
  sections.push(`<h2>Informations documentaires</h2>${table(['Libellé', 'Valeur'], (payload.documentaire || []).map((item) => [item.libelle, item.valeur]))}`)
  const seriesHtml = (contenu?.series || []).map((series) => {
    const matrix = matrixTable(series)
    const compact = characteristicTable(series, contenu?.resultats || [])
    const title = series?.original?.libelle || series?.original?.famille_serie || 'Série'
    let body = chartSvg(series)
    if (compact) {
      body += table(
        ['Caractéristique', 'Symbole', 'Valeur spécifiée', 'Moyenne', 'Maximum', 'Minimum', 'Nombre de valeurs', 'Unité', 'Date de prélèvement', 'Contexte'],
        compact.rows.map((row) => [row.caracteristique, row.symbole, row.specifiee, row.moyenne, row.maximum, row.minimum, row.effectif, row.unite, row.date, row.contexte]),
      )
    } else if (matrix) {
      body += table([matrix.rowAxis, ...matrix.columns], matrix.rows.map((row) => [row.label, ...matrix.columns.map((column) => row.cells[column] || '')]))
    }
    return `<h2>${escapeHtml(title)}</h2>${body}`
  }).join('')
  sections.push(seriesHtml)
  sections.push(`<h2>Informations non rattachées</h2>${table(['Libellé', 'Valeur'], (payload.non_rattachees || []).map((item) => [item.libelle, item.valeur]))}`)
  sections.push(`<h2>Problèmes et avertissements</h2>${table(['Message'], [...(payload.problemes || []), ...(payload.avertissements || []).map((item) => item.message)].map((item) => [item]))}`)
  sections.push(`<h2>Relations documentaires</h2>${table(['Champ', 'Valeur'], Object.entries(payload.relations || {}).map(([key, value]) => [key, value ?? '']))}`)
  const performances = (sheet.performances || []).map((group) => `<h2>${escapeHtml(group.label)}</h2>${table(['Libellé', 'Valeur'], (group.rows || []).map((item) => [item.original?.libelle, originalValue(item)]))}`).join('')
  return `<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>Export de vérification</title><style>
    @page { size: A4; margin: 12mm; }
    body { font-family: Georgia, serif; color: #172033; }
    h1, h2 { break-after: avoid; }
    table { width: 100%; border-collapse: collapse; margin: 0 0 12px; }
    th, td { border: 1px solid #c5ced8; padding: 3px 4px; font-size: 9pt; text-align: left; white-space: normal; word-break: break-word; vertical-align: top; }
    tr, svg { break-inside: avoid; }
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

export function printVerificationReport(html) {
  const frame = document.createElement('iframe')
  frame.setAttribute('title', 'Export de vérification')
  frame.style.position = 'fixed'
  frame.style.right = '0'
  frame.style.bottom = '0'
  frame.style.width = '0'
  frame.style.height = '0'
  frame.style.border = '0'
  document.body.appendChild(frame)
  const doc = frame.contentDocument
  doc.open()
  doc.write(html)
  doc.close()
  frame.contentWindow.focus()
  frame.contentWindow.print()
}
