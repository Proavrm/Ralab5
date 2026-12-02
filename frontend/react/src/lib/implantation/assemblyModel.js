/**
 * Assemblage de travail, en mémoire de session.
 * Le document original, le référentiel, la représentation, le calque, le groupe,
 * la transformation géométrique et le zoom d’affichage restent distincts.
 *
 * Le brouillon enregistré vit dans le schéma implantation. L’identité
 * documentaire stable est demande_documents.id, avec sa version, le numéro
 * de page et l’identifiant de demande. Un fichier seulement découvert dans
 * le dossier Plans conserve son chemin, sans identifiant inventé.
 * Une révision peut porter plusieurs calages. La calibration métrique
 * officielle appartient au référentiel ; la révision en garde une copie.
 * Le zoom d’affichage, l’aperçu de calage et le recadrage non appliqué
 * ne font pas partie du brouillon.
 */

const MIN_DETERMINANT = 1e-6
const MIN_POSITIVE_SCALE = 0.01
const MAX_SCALE = 1e6
const MAX_TRANSLATION = 1e12
const MAX_CONDITION_SQUARED = 1e12

export function nextPositiveScale(current, delta = 0) {
  const base = Number(current)
  const start = Number.isFinite(base) && base > 0 ? base : 1
  const requested = start + (Number(delta) || 0)
  if (requested > 0) return requested
  return start <= MIN_POSITIVE_SCALE ? start : MIN_POSITIVE_SCALE
}

export function identityTransform(cx = 0, cy = 0) {
  return { tx: 0, ty: 0, rotation: 0, scale: 1, cx, cy }
}

export function transformAxes(transform) {
  const namedX = Number(transform?.sx)
  const namedY = Number(transform?.sy)
  const uniform = Number(transform?.scale)
  const fallback = Number.isFinite(uniform) ? uniform : 1
  return {
    sx: Number.isFinite(namedX) ? namedX : fallback,
    sy: Number.isFinite(namedY) ? namedY : (Number.isFinite(namedX) ? namedX : fallback),
    shear: Number.isFinite(Number(transform?.shear)) ? Number(transform.shear) : 0,
  }
}

export function hasNonUniformScale(transform) {
  const { sx, sy, shear } = transformAxes(transform)
  return Math.abs(sx - sy) > 1e-6 || Math.abs(shear) > 1e-6
}

export function normalizeTransform(transform) {
  const { sx, sy, shear } = transformAxes(transform)
  const next = {
    tx: Number(transform?.tx) || 0,
    ty: Number(transform?.ty) || 0,
    rotation: Number(transform?.rotation) || 0,
    cx: Number(transform?.cx) || 0,
    cy: Number(transform?.cy) || 0,
  }
  if (Math.abs(sx - sy) <= 1e-9 && Math.abs(shear) <= 1e-9) {
    next.scale = sx
    return next
  }
  next.sx = sx
  next.sy = sy
  next.shear = shear
  return next
}

export function emptyCalage(id = 'calage-1') {
  return {
    id,
    referenceLayerId: null,
    mobileKind: 'layer',
    mobileId: null,
    method: 'similitude',
    marks: [],
    preview: null,
    quality: { state: 'non_evaluee', tolerance: null, validated: false, demonstrative: false, report: null },
    calibration: null,
  }
}

export function createAssembly() {
  const calage = emptyCalage()
  return {
    seq: 0,
    referential: { label: 'Référentiel de travail', calibrated: false, unit: 'px' },
    representation: { label: 'Assemblage de travail', published: false },
    layers: [],
    groups: [],
    selection: { kind: 'none', ids: [] },
    calage,
    calages: [calage],
    activeCalageId: calage.id,
    calibration: null,
  }
}

export function writeCalage(assembly, calage) {
  const id = calage.id || assembly.activeCalageId || assembly.calage?.id || 'calage-1'
  const next = { ...calage, id, calibration: assembly.calibration || calage.calibration || null }
  const source = assembly.calages?.length ? assembly.calages : [assembly.calage || emptyCalage(id)]
  const calages = source.some((item) => item?.id === id)
    ? source.map((item) => (item.id === id ? next : item))
    : [...source, next]
  return { ...assembly, calage: next, calages, activeCalageId: id }
}

export function writeCalibration(assembly, calibration) {
  return writeCalage({ ...assembly, calibration }, { ...assembly.calage, calibration })
}

