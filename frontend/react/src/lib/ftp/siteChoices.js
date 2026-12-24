/** Affiche l'organisation avec le site, sans inventer un rattachement absent. */

import { SITE_LINK_ROLE_LABEL } from './actorRoles.js'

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

export function siteOrganisationLinks(site) {
  const listed = Array.isArray(site?.organisations) ? site.organisations : []
  const links = listed
    .map((item) => ({
      nom: text(item?.sigle) || text(item?.nom) || text(item?.libelle) || text(item?.organisation),
      role: text(item?.role),
    }))
    .filter((item) => item.nom)
  if (links.length) return links
  const tag = organisationTag(site)
  if (!tag) return []
  return [{ nom: tag, role: '' }]
}

export function siteChoiceLabel(site) {
  const name = text(site?.nom)
  const quarry = site?.type_site === 'carriere' ? ' · carrière (granulats)' : ''
  if (!name) return text(site?.libelle)
  const links = siteOrganisationLinks(site)
  const organisations = links.map((item) => {
    const role = SITE_LINK_ROLE_LABEL[item.role] || item.role
    return role ? `${item.nom} (${role})` : item.nom
  })
  const prefixed = organisations.length && !name.startsWith(`${organisations[0]} —`)
    ? `${organisations.join(', ')} — ${name}`
    : name
  return quarry && !prefixed.includes('carrière') ? `${prefixed}${quarry}` : prefixed
}

export function sitesForOrganisation(sites, organisationId) {
  const list = sites || []
  if (!organisationId) return list
  return list.filter((site) => {
    if (String(site.organisation_id || '') === String(organisationId)) return true
    return (site.organisations || []).some((item) => String(item.id || item.organisation_id || '') === String(organisationId))
  })
}

export function siteSearch(sites, query) {
  const needle = text(query).toLocaleLowerCase('fr')
  if (!needle) return sites || []
  return (sites || []).filter((site) => (
    [siteChoiceLabel(site), site?.nom, site?.libelle, site?.sigle, site?.organisation, site?.raison_sociale, site?.adresse, site?.localisation]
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
