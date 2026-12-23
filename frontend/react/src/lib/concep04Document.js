/** Présentation CONCEP04 PMT. Les données viennent de presentPmtReport, jamais d’un jeu d’exemple. */

import { formatPmtReportNumber, formatStoredNumber } from './pmt/reportPresentation.js'
import { escapeHtml, splitRowsByFit } from './concept03Document.js'

/** Référence documentaire du modèle PMT. Distincte de l’indice du rapport d’essai. */
export const CONCEP04_PMT_DOCUMENT_REF = 'DST-LAB-PMT-001'
export const CONCEP04_PMT_DOCUMENT_INDEX = '01'
export const CONCEP04_PMT_DOCUMENT_FOOTER = `${CONCEP04_PMT_DOCUMENT_REF} · Ind. ${CONCEP04_PMT_DOCUMENT_INDEX}`

export { splitRowsByFit }

function shown(value) {
  return value != null && String(value).trim() !== ''
}

function text(value) {
  return shown(value) ? escapeHtml(value) : ''
}

function evaluationLabel(value) {
  if (value === 'conforme') return 'Conforme'
  if (value === 'non_conforme') return 'Non conforme'
  if (value === 'provisoire') return 'Synthèse provisoire'
  if (value === 'non_evaluee') return 'Non évaluée'
  if (value === 'non_applicable') return 'Non applicable'
  return ''
}

