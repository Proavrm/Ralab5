/** Intitulés permanents du Concept 03 PMT. Une valeur absente ne retire pas le champ. */

export const CONCEPT03_GENERAL_LABELS = Object.freeze([
  'AFFAIRE',
  'CHANTIER',
  'DATE D’ESSAI',
  'OPÉRATEUR',
  'MÉTÉO',
])

export const CONCEPT03_SURFACE_LABELS = Object.freeze([
  'SECTION CONTRÔLÉE',
  'COUCHE',
  'ÉPAISSEUR DE LA COUCHE',
  'PRODUIT CONTRÔLÉ',
  'N° DE FORMULE',
  'LIEU DE FABRICATION',
  'DATE DE MISE EN ŒUVRE',
  'ATELIER DE MISE EN ŒUVRE',
])

export const CONCEPT03_VISUAL_LABELS = Object.freeze([
  'DESCRIPTION VISUELLE',
  'ÉTAT APPARENT',
  'ANOMALIES VISIBLES',
])

export const CONCEPT03_CRITERIA_FIELDS = Object.freeze([
  'DÉFINITION DES CRITÈRES / OBJECTIFS',
  'RÉFÉRENCE NORMATIVE RENSEIGNÉE',
])

export const CONCEPT03_STAT_LABELS = Object.freeze([
  'MESURES',
  'MOYENNE',
  'MINIMUM',
  'MAXIMUM',
  'ÉCART-TYPE',
])

export const CONCEPT03_SECTIONS = Object.freeze([
  'RENSEIGNEMENTS GÉNÉRAUX',
  'SURFACE ET PRODUIT CONTRÔLÉS',
  'CRITÈRES DE RÉCEPTION',
  'RÉSULTATS',
  'CONCLUSION ET OBSERVATIONS',
  'VISAS ET VALIDATION',
])

export function concept03ConclusionClass({ conclusionLabel = '', provisional = false } = {}) {
  const label = String(conclusionLabel || '').trim()
  if (provisional) return 'conclusion is-provisional'
  if (label === 'Conforme') return 'conclusion'
  return 'conclusion is-plain'
}

export function concept03PmtLabels() {
  return {
    sections: CONCEPT03_SECTIONS,
    general: CONCEPT03_GENERAL_LABELS,
    surface: CONCEPT03_SURFACE_LABELS,
    visual: CONCEPT03_VISUAL_LABELS,
    criteria: CONCEPT03_CRITERIA_FIELDS,
    statistics: CONCEPT03_STAT_LABELS,
    footer: ['Affaire RST', 'Demande'],
  }
}
