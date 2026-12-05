const FIXED = [
  ['famille', 'Famille', 12],
  ['categorie', 'Catégorie', 10],
  ['type_produit', 'Type de produit', 9],
  ['groupe', 'Groupe', 8],
  ['granularite', 'Granularité', 8],
  ['classe', 'Classe', 7],
  ['liant', 'Liant', 8],
  ['taux_recyclage', 'Recyclage', 8],
  ['niveau_etude', 'Niveau', 8],
  ['reference_normative', 'Norme', 10],
  ['complement', 'Complément', 14],
]

function filled(value) {
  return String(value ?? '').trim()
}

function same(left, right) {
  const a = filled(left)
  const b = filled(right)
  return Boolean(a) && a.localeCompare(b, 'fr', { sensitivity: 'accent' }) === 0
}

function isEnrobe(row) {
  const family = filled(row?.famille).toLocaleLowerCase('fr')
  const category = filled(row?.categorie).toLocaleLowerCase('fr')
  return family.includes('bitum') || category.includes('enrob') || Boolean(filled(row?.type_produit))
}

export function documentaryDiffers(row) {
  const label = filled(row?.libelle_documentaire)
  if (!label) return false
  return !same(label, row?.type_produit)
}

export function realCommercial(row) {
  const commercial = filled(row?.designation_commerciale)
  if (!commercial) return false
  return !same(commercial, row?.appellation_francaise)
    && !same(commercial, row?.appellation_europeenne)
    && !same(commercial, row?.designation_produit)
}

export function importColumns(rows = []) {
  const enrobe = rows.some(isEnrobe)
  const explicitFrench = rows.some((row) => row?.designation_francaise_identifiee)
  const distinctProduct = rows.some((row) => filled(row?.designation_produit))
  const columns = [{ key: 'code', label: 'Code', rem: 8 }]
  if (!explicitFrench || distinctProduct) {
    columns.push({
      key: explicitFrench ? 'designation_produit' : 'appellation_francaise',
      label: 'Désignation du produit',
      rem: 22,
    })
  }
  if (explicitFrench) {
    columns.push({ key: 'appellation_francaise', label: 'Désignation française', rem: 22 })
  }
  if (enrobe || rows.some((row) => filled(row?.appellation_europeenne))) {
    columns.push({ key: 'appellation_europeenne', label: 'Désignation européenne', rem: 22 })
  }
  if (rows.some(realCommercial)) {
    columns.push({ key: 'designation_commerciale', label: 'Désignation commerciale', rem: 18 })
  }
  for (const [key, label, rem] of FIXED) columns.push({ key, label, rem })
  if (rows.some(documentaryDiffers)) {
    const typeIndex = columns.findIndex((column) => column.key === 'type_produit')
    columns.splice(typeIndex + 1, 0, { key: 'libelle_documentaire', label: 'Libellé documentaire', rem: 16 })
  }
  return columns
}
