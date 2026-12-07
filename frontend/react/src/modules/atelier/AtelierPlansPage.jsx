import { useEffect, useRef, useState } from 'react'
import { atelierPlansApi } from '@/services/api'
import { canMove, computeCalage, localToWorld, worldToLocal } from './atelierGeometry'
import {
  boundedLocal,
  cropBox,
  emptyCalage,
  insideCrop,
  moveCalageHandle,
  movePending,
  placeCalagePoint,
} from './atelierInteraction'
import './atelier.css'

const EMPTY_VUE = { zoom: 1, cx: 0, cy: 0, rotation: 0 }

function mediaOf(file) {
  if (file.type === 'image/png') return 'png'
  if (file.type === 'image/jpeg') return 'jpeg'
  if (file.type === 'image/webp') return 'webp'
  if (file.type === 'image/gif') return 'gif'
  return ''
}

function readImage(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file)
    const image = new Image()
    image.onload = () => {
      URL.revokeObjectURL(url)
      resolve({ width: image.naturalWidth, height: image.naturalHeight })
    }
    image.onerror = () => reject(new Error('Image illisible.'))
    image.src = url
  })
}

function rotate(point, degrees) {
  const angle = (degrees * Math.PI) / 180
  return {
    x: Math.cos(angle) * point.x - Math.sin(angle) * point.y,
    y: Math.sin(angle) * point.x + Math.cos(angle) * point.y,
  }
}

function worldFromScreen(point, view) {
  return rotate({ x: (point.x - view.x) / view.z, y: (point.y - view.y) / view.z }, -view.r)
}

function viewFromVue(vue, size) {
  const z = Number(vue?.zoom) || 1
  const r = Number(vue?.rotation) || 0
  const turned = rotate({ x: Number(vue?.cx) || 0, y: Number(vue?.cy) || 0 }, r)
  return { x: size.w / 2 - turned.x * z, y: size.h / 2 - turned.y * z, z, r }
}

function vueFromView(view, size) {
  const center = worldFromScreen({ x: size.w / 2, y: size.h / 2 }, view)
  return { zoom: view.z, cx: center.x, cy: center.y, rotation: view.r }
}

function sourceOf(doc, sourceId) {
  return doc?.sources?.find((item) => item.id === sourceId)
}

