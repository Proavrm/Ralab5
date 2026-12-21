import { formatPmtReportNumber, formatStoredNumber } from './pmt/reportPresentation.js'
import {
  CONCEPT03_CRITERIA_FIELDS,
  CONCEPT03_GENERAL_LABELS,
  CONCEPT03_STAT_LABELS,
  CONCEPT03_SURFACE_LABELS,
  CONCEPT03_VISUAL_LABELS,
  concept03ConclusionClass,
} from './reportDocumentStructure.js'

export function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[char]))
}

function shown(value) {
  return value != null && String(value).trim() !== ''
}

function field(label, value) {
  return `<div class="field"><b>${label}</b><span>${escapeHtml(shown(value) ? value : '')}</span></div>`
}

function evaluationLabel(value) {
  if (value === 'conforme') return 'Conforme'
  if (value === 'non_conforme') return 'Non conforme'
  if (value === 'provisoire') return 'Synthèse provisoire'
  if (value === 'non_evaluee') return 'Non évaluée'
  if (value === 'non_applicable') return 'Non applicable'
  return ''
}

export function concept03Evaluation(state) {
  const label = evaluationLabel(state || 'non_evaluee')
  return { label, className: label === 'Conforme' ? 'ok' : '' }
}

function formatMeasuredNumber(value, digits) {
  const number = Number(value)
  if (!Number.isFinite(number)) return ''
  return number.toLocaleString('fr-FR', { maximumFractionDigits: digits, minimumFractionDigits: 0 })
}

function statCells(summary) {
  if (summary && shown(summary.unit) && summary.unit !== 'mm' && summary.meanMm == null) {
    const digits = Number.isInteger(summary.digits) ? summary.digits : 1
    const unit = ` ${summary.unit}`
    const cell = (value) => (shown(value) ? `${formatMeasuredNumber(value, digits)}${unit}` : '')
    return [
      shown(summary.count) ? formatStoredNumber(summary.count) : '',
      cell(summary.mean),
      cell(summary.min),
      cell(summary.max),
      cell(summary.stdev),
    ]
  }
  return [
    shown(summary?.count) ? formatStoredNumber(summary.count) : '',
    shown(summary?.meanMm) ? `${formatPmtReportNumber(summary.meanMm)} mm` : '',
    shown(summary?.minMm) ? `${formatPmtReportNumber(summary.minMm)} mm` : '',
    shown(summary?.maxMm) ? `${formatPmtReportNumber(summary.maxMm)} mm` : '',
    shown(summary?.stdevMm) ? `${formatPmtReportNumber(summary.stdevMm)} mm` : '',
  ]
}

function stats(summary) {
  const source = summary && typeof summary === 'object' ? summary : {}
  const cells = statCells(source)
  const labels = CONCEPT03_STAT_LABELS.slice()
  if (shown(source.conformityShare)) {
    labels.push('CONFORMITÉ')
    cells.push(source.conformityShare)
  }
  const variant = labels.length > CONCEPT03_STAT_LABELS.length ? ' stats-with-conformity' : ''
  return `<div class="stats${variant}">${labels.map((label, index) => `<div class="stat"><b>${label}</b><span>${escapeHtml(cells[index] || '')}</span></div>`).join('')}</div>`
}

function manualCells(count) {
  return `<tr class="manual">${'<td></td>'.repeat(count)}</tr>`
}

function centered(value) {
  return `<td class="center">${value}</td>`
}

function table(rows, showVolume) {
  const volumeHead = showVolume ? '<th>Volume (mm³)</th>' : ''
  const recorded = rows.map((row) => `<tr><td>${escapeHtml(row.point || '')}</td><td>${escapeHtml(row.profil || '')}</td>${centered(escapeHtml(Array.isArray(row.positionCodes) ? row.positionCodes.join(' ') : ''))}${showVolume ? `<td>${escapeHtml(formatStoredNumber(row.volume))}</td>` : ''}${centered(escapeHtml(formatStoredNumber(row.diameter)))}${centered(escapeHtml(formatPmtReportNumber(row.depth)))}</tr>`).join('')
  return `<table><thead><tr><th>Point</th><th>Profil</th><th class="center">Position</th>${volumeHead}<th class="center">Ø moyen (mm)</th><th class="center">PMT (mm)</th></tr></thead><tbody>${recorded}</tbody></table>`
}

function visa(last, total, extra = '', validator = {}) {
  const name = escapeHtml(validator.name || '')
  const role = escapeHtml(validator.role || '')
  return `<div class="continuation"><div class="notice">${extra}<div>La validation du rapport figure en page ${last}/${total}.</div><div>Ce rapport ne peut être reproduit que dans son intégralité, sauf accord écrit du laboratoire.</div></div><div class="stamp">VISA DU<br>VALIDATEUR${name ? `<br>${name}` : ''}${role ? `<br>${role}` : ''}</div></div>`
}

