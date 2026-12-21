/** Libellés de rôle. Un laboratoire ou un émetteur n'est jamais un site de production. */

export const ACTOR_ROLE_LABEL = {
  laboratoire_essais: "Laboratoire d'essai",
  laboratoire_formulateur: 'Laboratoire formulateur',
  laboratoire_controle: 'Laboratoire de contrôle',
  laboratoire_emetteur: 'Laboratoire émetteur',
  fabricant: 'Fabricant',
  fournisseur: 'Fournisseur',
  emetteur: 'Organisation émettrice',
  site: 'Site de production',
}

export const SITE_LINK_ROLE_LABEL = {
  exploitant: 'exploitant',
  fournisseur: 'fournisseur',
  distributeur: 'distributeur',
  rattachement: 'rattachement',
}

export function actorRoleLabel(role) {
  const key = String(role || '').trim()
  if (!key) return 'Acteur'
  return ACTOR_ROLE_LABEL[key] || key
}

export function actorKind(role) {
  const key = String(role || '').trim()
  if (key === 'site') return 'site'
  if (key.startsWith('laboratoire_')) return 'laboratoire'
  return 'organisation'
}

export function actorEditKey(actor, index) {
  return `${index}:${actor?.role || ''}:${actor?.nom || ''}`
}
