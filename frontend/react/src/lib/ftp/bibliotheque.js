/** Navigation commune de la bibliothèque FTP. Aucune donnée n’est écrite ici. */

export const ROUTES = {
  material: {
    title: 'Par matériau',
    icon: 'layers',
    desc: 'Famille, catégorie, type, puis formulations',
    keys: ['family', 'category', 'type'],
  },
  site: {
    title: 'Par site de production',
    icon: 'factory',
    desc: 'Centrales, carrières et usines',
    keys: ['site'],
  },
  org: {
    title: 'Par organisation',
    icon: 'building',
    desc: 'Producteurs, fabricants et fournisseurs',
    keys: ['organisation', 'site'],
  },
  catalogue: {
    title: 'Par catalogue',
    icon: 'book',
    desc: 'Catalogues et références de production',
    keys: ['catalogue'],
  },
}

export const FIELDS = {
  family: 'Familles de matériaux',
  category: 'Catégories',
  type: 'Types de produits',
  site: 'Sites de production',
  organisation: 'Organisations',
  catalogue: 'Catalogues de production',
}

export const FIELD_ICONS = {
  family: 'layers',
  category: 'layers',
  type: 'layers',
  site: 'factory',
  organisation: 'building',
  catalogue: 'book',
}

export const STATUSES = {
  published: { label: 'FTP en vigueur', icon: 'check', className: 'published' },
  revision: { label: 'FTP en vigueur', icon: 'check', className: 'published' },
  pending: { label: 'En vérification', icon: 'clock', className: 'pending' },
  catalogue: { label: 'FTP à déposer', icon: 'plus', className: 'catalogue' },
  archived: { label: 'Retirée', icon: 'file', className: 'catalogue' },
  suspended: { label: 'FTP suspendue', icon: 'clock', className: 'pending' },
}

const STORAGE = 'ralab5.ftp.bibliotheque'

export function preferenceKey(email) {
  const identity = String(email || 'anonyme').trim().toLowerCase() || 'anonyme'
  return `${STORAGE}.${identity}`
}

export function readPreference(storage, email) {
  try {
    const parsed = JSON.parse(storage.getItem(preferenceKey(email)) || '{}')
    const route = ROUTES[parsed.route] ? parsed.route : null
    const recent = Array.isArray(parsed.recent)
      ? parsed.recent.filter((item) => typeof item === 'string').slice(0, 5)
      : []
    return { route, recent }
  } catch {
    return { route: null, recent: [] }
  }
}

export function writePreference(storage, email, preference) {
  storage.setItem(preferenceKey(email), JSON.stringify({
    route: preference.route || null,
    recent: (preference.recent || []).slice(0, 5),
  }))
}

export function rememberRecent(recent, id) {
  return [id, ...(recent || []).filter((item) => item !== id)].slice(0, 5)
}

export function nextKey(route, path, scopeAll) {
  if (!route || scopeAll || !ROUTES[route]) return null
  const keys = ROUTES[route].keys
  return path.length < keys.length ? keys[path.length] : null
}

export function confirmAllowed(entry) {
  if (entry?.validite === 'expiree') return false
  return Boolean(entry && entry.selectable && (entry.statut === 'published' || entry.statut === 'revision'))
}

export function suggestPath(context) {
  if (!context) return null
  const step = (key, value, label) => ({ key, value: String(value), label: label || String(value) })
  if (context.catalogueId) {
    return { route: 'catalogue', path: [step('catalogue', context.catalogueId, context.catalogue)] }
  }
  if (context.organisationId && context.siteId) {
    return {
      route: 'org',
      path: [
        step('organisation', context.organisationId, context.organisation),
        step('site', context.siteId, context.site),
      ],
    }
  }
  if (context.siteId) return { route: 'site', path: [step('site', context.siteId, context.site)] }
  if (context.organisationId) return { route: 'org', path: [step('organisation', context.organisationId, context.organisation)] }
  if (context.famille) {
    const path = [step('family', context.famille, context.familleLibelle || context.famille)]
    if (context.categorie) path.push(step('category', context.categorie, context.categorieLibelle || context.categorie))
    if (context.type) path.push(step('type', context.type, context.typeLibelle || context.type))
    return { route: 'material', path }
  }
  return null
}

export function filtersFromPath(path, query, statut) {
  const params = { q: query || '', statut: statut || 'all' }
  for (const step of path || []) {
    if (step.key === 'family') params.famille = step.value
    if (step.key === 'category') params.categorie = step.value
    if (step.key === 'type') params.type = step.value
    if (step.key === 'site') params.site = step.value
    if (step.key === 'organisation') params.organisation = step.value
    if (step.key === 'catalogue') params.catalogue = step.value
  }
  return params
}

export function facetValue(dimension, item) {
  if (dimension === 'family' || dimension === 'category' || dimension === 'type') return item.code
  return String(item.id)
}

export function selectionFrom(entry) {
  return {
    product_id: entry.produit_id,
    formulation_id: entry.formulation_id,
    technical_version_id: entry.version_id,
    document_revision_id: entry.revision_id || '',
    designation: entry.nom,
    identifiant: entry.numero || '',
    code: entry.code || '',
    family_code: entry.famille_code || '',
    status: 'publiee',
    documentary_status: entry.statut,
    captured_values: [],
  }
}

export function formatDate(value) {
  if (!value) return 'Non renseignée'
  const match = String(value).match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (!match) return String(value)
  return `${match[3]}/${match[2]}/${match[1]}`
}
