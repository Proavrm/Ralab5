export const PROVENANCE_LABEL = {
  extraite: 'Extraite du document',
  referentiel: 'Référentiel',
  manuelle: 'Renseignée manuellement',
  catalogue: 'Catalogue de production',
  inconnue: 'Non connue',
  non_applicable: 'Non applicable',
}

export function siteSuggestion(family) {
  if (family === 'bitumineux') return { label: "Centrale d'enrobage", type: 'centrale_enrobage' }
  if (family === 'granulats') return { label: "Carrière ou usine d'origine", type: 'carriere' }
  if (family === 'betons' || family === 'liants_hydrauliques') return { label: 'Centrale à béton ou usine', type: 'centrale_beton' }
  return { label: 'Site de production', type: 'autre' }
}

export function missingPrompts(family, complement = {}) {
  const prompts = []
  if (!(complement.fabricants || []).length) prompts.push({ key: 'fabricants', label: 'Fabricant', kind: 'list' })
  if (!(complement.fournisseurs || []).length) prompts.push({ key: 'fournisseurs', label: 'Fournisseur', kind: 'list' })
  if (!(complement.sites || []).length) prompts.push({ key: 'sites', label: siteSuggestion(family).label, kind: 'site' })
  if (!complement.code_production && (family === 'bitumineux' || family === 'granulats' || family === 'betons')) {
    prompts.push({ key: 'code_production', label: 'Code de production', kind: 'value' })
  }
  if (!complement.reference_catalogue && (family === 'bitumineux' || family === 'granulats' || family === 'betons')) {
    prompts.push({ key: 'reference_catalogue', label: 'Référence du catalogue', kind: 'value' })
  }
  if (!complement.designation_commerciale) prompts.push({ key: 'designation_commerciale', label: 'Désignation commerciale', kind: 'value' })
  if (!complement.formulation) prompts.push({ key: 'formulation', label: 'Formulation associée', kind: 'value' })
  if (!(complement.laboratoires || []).length) prompts.push({ key: 'laboratoires', label: 'Laboratoire intervenant', kind: 'laboratory' })
  return prompts
}

export function stamp(author, provenance, fields = {}) {
  return {
    ...fields,
    provenance,
    auteur: author || '',
    date: new Date().toISOString(),
    source: fields.source || provenance,
  }
}
