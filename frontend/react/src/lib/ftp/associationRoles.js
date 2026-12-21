/** Tableau unique des associations d'une fiche. Un rôle, une valeur retenue. */

import { actorKind, actorRoleLabel } from './actorRoles.js'
import { siteChoiceLabel } from './siteChoices.js'

export const ASSOCIATION_ROLES = [
  'fabricant',
  'site',
  'fournisseur',
  'laboratoire_formulateur',
  'emetteur',
]

const UNIQUE_ROLES = new Set(['fabricant', 'site', 'fournisseur'])

function text(value) {
  return String(value ?? '').trim()
}

function folded(value) {
  return text(value).toLocaleLowerCase('fr')
}

function firstActor(contenu, role) {
  const actors = contenu?.acteurs || []
  const index = actors.findIndex((actor) => actor?.role === role && actor?.action !== 'ecarter' && text(actor?.nom))
  if (index < 0) {
    const discarded = actors.findIndex((actor) => actor?.role === role && actor?.action === 'ecarter')
    return discarded < 0 ? { actor: null, index: -1 } : { actor: actors[discarded], index: discarded }
  }
  return { actor: actors[index], index }
}

function complementEntry(contenu, role) {
  const extra = contenu?.identification_complementaire || {}
  if (role === 'fabricant') return (extra.fabricants || []).find((item) => text(item?.valeur) || item?.entite_id) || null
  if (role === 'fournisseur') return (extra.fournisseurs || []).find((item) => text(item?.valeur) || item?.entite_id) || null
  if (role === 'site') return (extra.sites || []).find((item) => text(item?.valeur) || item?.entite_id) || null
  if (role === 'laboratoire_formulateur') {
    return (extra.laboratoires || []).find((item) => item?.role === 'laboratoire_formulateur' && (text(item?.valeur) || item?.entite_id)) || null
  }
  return null
}

function formulationLaboratory(contenu) {
  return (contenu?.formulations || []).map((item) => text(item?.laboratoire_formulateur)).find(Boolean) || ''
}

function linkedName(role, actor, organisations, sites, laboratories) {
  if (!actor) return ''
  if (role === 'site' && actor.site_id) {
    const site = (sites || []).find((item) => String(item.id) === String(actor.site_id))
    if (site) return siteChoiceLabel(site)
  }
  if (actorKind(role) === 'laboratoire' && actor.laboratoire_id) {
    const laboratory = (laboratories || []).find((item) => String(item.id) === String(actor.laboratoire_id) && Boolean(item.interne) === Boolean(actor.laboratoire_interne))
    if (laboratory) return text(laboratory.nom || laboratory.libelle)
  }
  if (actor.organisation_id) {
    const organisation = (organisations || []).find((item) => String(item.id) === String(actor.organisation_id))
    if (organisation) return text(organisation.nom || organisation.libelle)
  }
  return ''
}

function retainedLabel(role, actor, organisations, sites, laboratories) {
  if (!actor) return ''
  const documentary = text(actor.nom)
  const linked = linkedName(role, actor, organisations, sites, laboratories)
  if (role === 'site' && linked) return linked
  if (documentary && linked && folded(documentary) !== folded(linked)) return documentary
  return documentary || linked
}

function associationStatus(actor, retained, linked = '') {
  const attached = Boolean(actor?.site_id || actor?.organisation_id || actor?.laboratoire_id)
  const confirmed = actor?.validation === 'confirmee'
  if (actor?.action === 'ecarter') return 'Association retirée'
  if (actor?.action === 'inconnu') return 'Non connu'
  if (actor?.action === 'non_applicable') return 'Non applicable'
  if (attached && retained && linked && folded(retained) !== folded(linked)) return `Rattaché à ${linked}`
  if (attached && confirmed) return 'Rattaché et confirmé'
  if (attached) return 'Rattaché'
  if (confirmed && retained) return 'Confirmé, non rattaché'
  if (retained) return 'Extrait, non rattaché'
  return 'Non renseigné'
}

