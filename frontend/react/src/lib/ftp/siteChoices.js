/** Affiche l'organisation avec le site, sans modifier les noms enregistrés. */

function text(value) {
  return String(value ?? '').trim()
}

export function organisationTag(site) {
  const sigle = text(site?.sigle)
  if (sigle) return sigle
  const organisation = text(site?.organisation)
  if (!organisation || organisation === 'Non renseignée') return ''
  return organisation.split(' — ')[0].trim()
}

export function siteChoiceLabel(site) {
  const name = text(site?.nom)
  const tag = organisationTag(site)
  const quarry = site?.type_site === 'carriere' ? ' · carrière (granulats)' : ''
  if (name) {
    const prefixed = tag && !name.startsWith(`${tag} ·`) ? `${tag} · ${name}` : name
    return quarry && !prefixed.includes('carrière') ? `${prefixed}${quarry}` : prefixed
  }
  return text(site?.libelle)
}

export function sitesForOrganisation(sites, organisationId) {
  const list = sites || []
  if (!organisationId) return list
  return list.filter((site) => String(site.organisation_id || '') === String(organisationId))
}

export function siteSearch(sites, query) {
  const needle = text(query).toLocaleLowerCase('fr')
  if (!needle) return sites || []
  return (sites || []).filter((site) => (
    [siteChoiceLabel(site), site?.nom, site?.libelle, site?.sigle, site?.organisation, site?.raison_sociale]
      .filter(Boolean)
      .join(' ')
      .toLocaleLowerCase('fr')
      .includes(needle)
  ))
}

export function compatibleSite(siteId, sites, organisationId) {
  if (!siteId) return ''
  const allowed = sitesForOrganisation(sites, organisationId)
  return allowed.some((site) => String(site.id) === String(siteId)) ? String(siteId) : ''
}

export function optionsWithValue(sites, allSites, value) {
  if (!value || (sites || []).some((site) => String(site.id) === String(value))) return sites || []
  const selected = (allSites || []).find((site) => String(site.id) === String(value))
  return selected ? [selected, ...(sites || [])] : (sites || [])
}
