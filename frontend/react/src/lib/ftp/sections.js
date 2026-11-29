const SECTION_DEFS = [
  { id: 'identification', label: 'Identification' },
  { id: 'acteurs', label: 'Fabricants, fournisseurs et sites' },
  { id: 'formulations', label: 'Formulations' },
  { id: 'composition', label: 'Composition' },
  { id: 'caracteristiques', label: 'Caractéristiques techniques' },
  { id: 'performances', label: 'Performances' },
  { id: 'domaine', label: "Domaine d'emploi" },
  { id: 'documents', label: 'Documents' },
  { id: 'historique', label: 'Historique' },
  { id: 'utilisations', label: 'Utilisations' },
]

export function visibleSections(product, values = []) {
  if (!product) return []
  const present = new Set(['identification'])
  if (product.manufacturerId || product.supplierIds?.length || product.siteIds?.length) present.add('acteurs')
  if (product.formulations?.length) present.add('formulations')
  if (product.composition?.length) present.add('composition')
  const natures = new Set(values.map((item) => item.nature).filter(Boolean))
  if (natures.has('caracteristique') || natures.has('composition')) present.add('caracteristiques')
  if (natures.has('performance')) present.add('performances')
  if (String(product.domaineEmploi || '').trim()) present.add('domaine')
  if (product.documentIds?.length || product.documents?.length) present.add('documents')
  if (product.history?.length) present.add('historique')
  if (product.uses?.length) present.add('utilisations')
  return SECTION_DEFS.filter((item) => present.has(item.id))
}
