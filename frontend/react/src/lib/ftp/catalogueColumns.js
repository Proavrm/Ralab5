import { documentaryState } from './catalogueDeposit.js'

const OPTIONAL = [
  ['appellation_europeenne', 'Désignation européenne'],
  ['appellation_francaise', 'Désignation du produit'],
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
  const french = columns.find((column) => column.key === 'appellation_francaise')
  if (french && references.some((row) => filled(row.appellation_europeenne))) {
    french.label = 'Désignation française'
  }
  if (references.some((row) => {
    const commercial = filled(row.designation_commerciale)
    const same = (value) => commercial.localeCompare(filled(value), 'fr', { sensitivity: 'accent' }) === 0
    return commercial && !same(row.appellation_francaise) && !same(row.appellation_europeenne)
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
  const counts = { publiee: 0, sans: 0, depose: 0, verification: 0, cours: 0 }
  for (const row of references) {
    const state = documentaryState(row)
    if (state === 'publiee') counts.publiee += 1
    else if (state === 'sans') counts.sans += 1
    else if (state === 'depose') counts.depose += 1
    else if (state === 'verification') counts.verification += 1
    else counts.cours += 1
  }
  return {
    total: references.length,
    avecFtp: counts.publiee,
    sansFtp: counts.sans,
    recues: counts.depose,
    verification: counts.verification,
    enCours: counts.cours,
  }
}