export function addCalage(assembly) {
  const issued = nextId(assembly, 'calage')
  const calage = { ...emptyCalage(issued.id), calibration: assembly.calibration || null }
  return {
    ...assembly,
    seq: issued.seq,
    calage,
    calages: [...(assembly.calages || [assembly.calage]), calage],
    activeCalageId: calage.id,
  }
}

export function selectCalage(assembly, id) {
  const found = (assembly.calages || []).find((item) => item.id === id)
  if (!found) return assembly
  return writeCalage(assembly, found)
}

function nextId(assembly, prefix) {
  const seq = assembly.seq + 1
  return { seq, id: `${prefix}-${seq}` }
}

export function layerMatrix(transform) {
  const { sx, sy, shear } = transformAxes(transform)
  const radians = ((Number(transform?.rotation) || 0) * Math.PI) / 180
  const cos = Math.cos(radians)
  const sin = Math.sin(radians)
  const a = cos * sx
  const b = sin * sx
  const c = cos * shear - sin * sy
  const d = sin * shear + cos * sy
  const cx = Number(transform?.cx) || 0
  const cy = Number(transform?.cy) || 0
  const tx = Number(transform?.tx) || 0
  const ty = Number(transform?.ty) || 0
  return {
    a,
    b,
    c,
    d,
    e: tx + cx - a * cx - c * cy,
    f: ty + cy - b * cx - d * cy,
  }
}

export function similarityMatrix(transform) {
  return layerMatrix(transform)
}

export function isStableMatrix(matrix) {
  if (!matrix) return false
  const values = [matrix.a, matrix.b, matrix.c, matrix.d, matrix.e, matrix.f]
  if (values.some((value) => !Number.isFinite(value))) return false
  if (Math.abs(matrix.e) > MAX_TRANSLATION || Math.abs(matrix.f) > MAX_TRANSLATION) return false
  const det = matrix.a * matrix.d - matrix.b * matrix.c
  if (!(det >= MIN_DETERMINANT)) return false
  const columnX = Math.hypot(matrix.a, matrix.b)
  const columnY = Math.hypot(matrix.c, matrix.d)
  if (columnX < MIN_POSITIVE_SCALE || columnX > MAX_SCALE || columnY < MIN_POSITIVE_SCALE || columnY > MAX_SCALE) return false
  const frobenius = matrix.a ** 2 + matrix.b ** 2 + matrix.c ** 2 + matrix.d ** 2
  const discriminant = Math.max(0, frobenius ** 2 - 4 * det ** 2)
  const root = Math.sqrt(discriminant)
  const largest = (frobenius + root) / 2
  const smallest = (frobenius - root) / 2
  return smallest > 1e-12 && largest / smallest <= MAX_CONDITION_SQUARED
}

export function encodeAffine(matrix, center) {
  if (!isStableMatrix(matrix)) return null
  const sx = Math.hypot(matrix.a, matrix.b)
  if (sx < 1e-8) return null
  const rotation = (Math.atan2(matrix.b, matrix.a) * 180) / Math.PI
  const radians = (rotation * Math.PI) / 180
  const cos = Math.cos(radians)
  const sin = Math.sin(radians)
  const shear = cos * matrix.c + sin * matrix.d
  const sy = -sin * matrix.c + cos * matrix.d
  const cx = Number(center?.cx) || 0
  const cy = Number(center?.cy) || 0
  return normalizeTransform({
    tx: matrix.e - cx + matrix.a * cx + matrix.c * cy,
    ty: matrix.f - cy + matrix.b * cx + matrix.d * cy,
    rotation,
    sx,
    sy,
    shear,
    cx,
    cy,
  })
}

export function multiplyMatrix(left, right) {
  return {
    a: left.a * right.a + left.c * right.b,
    b: left.b * right.a + left.d * right.b,
    c: left.a * right.c + left.c * right.d,
    d: left.b * right.c + left.d * right.d,
    e: left.a * right.e + left.c * right.f + left.e,
    f: left.b * right.e + left.d * right.f + left.f,
  }
}

export function inverseMatrix(matrix) {
  const det = matrix.a * matrix.d - matrix.b * matrix.c
  if (!Number.isFinite(det) || Math.abs(det) < 1e-12) return null
  const a = matrix.d / det
  const b = -matrix.b / det
  const c = -matrix.c / det
  const d = matrix.a / det
  return {
    a,
    b,
    c,
    d,
    e: -(a * matrix.e + c * matrix.f),
    f: -(b * matrix.e + d * matrix.f),
  }
}

