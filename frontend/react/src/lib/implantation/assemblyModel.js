/**
 * Assemblage de travail, en mémoire de session.
 * Le document original, le référentiel, la représentation, le calque, le groupe,
 * la transformation géométrique et le zoom d’affichage restent distincts.
 *
 * Contrat prévu, non créé en base :
 * referentiel_spatial, representation, representation_group, representation_layer.
 * source_path désigne le fichier existant. Retirer un calque ne le supprime pas.
 * plans_implantation n’est pas remplacé. Aucune migration à cette étape.
 */

export function identityTransform(cx = 0, cy = 0) {
  return { tx: 0, ty: 0, rotation: 0, scale: 1, cx, cy }
}

export function createAssembly() {
  return {
    seq: 0,
    referential: { label: 'Référentiel de travail', calibrated: false, unit: 'px' },
    representation: { label: 'Assemblage de travail', published: false },
    layers: [],
    groups: [],
    selection: { kind: 'none', ids: [] },
  }
}

function nextId(assembly, prefix) {
  const seq = assembly.seq + 1
  return { seq, id: `${prefix}-${seq}` }
}

export function similarityMatrix(transform) {
  const scale = Number(transform?.scale) || 1
  const radians = ((Number(transform?.rotation) || 0) * Math.PI) / 180
  const cos = Math.cos(radians)
  const sin = Math.sin(radians)
  const a = scale * cos
  const b = scale * sin
  const c = -scale * sin
  const d = scale * cos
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
    src: source.src,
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
    return {
      ...layer,
      contentWidth: width,
      contentHeight: height,
      sourcePath: layer.sourcePath || '',
      transform: fresh ? { ...layer.transform, cx: width / 2, cy: height / 2 } : layer.transform,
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

export function updateLayerTransform(assembly, layerId, patch) {
  return {
    ...assembly,
    layers: assembly.layers.map((layer) => (
      layer.id === layerId ? { ...layer, transform: { ...layer.transform, ...patch } } : layer
    )),
  }
}

export function setLayerCenter(assembly, layerId, cx, cy) {
  return {
    ...assembly,
    layers: assembly.layers.map((layer) => {
      if (layer.id !== layerId) return layer
      const matrix = worldMatrix(layer, null)
      return { ...layer, transform: decomposeSimilarity(matrix, { cx, cy }) }
    }),
  }
}

export function resetLayerTransform(assembly, layerId) {
  return {
    ...assembly,
    layers: assembly.layers.map((layer) => (
      layer.id === layerId
        ? { ...layer, transform: identityTransform(layer.contentWidth / 2, layer.contentHeight / 2) }
        : layer
    )),
  }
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

function translateTransform(transform, dx, dy) {
  return { ...transform, tx: transform.tx + dx, ty: transform.ty + dy }
}

export function translateLayers(assembly, layerIds, dx, dy) {
  const ids = new Set(layerIds)
  return {
    ...assembly,
    layers: assembly.layers.map((layer) => (
      ids.has(layer.id) ? { ...layer, transform: translateTransform(layer.transform, dx, dy) } : layer
    )),
  }
}

export function translateGroups(assembly, groupIds, dx, dy) {
  const ids = new Set(groupIds)
  return {
    ...assembly,
    groups: assembly.groups.map((group) => (
      ids.has(group.id) ? { ...group, transform: translateTransform(group.transform, dx, dy) } : group
    )),
  }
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
  const group = {
    id: issued.id,
    name: name || 'Groupe',
    visible: true,
    transform: identityTransform(center.x / members.length, center.y / members.length),
  }
  return {
    ...freed,
    seq: issued.seq,
    groups: [...freed.groups, group],
    layers: freed.layers.map((layer) => (ids.includes(layer.id) ? { ...layer, groupId: group.id } : layer)),
    selection: { kind: 'group', ids: [group.id] },
  }
}

function bakeLayer(layer, group) {
  if (!group) return layer
  const world = worldMatrix(layer, group)
  return {
    ...layer,
    groupId: null,
    transform: decomposeSimilarity(world, { cx: layer.transform.cx, cy: layer.transform.cy }),
  }
}

export function removeLayersFromGroup(assembly, layerIds) {
  const ids = new Set(layerIds)
  return {
    ...assembly,
    layers: assembly.layers.map((layer) => (
      ids.has(layer.id) ? bakeLayer(layer, groupById(assembly, layer.groupId)) : layer
    )),
  }
}

export function dissolveGroup(assembly, groupId) {
  const group = groupById(assembly, groupId)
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
  if (!group) return assembly
  const inverse = inverseMatrix(similarityMatrix(group.transform))
  if (!inverse) return assembly
  const ids = new Set(layerIds)
  return {
    ...assembly,
    layers: assembly.layers.map((layer) => {
      if (!ids.has(layer.id) || layer.groupId === groupId) return layer
      const freed = bakeLayer(layer, groupById(assembly, layer.groupId))
      const local = multiplyMatrix(inverse, similarityMatrix(freed.transform))
      return {
        ...freed,
        groupId,
        transform: decomposeSimilarity(local, { cx: freed.transform.cx, cy: freed.transform.cy }),
      }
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
  return {
    ...assembly,
    groups: assembly.groups.map((group) => {
      if (group.id !== groupId) return group
      return { ...group, transform: decomposeSimilarity(similarityMatrix(group.transform), { cx, cy }) }
    }),
  }
}

export function updateGroupTransform(assembly, groupId, patch) {
  return {
    ...assembly,
    groups: assembly.groups.map((group) => (
      group.id === groupId ? { ...group, transform: { ...group.transform, ...patch } } : group
    )),
  }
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
    for (const [x, y] of [[0, 0], [layer.contentWidth, 0], [layer.contentWidth, layer.contentHeight], [0, layer.contentHeight]]) {
      const point = transformPoint(matrix, x, y)
      minX = Math.min(minX, point.x)
      minY = Math.min(minY, point.y)
      maxX = Math.max(maxX, point.x)
      maxY = Math.max(maxY, point.y)
    }
  }
  return { minX, minY, maxX, maxY }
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