function footer(model, pageNumber, total) {
  return `<div class="footer"><span>${escapeHtml(model.reference)} · Indice ${escapeHtml(model.revisionLabel)}<br>Affaire : ${escapeHtml(model.affaireRst)} · Demande : ${escapeHtml(model.demande)}</span><span>Page ${pageNumber} / ${total}</span></div>`
}

function visualSection(visuals) {
  const list = visuals?.length ? visuals : [{}]
  return list.map((item) => {
    const name = shown(item.libelle) && list.length > 1
      ? `<div class="fields paired"><div class="field"><b>${escapeHtml(item.libelle)}</b><span></span></div></div>`
      : ''
    const visual = [item.description, item.etatApparent, item.anomalies].map((value) => String(value || '').trim()).filter(Boolean).join('\n')
    return `${name}<div class="fields paired">${field(CONCEPT03_VISUAL_LABELS[0], visual)}</div>`
  }).join('')
}

function criteriaBlock(model) {
  const criteria = model.criteria || []
  const criteriaRows = criteria.length
    ? criteria.map((item) => {
      const mark = concept03Evaluation(item.state)
      return `<tr><td>${escapeHtml(item.label || '')}</td><td>${escapeHtml(item.requirement || '')}</td><td>${escapeHtml([item.source, item.reference].filter(shown).join(' · '))}</td><td${mark.className ? ` class="${mark.className}"` : ''}>${escapeHtml(item.state ? mark.label : '')}</td></tr>`
    }).join('')
    : manualCells(4)
  return `<h2>CRITÈRES DE RÉCEPTION</h2><table><thead><tr><th>Critère</th><th>Exigence</th><th>Référence</th><th>Évaluation</th></tr></thead><tbody>${criteriaRows}</tbody></table><div class="fields two">${field(CONCEPT03_CRITERIA_FIELDS[0], model.criteriaDefinition)}${field(CONCEPT03_CRITERIA_FIELDS[1], model.criteriaStandard)}</div>`
}

function intro(model) {
  if (Array.isArray(model.sections)) {
    const sections = model.sections.map((section) => {
      const fields = (section.fields || []).map((item) => field(item.label, item.value)).join('')
      return `<h2>${escapeHtml(section.title || '')}</h2><div class="fields paired">${fields}</div>`
    }).join('')
    return `${sections}${visualSection(model.visuals)}${criteriaBlock(model)}`
  }
  return `<h2>RENSEIGNEMENTS GÉNÉRAUX</h2><div class="fields paired">${field(CONCEPT03_GENERAL_LABELS[0], model.affaire)}${field(CONCEPT03_GENERAL_LABELS[1], model.chantier)}${field(CONCEPT03_GENERAL_LABELS[2], model.testDate)}${field(CONCEPT03_GENERAL_LABELS[3], model.operators)}${field(CONCEPT03_GENERAL_LABELS[4], model.weather)}</div><h2>SURFACE ET PRODUIT CONTRÔLÉS</h2><div class="fields paired">${field(CONCEPT03_SURFACE_LABELS[0], model.section)}${field(CONCEPT03_SURFACE_LABELS[1], model.layer)}${field(CONCEPT03_SURFACE_LABELS[2], shown(model.thickness) ? `${model.thickness} cm` : '')}</div><div class="fields product-line">${field(CONCEPT03_SURFACE_LABELS[3], model.product)}${field(CONCEPT03_SURFACE_LABELS[4], model.formula)}${field(CONCEPT03_SURFACE_LABELS[5], model.manufacturing)}</div><div class="fields workshop-line">${field(CONCEPT03_SURFACE_LABELS[6], model.implementationDate)}${field(CONCEPT03_SURFACE_LABELS[7], model.workshop)}</div>${visualSection(model.visuals)}${criteriaBlock(model)}`
}

function formatSignatureDate(value) {
  const raw = String(value ?? '').trim()
  const stamp = raw.match(/^(\d{4})-(\d{2})-(\d{2})[T\s](\d{2}):(\d{2})/)
  if (stamp) return `${stamp[3]}/${stamp[2]}/${stamp[1]} à ${stamp[4]}:${stamp[5]}`
  const day = raw.match(/^(\d{4})-(\d{2})-(\d{2})$/)
  if (day) return `${day[3]}/${day[2]}/${day[1]}`
  return raw
}

