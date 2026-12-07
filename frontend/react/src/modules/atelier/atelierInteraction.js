/** Interactions de calage de la V18.7 : points à la souris, paires, aperçu. */

import { localToWorld, worldToLocal } from './atelierGeometry'

export function emptyCalage(reference = '', mobile = '') {
  return {
    reference,
    mobile,
    pairs: [],
    pending: null,
    editing: null,
    result: null,
    applied: false,
    split: false,
    views: {},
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

export function placeCalagePoint(calage, target, world, native) {
  if (!calage.reference || !calage.mobile) {
    return { calage, message: 'Sélectionner la référence et le document mobile.' }
  }
  if (String(calage.reference) === String(calage.mobile)) {
    return { calage, message: 'Choisir deux documents distincts.' }
  }
  const next = { ...calage, pairs: calage.pairs.map((pair) => ({ ...pair, a: { ...pair.a }, b: { ...pair.b }, native: pair.native ? { ...pair.native } : null })) }
  if (next.editing) {
    const pair = next.pairs[next.editing.index]
    const expected = next.editing.side === 'ref' ? next.reference : next.mobile
    if (String(target) !== String(expected)) {
      return {
        calage,
        message: next.editing.side === 'ref'
          ? 'Cliquer sur le document de référence.'
          : 'Cliquer sur le document mobile.',
      }
    }
    if (next.editing.side === 'ref') pair.a = { ...world }
    else {
      pair.b = { ...world }
      pair.native = { ...native }
    }
    return { calage: { ...cleared(next), pending: null, editing: null }, clearedPreview: true }
  }
  const expected = next.pending ? next.mobile : next.reference
  if (String(target) !== String(expected)) {
    return {
      calage,
      message: next.pending ? 'Cliquer sur le document mobile.' : 'Cliquer sur le document de référence.',
    }
  }
  if (next.applied && !next.split) {
    return { calage, message: 'Ajuster un repère existant ou revenir à Côte à côte avant d’ajouter une paire.' }
  }
  const base = next.applied ? cleared(next) : next
  if (!base.pending) return { calage: { ...base, pending: { ...world } }, clearedPreview: next.applied }
  return {
    calage: {
      ...base,
      pairs: [...base.pairs, { a: { ...base.pending }, b: { ...world }, native: { ...native } }],
      pending: null,
      result: null,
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
  return { ...cleared(calage), pairs, editing: null }
}

export function movePending(calage, world) {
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
