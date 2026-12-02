const OPTIONAL = [
  ['appellation_europeenne', 'Appellation européenne'],
  ['appellation_francaise', 'Appellation française'],
  ['groupe', 'Gamme de production'],
  ['granularite', 'Granularité'],
  ['classe', 'Classe'],
  ['liant', 'Liant'],
  ['taux_recyclage', 'Taux de recyclage'],
  ['niveau_etude', 'Niveau de formulation'],
]

function filled(value) {
  return String(value ?? '').trim()
}

function distinctValues(references, key) {
  return new Set(references.map((row) => filled(row[key])).filter(Boolean))
}

export function referenceColumns(references = []) {
  const columns = [{ key: 'code', label: 'Code de production' }]
  for (const [key, label] of OPTIONAL) {
    if (references.some((row) => filled(row[key]))) columns.push({ key, label })
  }
  if (references.some((row) => {
    const commercial = filled(row.designation_commerciale)
    return commercial && commercial.localeCompare(filled(row.appellation_francaise), 'fr', { sensitivity: 'accent' }) !== 0
  })) {
    const gamme = columns.findIndex((column) => column.key === 'groupe')
    const column = { key: 'designation_commerciale', label: 'Désignation commerciale' }
    columns.splice(gamme === -1 ? columns.length : gamme, 0, column)
  }
  if (distinctValues(references, 'site_nom').size > 1) columns.push({ key: 'site_nom', label: 'Site' })
  if (distinctValues(references, 'famille').size > 1) columns.push({ key: 'famille', label: 'Famille' })
  columns.push({ key: 'etat', label: 'État documentaire' })
  columns.push({ key: 'identifiant', label: 'N° FTP' })
  return columns
}

export function catalogueCounters(references = []) {
  const withFtp = references.filter((row) => row.version_id || row.produit_id).length
  return { total: references.length, avecFtp: withFtp, sansFtp: references.length - withFtp }
}