function visaImage(signer) {
  const source = String(signer?.signature_image_data || '').trim()
  if (!source.startsWith('data:image/')) return ''
  return `<img alt="" src="${escapeHtml(source)}" style="max-height:12mm;max-width:42mm;object-fit:contain">`
}

function signerText(signers, fallbackName = '', fallbackDate = '') {
  const list = Array.isArray(signers) ? signers : []
  if (!list.length) {
    return { name: fallbackName, role: '', date: formatSignatureDate(fallbackDate), image: '' }
  }
  return {
    name: list.map((item) => item.signature_display_name || item.email || '').filter(Boolean).join(', '),
    role: list.map((item) => item.signature_role_title || '').filter(Boolean).join(', '),
    date: list.map((item) => formatSignatureDate(item.signed_at)).filter(Boolean).join(', '),
    image: visaImage(list[0]),
  }
}

function signatureCard(title, signer) {
  return `<div class="sig"><strong>${title}</strong><p><b>Nom</b><span>${escapeHtml(signer.name)}</span></p><p><b>Fonction</b><span>${escapeHtml(signer.role)}</span></p><p><b>Date</b><span>${escapeHtml(signer.date)}</span></p><span class="visa">${signer.image || 'Visa / signature'}</span></div>`
}

function signatures(model) {
  const acts = model.documentSignatures?.applicable || {}
  const realised = signerText(acts.realisation, model.operators, '')
  const writer = signerText(acts.redaction)
  const validator = signerText(acts.validation, model.validatorName, model.validatedAt)
  return `<div class="signatures"><h2>VISAS ET VALIDATION</h2><div class="siggrid">${signatureCard('RÉALISÉ PAR', realised)}${signatureCard('RÉDACTEUR', writer)}${signatureCard('VALIDÉ PAR', validator)}</div></div><div class="sign-note">La validation porte sur l’intégralité du rapport, plan d’implantation compris. Le visa graphique n’est pas une signature électronique qualifiée.</div>`
}

const SIGNATURE_MODES = new Set(['final', 'rest', 'signatures', 'afterStats'])

function pageMode(final) {
  if (typeof final === 'string' && final) return final
  return final ? 'final' : 'open'
}

function endingHtml(model, mode) {
  const withStats = mode === 'stats' || mode === 'conclusion' || mode === 'final' || mode === 'rest'
  const withConclusion = mode === 'conclusion' || mode === 'final' || mode === 'rest' || mode === 'afterStats'
  if (!withStats && !withConclusion) return ''
  const summary = model.summary && typeof model.summary === 'object'
    ? { ...model.summary }
    : (shown(model.conformityShare) ? {} : null)
  if (summary && shown(model.conformityShare) && !shown(summary.conformityShare)) {
    summary.conformityShare = model.conformityShare
  }
  const statsHtml = withStats
    ? `${stats(summary)}${(model.surfaceStats || []).map((item) => `<h2>${escapeHtml(item.title || 'SURFACE')}</h2>${stats(item)}`).join('')}${model.historicalNote ? `<div class="muted">${escapeHtml(model.historicalNote)}</div>` : ''}`
    : ''
  const followUp = [model.technicalValidity].filter(shown)
  const conclusionHtml = withConclusion
    ? `<h2>CONCLUSION ET OBSERVATIONS</h2><div class="${concept03ConclusionClass(model)}"><strong>${escapeHtml(model.conclusionLabel)}</strong><div>${escapeHtml(model.complement)}</div>${followUp.map((line) => `<div>${escapeHtml(line)}</div>`).join('')}</div><div class="obs">${escapeHtml(model.comments)}</div>`
    : ''
  return `${statsHtml}${conclusionHtml}`
}

