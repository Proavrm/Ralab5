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

function statCells(summary) {
  return [
    shown(summary?.count) ? formatStoredNumber(summary.count) : '',
    shown(summary?.meanMm) ? `${formatPmtReportNumber(summary.meanMm)} mm` : '',
    shown(summary?.minMm) ? `${formatPmtReportNumber(summary.minMm)} mm` : '',
    shown(summary?.maxMm) ? `${formatPmtReportNumber(summary.maxMm)} mm` : '',
    shown(summary?.stdevMm) ? `${formatPmtReportNumber(summary.stdevMm)} mm` : '',
  ]
}

function stats(summary) {
  return `<div class="stats">${CONCEPT03_STAT_LABELS.map((label, index) => `<div class="stat"><b>${label}</b><span>${escapeHtml(statCells(summary)[index])}</span></div>`).join('')}</div>`
}

function manualCells(count) {
  return `<tr class="manual">${'<td></td>'.repeat(count)}</tr>`
}

function table(rows) {
  const recorded = rows.map((row) => `<tr><td>${escapeHtml(row.point || '')}</td><td>${escapeHtml(row.profil || '')}</td><td>${escapeHtml(Array.isArray(row.positionCodes) ? row.positionCodes.join(' ') : '')}</td><td>${escapeHtml(formatStoredNumber(row.volume))}</td><td>${escapeHtml(formatStoredNumber(row.diameter))}</td><td>${escapeHtml(formatPmtReportNumber(row.depth))}</td></tr>`).join('')
  return `<table><thead><tr><th>Point</th><th>Profil</th><th>Position</th><th>Volume (mm³)</th><th>Ø moyen (mm)</th><th>PMT (mm)</th></tr></thead><tbody>${recorded}</tbody></table>`
}

function visa(last, total, extra = '', validator = {}) {
  const name = escapeHtml(validator.name || '')
  const role = escapeHtml(validator.role || '')
  return `<div class="continuation"><div class="notice">${extra}<div>La validation du rapport figure en page ${last}/${total}.</div><div>Ce rapport ne peut être reproduit que dans son intégralité, sauf accord écrit du laboratoire.</div></div><div class="stamp">VISA DU<br>VALIDATEUR${name ? `<br>${name}` : ''}${role ? `<br>${role}` : ''}</div></div>`
}

function footer(model, pageNumber, total) {
  return `<div class="footer"><span>${escapeHtml(model.reference)} · Indice ${escapeHtml(model.revisionLabel)}<br>Affaire RST : ${escapeHtml(model.affaireRst)} · Demande : ${escapeHtml(model.demande)}</span><span>Page ${pageNumber} / ${total}</span></div>`
}

function intro(model) {
  const visuals = model.visuals?.length ? model.visuals : [{}]
  const criteria = model.criteria || []
  const criteriaRows = criteria.length
    ? criteria.map((item) => {
      const label = evaluationLabel(item.state)
      return `<tr><td>${escapeHtml(item.label || '')}</td><td>${escapeHtml(item.requirement || '')}</td><td>${escapeHtml([item.source, item.reference].filter(shown).join(' · '))}</td><td${label === 'Conforme' ? ' class="ok"' : ''}>${escapeHtml(label)}</td></tr>`
    }).join('')
    : manualCells(4)
  return `<h2>RENSEIGNEMENTS GÉNÉRAUX</h2><div class="fields paired">${field(CONCEPT03_GENERAL_LABELS[0], model.affaire)}${field(CONCEPT03_GENERAL_LABELS[1], model.chantier)}${field(CONCEPT03_GENERAL_LABELS[2], model.testDate)}${field(CONCEPT03_GENERAL_LABELS[3], model.operators)}${field(CONCEPT03_GENERAL_LABELS[4], model.weather)}</div><h2>SURFACE ET PRODUIT CONTRÔLÉS</h2><div class="fields paired">${field(CONCEPT03_SURFACE_LABELS[0], model.section)}${field(CONCEPT03_SURFACE_LABELS[1], model.layer)}${field(CONCEPT03_SURFACE_LABELS[2], shown(model.thickness) ? `${model.thickness} cm` : '')}${field(CONCEPT03_SURFACE_LABELS[3], model.product)}${field(CONCEPT03_SURFACE_LABELS[4], model.formula)}${field(CONCEPT03_SURFACE_LABELS[5], model.manufacturing)}</div><div class="fields two visual-state paired">${field(CONCEPT03_SURFACE_LABELS[6], model.implementationDate)}${field(CONCEPT03_SURFACE_LABELS[7], model.workshop)}${visuals.map((item) => `${shown(item.libelle) && visuals.length > 1 ? `<div class="field"><b>${escapeHtml(item.libelle)}</b><span></span></div>` : ''}${field(CONCEPT03_VISUAL_LABELS[0], item.description)}${field(CONCEPT03_VISUAL_LABELS[1], item.etatApparent)}${field(CONCEPT03_VISUAL_LABELS[2], item.anomalies)}`).join('')}</div><h2>CRITÈRES DE RÉCEPTION</h2><table><thead><tr><th>Critère</th><th>Exigence</th><th>Référence</th><th>Évaluation</th></tr></thead><tbody>${criteriaRows}</tbody></table><div class="fields two">${field(CONCEPT03_CRITERIA_FIELDS[0], model.criteriaDefinition)}${field(CONCEPT03_CRITERIA_FIELDS[1], model.criteriaStandard)}</div>`
}

