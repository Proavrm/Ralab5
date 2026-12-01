import { cssMatrix, groupById, transformAxes, worldMatrix } from './assemblyModel.js'
import { layerConsumesPointer } from './graphicView.js'

export function placeOnPublishedPlan({ tool, button = 0, onImplantation = false, clientX, clientY, left, top, view }) {
  if (button !== 0 || tool !== 'point' || onImplantation || layerConsumesPointer(tool, button)) return null
  return worldFromPointer({ clientX, clientY, left, top, view })
}

export function worldFromPointer({ clientX, clientY, left, top, view }) {
  const scale = Number(view?.scale) || 1
  return {
    x: (Number(clientX) - Number(left) - (Number(view?.x) || 0)) / scale,
    y: (Number(clientY) - Number(top) - (Number(view?.y) || 0)) / scale,
  }
}

export function publishedViewportLayers(assembly) {
  return (assembly?.layers || []).flatMap((layer) => {
    const group = groupById(assembly, layer.groupId)
    if (layer.visible === false || (group && group.visible === false)) return []
    const matrix = worldMatrix(layer, group)
    const axes = transformAxes(layer.transform)
    return [{
      id: layer.id,
      kind: layer.kind,
      src: layer.src,
      pageNumber: layer.pageNumber,
      opacity: layer.opacity,
      order: layer.order,
      matrix,
      crop: layer.crop,
      contentWidth: layer.contentWidth,
      contentHeight: layer.contentHeight,
      geometryScale: Math.max(Math.abs(axes.sx), Math.abs(axes.sy), 0.01),
      cssTransform: cssMatrix(matrix),
      guides: [],
      sourceUnavailable: Boolean(layer.sourceUnavailable),
      selected: false,
      shortName: '',
      roleLabel: '',
      frame: '',
      showFrame: false,
    }]
  })
}

export function shownImplantations(points, hiddenIds) {
  const hidden = hiddenIds instanceof Set ? hiddenIds : new Set(hiddenIds || [])
  return (points || []).filter((point) => !hidden.has(point.id))
}

export function pointLegend(points) {
  const rows = []
  const seen = new Set()
  for (const point of points || []) {
    const key = `${point.symbole}|${point.couleur}|${point.etat}`
    if (seen.has(key)) continue
    seen.add(key)
    rows.push({
      symbole: point.symbole || 'cercle',
      couleur: point.couleur || '#003170',
      etat: point.etat === 'realise' ? 'realise' : 'previsionnel',
      libelle: point.etat === 'realise' ? 'Implantation réalisée' : 'Implantation prévisionnelle',
    })
  }
  return rows
}
