const FRAME_DEFS = [
  { id: 'identification', label: 'Identification et acteurs' },
  { id: 'formulation', label: 'Formulation et composition' },
  { id: 'mesures', label: 'Caractéristiques techniques et performances' },
  { id: 'courbes', label: 'Courbes et tableaux de résultats' },
  { id: 'domaine', label: "Domaine d'emploi" },
  { id: 'documents', label: 'Documents sources' },
  { id: 'historique', label: 'Historique des versions et utilisations' },
]

const MIX_FAMILIES = new Set(['bitumineux', 'betons', 'materiaux_traites', 'produits_routiers'])
const CURVE_FAMILIES = new Set(['bitumineux', 'granulats', 'sols', 'materiaux_traites', 'materiaux_alternatifs', 'produits_routiers'])
const PERFORMANCE_FAMILIES = new Set(['bitumineux', 'betons', 'materiaux_traites', 'geosynthetiques', 'metaux', 'produits_routiers'])
const BINDER_CATEGORIES = new Set([
  'liant',
  'bitumes',
  'bitumes_modifies',
  'emulsions',
  'ciments',
  'chaux',
  'liants_hydrauliques_routiers',
])

function profile(product) {
  const family = product.familyCode || ''
  const category = product.categoryCode || ''
  if (!family || family === 'inconnue') {
    return { formulation: true, caracteristiques: true, performances: true, courbes: true }
  }
  const binder = BINDER_CATEGORIES.has(category) || family === 'liants_hydrauliques' || family === 'adjuvants'
  return {
    formulation: MIX_FAMILIES.has(family) && !binder,
    caracteristiques: true,
    performances: PERFORMANCE_FAMILIES.has(family) && !binder,
    courbes: CURVE_FAMILIES.has(family) && !binder,
  }
}

function hasActors(product) {
  return Boolean(
    product.manufacturerId
    || product.manufacturerName
    || product.supplierIds?.length
    || product.supplierName
    || product.siteIds?.length
    || product.siteNames?.length,
  )
}

export function sheetContent(product, values = []) {
  const allowed = product ? profile(product) : null
  const compositionValues = values.filter((item) => item.nature === 'composition')
  const characteristics = values.filter((item) => item.nature === 'caracteristique')
  const performances = values.filter((item) => item.nature === 'performance')
  const seriesValues = values.filter((item) => item.nature === 'serie')
  const formulation = {
    formulations: product?.formulations || [],
    composition: product?.composition || [],
    values: compositionValues,
  }
  const curves = [
    ...(product?.series || []),
    ...(product?.curves || []),
    ...seriesValues,
  ]
  const compositionAsTable = Boolean(!allowed?.formulation && (formulation.composition.length || formulation.values.length))
  return {
    allowed,
    hasActors: product ? hasActors(product) : false,
    formulation,
    characteristics: allowed?.caracteristiques ? characteristics : [],
    performances: allowed?.performances ? performances : [],
    curves: allowed?.courbes ? curves : [],
    compositionAsTable,
  }
}

export function visibleSections(product, values = []) {
  if (!product) return []
  const content = sheetContent(product, values)
  const present = new Set(['identification'])
  const formulationFilled = content.formulation.formulations.length
    || content.formulation.composition.length
    || content.formulation.values.length
  if (content.allowed.formulation && formulationFilled) present.add('formulation')
  if (content.characteristics.length || content.performances.length) present.add('mesures')
  if (content.allowed.courbes && (content.curves.length || content.compositionAsTable)) present.add('courbes')
  if (String(product.domaineEmploi || '').trim()) present.add('domaine')
  if (product.documentIds?.length || product.documents?.length) present.add('documents')
  if (product.versions?.length || product.history?.length || product.uses?.length) present.add('historique')
  return FRAME_DEFS.filter((item) => present.has(item.id))
}