function visaImage(signer) {
  const source = String(signer?.signature_image_data || '').trim()
  if (!source.startsWith('data:image/')) return ''
  return `<img alt="" src="${escapeHtml(source)}" style="max-height:12mm;max-width:42mm;object-fit:contain">`
}

function signerText(signers, fallbackName = '', fallbackDate = '') {
  const list = Array.isArray(signers) ? signers : []
  if (!list.length) {
    return { name: fallbackName, role: '', date: fallbackDate, image: '' }
  }
  return {
    name: list.map((item) => item.signature_display_name || item.email || '').filter(Boolean).join(', '),
    role: list.map((item) => item.signature_role_title || '').filter(Boolean).join(', '),
    date: list.map((item) => item.signed_at || '').filter(Boolean).join(', '),
    image: visaImage(list[0]),
  }
}

function signatureCard(title, hint, signer) {
  return `<div class="sig"><strong>${title}</strong><div class="muted">${escapeHtml(hint)}</div><p>Nom : ${escapeHtml(signer.name)}</p><p>Fonction : ${escapeHtml(signer.role)}</p><p>Date : ${escapeHtml(signer.date)}</p><span class="visa">${signer.image || 'Visa / signature'}</span></div>`
}

function signatures(model) {
  const acts = model.documentSignatures?.applicable || {}
  const realised = signerText(acts.realisation, model.operators, '')
  const writer = signerText(acts.redaction)
  const validator = signerText(acts.validation, model.validatorName, model.validatedAt)
  return `<div class="signatures"><h2>VISAS ET VALIDATION</h2><div class="siggrid">${signatureCard('RÉALISÉ PAR', 'Opérateur(s)', realised)}${signatureCard('RÉDACTEUR', writer.role, writer)}${signatureCard('VALIDÉ PAR', validator.role, validator)}</div></div><div class="sign-note">La validation porte sur l’intégralité du rapport, plan d’implantation compris. Le visa graphique n’est pas une signature électronique qualifiée.</div>`
}

export function concept03ReportPageHtml(model, chunk, index, final, total, next, signaturePage = total) {
  const surface = shown(model.surfaceLabel) ? ` • SURFACE ${escapeHtml(model.surfaceLabel)}` : ''
  const suite = index ? `<div class="muted" style="margin-bottom:1mm">Suite de la page ${index} · ${escapeHtml(chunk[0]?.point || '')} à ${escapeHtml(chunk.at(-1)?.point || '')}</div>` : ''
  const ending = final ? `${stats(model.summary)}${(model.surfaceStats || []).map((item) => `<h2>${escapeHtml(item.title || 'SURFACE')}</h2>${stats(item)}`).join('')}${model.historicalNote ? `<div class="muted">${escapeHtml(model.historicalNote)}</div>` : ''}<h2>CONCLUSION ET OBSERVATIONS</h2><div class="${concept03ConclusionClass(model)}"><strong>${escapeHtml(model.conclusionLabel)}</strong><div>${escapeHtml(model.complement)}</div></div><div class="obs">${escapeHtml(model.comments)}</div>` : ''
  const content = `<div class="sections">${index === 0 ? intro(model) : ''}<h2>RÉSULTATS${surface}${index ? ' (SUITE)' : ''}</h2>${suite}${table(chunk)}${ending}</div>`
  const close = final
    ? signatures(model)
    : visa(signaturePage, total, `<strong>Suite des résultats en page ${index + 2}/${total} · ${escapeHtml(next?.[0]?.point || '')} à ${escapeHtml(next?.at(-1)?.point || '')}</strong>`, signerText(model.documentSignatures?.applicable?.validation, model.validatorName, model.validatedAt))
  const warning = model.unvalidated && index === 0
    ? '<div class="unvalidated"><strong>Document non validé</strong> — prévisualisation. Ce rapport n’est pas un document techniquement approuvé.</div>'
    : ''
  return `<div class="head"><img alt="NGE" class="logo" src="/assets/logos/nge-logo.png"><div class="heading"><div class="head-ref">${escapeHtml(model.reference)}<span>Indice ${escapeHtml(model.revisionLabel)}</span></div><strong>RAPPORT D’ESSAI • PMT</strong><span>${escapeHtml(model.norm)}</span><span class="norm-title">Mesurage de la profondeur de macrotexture par technique volumétrique à la tache</span></div></div><div class="identity"><div><strong>${escapeHtml(model.laboratoryName)}</strong><div class="muted lab-address">${escapeHtml(model.laboratoryAddress)}</div></div></div>${warning}${content}${close}${footer(model, index + 1, total)}`
}

export function splitRowsByFit(rows, fits) {
  const list = Array.isArray(rows) ? rows : []
  if (!list.length) return [[]]
  const chunks = []
  let pos = 0
  while (pos < list.length && chunks.length <= list.length) {
    const index = chunks.length
    const remaining = list.slice(pos)
    if (fits(remaining, index, true)) {
      chunks.push(remaining)
      break
    }
    let lo = 1
    let hi = remaining.length - 1
    let best = 0
    while (lo <= hi) {
      const mid = Math.floor((lo + hi) / 2)
      if (fits(remaining.slice(0, mid), index, false)) {
        best = mid
        lo = mid + 1
      } else {
        hi = mid - 1
      }
    }
    const take = best || 1
    chunks.push(remaining.slice(0, take))
    pos += take
  }
  return chunks
}
