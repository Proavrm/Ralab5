export function affaireAvailability({ plan = false, brouillon = false } = {}) {
  if (plan) return 'plan'
  if (brouillon) return 'brouillon'
  return 'aucune'
}

export function affaireAvailabilityLabel(kind) {
  if (kind === 'plan') return "Plan d'implantation existant"
  if (kind === 'brouillon') return 'Assemblage enregistré en brouillon'
  return "Aucun plan d'implantation ni assemblage enregistré"
}

export function shortLayerName(name) {
  const base = String(name || 'Calque').split(/[/\\]/).pop().replace(/\.[a-z0-9]+$/i, '').trim()
  const text = base || 'Calque'
  return text.length > 28 ? `${text.slice(0, 27)}…` : text
}

export function viewPreferenceKey(userEmail, assemblageId) {
  const user = String(userEmail || 'local').trim().toLowerCase() || 'local'
  return `ralab.implantation.vue.${user}.${assemblageId}`
}

export function readViewPreference(storage, userEmail, assemblageId) {
  if (!storage || !assemblageId) return null
  try {
    const parsed = JSON.parse(storage.getItem(viewPreferenceKey(userEmail, assemblageId)) || '')
    if (!Number.isFinite(parsed?.scale) || parsed.scale <= 0) return null
    if (!Number.isFinite(parsed.x) || !Number.isFinite(parsed.y)) return null
    return { scale: parsed.scale, x: parsed.x, y: parsed.y }
  } catch {
    return null
  }
}

export function writeViewPreference(storage, userEmail, assemblageId, view) {
  if (!storage || !assemblageId || !view) return
  if (!Number.isFinite(view.scale) || view.scale <= 0) return
  if (!Number.isFinite(view.x) || !Number.isFinite(view.y)) return
  storage.setItem(viewPreferenceKey(userEmail, assemblageId), JSON.stringify({
    scale: view.scale,
    x: view.x,
    y: view.y,
  }))
}

export function currentUserEmail() {
  try {
    return String(JSON.parse(localStorage.getItem('ralab_user') || 'null')?.email || '').trim().toLowerCase()
  } catch {
    return ''
  }
}

export function mobileLock(assembly) {
  const calage = assembly?.calage
  if (!calage?.mobileId) return null
  if (calage.mobileKind === 'group') {
    const group = (assembly.groups || []).find((item) => item.id === calage.mobileId)
    if (group?.locked) return { kind: 'groupe', name: group.name || 'Groupe' }
    return null
  }
  const layer = (assembly.layers || []).find((item) => item.id === calage.mobileId)
  if (!layer) return null
  if (layer.locked) return { kind: 'calque', name: layer.name || 'Calque' }
  const group = (assembly.groups || []).find((item) => item.id === layer.groupId)
  if (group?.locked) return { kind: 'groupe', name: group.name || 'Groupe', layerName: layer.name || 'Calque' }
  return null
}

export function lockMessage(lock) {
  if (!lock) return ''
  if (lock.kind === 'groupe' && lock.layerName) {
    return `Le calque « ${lock.layerName} » est verrouillé par le groupe « ${lock.name} ». Le verrou n’est pas levé automatiquement.`
  }
  if (lock.kind === 'groupe') {
    return `Le groupe « ${lock.name} » est verrouillé. Le verrou n’est pas levé automatiquement.`
  }
  return `Le calque « ${lock.name} » est verrouillé. Le verrou n’est pas levé automatiquement.`
}

export function calageInstruction(hasSource) {
  return hasSource
    ? 'Sélectionnez la cible sur le calque de référence.'
    : 'Sélectionnez la source sur l’élément mobile.'
}

export function calageMembership(layer, calage) {
  if (!layer || !calage) return { reference: false, mobile: false }
  return {
    reference: layer.id === calage.referenceLayerId,
    mobile: calage.mobileKind === 'group' ? layer.groupId === calage.mobileId : layer.id === calage.mobileId,
  }
}