export default function AtelierPlansPage() {
  const [espaces, setEspaces] = useState([])
  const [doc, setDoc] = useState(null)
  const [planId, setPlanId] = useState(null)
  const [layerId, setLayerId] = useState(null)
  const [mode, setMode] = useState('select')
  const [urls, setUrls] = useState({})
  const [message, setMessage] = useState('')
  const [dialog, setDialog] = useState(null)
  const [calage, setCalage] = useState(emptyCalage())
  const [override, setOverride] = useState(null)
  const [cropDraft, setCropDraft] = useState(null)
  const [vue, setVue] = useState(EMPTY_VUE)
  const [size, setSize] = useState({ w: 800, h: 600 })
  const [historyTick, setHistoryTick] = useState(0)
  const stageRef = useRef(null)
  const dragRef = useRef(null)
  const planIdRef = useRef(null)
  const undoRef = useRef([])
  const spacePan = useRef(false)
  const redoRef = useRef([])
  const localUndo = useRef([])
  const localRedo = useRef([])
  const sizeRef = useRef(size)
  sizeRef.current = size
  planIdRef.current = planId

  const plan = doc?.plans?.find((item) => item.id === planId) || null
  const layers = plan?.brouillon?.calques || []
  const referenceLayers = plan?.brouillon?.reference || []
  const layer = layers.find((item) => item.id === layerId) || null
  const fixe = Boolean(plan?.brouillon?.referentiel_fixe || (doc?.referentiel?.etat === 'fixe' && plan?.kind === 'general'))
  const shown = layers.map((item) => (override && override.id === item.id ? { ...item, ...override } : item))
  const mobile = shown.find((item) => String(item.id) === String(calage.mobile))
  const reference = calage.reference === 'reference'
    ? referenceLayers[0]
    : shown.find((item) => String(item.id) === String(calage.reference)) || referenceLayers.find((item) => String(item.id) === String(calage.reference))
  const screen = viewFromVue(vue, size)
  const center = { x: Number(vue.cx) || 0, y: Number(vue.cy) || 0 }

  async function refreshList() {
    setEspaces(await atelierPlansApi.list())
  }

  async function openDoc(next, options = {}) {
    setDoc(next)
    const keep = options.planId ?? planIdRef.current
    const chosen = next.plans.find((item) => item.id === keep) || next.plans[0]
    setPlanId(chosen?.id || null)
    if (!options.preserveView && chosen) setVue(chosen.vue || EMPTY_VUE)
    const images = {}
    await Promise.all(next.sources.map(async (source) => {
      images[source.id] = await atelierPlansApi.imageUrl(source.id)
    }))
    setUrls((current) => {
      Object.values(current).forEach((url) => URL.revokeObjectURL(url))
      return images
    })
  }

  useEffect(() => {
    refreshList().catch((error) => setMessage(error.message))
  }, [])

  useEffect(() => () => {
    Object.values(urls).forEach((url) => URL.revokeObjectURL(url))
  }, [urls])

  useEffect(() => {
    const node = stageRef.current
    if (!node) return undefined
    const measure = () => {
      const next = { w: Math.max(1, node.clientWidth), h: Math.max(1, node.clientHeight) }
      sizeRef.current = next
      setSize(next)
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(node)
    const blockWheel = (event) => event.preventDefault()
    node.addEventListener('wheel', blockWheel, { passive: false })
    return () => {
      observer.disconnect()
      node.removeEventListener('wheel', blockWheel)
    }
  }, [doc, calage.split])

  useEffect(() => {
    function typing(event) {
      return event.target instanceof Element && event.target.closest('input, textarea, select')
    }
    function onKey(event) {
      if (typing(event)) return
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'z') {
        event.preventDefault()
        if (event.shiftKey) redo()
        else undo()
      }
      if (event.code === 'Space') {
        spacePan.current = true
        stageRef.current?.classList.add('space-pan')
        event.preventDefault()
      }
    }
    function onKeyUp(event) {
      if (event.code !== 'Space') return
      spacePan.current = false
      stageRef.current?.classList.remove('space-pan')
    }
    window.addEventListener('keydown', onKey)
    window.addEventListener('keyup', onKeyUp)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('keyup', onKeyUp)
    }
  })

  async function apply(work, options = {}) {
    try {
      const next = await work()
      await openDoc(next, { preserveView: options.preserveView !== false, planId: options.planId })
      setMessage('')
      return next
    } catch (error) {
      setMessage(error.message)
      throw error
    }
  }

  function snapshot() {
    if (!plan) return null
    return {
      planId: plan.id,
      fixe: Boolean(plan.brouillon?.referentiel_fixe),
      layers: layers.map((item) => ({ ...item, crop: item.crop ? { ...item.crop } : null })),
      calages: (plan.brouillon?.calages || []).map((item) => ({ ...item, pairs: item.pairs.map((pair) => ({ ...pair })) })),
    }
  }

  async function commit(work) {
    const snap = snapshot()
    const next = await apply(work)
    if (snap) undoRef.current.push(snap)
    redoRef.current = []
    setHistoryTick((value) => value + 1)
    return next
  }

  function rememberLocal() {
    localUndo.current.push({ calage: structuredClone(calage), override: override ? { ...override } : null })
    localRedo.current = []
    setHistoryTick((value) => value + 1)
  }

  async function undo() {
    if (localUndo.current.length) {
      localRedo.current.push({ calage: structuredClone(calage), override: override ? { ...override } : null })
      const previous = localUndo.current.pop()
      setCalage(previous.calage)
      setOverride(previous.override)
      setHistoryTick((value) => value + 1)
      return
    }
    const snap = undoRef.current.pop()
    if (!snap) return
    const current = snapshot()
    await apply(() => atelierPlansApi.restore(snap.planId, { referentiel_fixe: snap.fixe, layers: snap.layers, calages: snap.calages || [] }))
    if (current) redoRef.current.push(current)
    setOverride(null)
    setHistoryTick((value) => value + 1)
  }

  async function redo() {
    if (localRedo.current.length) {
      localUndo.current.push({ calage: structuredClone(calage), override: override ? { ...override } : null })
      const next = localRedo.current.pop()
      setCalage(next.calage)
      setOverride(next.override)
      setHistoryTick((value) => value + 1)
      return
    }
    const snap = redoRef.current.pop()
    if (!snap) return
    const current = snapshot()
    await apply(() => atelierPlansApi.restore(snap.planId, { referentiel_fixe: snap.fixe, layers: snap.layers, calages: snap.calages || [] }))
    if (current) undoRef.current.push(current)
    setOverride(null)
    setHistoryTick((value) => value + 1)
  }

  function ask(title, fields, onAccept) {
    setDialog({ title, fields, onAccept })
  }

  async function createEspace() {
    ask('Nouveau plan', [{ name: 'nom', label: 'Nom du plan libre' }], async (values) => {
      const next = await apply(() => atelierPlansApi.create(values.nom), { preserveView: false })
      setPlanId(next.plans[0]?.id || null)
      await refreshList()
    })
  }

  async function importImage(event) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file || !doc) return
    const media = mediaOf(file)
    if (!media) {
      setMessage('Image PNG, JPEG, WEBP ou GIF requise.')
      return
    }
    const imageSize = await readImage(file)
    try {
      await apply(() => atelierPlansApi.importImage(doc.espace.id, file, file.name, imageSize.width, imageSize.height, media))
    } catch (error) {
      if (error.status !== 409) return
      ask('Nom déjà utilisé', [{ name: 'nom', label: 'Nouveau nom du document', value: file.name }], async (values) => {
        await apply(() => atelierPlansApi.importImage(doc.espace.id, file, values.nom, imageSize.width, imageSize.height, media))
      })
    }
  }

  async function addLayer(source) {
    if (!plan) return
    ask('Calque', [{ name: 'nom', label: 'Nom du calque', value: source.nom }], async (values) => {
      await commit(() => atelierPlansApi.addLayer(plan.id, source.id, values.nom))
    })
  }

  function selectPlan(next) {
    setPlanId(next.id)
    setLayerId(null)
    setOverride(null)
    setCalage(emptyCalage())
    setCropDraft(null)
    setMode('select')
    setVue(next.vue || EMPTY_VUE)
  }

  function enterMode(next) {
    const chosen = next === mode ? 'select' : next
    if (mode === 'calage' && chosen !== 'calage') {
      setCalage(emptyCalage())
      setOverride(null)
      localUndo.current = []
      localRedo.current = []
    }
    if (chosen === 'crop') {
      if (!layer) {
        setMessage('Sélectionner un calque propre au plan.')
        return
      }
      const source = sourceOf(doc, layer.source_id)
      setCropDraft(layer.crop || { x: 0, y: 0, w: source?.largeur || 1, h: source?.hauteur || 1 })
    }
    if (chosen === 'calage') {
      const mobileId = String(layer?.id || layers.find((item) => !item.validated)?.id || '')
      const referenceId = plan?.kind === 'general'
        ? String(layers.find((item) => String(item.id) !== mobileId)?.id || '')
        : 'reference'
      setCalage(emptyCalage(referenceId, mobileId))
      setOverride(null)
    }
    setMode(chosen)
    setMessage('')
  }

  function pointerInViewBox(event) {
    const svg = stageRef.current.querySelector('svg.plan')
    const point = svg.createSVGPoint()
    point.x = event.clientX
    point.y = event.clientY
    const mapped = point.matrixTransform(svg.getScreenCTM().inverse())
    return { x: mapped.x, y: mapped.y }
  }

  function eventWorld(event) {
    return worldFromScreen(pointerInViewBox(event), screen)
  }

  function targetOf(node) {
    if (!node) return ''
    if (node.dataset.layerRole === 'reference') return calage.reference === 'reference' ? 'reference' : node.dataset.layerId
    return node.dataset.layerId
  }

  function layerFor(target) {
    if (target === 'reference') return referenceLayers[0]
    return shown.find((item) => String(item.id) === String(target))
      || referenceLayers.find((item) => String(item.id) === String(target))
  }

  function acceptPoint(target, world) {
    const clicked = layerFor(target)
    const source = sourceOf(doc, clicked?.source_id)
    if (!clicked || !source) return
    const local = worldToLocal(world, clicked)
    if (!insideCrop(local, cropBox(clicked, source))) {
      setMessage('Le point est hors du recadrage.')
      return
    }
    const native = target === String(calage.mobile) || String(clicked.id) === String(calage.mobile)
      ? worldToLocal(world, mobile || clicked)
      : local
    rememberLocal()
    const placed = placeCalagePoint(calage, target, world, native)
    if (placed.message) {
      localUndo.current.pop()
      setMessage(placed.message)
      return
    }
    if (placed.clearedPreview) setOverride(null)
    setCalage(placed.calage)
    setMessage('')
  }

  function onPointerDown(event) {
    if (event.target.closest('.split')) return
    if (event.button !== 0 && event.button !== 1) return
    const handle = event.target.closest('[data-handle]')
    const layerNode = event.target.closest('[data-layer-id]')
    stageRef.current?.setPointerCapture?.(event.pointerId)
    if (event.button === 1 || mode === 'pan' || spacePan.current) {
      dragRef.current = { kind: 'pan', sx: event.clientX, sy: event.clientY, screen: { ...screen } }
      return
    }
    if (handle && mode === 'calage') {
      event.stopPropagation()
      rememberLocal()
      dragRef.current = {
        kind: 'handle',
        index: handle.dataset.handle,
        side: handle.dataset.side,
        sx: event.clientX,
        sy: event.clientY,
        moved: false,
      }
      return
    }
    if (mode === 'crop' && layer) {
      dragRef.current = { kind: 'crop', start: worldToLocal(eventWorld(event), layer) }
      return
    }
    if (mode === 'select' && layerNode && layerNode.dataset.layerRole !== 'reference') {
      const id = Number(layerNode.dataset.layerId)
      const chosen = layers.find((item) => item.id === id)
      setLayerId(id)
      if (chosen && canMove(chosen, layers, fixe && plan?.kind === 'general')) {
        dragRef.current = { kind: 'layer', id, sx: event.clientX, sy: event.clientY, origin: { x: chosen.x, y: chosen.y }, x: chosen.x, y: chosen.y, moved: false }
        return
      }
    }
    dragRef.current = { kind: 'click', sx: event.clientX, sy: event.clientY, target: targetOf(layerNode) }
  }

  function onPointerMove(event) {
    const drag = dragRef.current
    if (!drag || drag.kind === 'split' || drag.kind === 'split-handle' || drag.kind === 'split-handle-done') return
    if (drag.kind === 'pan') {
      const nextScreen = { ...drag.screen, x: drag.screen.x + event.clientX - drag.sx, y: drag.screen.y + event.clientY - drag.sy }
      setVue(vueFromView(nextScreen, sizeRef.current))
      return
    }
    if (Math.hypot(event.clientX - drag.sx, event.clientY - drag.sy) < 4) return
    drag.moved = true
    const world = eventWorld(event)
    if (drag.kind === 'layer') {
      const delta = worldFromScreen({ x: event.clientX - drag.sx, y: event.clientY - drag.sy }, { ...screen, x: 0, y: 0 })
      drag.x = drag.origin.x + delta.x
      drag.y = drag.origin.y + delta.y
      setOverride({ id: drag.id, x: drag.x, y: drag.y })
    } else if (drag.kind === 'crop' && layer) {
      const local = worldToLocal(world, layer)
      const source = sourceOf(doc, layer.source_id)
      const x = Math.max(0, Math.min(source.largeur, Math.min(drag.start.x, local.x)))
      const y = Math.max(0, Math.min(source.hauteur, Math.min(drag.start.y, local.y)))
      const x2 = Math.min(source.largeur, Math.max(drag.start.x, local.x))
      const y2 = Math.min(source.hauteur, Math.max(drag.start.y, local.y))
      setCropDraft({ x, y, w: Math.max(1, x2 - x), h: Math.max(1, y2 - y) })
    } else if (drag.kind === 'handle') {
      const clicked = drag.side === 'ref' || drag.side === 'pending' ? reference : mobile
      const source = sourceOf(doc, clicked?.source_id)
      if (!clicked || !source) return
      const local = boundedLocal(worldToLocal(world, clicked), cropBox(clicked, source))
      const point = localToWorld(local, clicked)
      if (drag.side === 'pending') setCalage(movePending(calage, point))
      else setCalage(moveCalageHandle(calage, Number(drag.index), drag.side, point, local))
      setOverride(null)
    }
  }

  function onPointerUp(event) {
    const drag = dragRef.current
    if (!drag || drag.kind === 'split' || drag.kind === 'split-handle' || drag.kind === 'split-handle-done') return
    dragRef.current = null
    if (drag.kind === 'handle' && !drag.moved) localUndo.current.pop()
    if (drag.kind === 'click' && Math.hypot(event.clientX - drag.sx, event.clientY - drag.sy) < 6) {
      if (mode === 'select') setLayerId(drag.target ? Number(drag.target) : null)
      else if (mode === 'calage') acceptPoint(drag.target, eventWorld(event))
      return
    }
    if (drag.kind === 'layer' && drag.moved) {
      const x = drag.x
      const y = drag.y
      setOverride(null)
      commit(async () => {
        await atelierPlansApi.transform(drag.id, 'x', x)
        return atelierPlansApi.transform(drag.id, 'y', y)
      }).catch(() => {})
    }
  }

  function onWheel(event) {
    const cursor = pointerInViewBox(event)
    const factor = Math.exp(-event.deltaY * 0.001)
    const z = Math.max(0.025, Math.min(15, screen.z * factor))
    const ratio = z / screen.z
    const nextScreen = { ...screen, z, x: cursor.x - (cursor.x - screen.x) * ratio, y: cursor.y - (cursor.y - screen.y) * ratio }
    setVue(vueFromView(nextScreen, sizeRef.current))
  }

  function splitBox(side, item) {
    const saved = calage.views[side]
    if (saved && saved.id === item.id) return saved.box
    const source = sourceOf(doc, item.source_id)
    const crop = cropBox(item, source)
    return [crop.x, crop.y, crop.w, crop.h]
  }

  function splitLocal(event, svg, box) {
    const rect = svg.getBoundingClientRect()
    return {
      x: box[0] + ((event.clientX - rect.left) / rect.width) * box[2],
      y: box[1] + ((event.clientY - rect.top) / rect.height) * box[3],
    }
  }

  function onSplitWheel(event, side, item) {
    event.stopPropagation()
    const box = splitBox(side, item)
    const local = splitLocal(event, event.currentTarget, box)
    const factor = Math.exp(event.deltaY * 0.0015)
    const width = Math.max(15, Math.min(8000, box[2] * factor))
    const ratio = width / box[2]
    const next = [local.x + (box[0] - local.x) * ratio, local.y + (box[1] - local.y) * ratio, width, box[3] * ratio]
    setCalage({ ...calage, views: { ...calage.views, [side]: { id: item.id, box: next } } })
  }

  function onSplitPointerDown(event, side, item) {
    if (event.button !== 0 && event.button !== 1) return
    const box = splitBox(side, item)
    const local = splitLocal(event, event.currentTarget, box)
    const handle = event.target.closest('[data-handle]')
    const panning = event.button === 1 || spacePan.current
    if (handle && !panning) rememberLocal()
    dragRef.current = {
      kind: handle && !panning ? 'split-handle' : 'split',
      side,
      item,
      svg: event.currentTarget,
      sx: event.clientX,
      sy: event.clientY,
      box,
      local,
      handle: handle ? { index: handle.dataset.handle, side: handle.dataset.side } : null,
      moved: false,
    }
  }

  function onSplitPointerMove(event) {
    const drag = dragRef.current
    if (!drag || (drag.kind !== 'split' && drag.kind !== 'split-handle')) return
    if (Math.hypot(event.clientX - drag.sx, event.clientY - drag.sy) < (drag.kind === 'split-handle' ? 2 : 5)) return
    drag.moved = true
    const local = splitLocal(event, drag.svg, drag.box)
    if (drag.kind === 'split') {
      const scale = drag.svg.getBoundingClientRect().width / drag.box[2]
      const next = [drag.box[0] - (event.clientX - drag.sx) / scale, drag.box[1] - (event.clientY - drag.sy) / scale, drag.box[2], drag.box[3]]
      setCalage({ ...calage, views: { ...calage.views, [drag.side]: { id: drag.item.id, box: next } } })
      return
    }
    const source = sourceOf(doc, drag.item.source_id)
    const bounded = boundedLocal(local, cropBox(drag.item, source))
    const world = localToWorld(bounded, drag.item)
    if (drag.handle.side === 'pending') setCalage(movePending(calage, world))
    else {
      setCalage(moveCalageHandle(calage, Number(drag.handle.index), drag.handle.side, world, bounded))
      setOverride(null)
      drag.kind = 'split-handle-done'
    }
  }

  function onSplitPointerUp(event) {
    const drag = dragRef.current
    if (!drag || (drag.kind !== 'split' && drag.kind !== 'split-handle' && drag.kind !== 'split-handle-done')) return
    dragRef.current = null
    if (drag.handle && !drag.moved) localUndo.current.pop()
    if (drag.moved || drag.handle) return
    const local = splitLocal(event, drag.svg, drag.box)
    const source = sourceOf(doc, drag.item.source_id)
    const crop = cropBox(drag.item, source)
    if (!insideCrop(local, crop)) return
    const world = localToWorld(local, drag.item)
    const target = drag.side === 'ref' ? calage.reference : calage.mobile
    const native = drag.side === 'mobile' ? local : worldToLocal(world, mobile || drag.item)
    rememberLocal()
    const placed = placeCalagePoint({ ...calage, split: true }, target, world, native)
    if (placed.message) {
      localUndo.current.pop()
      setMessage(placed.message)
      return
    }
    if (placed.clearedPreview) setOverride(null)
    setCalage({ ...placed.calage, split: true })
    setMessage('')
  }

  function previewCalage() {
    try {
      const result = computeCalage(calage.pairs.map((pair) => ({ a: pair.a, b: pair.native })))
      rememberLocal()
      setOverride({ id: Number(calage.mobile), x: result.x, y: result.y, rotation: result.rotation, scale: result.scale })
      setCalage({ ...calage, result, applied: true, split: false })
      setMessage('Aperçu provisoire : vérifier le recouvrement avant de valider.')
    } catch (error) {
      setMessage(error.message)
    }
  }

  async function validateCalage() {
    if (!calage.result) {
      setMessage('Calculer le calage au préalable.')
      return
    }
    if (!calage.applied) {
      setMessage('Afficher et vérifier l’aperçu avant validation.')
      return
    }
    const pairs = calage.pairs.map((pair) => ({ a: pair.a, b: pair.native }))
    const referenceId = calage.reference === 'reference' ? null : Number(calage.reference)
    await commit(() => atelierPlansApi.calage(plan.id, { mobile_id: Number(calage.mobile), reference_id: referenceId, pairs }))
    setCalage(emptyCalage())
    setOverride(null)
    setMode('select')
    localUndo.current = []
    localRedo.current = []
  }

  function cancelCalage() {
    setCalage(emptyCalage())
    setOverride(null)
    setMode('select')
    localUndo.current = []
    localRedo.current = []
    setMessage('')
  }

  function recenter(axis, value) {
    const key = axis === 'x' ? 'cx' : 'cy'
    setVue((current) => ({ ...current, [key]: Number(value) }))
  }

  function drawImage(entry, role) {
    const source = sourceOf(doc, entry.source_id)
    if (!source) return null
    const crop = entry.id === layerId && cropDraft ? cropDraft : entry.crop
    const clip = crop || { x: 0, y: 0, w: source.largeur, h: source.hauteur }
    return (
      <g
        key={`${role}-${entry.id}`}
        data-layer-id={entry.id}
        data-layer-role={role}
        opacity={entry.opacity}
        transform={`translate(${entry.x} ${entry.y}) rotate(${entry.rotation}) scale(${entry.scale})`}
      >
        <clipPath id={`clip-${role}-${entry.id}`}>
          <rect x={clip.x} y={clip.y} width={clip.w} height={clip.h} />
        </clipPath>
        <image href={urls[entry.source_id]} width={source.largeur} height={source.hauteur} clipPath={`url(#clip-${role}-${entry.id})`} />
        <rect x={clip.x} y={clip.y} width={clip.w} height={clip.h} fill="none" stroke={role === 'reference' ? '#31865e' : entry.id === layerId ? '#003170' : '#8195ac'} strokeWidth={entry.id === layerId ? 2 : 1} />
      </g>
    )
  }

  function marker(point, label, color, handle, side) {
    if (!point) return null
    const scale = 1 / screen.z
    return (
      <g key={`${side}-${label}`} transform={`translate(${point.x} ${point.y}) scale(${scale})`} data-handle={handle} data-side={side}>
        <circle r="6" fill="white" stroke={color} strokeWidth="2" />
        <text x="8" y="-8" fill={color} fontSize="12" fontWeight="700">{label}</text>
      </g>
    )
  }

  const pairMarks = mode === 'calage' && !calage.split && mobile ? calage.pairs.flatMap((pair, index) => [
    marker(pair.a, `R${index + 1}`, '#2d8b63', String(index), 'ref'),
    marker(localToWorld(pair.native, mobile), `M${index + 1}`, '#bb8d1b', String(index), 'mobile'),
  ]) : []

  return (
    <div className="atelier">
      <header>
        <div>
          <div>Implantation / Plans & Calage</div>
          <h1>Plans & Calage</h1>
        </div>
        <div className="switch">
          <button type="button" className="active">Plans & Calage</button>
          <button type="button" disabled title="Écran du lot suivant">Implantations</button>
        </div>
        <button type="button" onClick={createEspace}>Nouveau plan</button>
        <label>Ouvrir un plan
          <select value={doc?.espace?.id || ''} onChange={(event) => apply(() => atelierPlansApi.open(event.target.value), { preserveView: false })}>
            <option value="">Choisir</option>
            {espaces.map((espace) => <option key={espace.id} value={espace.id}>{espace.nom}</option>)}
          </select>
        </label>
        <button type="button" disabled={!doc || !plan} onClick={() => apply(() => atelierPlansApi.view(plan.id, vue)).then(() => setMessage('Vue de travail enregistrée.'))}>Enregistrer</button>
        <button type="button" disabled={!plan} onClick={() => apply(() => atelierPlansApi.publish(plan.id, ''))}>Publier</button>
        <button type="button" disabled={!doc} onClick={() => ask('Enregistrer sous', [{ name: 'nom', label: 'Nom de la copie' }], (values) => apply(() => atelierPlansApi.saveAs(doc.espace.id, values.nom)).then(refreshList))}>Enregistrer sous</button>
        <label>Importer JSON
          <input type="file" accept="application/json,.json" onChange={async (event) => {
            const file = event.target.files?.[0]
            event.target.value = ''
            if (!file) return
            const document = JSON.parse(await file.text())
            const assets = document?.current?.assets || {}
            const seen = new Map()
            const fields = []
            Object.entries(assets).forEach(([key, asset]) => {
              const name = String(asset.name || '')
              if (seen.has(name.toLowerCase())) {
                fields.push({ name: key, label: `Renommer ${name}`, value: '' })
                const previous = seen.get(name.toLowerCase())
                if (!fields.some((field) => field.name === previous)) fields.unshift({ name: previous, label: `Renommer ${name}`, value: '' })
              }
              seen.set(name.toLowerCase(), key)
            })
            const send = async (renames) => {
              const next = await apply(() => atelierPlansApi.importProject(document, renames), { preserveView: false })
              setPlanId(next.plans[0]?.id || null)
              await refreshList()
            }
            if (fields.length) ask('Noms déjà utilisés', fields, send)
            else await send({})
          }} />
        </label>
        <strong>{plan?.nom || 'Aucun plan'}</strong>
        <span>{plan?.publications?.length ? `Rév. ${plan.publications.at(-1).numero} publiée` : 'Brouillon'}</span>
      </header>
      <div className="bar">
        {['select', 'pan', 'crop', 'calage', 'measure', 'landmark', 'calibrate'].map((item) => (
          <button key={item} type="button" className={mode === item ? 'active' : ''} onClick={() => enterMode(item)}>
            {{ select: 'Sélection', pan: 'Déplacer la vue', crop: 'Recadrer', calage: 'Caler', measure: 'Mesurer', landmark: 'Repères terrain', calibrate: 'Calibration' }[item]}
          </button>
        ))}
        <button type="button" className="icononly" aria-label="Annuler la dernière modification" title="Annuler la dernière modification" disabled={!localUndo.current.length && !undoRef.current.length} onClick={undo}>
          <svg className="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 14 3 8l6-6M3 8h10a7 7 0 0 1 0 14" /></svg>
        </button>
        <button type="button" className="icononly" aria-label="Rétablir la dernière modification" title="Rétablir la dernière modification" disabled={!localRedo.current.length && !redoRef.current.length} onClick={redo}>
          <svg className="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="m15 14 6-6-6-6m6 6H11a7 7 0 0 0 0 14" /></svg>
        </button>
        <button type="button" disabled={!plan} onClick={() => setVue({ ...vue, zoom: Math.min(15, vue.zoom * 1.15) })}>Zoom +</button>
        <button type="button" disabled={!plan} onClick={() => setVue({ ...vue, zoom: Math.max(0.025, vue.zoom / 1.15) })}>Zoom −</button>
      </div>
      <div className="work">
        <aside>
          <strong>Plans</strong>
          <div className="tree">
            {(doc?.plans || []).map((item) => (
              <div key={item.id}>
                <button type="button" className={item.id === plan?.id ? 'active' : ''} onClick={() => selectPlan(item)}>{item.nom}</button>
                {item.brouillon?.calques?.map((entry) => (
                  <button key={entry.id} type="button" className={`layer${entry.id === layerId ? ' active' : ''}`} onClick={() => { if (item.id !== plan?.id) selectPlan(item); setLayerId(entry.id) }}>{entry.nom}</button>
                ))}
              </div>
            ))}
          </div>
          <label>Importer une image
            <input type="file" accept="image/png,image/jpeg,image/webp,image/gif" disabled={!doc} onChange={importImage} />
          </label>
          {(doc?.sources || []).map((source) => (
            <button key={source.id} type="button" disabled={!plan} onClick={() => addLayer(source)}>{source.nom}</button>
          ))}
          <button type="button" disabled={!doc} onClick={() => ask('Nouveau plan spécifique', [{ name: 'nom', label: 'Nom' }], (values) => apply(() => atelierPlansApi.createPlan(doc.espace.id, values.nom)))}>Nouveau plan</button>
        </aside>
        <div
          className="stage"
          ref={stageRef}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onWheel={onWheel}
        >
          <svg
            className="plan"
            data-pairs={calage.pairs.length}
            data-applied={calage.applied ? '1' : '0'}
            data-split={calage.split ? '1' : '0'}
            data-mobile-x={mobile ? mobile.x : ''}
            viewBox={`0 0 ${size.w} ${size.h}`}
          >
            <g transform={`translate(${screen.x} ${screen.y}) scale(${screen.z}) rotate(${screen.r})`}>
              {plan?.brouillon?.ref_visible && referenceLayers.map((entry) => drawImage({ ...entry, opacity: plan.brouillon.ref_opacite }, 'reference'))}
              {shown.filter((entry) => entry.visible).map((entry) => drawImage(entry, 'own'))}
              {pairMarks}
              {calage.pending && marker(calage.pending, `R${calage.pairs.length + 1}`, '#2d8b63', 'pending', 'pending')}
            </g>
          </svg>
          {calage.split && (
            <div className="split" data-testid="split" onPointerMove={onSplitPointerMove} onPointerUp={onSplitPointerUp}>
              {[['ref', reference, 'Référence'], ['mobile', mobile, 'Document mobile']].map(([side, item, title]) => {
                const box = item ? splitBox(side, item) : [0, 0, 1, 1]
                const source = item ? sourceOf(doc, item.source_id) : null
                const crop = item ? cropBox(item, source) : null
                const points = item ? calage.pairs.map((pair, index) => ({
                  index,
                  point: side === 'mobile' ? pair.native : worldToLocal(pair.a, item),
                })) : []
                if (side === 'ref' && calage.pending && item) points.push({ index: points.length, point: worldToLocal(calage.pending, item), pending: true })
                return (
                  <div key={side} className={`split-pane${side === 'mobile' ? ' mobile' : ''}`}>
                    <div className="split-head">{title} · {item?.nom || 'Sélectionner un document'}
                      <button type="button" data-split-fit={side} onClick={() => setCalage({ ...calage, views: { ...calage.views, [side]: undefined } })}>Ajuster</button>
                    </div>
                    {item && source ? (
                      <svg
                        data-split-side={side}
                        viewBox={box.join(' ')}
                        preserveAspectRatio="none"
                        onWheel={(event) => onSplitWheel(event, side, item)}
                        onPointerDown={(event) => onSplitPointerDown(event, side, item)}
                      >
                        <clipPath id={`split-${side}`}>
                          <rect x={crop.x} y={crop.y} width={crop.w} height={crop.h} />
                        </clipPath>
                        <image href={urls[item.source_id]} width={source.largeur} height={source.hauteur} clipPath={`url(#split-${side})`} />
                        {points.map((point) => (
                          <g key={`${side}-${point.index}`}>
                            <circle data-handle={point.pending ? 'pending' : String(point.index)} data-side={point.pending ? 'pending' : side} cx={point.point.x} cy={point.point.y} r={8} fill="white" stroke={side === 'ref' ? '#21805b' : '#b58b25'} strokeWidth="3" />
                            <text x={point.point.x + 12} y={point.point.y - 12} fontSize="18" fill="#003170" fontWeight="700">{side === 'ref' ? 'R' : 'M'}{point.index + 1}</text>
                          </g>
                        ))}
                      </svg>
                    ) : <p>Sélectionner un document</p>}
                  </div>
                )
              })}
            </div>
          )}
        </div>
        <aside className="side">
          {message && <p className="warn">{message}</p>}
          {['measure', 'landmark', 'calibrate'].includes(mode) && <p>Outil visible comme dans la V18.7. Son calcul appartient au lot suivant.</p>}
          {mode === 'pan' && (
            <>
              <label>Centre X<input value={Number.isFinite(center.x) ? center.x : 0} onChange={(event) => recenter('x', event.target.value)} /></label>
              <label>Centre Y<input value={Number.isFinite(center.y) ? center.y : 0} onChange={(event) => recenter('y', event.target.value)} /></label>
              <label>Rotation de la vue<input value={vue.rotation} onChange={(event) => setVue({ ...vue, rotation: Number(event.target.value) })} /></label>
              <button type="button" onClick={() => apply(() => atelierPlansApi.view(plan.id, vue)).then(() => setMessage('Vue de travail enregistrée.'))}>Enregistrer la vue</button>
            </>
          )}
          {layer && mode !== 'calage' && (
            <>
              <h2>{layer.nom}</h2>
              {['x', 'y', 'rotation', 'scale'].map((key) => (
                <label key={key}>{key}
                  <input disabled={!canMove(layer, layers, fixe && plan?.kind === 'general')} defaultValue={(override && override.id === layer.id && override[key] != null) ? override[key] : layer[key]} key={`${layer.id}-${key}-${layer[key]}-${override?.x || 0}`} onBlur={(event) => commit(() => atelierPlansApi.transform(layer.id, key, Number(event.target.value)))} />
                </label>
              ))}
              <button type="button" onClick={() => ask('Renommer le calque', [{ name: 'nom', label: 'Nom', value: layer.nom }], (values) => commit(() => atelierPlansApi.renameLayer(layer.id, values.nom)))}>Renommer</button>
            </>
          )}
          {mode === 'crop' && layer && (
            <>
              {['x', 'y', 'w', 'h'].map((key) => (
                <label key={key}>Recadrage {key}
                  <input value={cropDraft?.[key] ?? layer.crop?.[key] ?? ''} onChange={(event) => setCropDraft({ ...(cropDraft || layer.crop || { x: 0, y: 0, w: 1, h: 1 }), [key]: Number(event.target.value) })} />
                </label>
              ))}
              <p>Glisser sur l’image pour tracer le recadrage. Il reste indépendant de la transformation.</p>
              <button type="button" onClick={() => setCropDraft(null)}>Annuler le recadrage</button>
              <button type="button" className="primary" onClick={() => commit(() => atelierPlansApi.crop(layer.id, cropDraft)).then(() => setCropDraft(null))}>Valider le recadrage</button>
            </>
          )}
          {mode === 'calage' && plan && (
            <>
              <h2>Caler un document</h2>
              <label>Référence
                <select value={calage.reference} onChange={(event) => { setOverride(null); setCalage(emptyCalage(event.target.value, calage.mobile)) }}>
                  {plan.kind !== 'general' && <option value="reference">Plan général — Référence</option>}
                  {layers.filter((entry) => String(entry.id) !== String(calage.mobile)).map((entry) => <option key={entry.id} value={entry.id}>{entry.nom}</option>)}
                </select>
              </label>
              <label>Document mobile
                <select value={calage.mobile} onChange={(event) => { setOverride(null); setCalage(emptyCalage(calage.reference === event.target.value ? '' : calage.reference, event.target.value)) }}>
                  <option value="">Sélectionner</option>
                  {layers.map((entry) => <option key={entry.id} value={entry.id}>{entry.nom}</option>)}
                </select>
              </label>
              <button type="button" className={calage.split ? 'primary' : ''} onClick={() => setCalage({ ...calage, split: !calage.split })}>Côte à côte</button>
              <p>{calage.pairs.length} paire{calage.pairs.length === 1 ? '' : 's'}. Placer un point sur chaque document. Deux paires au minimum. Les repères existants peuvent être ajustés.</p>
              {calage.editing && <p>Ajustement en cours : {calage.editing.side === 'ref' ? 'repère de référence' : 'repère mobile'} {calage.editing.index + 1}</p>}
              {calage.pairs.map((pair, index) => (
                <div key={index}>
                  <span>R{index + 1}</span>
                  <button type="button" onClick={() => { rememberLocal(); setOverride(null); setCalage({ ...clearedResult(calage), editing: { index, side: 'ref' } }) }}>Ajuster</button>
                  <span>M{index + 1}</span>
                  <button type="button" onClick={() => { rememberLocal(); setOverride(null); setCalage({ ...clearedResult(calage), editing: { index, side: 'mobile' } }) }}>Ajuster mobile</button>
                  <button type="button" onClick={() => { rememberLocal(); setOverride(null); setCalage({ ...clearedResult(calage), pairs: calage.pairs.filter((_, position) => position !== index) }) }}>Supprimer la paire</button>
                </div>
              ))}
              <button type="button" className={calage.pairs.length >= 2 ? 'primary' : ''} onClick={previewCalage}>Calculer et prévisualiser</button>
              {calage.result && <p>Rotation {calage.result.rotation.toFixed(2)}° · échelle {calage.result.scale.toFixed(4)} · résidu {calage.result.rms.toFixed(2)} px</p>}
              <button type="button" onClick={cancelCalage}>Annuler</button>
              <button type="button" className="primary" onClick={validateCalage}>Valider</button>
            </>
          )}
          {plan?.kind === 'general' && mode !== 'calage' && (
            <button type="button" className="primary" onClick={() => commit(() => atelierPlansApi.fix(plan.id))}>Fixer le référentiel</button>
          )}
          {plan?.kind === 'specifique' && (
            <button type="button" onClick={() => apply(() => atelierPlansApi.recover(plan.id, false)).then((next) => {
              if (next.recuperation && !next.recuperation.applique) {
                ask('Récupérer la révision du plan général', [], () => apply(() => atelierPlansApi.recover(plan.id, true)))
                setMessage(next.recuperation.ecarts.join(' '))
              }
            })}>Récupérer la révision du plan général</button>
          )}
          <p>{doc?.referentiel?.etat === 'fixe' ? `Référentiel fixé (${doc.referentiel.id})` : 'Référentiel graphique · non calibré'}</p>
          <span data-history={historyTick} />
        </aside>
      </div>
      <footer>
        <span>Zoom {vue.zoom.toFixed(2)} · centre {center.x.toFixed(1)}, {center.y.toFixed(1)} · vue {vue.rotation}°</span>
        <span>{doc?.referentiel?.etat === 'fixe' ? `Référentiel fixé (${doc.referentiel.id})` : 'Référentiel non fixé'}</span>
      </footer>
      {dialog && (
        <div className="modal">
          <form className="sheet" onSubmit={(event) => {
            event.preventDefault()
            const values = Object.fromEntries(new FormData(event.currentTarget).entries())
            const action = dialog.onAccept
            setDialog(null)
            action(values)
          }}>
            <h2>{dialog.title}</h2>
            {dialog.fields.map((field) => (
              <label key={field.name}>{field.label}<input name={field.name} defaultValue={field.value || ''} /></label>
            ))}
            <button type="button" onClick={() => setDialog(null)}>Annuler</button>
            <button type="submit" className="primary">Valider</button>
          </form>
        </div>
      )}
    </div>
  )
}

function clearedResult(calage) {
  return { ...calage, result: null, applied: false }
}