export function transformPoint(matrix, x, y) {
  return {
    x: matrix.a * x + matrix.c * y + matrix.e,
    y: matrix.b * x + matrix.d * y + matrix.f,
  }
}

export function cssMatrix(matrix) {
  return `matrix(${matrix.a}, ${matrix.b}, ${matrix.c}, ${matrix.d}, ${matrix.e}, ${matrix.f})`
}

export function decomposeSimilarity(matrix, center) {
  const scale = Math.hypot(matrix.a, matrix.b) || 1
  const rotation = (Math.atan2(matrix.b, matrix.a) * 180) / Math.PI
  const radians = (rotation * Math.PI) / 180
  const cos = Math.cos(radians)
  const sin = Math.sin(radians)
  const a = scale * cos
  const b = scale * sin
  const c = -scale * sin
  const d = scale * cos
  const cx = Number(center?.cx) || 0
  const cy = Number(center?.cy) || 0
  return {
    tx: matrix.e - cx + a * cx + c * cy,
    ty: matrix.f - cy + b * cx + d * cy,
    rotation,
    scale,
    cx,
    cy,
  }
}

export function groupById(assembly, groupId) {
  if (!groupId) return null
  return assembly.groups.find((group) => group.id === groupId) || null
}

export function isLayerLocked(assembly, layer) {
  if (!layer || layer.locked) return true
  const group = groupById(assembly, layer.groupId)
  return Boolean(group?.locked)
}

export function isGroupLocked(group) {
  return Boolean(group?.locked)
}

export function worldMatrix(layer, group) {
  const local = similarityMatrix(layer.transform)
  if (!group) return local
  return multiplyMatrix(similarityMatrix(group.transform), local)
}

export function layerRoleForFamily(family) {
  if (family === 'situation' || family === 'itineraire') return 'reperage'
  return 'technique'
}

export function addLayer(assembly, source) {
  const issued = nextId(assembly, 'calque')
  const layer = {
    id: issued.id,
    documentKey: source.documentKey,
    name: source.name || 'Calque',
    pageNumber: source.pageNumber ?? null,
    kind: source.kind === 'pdf' ? 'pdf' : 'image',
    role: source.role || layerRoleForFamily(source.family),
    visible: true,
    opacity: 1,
    order: assembly.layers.length,
    groupId: null,
    locked: false,
    crop: null,
    src: source.src,
    sourceDocumentId: source.documentId ?? null,
    sourceVersion: source.version || '',
    demandeId: source.demandeId ?? null,
    sourcePath: source.sourcePath || '',
    sourceName: source.sourceName || source.name || 'Document',
    contentWidth: 0,
    contentHeight: 0,
    transform: identityTransform(),
  }
  return {
    ...assembly,
    seq: issued.seq,
    layers: [...assembly.layers, layer],
    selection: { kind: 'layer', ids: [layer.id] },
  }
}

export function noteContentSize(assembly, layerId, width, height) {
  if (!width || !height) return assembly
  let changed = false
  const layers = assembly.layers.map((layer) => {
    if (layer.id !== layerId || layer.contentWidth) return layer
    changed = true
    const fresh = layer.transform.tx === 0 && layer.transform.ty === 0 && layer.transform.rotation === 0 && layer.transform.scale === 1
    const savedCenter = (Number(layer.transform.cx) || 0) !== 0 || (Number(layer.transform.cy) || 0) !== 0
    const center = defaultTransformCenter({ ...layer, contentWidth: width, contentHeight: height })
    return {
      ...layer,
      contentWidth: width,
      contentHeight: height,
      sourcePath: layer.sourcePath || '',
      transform: fresh && !savedCenter ? { ...layer.transform, ...center } : layer.transform,
    }
  })
  return changed ? { ...assembly, layers } : assembly
}

export function updateLayer(assembly, layerId, patch) {
  return {
    ...assembly,
    layers: assembly.layers.map((layer) => (layer.id === layerId ? { ...layer, ...patch } : layer)),
  }
}

function applyTransformPatch(transform, patch) {
  if (Object.prototype.hasOwnProperty.call(patch, 'scale')) {
    const scale = Number(patch.scale)
    return normalizeTransform({
      ...transform,
      ...patch,
      scale,
      sx: scale,
      sy: scale,
      shear: 0,
    })
  }
  return normalizeTransform({ ...transform, ...patch })
}

