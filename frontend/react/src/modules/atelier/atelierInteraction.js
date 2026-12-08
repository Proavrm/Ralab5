/** Interactions de calage de la V18.7 : points à la souris, paires, aperçu. */

import { localToWorld, worldToLocal } from './atelierGeometry'

export function emptyCalage(reference = '', mobile = '') {
  return {
    reference,
    mobile,
    pairs: [],
    pending: null,
    draftPair: null,
    editing: null,
    result: null,
    applied: false,
    split: false,
    views: {},
    oldTransforms: null,
  }
}

export function cropBox(layer, source) {
  if (layer?.crop) return layer.crop
  return { x: 0, y: 0, w: source?.largeur || 1, h: source?.hauteur || 1 }
}

export function insideCrop(local, crop) {
  return local.x >= crop.x - 1e-6
    && local.y >= crop.y - 1e-6
    && local.x <= crop.x + crop.w + 1e-6
    && local.y <= crop.y + crop.h + 1e-6
}

export function boundedLocal(local, crop) {
  return {
    x: Math.max(crop.x, Math.min(crop.x + crop.w, local.x)),
    y: Math.max(crop.y, Math.min(crop.y + crop.h, local.y)),
  }
}

function cleared(calage) {
  return { ...calage, result: null, applied: false }
}

function isReferenceTarget(calage, target, meta = {}) {
  const id = String(target)
  if (id === String(calage.reference) || (calage.reference === 'reference' && id === 'reference')) return true
  const refIds = meta.referenceIds
  if (refIds && refIds.has(id)) {
    if (calage.reference === 'reference') return true
    if (refIds.has(String(calage.reference))) return true
  }
  return false
}

function isMobileTarget(calage, target, meta = {}) {
  const id = String(target)
  if (id === String(calage.mobile)) return true
  const mobileIds = meta.mobileIds
  return Boolean(mobileIds && mobileIds.has(id) && mobileIds.has(String(calage.mobile)))
}

/** Placement libre : la première extrémité peut être référence ou mobile. */
export function placeCalagePoint(calage, target, world, native, meta = {}) {
  if (!calage.reference || !calage.mobile) {
    return { calage, message: 'Sélectionner la référence et le document mobile.' }
  }
  if (String(calage.reference) === String(calage.mobile)) {
    return { calage, message: 'Choisir deux documents distincts.' }
  }
  const onRef = isReferenceTarget(calage, target, meta)
  const onMobile = isMobileTarget(calage, target, meta)
  if (!onRef && !onMobile) {
    return { calage, message: 'Cliquer sur la référence ou sur le document mobile.' }
  }

  const next = {
    ...calage,
    pairs: calage.pairs.map((pair) => ({
      ...pair,
      a: pair.a ? { ...pair.a } : null,
      b: pair.b ? { ...pair.b } : null,
      native: pair.native ? { ...pair.native } : null,
    })),
  }

  if (next.editing) {
    const pair = next.pairs[next.editing.index]
    const expectedRef = next.editing.side === 'ref'
    if (expectedRef && !onRef) return { calage, message: 'Cliquer sur le document de référence.' }
    if (!expectedRef && !onMobile) return { calage, message: 'Cliquer sur le document mobile.' }
    if (expectedRef) pair.a = { ...world }
    else {
      pair.b = { ...world }
      pair.native = { ...native }
    }
    return { calage: { ...cleared(next), pending: null, draftPair: null, editing: null }, clearedPreview: true }
  }

  if (next.applied && !next.split) {
    return { calage, message: 'Ajuster un repère existant ou revenir à Côte à côte avant d’ajouter une paire.' }
  }

  const base = next.applied ? cleared(next) : next
  const draft = base.draftPair

  if (draft) {
    if (draft.side === 'ref' && onMobile) {
      return {
        calage: {
          ...base,
          pairs: [...base.pairs, { a: { ...draft.world }, b: { ...world }, native: { ...native } }],
          draftPair: null,
          pending: null,
          result: null,
        },
        clearedPreview: next.applied,
      }
    }
    if (draft.side === 'mobile' && onRef) {
      return {
        calage: {
          ...base,
          pairs: [...base.pairs, { a: { ...world }, b: { ...draft.world }, native: { ...draft.native } }],
          draftPair: null,
          pending: null,
          result: null,
        },
        clearedPreview: next.applied,
      }
    }
    if (draft.side === 'ref' && onRef) {
      return { calage: { ...base, draftPair: { side: 'ref', world: { ...world } } } }
    }
    if (draft.side === 'mobile' && onMobile) {
      return { calage: { ...base, draftPair: { side: 'mobile', world: { ...world }, native: { ...native } } } }
    }
  }

  if (onRef) {
    return {
      calage: { ...base, draftPair: { side: 'ref', world: { ...world } }, pending: { ...world } },
      clearedPreview: next.applied,
    }
  }
  return {
    calage: {
      ...base,
      draftPair: { side: 'mobile', world: { ...world }, native: { ...native } },
      pending: null,
    },
    clearedPreview: next.applied,
  }
}

export function moveCalageHandle(calage, index, side, world, native) {
  const pairs = calage.pairs.map((pair, position) => {
    if (position !== index) return pair
    if (side === 'ref') return { ...pair, a: { ...world } }
    return { ...pair, b: { ...world }, native: { ...native } }
  })
  return { ...cleared(calage), pairs, editing: null, draftPair: null }
}

export function movePending(calage, world) {
  if (calage.draftPair?.side === 'ref') {
    return { ...calage, pending: { ...world }, draftPair: { ...calage.draftPair, world: { ...world } } }
  }
  return { ...calage, pending: { ...world } }
}

export function markerPoint(pair, side, referenceLayer, mobileLayer) {
  if (side === 'ref') return worldToLocal(pair.a, referenceLayer)
  if (pair.native) return pair.native
  return worldToLocal(pair.b, mobileLayer)
}

export function worldFromNative(local, layer) {
  return localToWorld(local, layer)
}

export function ensembleMembers(layer, layers) {
  if (!layer) return []
  if (!layer.composante) return [layer]
  return layers.filter((item) => item.composante === layer.composante)
}