export function concep04ConclusionClass({ conclusionLabel = '', provisional = false } = {}) {
  const label = String(conclusionLabel || '').trim()
  if (provisional) return 'conclusion is-provisional'
  if (label === 'Conforme') return 'conclusion'
  if (label === 'Non conforme') return 'conclusion is-bad'
  return 'conclusion is-plain'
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
  return `<img alt="" src="${escapeHtml(source)}">`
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

function field(label, value, extra = '') {
  return `<div class="field${extra ? ` ${extra}` : ''}"><span>${escapeHtml(label)}</span><strong>${text(value)}</strong></div>`
}

function header(model) {
  const indice = shown(model.revisionLabel) ? `Indice ${escapeHtml(model.revisionLabel)}` : ''
  const norm = shown(model.norm) ? `${escapeHtml(model.norm)}<br>` : ''
  return `<header class="report-header"><div class="logo"><img src="/assets/logos/nge-logo.png" alt="NGE"></div><div class="headmain"><div class="headtext"><h1>RAPPORT D’ESSAI <span class="dot">•</span> PMT</h1><p>${norm}Mesurage de la profondeur de macrotexture par technique volumétrique à la tache</p></div><div class="docref"><small>RÉFÉRENCE RAPPORT</small><b>${text(model.reference)}</b><span>${indice}</span></div></div></header>`
}

function lab(model) {
  return `<div class="lab"><strong>${text(model.laboratoryName) || 'LABORATOIRE'}</strong><span>${text(model.laboratoryAddress)}</span></div>`
}

function draftBanner(model) {
  if (!model.unvalidated) return ''
  return '<div class="draft"><strong>DOCUMENT NON VALIDÉ</strong><span>Prévisualisation — Ce rapport n’est pas un document techniquement approuvé.</span></div>'
}

function visualValue(item) {
  return [item?.description, item?.etatApparent, item?.anomalies].map((value) => String(value || '').trim()).filter(Boolean).join('\n')
}

function intro(model) {
  const visuals = model.visuals?.length ? model.visuals : [{}]
  const visualHtml = visuals.map((item) => {
    const name = shown(item.libelle) && visuals.length > 1 ? `${item.libelle} — ` : ''
    return field(`${name}Description visuelle, état apparent et anomalies visibles`, visualValue(item), 'full observations')
  }).join('')
  const criteria = model.criteria || []
  const criteriaRows = criteria.length
    ? criteria.map((item) => {
      const state = evaluationLabel(item.state)
      const mark = item.state === 'conforme' ? ' class="ok"' : (item.state === 'non_conforme' ? ' class="is-bad"' : '')
      return `<tr><td>${text(item.label)}</td><td>${text(item.requirement)}</td><td>${escapeHtml([item.source, item.reference].filter(shown).join(' · '))}</td><td${mark}>${escapeHtml(item.state ? state : '')}</td></tr>`
    }).join('')
    : '<tr><td></td><td></td><td></td><td></td></tr>'
  const thickness = shown(model.thickness) ? `${model.thickness} cm` : ''
  return `<h2 class="section"><span>Renseignements généraux</span></h2><div class="fields horizontal general-fields">${field('Affaire', model.affaire)}${field('Chantier', model.chantier)}${field('Date d’essai', model.testDate)}${field('Opérateur', model.operators)}${field('Météo', model.weather)}</div><h2 class="section"><span>Surface et produit contrôlés</span></h2><div class="fields horizontal surface-fields">${field('Section contrôlée', model.section)}${field('Couche', model.layer)}${field('Produit contrôlé', model.product)}${field('N° de formule', model.formula)}${field('Lieu de fabrication', model.manufacturing)}${field('Épaisseur de la couche', thickness)}${field('Date de mise en œuvre', model.implementationDate, 'full')}${field('Atelier de mise en œuvre', model.workshop, 'full equipment')}${visualHtml}</div><h2 class="section"><span>Critères de réception</span></h2><table class="criteria"><thead><tr><th>Critère</th><th>Exigence</th><th>Référence</th><th>Évaluation</th></tr></thead><tbody>${criteriaRows}</tbody></table><div class="fields horizontal criteriafields">${field('Définition des critères / objectifs', model.criteriaDefinition)}${field('Référence normative renseignée', model.criteriaStandard)}</div>`
}

function resultsTable(model, rows) {
  const showVolume = Boolean(model.showPointVolumes)
  const volumeHead = showVolume ? '<th>Volume (mm³)</th>' : ''
  const recorded = (rows.length ? rows : [{}]).map((row) => {
    const position = Array.isArray(row.positionCodes) ? row.positionCodes.join(' ') : ''
    return `<tr><td>${text(row.point)}</td><td>${text(row.profil)}</td><td>${text(position)}</td>${showVolume ? `<td>${text(formatStoredNumber(row.volume))}</td>` : ''}<td>${text(formatStoredNumber(row.diameter))}</td><td>${text(formatPmtReportNumber(row.depth))}</td></tr>`
  }).join('')
  const cols = showVolume
    ? '<col style="width:12%"><col style="width:24%"><col style="width:14%"><col style="width:16%"><col style="width:17%"><col style="width:17%">'
    : '<col style="width:13%"><col style="width:29%"><col style="width:16%"><col style="width:22%"><col style="width:20%">'
  return `<table class="results"><colgroup>${cols}</colgroup><thead><tr><th>Point</th><th>Profil</th><th>Position</th>${volumeHead}<th>Ø moyen (mm)</th><th>PMT (mm)</th></tr></thead><tbody>${recorded}</tbody></table>`
}

function statsBlock(summary) {
  const source = summary && typeof summary === 'object' ? summary : {}
  const cells = [
    shown(source.count) ? formatStoredNumber(source.count) : '',
    shown(source.meanMm) ? `${formatPmtReportNumber(source.meanMm)} mm` : '',
    shown(source.minMm) ? `${formatPmtReportNumber(source.minMm)} mm` : '',
    shown(source.maxMm) ? `${formatPmtReportNumber(source.maxMm)} mm` : '',
    shown(source.stdevMm) ? `${formatPmtReportNumber(source.stdevMm)} mm` : '',
  ]
  const labels = ['Mesures', 'Moyenne', 'Minimum', 'Maximum', 'Écart-type']
  return `<div class="stats">${labels.map((label, index) => `<div><span>${label}</span><strong>${escapeHtml(cells[index] || '')}</strong></div>`).join('')}</div>`
}

function signatures(model) {
  const acts = model.documentSignatures?.applicable || {}
  const realised = signerText(acts.realisation, model.operators, '')
  const writer = signerText(acts.redaction)
  const validator = signerText(acts.validation, model.validatorName, model.validatedAt)
  const card = (title, signer) => `<div><h3>${title}</h3><dl><dt>Nom</dt><dd>${text(signer.name)}</dd><dt>Fonction</dt><dd>${text(signer.role)}</dd><dt>Date</dt><dd>${text(signer.date)}</dd></dl><div class="sign-space">${signer.image || 'Visa / signature'}</div></div>`
  return `<h2 class="section"><span>Visas et validation</span></h2><div class="signs">${card('Réalisé par', realised)}${card('Rédacteur', writer)}${card('Validé par', validator)}</div><p class="tiny">La validation porte sur l’intégralité du rapport, plan d’implantation compris. Le visa graphique n’est pas une signature électronique qualifiée.</p>`
}

function footer(model, pageNumber, total) {
  return `<footer class="document-footer"><div class="trace"><span>Affaire : <b>${text(model.affaireRst)}</b></span><span>Demande : <b>${text(model.demande)}</b></span></div><div class="model"><b>${CONCEP04_PMT_DOCUMENT_FOOTER}</b><span>Édité par RaLab</span></div><strong class="page-number">Page ${pageNumber} / ${total}</strong></footer>`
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
  const statsHtml = withStats
    ? `<h2 class="section"><span>Synthèse des mesures</span></h2>${statsBlock(model.summary)}${(model.surfaceStats || []).map((item) => `<div class="surface-stats"><h2 class="section"><span>${escapeHtml(item.title || 'Surface')}</span></h2>${statsBlock(item)}</div>`).join('')}${model.historicalNote ? `<p class="continuation">${escapeHtml(model.historicalNote)}</p>` : ''}`
    : ''
  const conclusionHtml = withConclusion
    ? `<h2 class="section"><span>Conclusion et observations</span></h2><div class="${concep04ConclusionClass(model)}"><strong>${text(model.conclusionLabel)}</strong></div>${shown(model.complement) ? `<p class="continuation">${text(model.complement)}</p>` : ''}${shown(model.comments) ? `<p class="continuation">${text(model.comments)}</p>` : ''}`
    : ''
  return `${statsHtml}${conclusionHtml}`
}

export function concep04ReportPageHtml(model, chunk, index, final, total, next, signaturePage = total) {
  const mode = pageMode(final)
  const rows = Array.isArray(chunk) ? chunk : []
  const showResults = mode !== 'rest' && mode !== 'signatures' && mode !== 'afterStats'
  const volumeNote = showResults && !model.showPointVolumes && shown(model.commonVolume)
    ? `<small>Volume de matériau utilisé : ${escapeHtml(formatStoredNumber(model.commonVolume))} mm³</small>`
    : ''
  const title = index ? 'Résultats (suite)' : 'Résultats'
  const suite = index && rows.length
    ? `<p class="continuation">Suite de la page ${index} · ${text(rows[0]?.point)} à ${text(rows.at(-1)?.point)}</p>`
    : ''
  const results = showResults
    ? `<h2 class="section"><span>${title}</span>${volumeNote}</h2>${suite}${resultsTable(model, rows)}`
    : ''
  const continuation = mode === 'open' && next?.length
    ? `<strong>Suite des résultats en page ${index + 2}/${total} · ${text(next[0]?.point)} à ${text(next.at(-1)?.point)}</strong>`
    : `<strong>Suite du rapport en page ${index + 2}/${total}</strong>`
  const close = SIGNATURE_MODES.has(mode)
    ? signatures(model)
    : `<div class="endnote"><div>${continuation}<br>La validation du rapport figure en page ${signaturePage}/${total}.<br>Ce rapport ne peut être reproduit que dans son intégralité, sauf accord écrit du laboratoire.</div><div class="visa">VISA DU<br>VALIDATEUR</div></div>`
  const watermark = model.draft ? '<div class="watermark">BROUILLON</div>' : ''
  return `${header(model)}${lab(model)}${draftBanner(model)}${index === 0 ? intro(model) : ''}${results}${endingHtml(model, mode)}<div class="push"></div>${close}${footer(model, index + 1, total)}${watermark}`
}

export function concep04PageFits(page) {
  const foot = page?.querySelector?.('.document-footer')
  if (!page || !foot) return false
  const pageRect = page.getBoundingClientRect()
  const scale = page.offsetHeight ? pageRect.height / page.offsetHeight : 1
  const paddingBottom = (parseFloat(getComputedStyle(page).paddingBottom) || 0) * scale
  const blocks = [...page.querySelectorAll('.endnote, .tiny, .signs, .conclusion, .stats, .results, .section')]
  const last = blocks.at(-1)
  if (last) {
    return last.getBoundingClientRect().bottom <= foot.getBoundingClientRect().top - 2
  }
  return foot.getBoundingClientRect().bottom <= pageRect.bottom - paddingBottom + 0.5
}