function withTransform(layer, patch) {
  const next = applyTransformPatch(layer.transform, patch)
  if (!isStableMatrix(layerMatrix(next))) return layer
  return { ...layer, transform: next }
}

export function spatialEditBlocked(assembly, layer) {
  return Boolean(layer?.spatial?.protege) && !(assembly.spatialEditIds || []).includes(layer.id)
}

function groupSpatiallyBlocked(assembly, groupId) {
  return (assembly.layers || []).some((layer) => layer.groupId === groupId && layer.spatial?.protege)
}

export function updateLayerTransform(assembly, layerId, patch) {
  const layers = assembly.layers.map((layer) => (
    layer.id === layerId && !isLayerLocked(assembly, layer) && !spatialEditBlocked(assembly, layer)
      ? withTransform(layer, patch) : layer
  ))
  if (layers.every((layer, index) => layer === assembly.layers[index])) return assembly
  return markCalageStale({ ...assembly, layers }, { layerIds: [layerId] })
}

export function setLayerCenter(assembly, layerId, cx, cy) {
  const layers = assembly.layers.map((layer) => {
    if (layer.id !== layerId || isLayerLocked(assembly, layer)) return layer
    const encoded = encodeAffine(layerMatrix(layer.transform), { cx, cy })
    return encoded ? { ...layer, transform: encoded } : layer
  })
  if (layers.every((layer, index) => layer === assembly.layers[index])) return assembly
  return markCalageStale({ ...assembly, layers }, { layerIds: [layerId] })
}

export function resetLayerTransform(assembly, layerId) {
  const layers = assembly.layers.map((layer) => {
    if (layer.id !== layerId || isLayerLocked(assembly, layer) || spatialEditBlocked(assembly, layer)) return layer
    const center = defaultTransformCenter(layer)
    return { ...layer, transform: identityTransform(center.cx, center.cy) }
  })
  if (layers.every((layer, index) => layer === assembly.layers[index])) return assembly
  return markCalageStale({ ...assembly, layers }, { layerIds: [layerId] })
}

export function effectiveCrop(layer) {
  const width = Number(layer?.contentWidth) || 0
  const height = Number(layer?.contentHeight) || 0
  if (!layer?.crop || !width || !height) return { x: 0, y: 0, width, height }
  return clampCrop(layer.crop, width, height)
}

export function defaultTransformCenter(layer) {
  const crop = effectiveCrop(layer)
  if (crop.width > 0 && crop.height > 0) {
    return { cx: crop.x + crop.width / 2, cy: crop.y + crop.height / 2 }
  }
  return {
    cx: (Number(layer?.contentWidth) || 0) / 2,
    cy: (Number(layer?.contentHeight) || 0) / 2,
  }
}

function sameCenter(transform, cx, cy) {
  return Math.abs((Number(transform?.cx) || 0) - cx) <= 1e-4
    && Math.abs((Number(transform?.cy) || 0) - cy) <= 1e-4
}

function preserveMatrixAt(layer, cx, cy) {
  if (sameCenter(layer.transform, cx, cy)) return layer
  const encoded = encodeAffine(layerMatrix(layer.transform), { cx, cy })
  return encoded ? { ...layer, transform: encoded } : layer
}

export function clampCrop(crop, width, height) {
  const boundsWidth = Number(width) || 0
  const boundsHeight = Number(height) || 0
  let nextWidth = Math.max(1, Number(crop?.width) || 0)
  let nextHeight = Math.max(1, Number(crop?.height) || 0)
  let x = Number(crop?.x) || 0
  let y = Number(crop?.y) || 0
  if (boundsWidth) {
    nextWidth = Math.min(nextWidth, boundsWidth)
    x = Math.min(Math.max(0, x), boundsWidth - nextWidth)
  }
  if (boundsHeight) {
    nextHeight = Math.min(nextHeight, boundsHeight)
    y = Math.min(Math.max(0, y), boundsHeight - nextHeight)
  }
  return { x, y, width: nextWidth, height: nextHeight }
}

