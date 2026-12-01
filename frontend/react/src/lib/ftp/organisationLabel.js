/** Sigle et raison sociale restent distincts. L'affichage les réunit sans en effacer un. */

export function organisationLabel(item) {
  const sigle = String(item?.sigle || '').trim()
  const raison = String(item?.raison_sociale || '').trim()
  const nom = String(item?.nom || item?.libelle || '').trim()
  if (sigle && raison && sigle.localeCompare(raison, 'fr', { sensitivity: 'accent' }) !== 0) {
    return `${sigle} — ${raison}`
  }
  if (sigle && nom && !raison && sigle.localeCompare(nom, 'fr', { sensitivity: 'accent' }) !== 0) {
    return `${sigle} — ${nom}`
  }
  return raison || sigle || nom || ''
}

export function matchesOrganisation(item, query) {
  const needle = String(query || '').trim().toLocaleLowerCase('fr')
  if (!needle) return true
  return [item?.sigle, item?.raison_sociale, item?.nom, item?.libelle, organisationLabel(item)]
    .filter(Boolean)
    .join(' ')
    .toLocaleLowerCase('fr')
    .includes(needle)
}