export function concept03ReportPageHtml(model, chunk, index, final, total, next, signaturePage = total) {
  const mode = pageMode(final)
  const rows = Array.isArray(chunk) ? chunk : []
  const showResults = mode !== 'rest' && mode !== 'signatures' && mode !== 'afterStats'
  const surface = shown(model.surfaceLabel) ? ` • SURFACE ${escapeHtml(model.surfaceLabel)}` : ''
  const suite = index && rows.length
    ? `<div class="muted" style="margin-bottom:1mm">Suite de la page ${index} · ${escapeHtml(rows[0]?.point || '')} à ${escapeHtml(rows.at(-1)?.point || '')}</div>`
    : ''
  const volumeNote = !model.renderRows && showResults && !model.showPointVolumes && shown(model.commonVolume)
    ? `<span class="volume-inline">Volume de matériau utilisé : ${escapeHtml(formatStoredNumber(model.commonVolume))} mm³</span>`
    : ''
  const recordedTable = typeof model.renderRows === 'function'
    ? model.renderRows(rows)
    : table(rows, Boolean(model.showPointVolumes))
  const results = showResults
    ? `<h2>RÉSULTATS${surface}${index ? ' (SUITE)' : ''}${volumeNote}</h2>${suite}${recordedTable}`
    : ''
  const content = `<div class="sections">${index === 0 ? intro(model) : ''}${results}${endingHtml(model, mode)}</div>`
  const validator = signerText(model.documentSignatures?.applicable?.validation, model.validatorName, model.validatedAt)
  const continuation = mode === 'open' && next?.length
    ? `<strong>Suite des résultats en page ${index + 2}/${total} · ${escapeHtml(next[0]?.point || '')} à ${escapeHtml(next.at(-1)?.point || '')}</strong>`
    : `<strong>Suite du rapport en page ${index + 2}/${total}</strong>`
  const close = SIGNATURE_MODES.has(mode)
    ? signatures(model)
    : visa(signaturePage, total, continuation, validator)
  const warning = model.unvalidated && index === 0
    ? '<div class="unvalidated"><strong>Document non validé</strong> — prévisualisation. Ce rapport n’est pas un document techniquement approuvé.</div>'
    : ''
  const draftMark = model.draft ? '<div class="draft-mark">BROUILLON</div>' : ''
  const documentTitle = model.documentTitle || 'RAPPORT D’ESSAI • PMT'
  const normTitle = model.normTitle || 'Mesurage de la profondeur de macrotexture par technique volumétrique à la tache'
  return `${draftMark}<div class="head"><img alt="NGE" class="logo" src="/assets/logos/nge-logo.png"><div class="heading"><div class="head-ref">${escapeHtml(model.reference)}<span>Indice ${escapeHtml(model.revisionLabel)}</span></div><strong>${escapeHtml(documentTitle)}</strong><span>${escapeHtml(model.norm)}</span><span class="norm-title">${escapeHtml(normTitle)}</span></div></div><div class="identity"><div><strong>${escapeHtml(model.laboratoryName)}</strong><div class="muted lab-address">${escapeHtml(model.laboratoryAddress)}</div></div></div>${warning}${content}${close}${footer(model, index + 1, total)}`
}

function maxThatFits(rows, index, mode, fits) {
  if (!rows.length || !fits(rows.slice(0, 1), index, mode)) return 0
  let lo = 1
  let hi = rows.length
  let best = 0
  while (lo <= hi) {
    const mid = Math.floor((lo + hi) / 2)
    if (fits(rows.slice(0, mid), index, mode)) {
      best = mid
      lo = mid + 1
    } else {
      hi = mid - 1
    }
  }
  return best
}

const MAX_RESULT_ROWS = 20

export function concept03PageFits(page) {
  const foot = page?.querySelector?.('.footer')
  if (!page || !foot) return false
  const pageRect = page.getBoundingClientRect()
  const scale = page.offsetHeight ? pageRect.height / page.offsetHeight : 1
  const paddingBottom = (parseFloat(getComputedStyle(page).paddingBottom) || 0) * scale
  return foot.getBoundingClientRect().bottom <= pageRect.bottom - paddingBottom + 0.5
}

export function splitRowsByFit(rows, fits) {
  const list = Array.isArray(rows) ? rows : []
  if (!list.length) return [{ rows: [], mode: 'final' }]
  const chunks = []
  let pos = 0
  while (pos < list.length && chunks.length <= list.length) {
    const index = chunks.length
    const remaining = list.slice(pos)
    const pageRows = remaining.slice(0, MAX_RESULT_ROWS)
    const continues = remaining.length > MAX_RESULT_ROWS
    if (!continues && fits(pageRows, index, 'final')) {
      chunks.push({ rows: pageRows, mode: 'final' })
      break
    }
    if (!continues && fits(pageRows, index, 'conclusion')) {
      chunks.push({ rows: pageRows, mode: 'conclusion' })
      chunks.push({ rows: [], mode: 'signatures' })
      break
    }
    if (!continues && fits(pageRows, index, 'stats')) {
      chunks.push({ rows: pageRows, mode: 'stats' })
      chunks.push({ rows: [], mode: 'afterStats' })
      break
    }
    const openMax = maxThatFits(pageRows, index, 'open', fits)
    if (!continues && openMax >= pageRows.length && pageRows.length > 0) {
      chunks.push({ rows: pageRows, mode: 'after' })
      chunks.push({ rows: [], mode: 'rest' })
      break
    }
    const take = Math.max(1, Math.min(openMax || 1, pageRows.length))
    chunks.push({ rows: pageRows.slice(0, take), mode: 'open' })
    pos += take
  }
  return chunks
}