export function setLayerCrop(assembly, layerId, crop) {
  let changed = false
  const layers = assembly.layers.map((layer) => {
    if (layer.id !== layerId || isLayerLocked(assembly, layer)) return layer
    const next = clampCrop(crop, layer.contentWidth, layer.contentHeight)
    const full = layer.contentWidth > 0
      && next.x === 0
      && next.y === 0
      && next.width === layer.contentWidth
      && next.height === layer.contentHeight
    const stored = full ? null : next
    const same = JSON.stringify(layer.crop) === JSON.stringify(stored)
    if (same) return layer
    changed = true
    let updated = { ...layer, crop: stored }
    if (layer.contentWidth > 0 && layer.contentHeight > 0) {
      const previous = effectiveCrop(layer)
      const automatic = sameCenter(layer.transform, layer.contentWidth / 2, layer.contentHeight / 2)
        || sameCenter(layer.transform, previous.x + previous.width / 2, previous.y + previous.height / 2)
      if (automatic) {
        const visible = stored || { x: 0, y: 0, width: layer.contentWidth, height: layer.contentHeight }
        updated = preserveMatrixAt(updated, visible.x + visible.width / 2, visible.y + visible.height / 2)
      }
    }
    return updated
  })
  return changed ? { ...assembly, layers } : assembly
}

export function resetLayerCrop(assembly, layerId) {
  return setLayerCrop(assembly, layerId, {
    x: 0,
    y: 0,
    width: assembly.layers.find((layer) => layer.id === layerId)?.contentWidth || 0,
    height: assembly.layers.find((layer) => layer.id === layerId)?.contentHeight || 0,
  })
}

export function removeLayer(assembly, layerId) {
  const layers = assembly.layers.filter((layer) => layer.id !== layerId)
  const ids = new Set(layers.map((layer) => layer.id))
  return {
    ...assembly,
    layers,
    selection: assembly.selection.kind === 'layer'
      ? { kind: 'layer', ids: assembly.selection.ids.filter((id) => ids.has(id)) }
      : assembly.selection,
  }
}

export function moveLayerOrder(assembly, layerId, direction) {
  const ordered = [...assembly.layers].sort((a, b) => a.order - b.order)
  const index = ordered.findIndex((layer) => layer.id === layerId)
  const target = index + direction
  if (index < 0 || target < 0 || target >= ordered.length) return assembly
  const current = ordered[index]
  const neighbor = ordered[target]
  return {
    ...assembly,
    layers: assembly.layers.map((layer) => {
      if (layer.id === current.id) return { ...layer, order: neighbor.order }
      if (layer.id === neighbor.id) return { ...layer, order: current.order }
      return layer
    }),
  }
}

export function selectLayer(assembly, layerId, { additive = false } = {}) {
  if (!additive) return { ...assembly, selection: { kind: 'layer', ids: [layerId] } }
  const ids = assembly.selection.kind === 'layer' ? [...assembly.selection.ids] : []
  const index = ids.indexOf(layerId)
  if (index >= 0) ids.splice(index, 1)
  else ids.push(layerId)
  return { ...assembly, selection: { kind: ids.length ? 'layer' : 'none', ids } }
}

export function selectGroup(assembly, groupId) {
  return { ...assembly, selection: { kind: 'group', ids: [groupId] } }
}

export function setLayerSelection(assembly, layerIds) {
  const known = new Set(assembly.layers.map((layer) => layer.id))
  const ids = []
  const seen = new Set()
  for (const id of layerIds || []) {
    if (!known.has(id) || seen.has(id)) continue
    seen.add(id)
    ids.push(id)
  }
  return { ...assembly, selection: { kind: ids.length ? 'layer' : 'none', ids } }
}

function translateTransform(transform, dx, dy) {
  return { ...transform, tx: transform.tx + dx, ty: transform.ty + dy }
}

export function translateLayers(assembly, layerIds, dx, dy) {
  const ids = new Set(layerIds)
  let changed = false
  const layers = assembly.layers.map((layer) => {
    if (!ids.has(layer.id) || isLayerLocked(assembly, layer) || spatialEditBlocked(assembly, layer)) return layer
    changed = true
    return { ...layer, transform: translateTransform(layer.transform, dx, dy) }
  })
  if (!changed) return assembly
  return markCalageStale({ ...assembly, layers }, { layerIds: [...ids] })
}

export function translateGroups(assembly, groupIds, dx, dy) {
  const ids = new Set(groupIds)
  let changed = false
  const groups = assembly.groups.map((group) => {
    if (!ids.has(group.id) || isGroupLocked(group) || groupSpatiallyBlocked(assembly, group.id)) return group
    changed = true
    return { ...group, transform: translateTransform(group.transform, dx, dy) }
  })
  if (!changed) return assembly
  return markCalageStale({ ...assembly, groups }, { groupIds: [...ids] })
}

