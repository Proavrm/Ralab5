/** Coquille Concept03 pour la portance. Le document PMT n'est pas modifié. */

import { escapeHtml, splitRowsByFit } from '../concept03Document.js'

function shown(value) {
  return value != null && String(value).trim() !== ''
}

function field(label, value) {
  return `<div class="field"><b>${escapeHtml(label)}</b><span>${escapeHtml(shown(value) ? value : '')}</span></div>`
}

function footer(model, pageNumber, total) {
  return `<div class="footer"><span>${escapeHtml(model.reference)} · Indice ${escapeHtml(model.revisionLabel)}<br>Affaire RST : ${escapeHtml(model.affaireRst)} · Demande : ${escapeHtml(model.demande)}</span><span>Page ${pageNumber} / ${total}</span></div>`
}

function formatSignatureDate(value) {
  const raw = String(value ?? '').trim()
  const stamp = raw.match(/^(\d{4})-(\d{2})-(\d{2})[T\s](\d{2}):(\d{2})/)
  if (stamp) return `${stamp[3]}/${stamp[2]}/${stamp[1]} à ${stamp[4]}:${stamp[5]}`
  const day = raw.match(/^(\d{4})-(\d{2})-(\d{2})$/)
  if (day) return `${day[3]}/${day[2]}/${day[1]}`
  return raw
}

function signerText(signers, fallbackName = '', fallbackDate = '') {
  const list = Array.isArray(signers) ? signers : []
  if (!list.length) return { name: fallbackName, role: '', date: formatSignatureDate(fallbackDate) }
  return {
    name: list.map((item) => item.signature_display_name || item.email || '').filter(Boolean).join(', '),
    role: list.map((item) => item.signature_role_title || '').filter(Boolean).join(', '),
    date: list.map((item) => formatSignatureDate(item.signed_at)).filter(Boolean).join(', '),
  }
}

function signatureCard(title, signer) {
  return `<div class="sig"><strong>${title}</strong><p><b>Nom</b><span>${escapeHtml(signer.name)}</span></p><p><b>Fonction</b><span>${escapeHtml(signer.role)}</span></p><p><b>Date</b><span>${escapeHtml(signer.date)}</span></p><span class="visa">Visa / signature</span></div>`
}

function signatures(model) {
  const acts = model.documentSignatures?.applicable || {}
  const realised = signerText(acts.realisation, model.operators, '')
  const writer = signerText(acts.redaction)
  const validator = signerText(acts.validation, model.validatorName, model.validatedAt)
  return `<div class="signatures"><h2>VISAS ET VALIDATION</h2><div class="siggrid">${signatureCard('RÉALISÉ PAR', realised)}${signatureCard('RÉDACTEUR', writer)}${signatureCard('VALIDÉ PAR', validator)}</div></div><div class="sign-note">La validation porte sur l’intégralité du rapport. Les pages d’implantation seront ajoutées lorsque le raccordement validé sur la PMT sera disponible. Le visa graphique n’est pas une signature électronique qualifiée.</div>`
}

function resultsTable(columns, rows) {
  const head = columns.map((column) => `<th${column.align === 'center' ? ' class="center"' : ''}>${escapeHtml(column.label)}</th>`).join('')
  const body = rows.map((row) => `<tr>${columns.map((column) => {
    const value = row?.[column.key]
    return `<td${column.align === 'center' ? ' class="center"' : ''}>${escapeHtml(value == null ? '' : value)}</td>`
  }).join('')}</tr>`).join('')
  return `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`
}

function intro(model) {
  const criteria = model.criteria || []
  const criteriaRows = criteria.length
    ? criteria.map((item) => `<tr><td>${escapeHtml(item.designation || '')}</td><td>${escapeHtml(item.seuil || '')}</td><td>${escapeHtml(item.unite || '')}</td><td>${escapeHtml([item.source, item.reference].filter(shown).join(' · '))}</td><td>${item.actif ? 'Activé' : 'Non activé'}</td></tr>`).join('')
    : '<tr><td></td><td></td><td></td><td></td><td></td></tr>'
  return `<h2>RENSEIGNEMENTS GÉNÉRAUX</h2><div class="fields paired">${field('AFFAIRE', model.affaire)}${field('CHANTIER', model.chantier)}${field('DATE D’ESSAI', model.testDate)}${field('OPÉRATEUR', model.operators)}${field('MÉTÉO', model.weather)}${field('SECTION CONTRÔLÉE', model.section)}</div><h2>MATÉRIAU ET COUCHE</h2><div class="fields paired">${field('LIEU DE PRODUCTION', model.productionSite)}${field('FTP', model.ftp)}${field('VERSION FTP', model.ftpVersion)}${field('PRODUIT CONTRÔLÉ', model.product)}${field('FORMULATION', model.formula)}${field('NATURE', model.material)}${field('GRANULARITÉ', model.grading)}${field('PARTIE D’OUVRAGE', model.structurePart)}${field('COUCHE', model.layer)}${field('ÉPAISSEUR PRÉVUE', model.plannedThickness)}${field('ÉPAISSEUR RÉELLE', model.actualThickness)}${field('DATE DE MISE EN ŒUVRE', model.implementationDate)}</div><h2>CRITÈRES DE RÉCEPTION</h2><table><thead><tr><th>Critère</th><th>Seuil</th><th>Unité</th><th>Référence</th><th>Activation</th></tr></thead><tbody>${criteriaRows}</tbody></table><p class="muted">${escapeHtml(model.ftpNotice || '')}</p>`
}

function ending(model) {
  const lines = (model.stats || []).map((item) => `<div>${escapeHtml(item)}</div>`).join('')
  return `<h2>STATISTIQUES</h2><div class="muted">${lines}</div><h2>CONCLUSION ET OBSERVATIONS</h2><div class="obs"><strong>${escapeHtml(model.conclusionLabel)}</strong><div>${escapeHtml(model.comments)}</div></div>`
}

export function portanceConcept03PageHtml(model, rows, index, mode, total) {
  const recorded = Array.isArray(rows) ? rows : []
  const showResults = mode !== 'signatures'
  const results = showResults
    ? `<h2>RÉSULTATS${index ? ' (SUITE)' : ''}</h2>${recorded.length ? resultsTable(model.columns || [], recorded) : '<p class="muted">Aucun point.</p>'}`
    : ''
  const content = `<div class="sections">${index === 0 ? intro(model) : ''}${results}${mode === 'final' || mode === 'signatures' ? ending(model) : ''}</div>`
  const close = mode === 'final' || mode === 'signatures' ? signatures(model) : `<div class="continuation"><div class="notice"><strong>Suite du rapport en page ${index + 2}/${total}</strong></div></div>`
  const warning = model.unvalidated && index === 0
    ? '<div class="unvalidated"><strong>Document non validé</strong> — prévisualisation. Ce rapport n’est pas un document techniquement approuvé.</div>'
    : ''
  return `<div class="head"><div class="heading"><div class="head-ref">${escapeHtml(model.reference)}<span>Indice ${escapeHtml(model.revisionLabel)}</span></div><strong>RAPPORT D’ESSAI • ${escapeHtml(model.method)}</strong><span>${escapeHtml(model.norm)}</span><span class="norm-title">${escapeHtml(model.methodTitle)}</span></div></div><div class="identity"><div><strong>${escapeHtml(model.laboratoryName || 'LABORATOIRE')}</strong></div></div>${warning}${content}${close}${footer(model, index + 1, total)}`
}

export function splitPortanceConcept03(rows, fits) {
  return splitRowsByFit(rows, fits)
}