export function associationRows(contenu, _context = null, organisations = [], sites = [], laboratories = []) {
  const rows = ASSOCIATION_ROLES.map((role) => {
    const found = firstActor(contenu, role)
    const complement = complementEntry(contenu, role)
    const extracted = role === 'laboratoire_formulateur' ? formulationLaboratory(contenu) : ''
    const actor = found.actor && found.actor.action !== 'ecarter' ? found.actor : null
    const nom = text(actor?.nom) || text(complement?.valeur) || extracted
    const retained = retainedLabel(role, actor, organisations, sites, laboratories) || nom
    const linked = linkedName(role, actor, organisations, sites, laboratories)
    return {
      role,
      label: actorRoleLabel(role),
      name: retained,
      nom,
      linked,
      status: associationStatus(found.actor, retained, linked),
      actorIndex: found.index,
      actor: actor || { role, nom, action: 'attente' },
      unique: UNIQUE_ROLES.has(role),
    }
  })
  for (const [index, actor] of (contenu?.acteurs || []).entries()) {
    if (!text(actor?.nom) || actor.action === 'ecarter') continue
    if (ASSOCIATION_ROLES.includes(actor.role)) continue
    rows.push({
      role: actor.role,
      label: actorRoleLabel(actor.role),
      name: retainedLabel(actor.role, actor, organisations, sites, laboratories) || text(actor.nom),
      nom: text(actor.nom),
      status: associationStatus(actor, text(actor.nom)),
      actorIndex: index,
      actor,
      unique: false,
    })
  }
  return rows
}

function complementKey(role) {
  if (role === 'fabricant') return 'fabricants'
  if (role === 'fournisseur') return 'fournisseurs'
  if (role === 'site') return 'sites'
  if (String(role || '').startsWith('laboratoire_')) return 'laboratoires'
  return ''
}

export function setRoleAssociation(contenu, role, next, author = '') {
  const actors = [...(contenu?.acteurs || [])]
  const current = firstActor({ acteurs: actors }, role)
  const stamp = {
    auteur: author || '',
    date: new Date().toISOString(),
  }
  const previous = current.actor || { role }
  const updated = {
    ...previous,
    ...next,
    role,
    nom: Object.prototype.hasOwnProperty.call(next || {}, 'nom') ? text(next.nom) : text(previous.nom),
    validation: Object.prototype.hasOwnProperty.call(next || {}, 'validation') ? next.validation : previous.validation,
    ...stamp,
  }
  if (current.index >= 0) actors[current.index] = updated
  else actors.push(updated)
  if (UNIQUE_ROLES.has(role)) {
    for (let index = 0; index < actors.length; index += 1) {
      if (index === (current.index >= 0 ? current.index : actors.length - 1)) continue
      if (actors[index]?.role === role && actors[index]?.action !== 'ecarter') {
        actors[index] = { ...actors[index], action: 'ecarter' }
      }
    }
  }
  const extra = { ...(contenu?.identification_complementaire || {}) }
  const key = complementKey(role)
  if (key) {
    const entry = {
      valeur: text(updated.nom),
      entite_id: updated.site_id || updated.organisation_id || updated.laboratoire_id || null,
      provenance: updated.action === 'ecarter' ? 'inconnue' : (updated.site_id || updated.organisation_id || updated.laboratoire_id ? 'referentiel' : 'manuelle'),
      auteur: author || '',
      date: stamp.date,
      source: 'verification',
      role,
    }
    extra[key] = updated.action === 'ecarter' ? [] : [entry]
  }
  const formulations = role === 'laboratoire_formulateur'
    ? (contenu?.formulations || []).map((item, index) => index === 0 ? { ...item, laboratoire_formulateur: updated.action === 'ecarter' ? '' : text(updated.nom) } : item)
    : contenu?.formulations
  return {
    ...contenu,
    acteurs: actors,
    identification_complementaire: extra,
    formulations,
  }
}

export function confirmRoleAssociation(contenu, role, author = '') {
  const found = firstActor(contenu, role)
  const actor = found.actor || { role, nom: '' }
  return setRoleAssociation(contenu, role, {
    nom: text(actor.nom),
    action: actor.action && actor.action !== 'ecarter' ? actor.action : 'attente',
    organisation_id: actor.organisation_id ?? null,
    site_id: actor.site_id ?? null,
    laboratoire_id: actor.laboratoire_id ?? null,
    laboratoire_interne: actor.laboratoire_interne,
    validation: 'confirmee',
  }, author)
}

export function sameAssociationName(left, right) {
  return folded(left) === folded(right)
}