export function nudgeSelection(assembly, { dx = 0, dy = 0, rotation = 0, scaleDelta = 0 } = {}) {
  if (assembly.selection.kind === 'group') {
    return assembly.selection.ids.reduce((next, id) => {
      const group = groupById(next, id)
      if (!group || isGroupLocked(group)) return next
      return updateGroupTransform(next, id, {
        tx: group.transform.tx + dx,
        ty: group.transform.ty + dy,
        rotation: (group.transform.rotation || 0) + rotation,
        ...scaledPatch(group.transform, scaleDelta),
      })
    }, assembly)
  }
  if (assembly.selection.kind !== 'layer') return assembly
  return assembly.selection.ids.reduce((next, id) => {
    const layer = next.layers.find((item) => item.id === id)
    if (!layer || isLayerLocked(next, layer)) return next
    return updateLayerTransform(next, id, {
      tx: layer.transform.tx + dx,
      ty: layer.transform.ty + dy,
      rotation: (layer.transform.rotation || 0) + rotation,
      ...scaledPatch(layer.transform, scaleDelta),
    })
  }, assembly)
}

function scaledPatch(transform, scaleDelta) {
  if (!scaleDelta) return {}
  const { sx, sy, shear } = transformAxes(transform)
  if (Math.abs(shear) > 1e-6 || Math.abs(sx - sy) > 1e-6) {
    return {
      sx: nextPositiveScale(sx, scaleDelta),
      sy: nextPositiveScale(sy, scaleDelta),
      shear,
    }
  }
  const current = Number(transform.scale)
  const base = Number.isFinite(current) && current > 0 ? current : sx
  return { scale: nextPositiveScale(base, scaleDelta) }
}

export function moveFromPointer(assembly, originLayerId, dx, dy) {
  if (assembly.selection.kind === 'group' && assembly.selection.ids.length) {
    return translateGroups(assembly, assembly.selection.ids, dx, dy)
  }
  let ids = assembly.selection.kind === 'layer' ? assembly.selection.ids : []
  if (!ids.includes(originLayerId)) ids = [originLayerId]
  return translateLayers(assembly, ids, dx, dy)
}

export function createGroup(assembly, name) {
  const ids = assembly.selection.kind === 'layer' ? assembly.selection.ids : []
  if (!ids.length) return assembly
  const freed = removeLayersFromGroup(assembly, ids)
  const issued = nextId(freed, 'groupe')
  const members = freed.layers.filter((layer) => ids.includes(layer.id))
  const center = members.reduce((sum, layer) => {
    const point = transformPoint(similarityMatrix(layer.transform), layer.transform.cx, layer.transform.cy)
    return { x: sum.x + point.x, y: sum.y + point.y }
  }, { x: 0, y: 0 })
  const eligible = new Set(members.filter((layer) => !layer.groupId && !layer.locked).map((layer) => layer.id))
  if (!eligible.size) return assembly
  const group = {
    id: issued.id,
    name: name || 'Groupe',
    visible: true,
    locked: false,
    transform: identityTransform(center.x / members.length, center.y / members.length),
  }
  return {
    ...freed,
    seq: issued.seq,
    groups: [...freed.groups, group],
    layers: freed.layers.map((layer) => (eligible.has(layer.id) ? { ...layer, groupId: group.id } : layer)),
    selection: { kind: 'group', ids: [group.id] },
  }
}

function bakeLayer(layer, group) {
  if (!group) return layer
  const encoded = encodeAffine(worldMatrix(layer, group), { cx: layer.transform.cx, cy: layer.transform.cy })
  if (!encoded) return layer
  return { ...layer, groupId: null, transform: encoded }
}

export function removeLayersFromGroup(assembly, layerIds) {
  const ids = new Set(layerIds)
  return {
    ...assembly,
    layers: assembly.layers.map((layer) => {
      if (!ids.has(layer.id)) return layer
      const group = groupById(assembly, layer.groupId)
      if (!group || group.locked || layer.locked) return layer
      return bakeLayer(layer, group)
    }),
  }
}

export function dissolveGroup(assembly, groupId) {
  const group = groupById(assembly, groupId)
  if (!group || group.locked) return assembly
  return {
    ...assembly,
    groups: assembly.groups.filter((item) => item.id !== groupId),
    layers: assembly.layers.map((layer) => (layer.groupId === groupId ? bakeLayer(layer, group) : layer)),
    selection: assembly.selection.kind === 'group' && assembly.selection.ids.includes(groupId)
      ? { kind: 'none', ids: [] }
      : assembly.selection,
  }
}

