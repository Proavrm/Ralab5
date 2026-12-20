/** Données Portance pour le générateur Concept03 unique. Aucun HTML de coquille. */

import { concept03Evaluation } from '../concept03Document.js'
import { combinedVisualDescription, displayedLayerThickness } from '../ftp/sheetCascade.js'

function shown(value) {
  return value != null && String(value).trim() !== ''
}

function frenchDate(value) {
  const match = String(value || '').trim().match(/^(\d{4})-(\d{2})-(\d{2})/)
  return match ? `${match[3]}/${match[2]}/${match[1]}` : String(value || '').trim()
}

function withUnit(value, unit) {
  const raw = String(value || '').trim()
  if (!raw) return ''
  if (raw.toLowerCase().includes(String(unit).toLowerCase())) return raw
  return `${raw} ${unit}`
}

function escapeCell(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[char]))
}

function resultsTable(columns, rows) {
  const head = (columns || []).map((column) => `<th${column.align === 'center' ? ' class="center"' : ''}>${escapeCell(column.label)}</th>`).join('')
  const body = (rows || []).map((row) => `<tr>${(columns || []).map((column) => {
    const raw = row?.[column.key]
    if (column.evaluation) {
      const mark = concept03Evaluation(raw)
      const classes = ['center', mark.className].filter(Boolean).join(' ')
      return `<td class="${classes}">${escapeCell(mark.label)}</td>`
    }
    return `<td${column.align === 'center' ? ' class="center"' : ''}>${escapeCell(raw == null ? '' : raw)}</td>`
  }).join('')}</tr>`).join('')
  return `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`
}

function identityText(value) {
  return value == null ? '' : String(value).trim()
}

export function portanceCatalogPresentation(payload = {}) {
  const body = payload && typeof payload === 'object' ? payload : {}
  return {
    productionSite: identityText(body.lieu_production) || identityText(body.lieu_fabrication),
    ftp: identityText(body.ftp_identifiant),
    ftpVersion: identityText(body.ftp_version),
    product: identityText(body.produit_controle) || identityText(body.ftp_designation),
    formula: identityText(body.formulation_produit) || identityText(body.numero_formule),
    material: identityText(body.nature_materiau),
    grading: identityText(body.granularite),
  }
}

export function portanceSheetIdentity(feuille = {}, payload = {}) {
  const sheet = feuille && typeof feuille === 'object' ? feuille : {}
  const body = payload && typeof payload === 'object' ? payload : {}
  return {
    affaire: identityText(sheet.affaire_nge) || identityText(body.affaire_nge),
    affaireRst: identityText(sheet.affaire_reference) || identityText(body.affaire_rst),
    chantier: identityText(sheet.affaire_chantier) || identityText(sheet.chantier) || identityText(body.chantier),
    demande: identityText(sheet.demande_reference) || identityText(body.demande_reference),
  }
}

export function portanceConcept03Model(input = {}) {
  const thickness = displayedLayerThickness({
    epaisseur_couche: input.layerThickness,
    epaisseur_prevue: input.plannedThickness,
    epaisseur_reelle: input.actualThickness,
  })
  const thicknessFields = thickness.conflict
    ? [
      { label: 'ÉPAISSEUR PRÉVUE (cm)', value: withUnit(thickness.planned, 'cm') },
      { label: 'ÉPAISSEUR RÉELLE (cm)', value: withUnit(thickness.actual, 'cm') },
    ]
    : [{ label: 'ÉPAISSEUR DE LA COUCHE (cm)', value: withUnit(thickness.value, 'cm') }]
  const criteria = (Array.isArray(input.criteria) ? input.criteria : [])
    .filter((row) => row && row.actif !== false)
    .map((row) => ({
      label: row.label || row.designation || '',
      requirement: row.requirement || [row.seuil, row.unite].filter(shown).join(' '),
      source: row.source || '',
      reference: row.reference || '',
      state: row.state || 'non_evaluee',
    }))
    .filter((row) => row.label || row.requirement)
  return {
    reference: input.reference || '',
    revisionLabel: input.revisionLabel || '',
    affaire: input.affaire || '',
    affaireRst: input.affaireRst || '',
    demande: input.demande || '',
    chantier: input.chantier || '',
    documentTitle: `RAPPORT D’ESSAI • ${input.method || ''}`,
    norm: input.norm || '',
    normTitle: input.methodTitle || '',
    laboratoryName: input.laboratoryName || '',
    laboratoryAddress: input.laboratoryAddress || '',
    sections: [
      {
        title: 'RENSEIGNEMENTS GÉNÉRAUX',
        fields: [
          { label: 'AFFAIRE', value: input.affaire },
          { label: 'CHANTIER', value: input.chantier },
          { label: 'DATE D’ESSAI', value: frenchDate(input.testDate) },
          { label: 'OPÉRATEUR', value: input.operators },
          { label: 'MÉTÉO', value: input.weather },
          { label: 'MATÉRIEL UTILISÉ', value: input.equipment },
          { label: 'SECTION CONTRÔLÉE', value: input.section },
        ],
      },
      {
        title: 'MATÉRIAU ET COUCHE',
        fields: [
          { label: 'LIEU DE PRODUCTION', value: input.productionSite },
          { label: 'PRODUIT', value: input.product },
          { label: 'FORMULATION', value: input.formula },
          { label: 'NATURE', value: input.material },
          { label: 'GRANULARITÉ', value: input.grading },
          { label: 'RÉFÉRENCE FTP', value: input.ftp },
          { label: 'VERSION DOCUMENTAIRE', value: input.ftpVersion },
          { label: 'PARTIE D’OUVRAGE', value: input.structurePart },
          { label: 'COUCHE CONTRÔLÉE', value: input.layer },
          ...thicknessFields,
          { label: 'DIAMÈTRE DE PLAQUE', value: withUnit(input.plateDiameter, 'mm') },
          { label: 'DATE DE MISE EN ŒUVRE', value: frenchDate(input.implementationDate) },
        ],
      },
    ],
    visuals: [{ description: combinedVisualDescription({
      description_visuelle: input.visualDescription,
      constat_visuel: input.constatVisuel,
    }) }],
    criteria,
    criteriaDefinition: input.criteriaDefinition || '',
    criteriaStandard: input.criteriaStandard || '',
    summary: input.summary || null,
    surfaceStats: input.surfaceStats || [],
    conclusionLabel: input.conclusionLabel || '',
    conformityShare: input.conformityShare || '',
    technicalValidity: input.technicalValidity || '',
    complement: input.complement || '',
    comments: input.comments || '',
    documentSignatures: input.documentSignatures || null,
    validatorName: input.validatorName || '',
    validatedAt: input.validatedAt || '',
    unvalidated: Boolean(input.unvalidated),
    renderRows: (rows) => resultsTable(input.columns || [], rows),
  }
}
