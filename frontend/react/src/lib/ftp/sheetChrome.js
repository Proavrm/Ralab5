const SUIVI_ETATS = [
  ['a_verifier', 'À vérifier'],
  ['a_demander', 'À demander'],
  ['demande', 'Demandé'],
  ['recu', 'Reçu'],
  ['non_disponible', 'Non disponible'],
  ['non_applicable', 'Non applicable'],
]

export { SUIVI_ETATS }

export function suiviLabel(etat) {
  return SUIVI_ETATS.find(([id]) => id === etat)?.[1] || etat || ''
}

export function frenchDate(value) {
  const text = String(value ?? '').trim()
  if (!text) return ''
  const iso = text.match(/^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?/)
  if (!iso) return text
  const date = `${iso[3]}/${iso[2]}/${iso[1]}`
  return iso[4] ? `${date} ${iso[4]}:${iso[5]}` : date
}

export function dossierSummary(lines = []) {
  if (!lines.length) return 'Aucune exigence documentaire'
  const counts = new Map()
  for (const line of lines) {
    const label = suiviLabel(line?.etat)
    counts.set(label, (counts.get(label) || 0) + 1)
  }
  return [...counts].map(([label, count]) => `${count} ${label}`).join(' · ')
}

export function currentVersionSummary(versions = []) {
  const current = versions.find((item) => item?.statut === 'publiee')
  if (!current) return ''
  return current.numero ? `Version ${current.numero} en vigueur` : 'Version interne en vigueur'
}