export function addLayersToGroup(assembly, groupId, layerIds) {
  const group = groupById(assembly, groupId)
  if (!group || group.locked) return assembly
  const inverse = inverseMatrix(layerMatrix(group.transform))
  if (!inverse) return assembly
  const ids = new Set(layerIds)
  return {
    ...assembly,
    layers: assembly.layers.map((layer) => {
      if (!ids.has(layer.id) || layer.groupId === groupId || layer.locked) return layer
      const previous = groupById(assembly, layer.groupId)
      if (previous?.locked) return layer
      const freed = bakeLayer(layer, previous)
      const local = multiplyMatrix(inverse, layerMatrix(freed.transform))
      const encoded = encodeAffine(local, { cx: freed.transform.cx, cy: freed.transform.cy })
      if (!encoded) return layer
      return { ...freed, groupId, transform: encoded }
    }),
  }
}

export function updateGroup(assembly, groupId, patch) {
  return {
    ...assembly,
    groups: assembly.groups.map((group) => (group.id === groupId ? { ...group, ...patch } : group)),
  }
}

export function setGroupCenter(assembly, groupId, cx, cy) {
  let changed = false
  const groups = assembly.groups.map((group) => {
    if (group.id !== groupId || isGroupLocked(group)) return group
    const encoded = encodeAffine(layerMatrix(group.transform), { cx, cy })
    if (!encoded) return group
    changed = true
    return { ...group, transform: encoded }
  })
  if (!changed) return assembly
  return markCalageStale({ ...assembly, groups }, { groupIds: [groupId] })
}

export function updateGroupTransform(assembly, groupId, patch) {
  let changed = false
  const groups = assembly.groups.map((group) => {
    if (group.id !== groupId || isGroupLocked(group) || groupSpatiallyBlocked(assembly, group.id)) return group
    const next = applyTransformPatch(group.transform, patch)
    if (!isStableMatrix(layerMatrix(next))) return group
    changed = true
    return { ...group, transform: next }
  })
  if (!changed) return assembly
  return markCalageStale({ ...assembly, groups }, { groupIds: [groupId] })
}

export function assemblyBounds(assembly) {
  const visible = assembly.layers.filter((layer) => layer.visible && layer.contentWidth && layer.contentHeight && groupVisible(assembly, layer))
  if (!visible.length) return null
  let minX = Infinity
  let minY = Infinity
  let maxX = -Infinity
  let maxY = -Infinity
  for (const layer of visible) {
    const matrix = worldMatrix(layer, groupById(assembly, layer.groupId))
    const crop = effectiveCrop(layer)
    for (const [x, y] of [
      [crop.x, crop.y],
      [crop.x + crop.width, crop.y],
      [crop.x + crop.width, crop.y + crop.height],
      [crop.x, crop.y + crop.height],
    ]) {
      const point = transformPoint(matrix, x, y)
      minX = Math.min(minX, point.x)
      minY = Math.min(minY, point.y)
      maxX = Math.max(maxX, point.x)
      maxY = Math.max(maxY, point.y)
    }
  }
  return { minX, minY, maxX, maxY }
}

export function groupBounds(assembly, groupId) {
  if (!groupId) return null
  return assemblyBounds({
    ...assembly,
    layers: assembly.layers.filter((layer) => layer.groupId === groupId),
  })
}

function groupVisible(assembly, layer) {
  const group = groupById(assembly, layer.groupId)
  return !group || group.visible
}

export function visibleLayers(assembly) {
  return [...assembly.layers]
    .filter((layer) => layer.visible && groupVisible(assembly, layer))
    .sort((a, b) => a.order - b.order)
}

export function screenToLocal({ clientX, clientY, containerLeft, containerTop, view, matrix }) {
  const inverse = inverseMatrix(matrix)
  if (!inverse || !view?.scale) return null
  const worldX = (clientX - containerLeft - view.x) / view.scale
  const worldY = (clientY - containerTop - view.y) / view.scale
  return transformPoint(inverse, worldX, worldY)
}

function persistedCalage(calage) {
  if (!calage) return null
  const { preview, calibration, ...rest } = calage
  return rest
}

function editableSignature(assembly) {
  const layers = (assembly.layers || []).map((layer) => {
    const { contentWidth, contentHeight, src, sourceUnavailable, ...rest } = layer
    return rest
  })
  const calages = (assembly.calages?.length ? assembly.calages : [assembly.calage]).map(persistedCalage)
  return JSON.stringify({
    layers,
    groups: assembly.groups || [],
    calages,
    activeCalageId: assembly.activeCalageId || assembly.calage?.id || null,
    calibration: assembly.calibration || null,
    name: assembly.representation?.label || '',
  })
}

export function captureAssembly(assembly) {
  return structuredClone({
    seq: assembly.seq,
    referential: assembly.referential,
    representation: assembly.representation,
    layers: assembly.layers,
    groups: assembly.groups,
    selection: assembly.selection,
    calage: assembly.calage || emptyCalage(),
    calages: assembly.calages || [assembly.calage || emptyCalage()],
    activeCalageId: assembly.activeCalageId || assembly.calage?.id || 'calage-1',
    calibration: assembly.calibration || null,
  })
}

function staleCalage(calage, layersTouched, groupsTouched) {
  const concerned = (calage.referenceLayerId && layersTouched.has(calage.referenceLayerId))
    || (calage.mobileKind === 'layer' && layersTouched.has(calage.mobileId))
    || (calage.mobileKind === 'group' && groupsTouched.has(calage.mobileId))
    || calage.marks.some((mark) => layersTouched.has(mark.sourceLayerId) || (mark.targetLayerId && layersTouched.has(mark.targetLayerId)))
  if (!concerned) return { calage, changed: false }
  let marksChanged = false
  const marks = calage.marks.map((mark) => {
    if (!mark.targetLayerId || !layersTouched.has(mark.targetLayerId) || mark.obsolete) return mark
    marksChanged = true
    return {
      ...mark,
      obsolete: true,
      obsoleteReason: 'Le calque porteur de la cible a été modifié.',
      residual: null,
    }
  })
  const mobileMoved = (calage.mobileKind === 'layer' && layersTouched.has(calage.mobileId))
    || (calage.mobileKind === 'group' && groupsTouched.has(calage.mobileId))
  const state = calage.quality?.state
  const qualityStale = mobileMoved && (state === 'calculee' || state === 'validee_manuellement')
  if (!marksChanged && !qualityStale) return { calage, changed: false }
  return {
    changed: true,
    calage: {
      ...calage,
      marks: marksChanged ? marks : calage.marks,
      preview: mobileMoved ? null : calage.preview,
      quality: qualityStale
        ? { ...calage.quality, state: 'obsolete', validated: false }
        : calage.quality,
    },
  }
}

export function markCalageStale(assembly, { layerIds = [], groupIds = [] } = {}) {
  const source = assembly.calages?.length ? assembly.calages : [assembly.calage].filter(Boolean)
  if (!source.length) return assembly
  const layersTouched = new Set(layerIds)
  const groupsTouched = new Set(groupIds)
  let changed = false
  const calages = source.map((calage) => {
    const next = staleCalage(calage, layersTouched, groupsTouched)
    changed = changed || next.changed
    return next.calage
  })
  if (!changed) return assembly
  const activeId = assembly.activeCalageId || assembly.calage?.id
  return {
    ...assembly,
    calages,
    calage: calages.find((item) => item.id === activeId) || calages[0],
  }
}

export function markPersisted(history, assembly) {
  return { ...history, baseline: editableSignature(assembly) }
}

export function createEditHistory(assembly) {
  return { past: [], future: [], baseline: editableSignature(assembly) }
}

export function isAssemblyDirty(history, assembly) {
  return editableSignature(assembly) !== history.baseline
}

export function pushEdit(history, before, after) {
  if (editableSignature(before) === editableSignature(after)) return history
  return {
    ...history,
    past: [...history.past, captureAssembly(before)].slice(-80),
    future: [],
  }
}

export function undoEdit(history, current) {
  if (!history.past.length) return { history, assembly: current }
  const previous = history.past[history.past.length - 1]
  return {
    history: {
      ...history,
      past: history.past.slice(0, -1),
      future: [captureAssembly(current), ...history.future],
    },
    assembly: { ...current, ...previous },
  }
}

export function redoEdit(history, current) {
  if (!history.future.length) return { history, assembly: current }
  const next = history.future[0]
  return {
    history: {
      ...history,
      past: [...history.past, captureAssembly(current)].slice(-80),
      future: history.future.slice(1),
    },
    assembly: { ...current, ...next },
  }
}
