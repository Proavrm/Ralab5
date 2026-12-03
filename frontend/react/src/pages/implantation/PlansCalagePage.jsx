import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowDown, ArrowUp, Eye, EyeOff, Folder, FolderPlus, Lock, LockOpen, Pencil, Ungroup, X } from 'lucide-react'
import CalagePanel from '@/components/implantation/CalagePanel'
import GraphicViewport from '@/components/implantation/GraphicViewport'
import ImplantationWorkspace from '@/components/implantation/ImplantationWorkspace'
import { AffaireSelectControl, useImplantationAffaire } from '@/components/implantation/ImplantationFrame'
import ImplantationReturnLink from '@/components/implantation/ImplantationReturnLink'
import { buildPathWithReturnTo, resolveReturnTo } from '@/lib/detailNavigation'
import {
  addCalage,
  addLayer,
  addLayersToGroup,
  assemblyBounds,
  createAssembly,
  clampCrop,
  createEditHistory,
  createGroup,
  cssMatrix,
  dissolveGroup,
  effectiveCrop,
  groupById,
  hasNonUniformScale,
  isAssemblyDirty,
  isLayerLocked,
  layerMatrix,
  multiplyMatrix,
  moveFromPointer,
  moveLayerOrder,
  noteContentSize,
  nudgeSelection,
  pushEdit,
  redoEdit,
  removeLayer,
  removeLayersFromGroup,
  resetLayerCrop,
  resetLayerTransform,
  selectCalage,
  spatialEditBlocked,
  selectGroup,
  selectLayer,
  setLayerSelection,
  setGroupCenter,
  setLayerCenter,
  setLayerCrop,
  transformAxes,
  undoEdit,
  updateGroup,
  updateGroupTransform,
  updateLayer,
  updateLayerTransform,
  visibleLayers,
  worldMatrix,
  transformPoint,
} from '@/lib/implantation/assemblyModel'
import {
  addCalageMark,
  applyCalagePreview,
  calculateCalage,
  cancelCalagePreview,
  checkMetricCalibration,
  configureCalage,
  metricLength,
  removeCalageMark,
  setCalageTolerance,
  setMetricCalibration,
  updateCalageMark,
  validateCalageControl,
} from '@/lib/implantation/assemblyCalage'
import {
  calageInstruction,
  calageMembership,
  currentUserEmail,
  lockMessage,
  mobileLock,
  readViewPreference,
  shortLayerName,
  writeViewPreference,
} from '@/lib/implantation/atelierDisplay'
import {
  calageLayerChrome,
  chooseTool,
  escapeOperation,
  finishCalage,
  framingOnSplitChange,
  toggleSplit,
  unionContentBounds,
} from '@/lib/implantation/atelierSession'
import { admissiblePlanRows, familyLabel, mergeGraphicSources } from '@/lib/implantation/graphicSources'
import { screenDeltaToAssembly } from '@/lib/implantation/graphicView'
import { buildStorageImageUrl, normalizePlanImagePath } from '@/lib/planImagePaths'
import PointImplantationPanel from '@/components/implantation/PointImplantationPanel'
import PublicationDialog from '@/components/implantation/PublicationDialog'
import useImplantationPersistence from '@/components/implantation/useImplantationPersistence'
import { assemblyFromDocument } from '@/lib/implantation/assemblyPersistence'
import { nextPublicationNumber, publicationOptionLabel } from '@/lib/implantation/publicationLabel'
import { publishedViewportLayers } from '@/lib/implantation/publishedView'
import { affairesApi, plansImplantationApi } from '@/services/api'
import { associatePoint, createPoint, deletePoint, designatePlanGeneral, listPoints, openPublishedRevision, pmtImplantationContext, prepareImplantationRestitution, readPlanGeneral, updatePoint } from '@/services/implantationApi'

function IconCommand({ title, onClick, disabled = false, active = false, inherited = false, children }) {
  return (
    <button
      type="button"
      title={title}
      aria-label={title}
      disabled={disabled}
      onClick={onClick}
      className={`grid h-6 w-6 shrink-0 place-items-center rounded text-[#003170] hover:bg-[#e7eef8] disabled:cursor-default disabled:hover:bg-transparent ${
        inherited ? 'opacity-100 ring-1 ring-inset ring-[#003170]' : 'disabled:opacity-40'
      } ${active ? 'bg-[#ffcc00]' : ''}`}
    >
      {children}
    </button>
  )
}

function BarButton({ children, pressed = false, disabled = false, title, onClick }) {
  return (
    <button
      type="button"
      disabled={disabled}
      aria-pressed={pressed}
      title={title}
      onClick={onClick}
      className={`rounded-md px-2.5 py-1 text-[12px] font-medium ${
        disabled
          ? 'cursor-not-allowed text-text-muted/50'
          : pressed
            ? 'bg-nge text-white'
            : 'text-text hover:bg-[#eef3fa]'
      }`}
    >
      {children}
    </button>
  )
}

function PanelTitle({ children, onCollapse, collapseLabel }) {
  return (
    <div className="flex items-center justify-between gap-2 border-b border-border px-3 py-2">
      <h2 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-text-muted">{children}</h2>
      {onCollapse ? (
        <button type="button" className="text-[11px] font-semibold text-nge" onClick={onCollapse}>
          {collapseLabel}
        </button>
      ) : null}
    </div>
  )
}

function PositiveScaleField({ label, value, step = 0.001, onCommit }) {
  const [draft, setDraft] = useState(String(value))
  const focused = useRef(false)
  useEffect(() => {
    if (!focused.current) setDraft(String(value))
  }, [value])
  return (
    <label className="flex items-center justify-between gap-2 text-[12px]">
      <span className="text-text-muted">{label}</span>
      <input
        type="number"
        min="0.01"
        step={step}
        value={draft}
        onFocus={() => { focused.current = true }}
        onBlur={() => {
          focused.current = false
          const number = Number(draft)
          if (number > 0) onCommit(number)
          else setDraft(String(value))
        }}
        onChange={(event) => {
          const text = event.target.value
          setDraft(text)
          const number = Number(text)
          if (number > 0) onCommit(number)
        }}
        className="w-24 rounded border border-border px-1.5 py-0.5 text-right text-text"
      />
    </label>
  )
}

function Field({ label, value, onChange, step = 0.1, min, max }) {
  return (
    <label className="flex items-center justify-between gap-2 text-[12px]">
      <span className="text-text-muted">{label}</span>
      <input
        type="number"
        step={step}
        min={min}
        max={max}
        value={Number.isFinite(value) ? value : 0}
        onChange={(event) => onChange(Number(event.target.value))}
        className="w-24 rounded border border-border px-1.5 py-0.5 text-right text-text"
      />
    </label>
  )
}

function roleLabel(role) {
  return role === 'reperage' ? 'Repérage' : 'Technique'
}

function measureStatus(points, assembly) {
  if (!points.length) return 'Mesure : aucun point'
  const last = points[points.length - 1]
  const parts = [`X ${reading(last.x)} px`, `Y ${reading(last.y)} px`]
  if (points.length >= 2) {
    const previous = points[points.length - 2]
    const graphic = Math.hypot(last.x - previous.x, last.y - previous.y)
    const meters = metricLength(assembly, graphic)
    parts.push(`distance ${reading(graphic)} px`)
    if (meters != null) parts.push(`${reading(meters)} m`)
  }
  if (points.length >= 3) {
    const origin = points[points.length - 3]
    const vertex = points[points.length - 2]
    const ux = origin.x - vertex.x
    const uy = origin.y - vertex.y
    const vx = last.x - vertex.x
    const vy = last.y - vertex.y
    const degrees = (Math.atan2(ux * vy - uy * vx, ux * vx + uy * vy) * 180) / Math.PI
    parts.push(`angle ${reading(degrees)} °`)
  }
  return parts.join(' · ')
}

function reading(value) {
  const number = Number(value)
  if (!Number.isFinite(number)) return 0
  return Math.round(number * 1000) / 1000
}

const LEAVE_WARNING = 'Le groupe n’est pas encore enregistré. Quitter l’atelier abandonne ce travail.'

function leaveWarning(saved) {
  return saved
    ? 'Les dernières modifications ne sont pas enregistrées. Quitter l’atelier abandonne uniquement ce qui n’a pas été confirmé par le serveur.'
    : LEAVE_WARNING
}

function askName(title, onSubmit) {
  const name = window.prompt(title)
  if (name && name.trim()) onSubmit(name.trim())
}

function editingField(target) {
  const tag = target?.tagName
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target?.isContentEditable
}

function editedCrop(layer, cropDraft, patch) {
  const base = cropDraft?.layerId === layer.id ? cropDraft.rect : effectiveCrop(layer)
  return clampCrop({ ...base, ...patch }, layer.contentWidth, layer.contentHeight)
}

export default function PlansCalagePage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const feuilleId = Number(searchParams.get('feuille')) || null
  const affaireState = useImplantationAffaire()
  const { selected } = affaireState
  const affaireUid = selected?.uid
  const [assembly, setAssembly] = useState(() => createAssembly())
  const [history, setHistory] = useState(() => createEditHistory(createAssembly()))
  const [tool, setTool] = useState('select')
  const [implanting, setImplanting] = useState(false)
  const [revisionId, setRevisionId] = useState(null)
  const [publicationDialog, setPublicationDialog] = useState(null)
  const [publicationError, setPublicationError] = useState('')
  const [publicationBusy, setPublicationBusy] = useState(false)
  const [publishedAssembly, setPublishedAssembly] = useState(null)
  const [points, setPoints] = useState([])
  const [selectedPointId, setSelectedPointId] = useState(null)
  const [pointError, setPointError] = useState('')
  const [pointNotice, setPointNotice] = useState('')
  const pointsRef = useRef([])
  const graphicSave = useRef(null)
  const [pick, setPick] = useState(null)
  const [measure, setMeasure] = useState([])
  const [calageError, setCalageError] = useState('')
  const [steps, setSteps] = useState({ move: 1, rotation: 1, scale: 0.01 })
  const [advancedScale, setAdvancedScale] = useState(false)
  const [cropDraft, setCropDraft] = useState(null)
  const [viewState, setViewState] = useState({ zoomPercent: 100, scale: 1 })
  const [showNames, setShowNames] = useState(true)
  const [addingPlan, setAddingPlan] = useState(false)
  const [isolateCalage, setIsolateCalage] = useState(false)
  const [splitCalage, setSplitCalage] = useState(false)
  const [groupNameDraft, setGroupNameDraft] = useState(null)
  const groupNameDraftRef = useRef(null)
  groupNameDraftRef.current = groupNameDraft
  const [leftWidth, setLeftWidth] = useState(300)
  const [rightWidth, setRightWidth] = useState(320)
  const [leftOpen, setLeftOpen] = useState(true)
  const [rightOpen, setRightOpen] = useState(true)
  const [rightTab, setRightTab] = useState('proprietes')
  const viewportRef = useRef(null)
  const workspaceRef = useRef(null)
  const assemblyRef = useRef(assembly)
  const historyRef = useRef(history)
  const viewScaleRef = useRef(1)
  const stepsRef = useRef(steps)
  const fittedRef = useRef(false)
  const viewIdRef = useRef(null)
  const heldViewRef = useRef(null)
  const skipWriteRef = useRef(false)
  const consultationViewRef = useRef(null)
  const sessionRef = useRef({ tool: 'select', rightTab: 'proprietes', splitCalage: false, isolateCalage: false })
  const pickRef = useRef(null)
  const measureRef = useRef(measure)
  pickRef.current = pick
  measureRef.current = measure
  sessionRef.current = { tool, rightTab, splitCalage, isolateCalage }
  const viewStateRef = useRef(viewState)
  viewStateRef.current = viewState
  const dirtyRef = useRef(false)
  assemblyRef.current = assembly
  historyRef.current = history
  viewScaleRef.current = viewState.scale || 1
  stepsRef.current = steps
  const dirty = isAssemblyDirty(history, assembly)
  dirtyRef.current = dirty
  const record = useImplantationPersistence({
    affaireUid,
    assemblyRef,
    setAssembly,
    setHistory,
    dirtyRef,
    dirty,
  })
  const recordRef = useRef(record)
  recordRef.current = record

  const documentsQuery = useQuery({
    queryKey: ['implantation-documents', affaireUid],
    queryFn: () => affairesApi.listDocuments(affaireUid),
    enabled: Boolean(affaireUid),
  })
  const imagesQuery = useQuery({
    queryKey: ['implantation-plan-images', affaireUid],
    queryFn: () => affairesApi.listPlanImages(affaireUid),
    enabled: Boolean(affaireUid),
  })
  const pmtQuery = useQuery({
    queryKey: ['implantation-pmt', feuilleId],
    queryFn: () => pmtImplantationContext(feuilleId),
    enabled: Boolean(feuilleId),
  })
  useEffect(() => {
    const affaireId = pmtQuery.data?.affaire_id
    if (affaireId) affaireState.select(affaireId)
  }, [pmtQuery.data?.affaire_id])
  const plansQuery = useQuery({
    queryKey: ['implantation-plans', affaireUid],
    queryFn: () => plansImplantationApi.list({ affaire_id: Number(affaireUid) }),
    enabled: Boolean(affaireUid),
  })

  const sources = useMemo(() => mergeGraphicSources({
    documents: documentsQuery.data?.documents || [],
    planFiles: imagesQuery.data?.files || [],
  }), [documentsQuery.data, imagesQuery.data])
  const rows = useMemo(() => admissiblePlanRows(sources), [sources])
  const planGeneralQuery = useQuery({
    queryKey: ['implantation-plan-general', affaireUid],
    queryFn: () => readPlanGeneral(affaireUid),
    enabled: Boolean(affaireUid),
  })
  const planGeneral = planGeneralQuery.data?.revision_id ? planGeneralQuery.data : null
  const sharesPlan = Boolean(
    planGeneral
    && Number(planGeneral.referentiel_id) === Number(record.persistence.referentielId)
    && Number(planGeneral.representation_id) !== Number(record.persistence.id),
  )
  const planCompositionQuery = useQuery({
    queryKey: ['implantation-plan-composition', planGeneral?.revision_id],
    queryFn: () => openPublishedRevision(planGeneral.revision_id),
    enabled: sharesPlan,
  })
  const plans = Array.isArray(plansQuery.data) ? plansQuery.data : []
  const publications = record.persistence.publications || []
  const publicationKey = publications.map((item) => item.id).join(',')
  useEffect(() => {
    const ids = publicationKey ? publicationKey.split(',').map(Number) : []
    if (!ids.length) {
      setRevisionId(null)
      setImplanting(false)
      return
    }
    setRevisionId((current) => (ids.includes(current) ? current : ids[ids.length - 1]))
    if (feuilleId && ids.length) setImplanting(true)
  }, [publicationKey, feuilleId])
  const publishedQuery = useQuery({
    queryKey: ['implantation-revision', revisionId],
    queryFn: () => openPublishedRevision(revisionId),
    enabled: implanting && Boolean(revisionId),
  })
  const pointsQuery = useQuery({
    queryKey: ['implantation-points', record.persistence.id, revisionId],
    queryFn: () => listPoints(record.persistence.id, revisionId),
    enabled: implanting && Boolean(record.persistence.id && revisionId),
  })
  useEffect(() => {
    if (publishedQuery.data) setPublishedAssembly(assemblyFromDocument(publishedQuery.data))
  }, [publishedQuery.data])
  useEffect(() => {
    if (Array.isArray(pointsQuery.data)) setPoints(pointsQuery.data)
  }, [pointsQuery.data])
  pointsRef.current = points
  const publishedLayers = useMemo(() => publishedViewportLayers(publishedAssembly), [publishedAssembly])
  const composedAssembly = useMemo(
    () => (sharesPlan && planCompositionQuery.data ? assemblyFromDocument(planCompositionQuery.data) : null),
    [sharesPlan, planCompositionQuery.data],
  )
  const composedLayers = useMemo(() => publishedViewportLayers(composedAssembly).map((layer) => ({
    ...layer,
    id: `plan-general-${layer.id}`,
    order: (Number(layer.order) || 0) - 1000,
    shortName: 'Plan général',
    showFrame: false,
    selected: false,
    frame: '',
    roleLabel: '',
    guides: [],
  })), [composedAssembly])
  const composedBounds = composedAssembly ? assemblyBounds(composedAssembly) : null
  const bounds = assemblyBounds(assembly)
  const shown = visibleLayers(assembly)
  const selectedLayers = assembly.selection.kind === 'layer'
    ? assembly.layers.filter((layer) => assembly.selection.ids.includes(layer.id))
    : []
  const selectedGroup = assembly.selection.kind === 'group'
    ? assembly.groups.find((group) => group.id === assembly.selection.ids[0]) || null
    : null
  const activeLayer = selectedLayers.length === 1 ? selectedLayers[0] : null
  const activeRow = activeLayer ? sources.find((row) => row.key === activeLayer.documentKey) || null : null

  useEffect(() => {
    if (tool !== 'crop' || !activeLayer || isLayerLocked(assembly, activeLayer)) return
    setCropDraft((current) => {
      if (current?.layerId === activeLayer.id && current.rect?.width) return current
      const rect = effectiveCrop(activeLayer)
      if (!rect.width || !rect.height) return current
      return { layerId: activeLayer.id, rect }
    })
  }, [tool, activeLayer, assembly])
  const orderedLayers = [...assembly.layers].sort((a, b) => b.order - a.order)

  useEffect(() => {
    const fresh = createAssembly()
    const nextHistory = createEditHistory(fresh)
    assemblyRef.current = fresh
    historyRef.current = nextHistory
    setAssembly(fresh)
    setHistory(nextHistory)
    setCropDraft(null)
    setPick(null)
    setMeasure([])
    setCalageError('')
  }, [affaireUid])

  useEffect(() => {
    function onBeforeUnload(event) {
      if (!dirtyRef.current) return
      event.preventDefault()
      event.returnValue = leaveWarning(recordRef.current.persistence.id)
    }
    function onClick(event) {
      if (!dirtyRef.current) return
      const anchor = event.target.closest?.('a[href]')
      if (!anchor) return
      const url = new URL(anchor.href, window.location.href)
      if (url.pathname === window.location.pathname) return
      if (!window.confirm(leaveWarning(recordRef.current.persistence.id))) {
        event.preventDefault()
        event.stopPropagation()
      }
    }
    window.addEventListener('beforeunload', onBeforeUnload)
    document.addEventListener('click', onClick, true)
    return () => {
      window.removeEventListener('beforeunload', onBeforeUnload)
      document.removeEventListener('click', onClick, true)
    }
  }, [])

  useEffect(() => {
    if (!dirty) return undefined
    window.history.pushState({ implantationGuard: true }, '')
    function onPop() {
      if (!dirtyRef.current) return
      if (!window.confirm(leaveWarning(recordRef.current.persistence.id))) {
        window.history.pushState({ implantationGuard: true }, '')
        return
      }
      dirtyRef.current = false
      window.history.back()
    }
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [dirty])

  useEffect(() => {
    function onKey(event) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
        event.preventDefault()
        const current = recordRef.current
        if (current.persistence.id) void current.save()
        else askName('Nom du groupe', (name) => { void current.createNamed(name) })
        return
      }
      if (event.key === 'Escape') {
        if (editingField(event.target)) return
        const next = escapeOperation(sessionRef.current)
        if (!next.abandon) return
        event.preventDefault()
        setTool(next.tool)
        setRightTab(next.rightTab)
        setSplitCalage(next.splitCalage)
        setIsolateCalage(next.isolateCalage)
        if (next.abandon === 'repere') setPick(null)
        if (next.abandon === 'mesure') setMeasure([])
        if (next.abandon === 'crop') setCropDraft(null)
        return
      }
      if (editingField(event.target)) return
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'z' && !event.shiftKey) {
        event.preventDefault()
        undo()
        return
      }
      if ((event.ctrlKey || event.metaKey) && (event.key.toLowerCase() === 'y' || (event.key.toLowerCase() === 'z' && event.shiftKey))) {
        event.preventDefault()
        redo()
        return
      }
      const step = stepsRef.current
      const factor = event.shiftKey ? 10 : 1
      if (event.altKey && event.key === 'ArrowLeft') commit((current) => nudgeSelection(current, { rotation: -step.rotation * factor }))
      else if (event.altKey && event.key === 'ArrowRight') commit((current) => nudgeSelection(current, { rotation: step.rotation * factor }))
      else if (event.altKey && event.key === 'ArrowUp') commit((current) => nudgeSelection(current, { scaleDelta: step.scale * factor }))
      else if (event.altKey && event.key === 'ArrowDown') commit((current) => nudgeSelection(current, { scaleDelta: -step.scale * factor }))
      else if (event.key === 'ArrowLeft') commit((current) => nudgeSelection(current, { dx: -step.move * factor }))
      else if (event.key === 'ArrowRight') commit((current) => nudgeSelection(current, { dx: step.move * factor }))
      else if (event.key === 'ArrowUp') commit((current) => nudgeSelection(current, { dy: -step.move * factor }))
      else if (event.key === 'ArrowDown') commit((current) => nudgeSelection(current, { dy: step.move * factor }))
      else return
      event.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  useEffect(() => {
    const id = record.persistence.id || null
    if (viewIdRef.current !== id) {
      viewIdRef.current = id
      fittedRef.current = false
      heldViewRef.current = null
      consultationViewRef.current = null
    }
    if (splitCalage) {
      if (!heldViewRef.current) {
        const current = consultationViewRef.current
        heldViewRef.current = current?.scale > 0 ? current : viewStateRef.current
      }
      return
    }
    const framing = framingOnSplitChange({ split: false, held: heldViewRef.current })
    if (framing.action === 'restore') {
      heldViewRef.current = null
      fittedRef.current = true
      skipWriteRef.current = true
      consultationViewRef.current = framing.view
      viewportRef.current?.restore(framing.view)
      return
    }
    heldViewRef.current = null
    if (!assemblyBounds(assembly) && !composedBounds) {
      fittedRef.current = false
      return
    }
    if (fittedRef.current) return
    const saved = id ? readViewPreference(localStorage, currentUserEmail(), id) : null
    if (saved) {
      fittedRef.current = true
      consultationViewRef.current = saved
      viewportRef.current?.restore(saved)
      return
    }
    fittedRef.current = true
    viewportRef.current?.fit()
  }, [assembly, composedBounds, record.persistence.id, splitCalage])

  useEffect(() => {
    if (splitCalage) return undefined
    if (skipWriteRef.current) {
      skipWriteRef.current = false
      return undefined
    }
    if (!record.persistence.id || !fittedRef.current) return undefined
    consultationViewRef.current = viewState
    const timer = window.setTimeout(() => {
      writeViewPreference(localStorage, currentUserEmail(), record.persistence.id, viewState)
    }, 300)
    return () => window.clearTimeout(timer)
  }, [record.persistence.id, splitCalage, viewState.scale, viewState.x, viewState.y])

  function applySession(next) {
    setTool(next.tool)
    setRightTab(next.rightTab)
    setSplitCalage(next.splitCalage)
    setIsolateCalage(next.isolateCalage)
  }

  function activateTool(requested) {
    applySession(chooseTool(sessionRef.current, requested))
  }

  function commit(recipe) {
    const current = assemblyRef.current
    const next = recipe(current)
    if (next === current) return
    const edited = pushEdit(historyRef.current, current, next)
    assemblyRef.current = next
    historyRef.current = edited
    setAssembly(next)
    setHistory(edited)
  }

  function undo() {
    const result = undoEdit(historyRef.current, assemblyRef.current)
    assemblyRef.current = result.assembly
    historyRef.current = result.history
    setAssembly(result.assembly)
    setHistory(result.history)
    setCropDraft(null)
    setPick(null)
  }

  function redo() {
    const result = redoEdit(historyRef.current, assemblyRef.current)
    assemblyRef.current = result.assembly
    historyRef.current = result.history
    setAssembly(result.assembly)
    setHistory(result.history)
    setCropDraft(null)
    setPick(null)
  }

  function rememberCalage(result) {
    if (result.error) {
      setCalageError(result.error.reason)
      return
    }
    setCalageError('')
    assemblyRef.current = result.assembly
    setAssembly(result.assembly)
  }

  function calculatePreview() {
    rememberCalage(calculateCalage(assemblyRef.current))
  }

  function selectAffaire(uid) {
    if (String(uid || '') === String(selected?.uid || '')) return
    if (dirtyRef.current && !window.confirm(leaveWarning(recordRef.current.persistence.id))) return
    affaireState.select(uid)
  }

  function addDocument(row) {
    if (row.kind !== 'image') return
    commit((current) => addLayer(current, {
      documentKey: row.key,
      documentId: row.documentId ?? null,
      version: row.documentVersion || '',
      demandeId: row.demandeId ?? null,
      name: row.name,
      sourceName: row.name,
      sourcePath: row.path,
      pageNumber: null,
      kind: 'image',
      family: row.family,
      src: buildStorageImageUrl(normalizePlanImagePath(row.path)),
    }))
  }

  function displayMatrix(current, layer) {
    const preview = current.calage?.preview
    const group = groupById(current, layer.groupId)
    if (preview?.kind === 'layer' && preview.id === layer.id) {
      return group ? multiplyMatrix(layerMatrix(group.transform), preview.matrix) : preview.matrix
    }
    if (preview?.kind === 'group' && layer.groupId === preview.id) {
      return multiplyMatrix(preview.matrix, layerMatrix(layer.transform))
    }
    return worldMatrix(layer, group)
  }

  function onLayerPointerDown(layerId, event, local) {
    if (event.button !== 0) return
    const current = assemblyRef.current
    const layer = current.layers.find((item) => item.id === layerId)
    if (!layer) return
    if ((tool === 'repere' || tool === 'mesure') && local && layer) {
      const point = transformPoint(displayMatrix(current, layer), local.x, local.y)
      if (tool === 'mesure') {
        setMeasure((points) => [...points, point].slice(-3))
        return
      }
      const locked = mobileLock(current)
      if (locked) return
      const onMobile = current.calage.mobileKind === 'group' ? layer.groupId === current.calage.mobileId : layer.id === current.calage.mobileId
      if (!pick || (onMobile && layer.id !== current.calage.referenceLayerId)) {
        if (onMobile) setPick({ sourceLayerId: layer.id, sourceX: local.x, sourceY: local.y })
        return
      }
      if (layer.id !== current.calage.referenceLayerId) return
      commit((next) => addCalageMark(next, {
        sourceLayerId: pick.sourceLayerId,
        sourceX: pick.sourceX,
        sourceY: pick.sourceY,
        targetX: point.x,
        targetY: point.y,
        targetOrigin: 'calque',
        targetLayerId: layer.id,
        targetNativeX: local.x,
        targetNativeY: local.y,
        role: 'calcul',
      }))
      setPick(null)
      return
    }
    const groupSelected = current.selection.kind === 'group' && layer?.groupId && current.selection.ids.includes(layer.groupId)
    if (!(tool === 'move' && groupSelected)) {
      const keep = tool === 'move' && current.selection.kind === 'layer' && current.selection.ids.includes(layerId) && !event.shiftKey && !event.ctrlKey && !event.metaKey
      const next = keep ? current : selectLayer(current, layerId, { additive: event.shiftKey || event.ctrlKey || event.metaKey })
      assemblyRef.current = next
      setAssembly(next)
    }
    if (tool !== 'move') return
    const gesture = assemblyRef.current
    const blockedLayer = gesture.layers.some((item) => (
      (item.id === layerId || (gesture.selection.kind === 'layer' && gesture.selection.ids.includes(item.id)))
      && spatialEditBlocked(gesture, item)
    ))
    const blockedGroup = gesture.selection.kind === 'group' && gesture.selection.ids.some((id) => (
      gesture.layers.some((item) => item.groupId === id && item.spatial?.protege)
    ))
    if (blockedLayer || blockedGroup) return
    const start = { x: event.clientX, y: event.clientY }
    function move(nextEvent) {
      const delta = screenDeltaToAssembly(nextEvent.clientX - start.x, nextEvent.clientY - start.y, viewScaleRef.current)
      start.x = nextEvent.clientX
      start.y = nextEvent.clientY
      if (!delta.x && !delta.y) return
      const moved = moveFromPointer(assemblyRef.current, layerId, delta.x, delta.y)
      assemblyRef.current = moved
      setAssembly(moved)
    }
    function up() {
      const edited = pushEdit(historyRef.current, gesture, assemblyRef.current)
      historyRef.current = edited
      setHistory(edited)
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
  }

  function patchTransforms(patch) {
    commit((current) => {
      const ids = current.selection.ids
      if (current.selection.kind === 'group') {
        return ids.reduce((next, id) => updateGroupTransform(next, id, patch), current)
      }
      if (current.selection.kind !== 'layer') return current
      return ids.reduce((next, id) => updateLayerTransform(next, id, patch), current)
    })
  }

  function patchCenters(cx, cy) {
    commit((current) => {
      if (current.selection.kind === 'group') {
        return current.selection.ids.reduce((next, id) => setGroupCenter(next, id, cx, cy), current)
      }
      return current.selection.ids.reduce((next, id) => setLayerCenter(next, id, cx, cy), current)
    })
  }

  function resetSelection() {
    commit((current) => {
      if (current.selection.kind === 'group') {
        return current.selection.ids.reduce((next, id) => updateGroupTransform(next, id, { tx: 0, ty: 0, rotation: 0, scale: 1 }), current)
      }
      return current.selection.ids.reduce((next, id) => resetLayerTransform(next, id), current)
    })
  }

  const transform = selectedGroup?.transform || activeLayer?.transform || (selectedLayers[0]?.transform ?? null)
  const selectedLayerIds = assembly.selection.kind === 'layer'
    ? assembly.selection.ids.filter((id) => assembly.layers.some((layer) => layer.id === id))
    : []
  const allLayersSelected = assembly.layers.length > 0 && selectedLayerIds.length === assembly.layers.length
  const selectionLabel = selectedGroup
    ? selectedGroup.name
    : selectedLayers.length > 1
      ? `${selectedLayers.length} calques`
      : activeLayer?.name || 'Aucune sélection'

  const calageActive = tool === 'repere'
  const lockText = lockMessage(mobileLock(assembly))
  const metricCalibration = assembly.calibration?.factor > 0 ? assembly.calibration : (assembly.calage?.calibration?.factor > 0 ? assembly.calage.calibration : null)
  const viewportLayers = shown.flatMap((layer) => {
    const membership = calageMembership(layer, assembly.calage)
    if (calageActive && isolateCalage && !membership.reference && !membership.mobile) return []
    const matrix = displayMatrix(assembly, layer)
    const axes = transformAxes(layer.transform)
    const chrome = calageLayerChrome(membership, calageActive)
    const guides = !calageActive ? [] : (assembly.calage?.marks || []).flatMap((mark, index) => {
      const number = String(index + 1)
      const rows = []
      const category = mark.role === 'controle' ? 'controle' : 'calcul'
      const roleName = category === 'controle' ? 'Contrôle' : 'Calcul'
      if (mark.sourceLayerId === layer.id) rows.push({ id: mark.id, tone: 'source', category, x: mark.sourceX, y: mark.sourceY, label: `${roleName} source ${number}`, number })
      if (mark.targetLayerId === layer.id && mark.targetNativeX != null) rows.push({ id: mark.id, tone: 'target', category, x: mark.targetNativeX, y: mark.targetNativeY, label: `${roleName} cible ${number}`, number })
      return rows
    })
    if (calageActive && pick && pick.sourceLayerId === layer.id) {
      guides.push({ id: 'pending', tone: 'pending', x: pick.sourceX, y: pick.sourceY, label: 'Source en cours', number: '…' })
    }
    const frame = chrome.frame
    const roleLabel = chrome.roleLabel
    return [{
      id: layer.id,
      kind: layer.kind,
      src: layer.src,
      pageNumber: layer.pageNumber,
      opacity: chrome.dimmed ? layer.opacity * 0.28 : layer.opacity,
      order: layer.order,
      matrix,
      crop: layer.crop,
      contentWidth: layer.contentWidth,
      contentHeight: layer.contentHeight,
      geometryScale: Math.max(Math.abs(axes.sx), Math.abs(axes.sy), 0.01),
      cssTransform: cssMatrix(matrix),
      guides,
      sourceUnavailable: Boolean(layer.sourceUnavailable),
      selected: selectedLayers.some((item) => item.id === layer.id) || (selectedGroup && layer.groupId === selectedGroup.id),
      shortName: shortLayerName(layer.name),
      roleLabel,
      frame,
      showFrame: showNames,
    }]
  })
  const mobileLayers = viewportLayers.filter((layer) => layer.frame === 'mobile' || layer.roleLabel === 'Référence et mobile')
  const referenceLayers = viewportLayers.filter((layer) => layer.frame === 'reference' || layer.roleLabel === 'Référence et mobile')
  const axes = transform ? transformAxes(transform) : null
  const selectionLocked = selectedGroup
    ? Boolean(selectedGroup.locked)
    : Boolean(activeLayer && isLayerLocked(assembly, activeLayer))

  async function placePoint(world) {
    if (!record.persistence.id || !revisionId) {
      setPointError('Aucune révision publiée : l’implantation n’est pas créée.')
      return
    }
    try {
      const created = await createPoint(record.persistence.id, {
        x: world.x,
        y: world.y,
        revision_id: revisionId,
        identification: `P${pointsRef.current.length + 1}`,
        symbole: 'cercle',
        couleur: '#003170',
        etat: 'previsionnel',
      })
      setPoints((current) => [...current, created])
      setSelectedPointId(created.id)
      setPointError('')
    } catch (error) {
      setPointError(error.message || 'Le point n’a pas été ajouté.')
    }
  }

  async function movePoint(id, coords, commitMove) {
    setPoints((current) => current.map((point) => (point.id === id ? { ...point, x: coords.x, y: coords.y } : point)))
    if (!commitMove) return
    const current = pointsRef.current.find((point) => point.id === id)
    try {
      const saved = await updatePoint(id, { ...(current || {}), x: coords.x, y: coords.y })
      setPoints((list) => list.map((point) => (point.id === id ? saved : point)))
      setPointError('')
    } catch (error) {
      setPointError(error.message || 'Le déplacement n’a pas été enregistré.')
    }
  }

  function changePoint(point, patch) {
    const pending = graphicSave.current?.id === point.id ? graphicSave.current : null
    const next = { ...(pending ? pending.next : point), ...patch }
    const previous = pending ? pending.previous : point
    setPoints((current) => current.map((item) => (item.id === point.id ? next : item)))
    if (pending?.timer) clearTimeout(pending.timer)
    const timer = setTimeout(() => {
      graphicSave.current = null
      void persistPointChange(previous, next)
    }, 400)
    graphicSave.current = { id: point.id, previous, next, timer }
  }

  async function persistPointChange(previous, next) {
    try {
      const saved = await updatePoint(previous.id, next)
      setPoints((current) => current.map((item) => (item.id === previous.id ? saved : item)))
      setPointError('')
    } catch (error) {
      setPoints((current) => current.map((item) => (item.id === previous.id ? previous : item)))
      setPointError(error.message || 'La modification n’a pas été enregistrée.')
    }
  }

  async function prepareRestitution() {
    if (!feuilleId || !revisionId) return
    try {
      const saved = await prepareImplantationRestitution(feuilleId, revisionId)
      const exclus = Array.isArray(saved?.exclus) ? saved.exclus : []
      const excluded = exclus.length
        ? ` Implantations associées exclues : ${exclus.map((item) => `${item.identification || 'Sans nom'} (${item.detail})`).join(', ')}.`
        : ''
      setPointError('')
      const label = String(saved?.publication_nom || '').trim()
        ? publicationOptionLabel(saved)
        : `révision publiée n° ${saved.revision_numero}`
      setPointNotice(`Restitution enregistrée, ${label}.${excluded}`)
    } catch (error) {
      setPointNotice('')
      setPointError(error.message || 'La restitution n’a pas été enregistrée.')
    }
  }

  async function linkSondage(point, cle) {
    if (!feuilleId) return
    try {
      const saved = await associatePoint(point.id, { feuille_id: feuilleId, objet_cle: cle })
      setPoints((current) => current.map((item) => (item.id === point.id ? saved : item)))
      setPointError('')
    } catch (error) {
      setPointError(error.message || 'Le sondage n’a pas été associé.')
    }
  }

  async function removePoint(point) {
    if (point.objet_kind) {
      setPointError('Ce point est associé à un sondage.')
      return
    }
    if (!window.confirm(`Supprimer le point ${point.identification || ''} ?`.trim())) return
    try {
      await deletePoint(point.id)
      setPoints((current) => current.filter((item) => item.id !== point.id))
      setSelectedPointId(null)
      setPointError('')
    } catch (error) {
      setPointError(error.message || 'Le point n’a pas été supprimé.')
    }
  }

  function finishGroupRename() {
    const draft = groupNameDraftRef.current
    groupNameDraftRef.current = null
    setGroupNameDraft(null)
    if (!draft) return
    const name = draft.name.trim()
    if (!name) return
    commit((current) => {
      const group = current.groups.find((item) => item.id === draft.id)
      if (!group || group.name === name) return current
      return updateGroup(current, draft.id, { name })
    })
  }

  const namedPublication = (implanting && publications.find((item) => item.id === revisionId)) || publications.at(-1) || null

  async function definePlanGeneral() {
    const revision = revisionId || publications.at(-1)?.id
    if (!affaireUid || !record.persistence.id || !revision) return
    try {
      await designatePlanGeneral(affaireUid, {
        representation_id: Number(record.persistence.id),
        revision_id: Number(revision),
      })
      await planGeneralQuery.refetch()
    } catch (error) {
      setCalageError(error.message || 'Le plan général n’a pas été désigné.')
    }
  }

  async function confirmPublication(values) {
    setPublicationBusy(true)
    setPublicationError('')
    const result = publicationDialog?.mode === 'edit'
      ? await record.namePublication(publicationDialog.revision.id, values)
      : await record.publish(values)
    setPublicationBusy(false)
    if (result?.ok) setPublicationDialog(null)
    else setPublicationError(result?.message || 'La publication n’a pas abouti.')
  }

  return (
    <>
    <ImplantationWorkspace
      workspaceRef={workspaceRef}
      title="Plans & Calage"
      commands={(
        <p className="mt-0.5 max-w-[18rem] truncate text-[12px] text-white/80">
          {record.persistence.name || 'Sans nom'}
          {' · '}
          {record.persistence.id ? 'Brouillon' : 'Non enregistré'}
          {publications.length ? ` · ${publicationOptionLabel(publications.at(-1))}` : ''}
        </p>
      )}
      leftLabel="Calques"
      leftWidth={leftWidth}
      rightWidth={rightWidth}
      setLeftWidth={setLeftWidth}
      setRightWidth={setRightWidth}
      leftOpen={leftOpen}
      rightOpen={rightOpen}
      setLeftOpen={setLeftOpen}
      setRightOpen={setRightOpen}
      affaire={(
        <div className="flex min-w-0 items-center gap-2">
          <ImplantationReturnLink />
          <div className="min-w-[220px] flex-1">
            <AffaireSelectControl {...affaireState} select={selectAffaire} tone="light" />
          </div>
        </div>
      )}
      toolbar={(
        <>
          <BarButton title="Créer un groupe vide dans l’affaire" onClick={() => { if (!dirtyRef.current || window.confirm(leaveWarning(record.persistence.id))) askName('Nom du nouveau groupe', (name) => { void record.createNamed(name, { blank: true }) }) }}>Nouveau groupe</BarButton>
          <BarButton pressed={record.catalogOpen} title="Afficher les groupes de l’affaire" onClick={() => { void record.refresh() }}>Groupes</BarButton>
          <BarButton title="Enregistrer le brouillon" onClick={() => { if (record.persistence.id) void record.save(); else askName('Nom du groupe', (name) => { void record.createNamed(name) }) }}>Enregistrer</BarButton>
          <BarButton disabled={!record.persistence.id || dirty} title={dirty ? 'Enregistrez le brouillon avant de publier.' : 'Publier une révision figée. Le brouillon reste modifiable.'} onClick={() => { setPublicationError(''); setPublicationDialog({ mode: 'publish' }) }}>Publier</BarButton>
          {publications.length && Number(planGeneral?.representation_id) !== Number(record.persistence.id) ? <BarButton disabled={dirty} title="Désigne la dernière publication de ce groupe comme plan général de l’affaire" onClick={() => { void definePlanGeneral() }}>Plan général</BarButton> : null}
          <span className="mx-1 h-4 w-px bg-border" />
          <BarButton pressed={tool === 'select'} title="Sélectionner un calque" onClick={() => activateTool('select')}>Sélection</BarButton>
          <BarButton pressed={tool === 'move'} title="Déplacer le calque ou le groupe sélectionné" onClick={() => activateTool('move')}>Déplacer</BarButton>
          <BarButton pressed={tool === 'pan'} title="Déplacer la vue, sans modifier le groupe" onClick={() => activateTool('pan')}>Vue</BarButton>
          <span className="mx-1 h-4 w-px bg-border" />
          <BarButton title="Zoom avant" onClick={() => viewportRef.current?.zoomIn()}>Zoom +</BarButton>
          <BarButton title="Zoom arrière" onClick={() => viewportRef.current?.zoomOut()}>Zoom −</BarButton>
          <BarButton title="Ajuster le groupe à la fenêtre" onClick={() => viewportRef.current?.fit()}>Ajuster</BarButton>
          <BarButton pressed={viewState.overview} title="Vue d’ensemble" onClick={() => viewportRef.current?.toggleOverview()}>Vue d’ensemble</BarButton>
          <BarButton title="Plein écran" onClick={() => viewportRef.current?.toggleFullscreen()}>Plein écran</BarButton>
          <span className="mx-1 h-4 w-px bg-border" />
          <BarButton pressed={tool === 'crop'} title="Recadrer le calque en coordonnées natives" onClick={() => activateTool('crop')}>Recadrer</BarButton>
          <BarButton pressed={tool === 'repere'} title="Créer une paire de repères homologues" onClick={() => activateTool('repere')}>Repères</BarButton>
          <BarButton pressed={showNames} title="Afficher ou masquer les noms des calques" onClick={() => setShowNames((value) => !value)}>Noms</BarButton>
          {tool === 'repere' ? <BarButton pressed={isolateCalage} title="N’afficher que la référence et l’élément mobile" onClick={() => setIsolateCalage((value) => !value)}>Isoler</BarButton> : null}
          {tool === 'repere' ? <BarButton pressed={splitCalage} title="Voir le plan mobile et le plan de référence côte à côte" onClick={() => applySession(toggleSplit(sessionRef.current))}>Côte à côte</BarButton> : null}
          <BarButton pressed={tool === 'mesure'} title="Mesurer une distance, un angle ou des coordonnées" onClick={() => activateTool('mesure')}>Mesurer</BarButton>
          <BarButton pressed={implanting} disabled={!publications.length} title={publications.length ? 'Ouvrir cette révision publiée dans Implantations' : 'Publiez le plan avant d’implanter un point.'} onClick={() => {
            const revision = revisionId || publications.at(-1)?.id
            if (!affaireUid || !record.persistence.id || !revision) return
            if (dirtyRef.current && !window.confirm(leaveWarning(record.persistence.id))) return
            const search = new URLSearchParams({
              affaire: String(affaireUid),
              representation: String(record.persistence.id),
              revision: String(revision),
            })
            if (feuilleId) search.set('feuille', String(feuilleId))
            navigate(buildPathWithReturnTo(`/implantation/registre?${search}`, resolveReturnTo(searchParams, '')))
          }}>Implanter</BarButton>
          <span className="mx-1 h-4 w-px bg-border" />
          {record.persistence.origineAValider ? <BarButton disabled={!record.persistence.id || dirty} title="Le premier document définit l’origine du référentiel, sans points homologues" onClick={() => { void record.validateOrigin().then((result) => { if (result?.ok) applySession(finishCalage()) }) }}>Valider l’origine</BarButton> : null}
          <BarButton disabled={!assembly.selection.ids?.length} title="Ouvre la modification spatiale. Elle n’est enregistrée qu’après validation." onClick={() => {
            const current = assemblyRef.current
            const selectedIds = current.selection?.ids || []
            const layerIds = current.selection?.kind === 'group'
              ? current.layers.filter((layer) => selectedIds.includes(layer.groupId)).map((layer) => layer.id)
              : selectedIds
            if (!layerIds.length) return
            const next = { ...current, spatialEditIds: [...new Set([...(current.spatialEditIds || []), ...layerIds])] }
            assemblyRef.current = next
            setAssembly(next)
            activateTool('move')
          }}>Recaler</BarButton>
          {(assembly.spatialEditIds || []).length ? <BarButton title="Abandonner la modification spatiale non validée" onClick={() => { void record.cancelRecalage().then((result) => { if (result?.ok) applySession(finishCalage()) }) }}>Annuler le recalage</BarButton> : null}
          {(assembly.spatialEditIds || []).length ? <BarButton title="Enregistrer la modification spatiale" onClick={() => { void record.validateRecalage().then((result) => { if (result?.ok) applySession(finishCalage()) }) }}>Valider le recalage</BarButton> : null}
          <BarButton disabled={!namedPublication} title="Renseigner ou modifier le nom et la description de la publication" onClick={() => { setPublicationError(''); setPublicationDialog({ mode: 'edit', revision: namedPublication }) }}>Nom</BarButton>
          <BarButton disabled={!record.persistence.id} title="Créer une copie du groupe" onClick={() => askName('Nom de la copie', (name) => { void record.saveCurrentAs(name) })}>Enregistrer sous</BarButton>
          <BarButton disabled={!record.persistence.id} title="Renommer le groupe" onClick={() => askName('Nouveau nom', (name) => { void record.rename(name) })}>Renommer</BarButton>
          <BarButton title="Effacer les mesures temporaires" disabled={measure.length === 0} onClick={() => setMeasure([])}>Effacer</BarButton>
          <BarButton title="Annuler la dernière opération" disabled={!history.past.length} onClick={undo}>Annuler</BarButton>
          <BarButton title="Rétablir l’opération annulée" disabled={!history.future.length} onClick={redo}>Rétablir</BarButton>
        </>
      )}
      left={(
        <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
          <div className="shrink-0 border-b border-border px-3 py-2">
            <div className="flex items-center justify-between gap-2">
              <h2 className="truncate text-[13px] font-semibold text-[#172033]">{record.persistence.name || 'Groupe'}</h2>
              <button type="button" className="shrink-0 rounded border border-[#003170] px-2 py-1 text-[12px] font-semibold text-[#003170]" onClick={() => setAddingPlan((value) => !value)}>
                {addingPlan ? 'Fermer' : 'Ajouter un plan'}
              </button>
            </div>
            <p className="mt-1 text-[12px] leading-snug text-text-muted">
              {!selected ? 'Choisissez une affaire.' : !planGeneral ? 'Aucun plan général désigné.' : Number(planGeneral.representation_id) === Number(record.persistence.id) ? 'Plan général de l’affaire.' : sharesPlan ? 'Le plan général est référencé, sans copie des calques.' : 'Ce groupe conserve son référentiel historique.'}
            </p>
            {record.catalogOpen ? (
              <ul className="mt-2 flex max-h-28 flex-col gap-0.5 overflow-y-auto">
                {record.catalog.length === 0 ? <li className="text-[12px] text-text-muted">Aucun groupe enregistré.</li> : record.catalog.map((item) => (
                  <li key={item.id}>
                    <button type="button" className={`block w-full truncate rounded px-1 py-0.5 text-left text-[13px] ${Number(item.id) === Number(record.persistence.id) ? 'bg-[#e7eef8] font-semibold text-[#003170]' : 'text-text hover:bg-[#f4f7fb]'}`} onClick={() => { void record.open(item.id) }}>
                      {item.nom}{Number(planGeneral?.representation_id) === Number(item.id) ? ' · Plan général' : ''}
                    </button>
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
          {addingPlan ? (
            <div className="max-h-56 shrink-0 overflow-y-auto border-b border-border px-2 py-2">
              {documentsQuery.isError || imagesQuery.isError ? <p className="px-1 text-sm text-red-700">La lecture des documents a échoué.</p> : null}
              {selected && rows.length === 0 && !documentsQuery.isLoading ? <p className="px-1 text-sm text-text-muted">Aucun plan image.</p> : null}
              <ul className="flex flex-col gap-1">
                {rows.map((row) => (
                  <li key={row.key} className="flex min-w-0 items-center gap-1 rounded-md px-1 py-1 hover:bg-[#f4f7fb]">
                    <div className="min-w-0 flex-1" title={row.name}>
                      <span className="block truncate text-[13px] font-medium text-text">{row.name}</span>
                      <span className="block truncate text-[11px] text-text-muted">{familyLabel(row.family)}</span>
                    </div>
                    <button
                      type="button"
                      title="Ajouter un calque. Le fichier original n’est pas modifié."
                      onClick={() => addDocument(row)}
                      className="shrink-0 rounded-md px-1.5 py-1 text-[11px] font-semibold text-nge"
                    >
                      Ajouter
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          <section className="flex min-h-0 flex-1 flex-col">
            <div className="flex items-center gap-2 px-3 py-2">
              <input
                ref={(node) => { if (node) node.indeterminate = selectedLayerIds.length > 0 && !allLayersSelected }}
                type="checkbox"
                checked={allLayersSelected}
                aria-label="Tout sélectionner"
                disabled={assembly.layers.length === 0}
                onChange={() => setAssembly((current) => setLayerSelection(current, allLayersSelected ? [] : current.layers.map((layer) => layer.id)))}
              />
              <h2 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-text-muted">Calques</h2>
              <span className="ml-auto text-[11px] text-text-muted">{selectedLayerIds.length} sélectionné{selectedLayerIds.length > 1 ? 's' : ''}</span>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden px-2 pb-2">
              {assembly.layers.length === 0 ? <p className="px-1 text-[12px] text-text-muted">Aucun calque constitué.</p> : null}
              <ul className="flex flex-col gap-1">
                {orderedLayers.map((layer, index) => {
                  const selected = assembly.selection.kind === 'layer' && assembly.selection.ids.includes(layer.id)
                  const parentGroup = groupById(assembly, layer.groupId)
                  const inheritedLock = Boolean(parentGroup?.locked) && !layer.locked
                  const lockTitle = layer.locked
                    ? `Déverrouiller ce calque.${parentGroup?.locked ? ` Le groupe « ${parentGroup.name} » reste verrouillé.` : ''} Ce verrou ne valide pas le calage.`
                    : inheritedLock
                      ? `Verrouillé par le groupe « ${parentGroup.name} ». Ce cadenas n’est pas celui du calque et n’est pas levé ici.`
                      : 'Verrouiller ce calque. Ce verrou ne valide pas le calage.'
                  return (
                    <li key={layer.id} className={`flex min-w-0 items-center gap-0.5 rounded-md px-1 py-1 ${selected ? 'bg-[#e7eef8] shadow-[inset_3px_0_0_#ffcc00]' : 'hover:bg-[#f4f7fb]'}`}>
                      <IconCommand title={layer.visible ? 'Masquer le calque' : 'Afficher le calque'} onClick={() => commit((current) => updateLayer(current, layer.id, { visible: !layer.visible }))}>
                        {layer.visible ? <Eye size={14} strokeWidth={2} /> : <EyeOff size={14} strokeWidth={2} />}
                      </IconCommand>
                      <IconCommand title={lockTitle} active={layer.locked} inherited={inheritedLock} disabled={inheritedLock} onClick={() => commit((current) => updateLayer(current, layer.id, { locked: !layer.locked }))}>
                        {layer.locked || inheritedLock ? <Lock size={14} strokeWidth={2} /> : <LockOpen size={14} strokeWidth={2} />}
                      </IconCommand>
                      <input
                        type="checkbox"
                        checked={selected}
                        aria-label={`Sélectionner ${layer.name}`}
                        onChange={() => setAssembly((current) => selectLayer(current, layer.id, { additive: true }))}
                      />
                      <button type="button" className="min-w-0 flex-1 text-left" onClick={(event) => setAssembly((current) => selectLayer(current, layer.id, { additive: event.shiftKey || event.ctrlKey || event.metaKey }))}>
                        <span className="block truncate text-[13px] font-medium text-text">{layer.name}</span>
                        <span className="block truncate text-[11px] text-text-muted">{roleLabel(layer.role)}{layer.groupId ? ` · ${parentGroup?.name || 'Groupe'}` : ''}</span>
                      </button>
                      <IconCommand title="Monter le calque" disabled={index === 0} onClick={() => commit((current) => moveLayerOrder(current, layer.id, 1))}>
                        <ArrowUp size={14} strokeWidth={2} />
                      </IconCommand>
                      <IconCommand title="Descendre le calque" disabled={index === orderedLayers.length - 1} onClick={() => commit((current) => moveLayerOrder(current, layer.id, -1))}>
                        <ArrowDown size={14} strokeWidth={2} />
                      </IconCommand>
                      <IconCommand title="Retirer le calque du groupe. Le document source est conservé." onClick={() => commit((current) => removeLayer(current, layer.id))}>
                        <X size={14} strokeWidth={2} />
                      </IconCommand>
                    </li>
                  )
                })}
              </ul>
            </div>
          </section>
          <section className="flex max-h-[34%] min-h-[108px] flex-col border-t border-border">
            <div className="flex items-center justify-between px-3 py-2">
              <h2 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-text-muted">Groupes</h2>
              <IconCommand
                title="Créer un groupe avec les calques sélectionnés, sans les déplacer"
                disabled={assembly.selection.kind !== 'layer' || assembly.selection.ids.length === 0}
                onClick={() => commit((current) => createGroup(current, 'Groupe'))}
              >
                <FolderPlus size={14} strokeWidth={2} />
              </IconCommand>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-2">
              {assembly.groups.length === 0 ? <p className="px-1 text-[12px] text-text-muted">Aucun groupe constitué.</p> : null}
              <ul className="flex flex-col gap-1">
                {assembly.groups.map((group) => {
                  const selected = selectedGroup?.id === group.id
                  const renaming = groupNameDraft?.id === group.id
                  return (
                    <li key={group.id} className={`flex min-w-0 items-center gap-0.5 rounded-md px-1 py-1 ${selected ? 'bg-[#e7eef8] shadow-[inset_3px_0_0_#ffcc00]' : 'hover:bg-[#f4f7fb]'}`}>
                      <IconCommand title={group.visible ? 'Masquer le groupe' : 'Afficher le groupe'} onClick={() => commit((current) => updateGroup(current, group.id, { visible: !group.visible }))}>
                        {group.visible ? <Eye size={14} strokeWidth={2} /> : <EyeOff size={14} strokeWidth={2} />}
                      </IconCommand>
                      <IconCommand
                        title={group.locked
                          ? 'Déverrouiller le groupe. Les calques verrouillés individuellement restent verrouillés. Ce verrou ne valide pas le calage.'
                          : 'Verrouiller le groupe et les transformations de ses calques. Ce verrou ne valide pas le calage.'}
                        active={group.locked}
                        onClick={() => commit((current) => updateGroup(current, group.id, { locked: !group.locked }))}
                      >
                        {group.locked ? <Lock size={14} strokeWidth={2} /> : <LockOpen size={14} strokeWidth={2} />}
                      </IconCommand>
                      <span title="Groupe" className="grid h-6 w-6 shrink-0 place-items-center text-[#003170]">
                        <Folder size={14} strokeWidth={2} fill={selected ? '#ffcc00' : 'none'} />
                      </span>
                      {renaming ? (
                        <input
                          autoFocus
                          value={groupNameDraft.name}
                          aria-label={`Nouveau nom du groupe ${group.name}`}
                          onChange={(event) => setGroupNameDraft({ id: group.id, name: event.target.value })}
                          onBlur={finishGroupRename}
                          onKeyDown={(event) => {
                            if (event.key === 'Enter') {
                              event.preventDefault()
                              event.currentTarget.blur()
                            }
                            if (event.key === 'Escape') {
                              event.preventDefault()
                              event.stopPropagation()
                              groupNameDraftRef.current = null
                              setGroupNameDraft(null)
                            }
                          }}
                          className="min-w-0 flex-1 rounded border border-[#003170] px-1 text-[13px]"
                        />
                      ) : (
                        <button type="button" className="min-w-0 flex-1 truncate text-left text-[13px] font-medium text-text" title={group.name} onClick={() => setAssembly((current) => selectGroup(current, group.id))}>
                          {group.name}
                        </button>
                      )}
                      <IconCommand title="Renommer le groupe" onClick={() => setGroupNameDraft({ id: group.id, name: group.name })}>
                        <Pencil size={14} strokeWidth={2} />
                      </IconCommand>
                      <IconCommand
                        title={group.locked ? 'Dissocier est impossible : le groupe est verrouillé.' : 'Dissocier le groupe sans déplacer les calques'}
                        disabled={group.locked}
                        onClick={() => commit((current) => dissolveGroup(current, group.id))}
                      >
                        <Ungroup size={14} strokeWidth={2} />
                      </IconCommand>
                    </li>
                  )
                })}
              </ul>
            </div>
          </section>
        </div>
      )}
      center={splitCalage && tool === 'repere' ? (
        <div className="grid h-full min-h-0 grid-cols-2">
          <section className="flex h-full min-h-0 flex-col border-r border-border">
            <p className="shrink-0 bg-[#fff6cc] px-2 py-1 text-[12px] font-semibold text-[#003170]">Élément mobile · jaune · source</p>
            <div className="min-h-0 flex-1">
            <GraphicViewport
              layers={mobileLayers}
              contentBounds={assemblyBounds({ ...assembly, layers: assembly.layers.filter((layer) => mobileLayers.some((item) => item.id === layer.id)) }) || bounds}
              autoFit
              label="Choisissez l’élément mobile dans Calage."
              tool={tool}
              showNames={showNames}
              instruction={calageInstruction(Boolean(pick))}
              notice={lockText}
              onLayerPointerDown={onLayerPointerDown}
              onLayerContentSize={(id, width, height) => setAssembly((current) => noteContentSize(current, id, width, height))}
              measures={[]}
              metricFactor={metricCalibration?.factor || null}
              calibrationFigure={metricCalibration}
            />
            </div>
          </section>
          <section className="flex h-full min-h-0 flex-col">
            <p className="shrink-0 bg-[#e5f6ec] px-2 py-1 text-[12px] font-semibold text-[#1f8a4c]">Calque de référence · vert · cible</p>
            <div className="min-h-0 flex-1">
            <GraphicViewport
              layers={referenceLayers}
              contentBounds={assemblyBounds({ ...assembly, layers: assembly.layers.filter((layer) => referenceLayers.some((item) => item.id === layer.id)) }) || bounds}
              autoFit
              label="Choisissez le calque de référence dans Calage."
              tool={tool}
              showNames={showNames}
              instruction={calageInstruction(Boolean(pick))}
              notice={lockText}
              onLayerPointerDown={onLayerPointerDown}
              onLayerContentSize={(id, width, height) => setAssembly((current) => noteContentSize(current, id, width, height))}
              measures={[]}
              metricFactor={metricCalibration?.factor || null}
              calibrationFigure={metricCalibration}
            />
            </div>
          </section>
        </div>
      ) : (
        <GraphicViewport
          ref={viewportRef}
          layers={implanting ? publishedLayers : (selected ? [...composedLayers, ...viewportLayers] : null)}
          contentBounds={implanting ? assemblyBounds(publishedAssembly || assembly) : unionContentBounds(bounds, composedBounds)}
          label={implanting ? 'Révision publiée indisponible.' : (selected ? 'Ajoutez un document de l’affaire pour constituer un calque.' : 'Sélectionnez une affaire.')}
          tool={implanting ? 'point' : tool}
          fullscreenTarget={workspaceRef}
          showNames={implanting ? false : showNames}
          instruction={implanting ? 'Cliquez sur le plan publié pour ajouter un point.' : (tool === 'repere' ? calageInstruction(Boolean(pick)) : '')}
          notice={implanting ? pointError : (tool === 'repere' ? lockText : '')}
          onState={setViewState}
          onLayerPointerDown={implanting ? undefined : onLayerPointerDown}
          onLayerContentSize={implanting
            ? ((id, width, height) => setPublishedAssembly((current) => (current ? noteContentSize(current, id, width, height) : current)))
            : ((id, width, height) => setAssembly((current) => noteContentSize(current, id, width, height)))}
          implantations={implanting ? points : []}
          selectedImplantationId={selectedPointId || ''}
          onSelectImplantation={setSelectedPointId}
          onPlaceImplantation={placePoint}
          onMoveImplantation={movePoint}
          cropLayerId={tool === 'crop' ? (cropDraft?.layerId || '') : ''}
          cropRect={tool === 'crop' ? (cropDraft?.rect || null) : null}
          onCropRect={(rect) => setCropDraft((current) => (current ? { ...current, rect } : current))}
          measures={!implanting && tool === 'mesure' ? measure : []}
          metricFactor={implanting ? (publishedAssembly?.calibration?.factor > 0 ? publishedAssembly.calibration.factor : null) : (metricCalibration?.factor || null)}
          calibrationFigure={!implanting && tool === 'repere' ? metricCalibration : null}
        />
      )}
      right={(
        <div className="flex min-h-0 flex-1 flex-col">
          {implanting ? (
            <PointImplantationPanel
              points={points}
              selectedId={selectedPointId}
              publications={publications}
              revisionId={revisionId}
              onRevision={setRevisionId}
              onSelect={setSelectedPointId}
              onChange={changePoint}
              onDelete={removePoint}
              sondages={pmtQuery.data?.sondages || []}
              onAssociate={linkSondage}
              onPrepare={feuilleId ? prepareRestitution : null}
              error={pointError}
              notice={pointNotice}
            />
          ) : null}
          {implanting ? null : (
          <>
          <PanelTitle onCollapse={() => setRightOpen(false)} collapseLabel="Replier">
            {rightTab === 'proprietes' ? 'Propriétés' : rightTab === 'calage' ? 'Calage' : 'Informations'}
          </PanelTitle>
          <div className="flex gap-1 border-b border-border px-2 py-1">
            <BarButton pressed={rightTab === 'proprietes'} onClick={() => setRightTab('proprietes')}>Propriétés</BarButton>
            <BarButton pressed={rightTab === 'calage'} onClick={() => setRightTab('calage')}>Calage</BarButton>
            <BarButton pressed={rightTab === 'informations'} onClick={() => setRightTab('informations')}>Informations</BarButton>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden px-3 py-3 text-sm">
            {rightTab === 'calage' ? (
              <CalagePanel
                assembly={assembly}
                layers={assembly.layers}
                groups={assembly.groups}
                pick={pick}
                measure={measure}
                error={calageError}
                onConfigure={(patch) => commit((current) => configureCalage(current, patch))}
                onRole={(id, role) => commit((current) => updateCalageMark(current, id, { role }))}
                onActive={(id, active) => commit((current) => updateCalageMark(current, id, { active }))}
                onMove={(id, patch) => commit((current) => updateCalageMark(current, id, patch))}
                onRemove={(id) => commit((current) => removeCalageMark(current, id))}
                onKnown={(values) => {
                  if (!pick) return
                  commit((current) => addCalageMark(current, {
                    sourceLayerId: pick.sourceLayerId,
                    sourceX: pick.sourceX,
                    sourceY: pick.sourceY,
                    targetX: Number(values.x),
                    targetY: Number(values.y),
                    targetOrigin: 'saisie',
                    referentialLabel: values.label,
                    role: 'calcul',
                  }))
                  setPick(null)
                }}
                onCalculate={calculatePreview}
                onApply={() => { setCalageError(''); commit((current) => applyCalagePreview(current)) }}
                onCancel={() => {
                  const next = cancelCalagePreview(assemblyRef.current)
                  assemblyRef.current = next
                  setAssembly(next)
                }}
                onTolerance={(value) => commit((current) => setCalageTolerance(current, value))}
                onValidate={() => commit((current) => {
                  const result = validateCalageControl(current)
                  if (result.error) {
                    setCalageError(result.error.reason)
                    return current
                  }
                  setCalageError('')
                  setPick(null)
                  applySession(finishCalage())
                  return result.assembly
                })}
                onCalibrate={(input) => {
                  const result = setMetricCalibration(assemblyRef.current, input)
                  if (result.error) {
                    setCalageError(result.error.reason)
                    return
                  }
                  setCalageError('')
                  commit(() => result.assembly)
                }}
                onCheck={(input) => {
                  const result = checkMetricCalibration(assemblyRef.current, input)
                  if (result.error) {
                    setCalageError(result.error.reason)
                    return
                  }
                  setCalageError('')
                  commit(() => result.assembly)
                }}
                onClearMeasure={() => setMeasure([])}
                onAddCalage={() => commit((current) => addCalage(current))}
                onSelectCalage={(id) => commit((current) => selectCalage(current, id))}
              />
            ) : rightTab === 'informations' ? (
              <div className="flex flex-col gap-3">
                <section>
                  <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-text-muted">Références de plans</h3>
                  <ul className="mt-2 flex flex-col gap-2">
                    {plans.length === 0 ? <li className="text-[12px] text-text-muted">Aucune fiche de plan pour cette affaire.</li> : null}
                    {plans.map((plan) => (
                      <li key={plan.uid} className="rounded-md border border-border px-2 py-1.5 text-[12px]">
                        <span className="font-medium text-text">{plan.reference || 'Plan sans référence'}</span>
                        <span className="mt-0.5 block text-text-muted">{plan.titre || 'Sans titre'}</span>
                        {plan.demande_reference ? <span className="block text-text-muted">Demande {plan.demande_reference}</span> : null}
                      </li>
                    ))}
                  </ul>
                </section>
                {activeLayer ? (
                  <details className="rounded-md border border-border px-2 py-1.5 text-[12px]">
                    <summary className="cursor-pointer font-medium text-text">Détails techniques</summary>
                    <p className="mt-2 text-text-muted">Document {activeLayer.sourceDocumentId ?? 'non rattaché'} · version {activeLayer.sourceVersion || 'non renseignée'} · page {activeLayer.pageNumber || 'image'}</p>
                    <p className="mt-1 break-all text-text-muted">{activeLayer.sourcePath}</p>
                  </details>
                ) : null}
              </div>
            ) : transform ? (
              <div className="flex flex-col gap-3">
                {activeRow ? (
                  <section>
                    <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-text-muted">Document</h3>
                    <p className="mt-1 break-words text-[13px] font-medium text-text">{activeRow.name}</p>
                    <p className="text-[12px] text-text-muted">{familyLabel(activeRow.family)}</p>
                  </section>
                ) : null}
                {selectedGroup ? (
                  <label className="flex flex-col gap-1 text-[12px]">
                    <span className="text-text-muted">Groupe</span>
                    <input
                      value={selectedGroup.name}
                      onChange={(event) => commit((current) => updateGroup(current, selectedGroup.id, { name: event.target.value }))}
                      className="rounded border border-border px-2 py-1 text-text"
                    />
                  </label>
                ) : null}
                {activeLayer ? (
                  <>
                    <label className="flex flex-col gap-1 text-[12px]">
                      <span className="text-text-muted">Calque</span>
                      <input
                        value={activeLayer.name}
                        onChange={(event) => commit((current) => updateLayer(current, activeLayer.id, { name: event.target.value }))}
                        className="rounded border border-border px-2 py-1 text-text"
                      />
                    </label>
                    <label className="flex items-center justify-between gap-2 text-[12px]">
                      <span className="text-text-muted">Rôle</span>
                      <select
                        value={activeLayer.role}
                        onChange={(event) => commit((current) => updateLayer(current, activeLayer.id, { role: event.target.value }))}
                        className="rounded border border-border px-1.5 py-0.5 text-text"
                      >
                        <option value="technique">Technique</option>
                        <option value="reperage">Repérage</option>
                      </select>
                    </label>
                    <label className="flex items-center justify-between gap-2 text-[12px]">
                      <span className="text-text-muted">Groupe</span>
                      <select
                        value={activeLayer.groupId || ''}
                        onChange={(event) => {
                          const groupId = event.target.value
                          commit((current) => (
                            groupId
                              ? addLayersToGroup(current, groupId, [activeLayer.id])
                              : removeLayersFromGroup(current, [activeLayer.id])
                          ))
                        }}
                        className="max-w-[150px] rounded border border-border px-1.5 py-0.5 text-text"
                      >
                        <option value="">Aucun</option>
                        {assembly.groups.map((group) => <option key={group.id} value={group.id}>{group.name}</option>)}
                      </select>
                    </label>
                    <label className="flex items-center justify-between gap-2 text-[12px]">
                      <span className="text-text-muted">Opacité</span>
                      <input
                        type="number"
                        min={0}
                        max={100}
                        value={Math.round(activeLayer.opacity * 100)}
                        onChange={(event) => commit((current) => updateLayer(current, activeLayer.id, { opacity: Math.min(1, Math.max(0, Number(event.target.value) / 100)) }))}
                        className="w-24 rounded border border-border px-1.5 py-0.5 text-right text-text"
                      />
                    </label>
                  </>
                ) : null}
                {selectedLayers.length > 1 ? <p className="text-[12px] text-text-muted">{selectedLayers.length} calques sélectionnés. La saisie s’applique à chacun.</p> : null}
                {selectionLocked ? <p className="rounded-md bg-[#fff8dd] px-2 py-1 text-[12px] text-text">Édition verrouillée. Le verrou ne constitue pas une validation du calage.</p> : null}
                <section className="flex flex-col gap-1.5">
                  <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-text-muted">Translation · px de travail</h3>
                  <Field label="X" value={reading(transform.tx)} onChange={(value) => patchTransforms({ tx: value })} />
                  <Field label="Y" value={reading(transform.ty)} onChange={(value) => patchTransforms({ ty: value })} />
                  <div className="flex gap-1">
                    <BarButton title="Pas vers la gauche" disabled={selectionLocked} onClick={() => commit((current) => nudgeSelection(current, { dx: -steps.move }))}>−X</BarButton>
                    <BarButton title="Pas vers la droite" disabled={selectionLocked} onClick={() => commit((current) => nudgeSelection(current, { dx: steps.move }))}>+X</BarButton>
                    <BarButton title="Pas vers le haut" disabled={selectionLocked} onClick={() => commit((current) => nudgeSelection(current, { dy: -steps.move }))}>−Y</BarButton>
                    <BarButton title="Pas vers le bas" disabled={selectionLocked} onClick={() => commit((current) => nudgeSelection(current, { dy: steps.move }))}>+Y</BarButton>
                  </div>
                  <Field label="Pas X/Y" value={steps.move} min={0.001} step={0.1} onChange={(value) => setSteps((current) => ({ ...current, move: value > 0 ? value : 1 }))} />
                  <p className="text-[11px] text-text-muted">Pixels du référentiel de travail, distincts des pixels d’écran. {assembly.calage?.calibration ? 'Une calibration métrique locale est enregistrée. Le référentiel n’est pas géoréférencé.' : 'Le référentiel n’est pas calibré.'}</p>
                </section>
                <section className="flex flex-col gap-1.5">
                  <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-text-muted">Rotation et échelle</h3>
                  <Field label="Rotation °" value={reading(transform.rotation)} onChange={(value) => patchTransforms({ rotation: value })} />
                  <div className="flex gap-1">
                    <BarButton title="Rotation antihoraire" disabled={selectionLocked} onClick={() => commit((current) => nudgeSelection(current, { rotation: -steps.rotation }))}>−°</BarButton>
                    <BarButton title="Rotation horaire" disabled={selectionLocked} onClick={() => commit((current) => nudgeSelection(current, { rotation: steps.rotation }))}>+°</BarButton>
                  </div>
                  <Field label="Pas °" value={steps.rotation} min={0.001} step={0.1} onChange={(value) => setSteps((current) => ({ ...current, rotation: value > 0 ? value : 1 }))} />
                  {advancedScale || hasNonUniformScale(transform) ? (
                    <>
                      <PositiveScaleField label="Échelle X" value={reading(axes.sx)} onCommit={(value) => patchTransforms({ sx: value, sy: axes.sy, shear: axes.shear })} />
                      <PositiveScaleField label="Échelle Y" value={reading(axes.sy)} onCommit={(value) => patchTransforms({ sx: axes.sx, sy: value, shear: axes.shear })} />
                      {Math.abs(axes.shear) > 1e-4 ? <p className="text-[12px] text-text">Cisaillement conservé : {reading(axes.shear)}. La transformation affine se choisit explicitement dans Calage.</p> : null}
                      <p className="text-[12px] text-text">Échelle différenciée : les proportions du plan sont modifiées.</p>
                      <button type="button" className="self-start text-[12px] font-semibold text-nge" onClick={() => { setAdvancedScale(false); patchTransforms({ scale: axes.sx }) }}>Revenir à l’échelle uniforme</button>
                    </>
                  ) : (
                    <>
                      <PositiveScaleField label="Échelle" value={reading(axes.sx)} onCommit={(value) => patchTransforms({ scale: value })} />
                      <button type="button" className="self-start text-[12px] font-semibold text-nge" onClick={() => setAdvancedScale(true)}>Échelle différenciée</button>
                    </>
                  )}
                  <div className="flex gap-1">
                    <BarButton title="Diminuer l’échelle du pas choisi, sans descendre à zéro ni inverser le plan" disabled={selectionLocked} onClick={() => commit((current) => nudgeSelection(current, { scaleDelta: -steps.scale }))}>−</BarButton>
                    <BarButton title="Augmenter l’échelle du pas choisi" disabled={selectionLocked} onClick={() => commit((current) => nudgeSelection(current, { scaleDelta: steps.scale }))}>+</BarButton>
                  </div>
                  <Field label="Pas d’échelle" value={steps.scale} min={0.0001} step={0.001} onChange={(value) => setSteps((current) => ({ ...current, scale: value > 0 ? value : 0.01 }))} />
                  <Field label="Centre X" value={reading(transform.cx)} onChange={(value) => patchCenters(value, transform.cy)} />
                  <Field label="Centre Y" value={reading(transform.cy)} onChange={(value) => patchCenters(transform.cx, value)} />
                  <p className="text-[11px] text-text-muted">L’échelle reste strictement positive. Une valeur inférieure à 1 réduit le calque ou le groupe sans l’inverser. Elle est distincte du zoom d’affichage. Flèches : translation. Alt+flèches : rotation et échelle. Maj augmente le pas.</p>
                  <button type="button" className="self-start text-[12px] font-semibold text-nge disabled:text-text-muted/50" disabled={selectionLocked} onClick={resetSelection}>Réinitialiser</button>
                </section>
                {activeLayer ? (
                  <section className="flex flex-col gap-1.5">
                    <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-text-muted">Recadrage · px natifs</h3>
                    <Field label="X" value={reading((cropDraft?.layerId === activeLayer.id ? cropDraft.rect : effectiveCrop(activeLayer)).x)} onChange={(value) => setCropDraft({ layerId: activeLayer.id, rect: editedCrop(activeLayer, cropDraft, { x: value }) })} />
                    <Field label="Y" value={reading((cropDraft?.layerId === activeLayer.id ? cropDraft.rect : effectiveCrop(activeLayer)).y)} onChange={(value) => setCropDraft({ layerId: activeLayer.id, rect: editedCrop(activeLayer, cropDraft, { y: value }) })} />
                    <Field label="Largeur" value={reading((cropDraft?.layerId === activeLayer.id ? cropDraft.rect : effectiveCrop(activeLayer)).width)} min={1} onChange={(value) => setCropDraft({ layerId: activeLayer.id, rect: editedCrop(activeLayer, cropDraft, { width: value }) })} />
                    <Field label="Hauteur" value={reading((cropDraft?.layerId === activeLayer.id ? cropDraft.rect : effectiveCrop(activeLayer)).height)} min={1} onChange={(value) => setCropDraft({ layerId: activeLayer.id, rect: editedCrop(activeLayer, cropDraft, { height: value }) })} />
                    <p className="text-[11px] text-text-muted">L’aperçu ne modifie pas le document. L’application conserve la position du contenu restant.</p>
                    <div className="flex flex-wrap gap-2">
                      <button type="button" className="text-[12px] font-semibold text-nge disabled:text-text-muted/50" disabled={selectionLocked || !cropDraft || !activeLayer.contentWidth} onClick={() => { commit((current) => setLayerCrop(current, activeLayer.id, cropDraft.rect)); setCropDraft(null) }}>Appliquer</button>
                      <button type="button" className="text-[12px] font-semibold text-text-muted" onClick={() => setCropDraft(null)}>Annuler l’aperçu</button>
                      <button type="button" className="text-[12px] font-semibold text-nge disabled:text-text-muted/50" disabled={selectionLocked} onClick={() => { commit((current) => resetLayerCrop(current, activeLayer.id)); setCropDraft(null) }}>Réinitialiser</button>
                    </div>
                  </section>
                ) : null}
              </div>
            ) : (
              <p className="text-[13px] text-text-muted">Sélectionnez un calque ou un groupe.</p>
            )}
          </div>
          </>
          )}
        </div>
      )}
      status={(
        <>
          <span className="min-w-0 truncate">{assembly.calage?.calibration ? `Calibration métrique locale · ${reading(assembly.calage.calibration.factor)} m/px · distincte du géoréférencement` : 'Référentiel graphique · non calibré · px'}</span>
          <span className="min-w-0 truncate">{measureStatus(measure, assembly)}</span>
          <span className="min-w-0 truncate">{selectionLabel}</span>
          <span>Zoom {viewState.zoomPercent ?? 100} %</span>
          <span className="min-w-0 truncate">{spatialStatusLabel(assembly)}</span>
          <span>{record.statusLabel}</span>
        </>
      )}
    />
    <PublicationDialog
      open={Boolean(publicationDialog)}
      mode={publicationDialog?.mode || 'publish'}
      assemblageName={record.persistence.name}
      numero={publicationDialog?.mode === 'edit' ? publicationDialog.revision?.numero : nextPublicationNumber(publications)}
      initialName={publicationDialog?.mode === 'edit' ? publicationDialog.revision?.nom : ''}
      initialDescription={publicationDialog?.mode === 'edit' ? publicationDialog.revision?.description : ''}
      error={publicationError}
      busy={publicationBusy}
      origine={publicationDialog?.mode !== 'edit' && Boolean(record.persistence.origineAValider)}
      divergences={publicationDialog?.mode === 'edit' ? [] : (record.persistence.divergences || [])}
      onCancel={() => setPublicationDialog(null)}
      onConfirm={(values) => { void confirmPublication(values) }}
    />
    </>
  )
}

function spatialStatusLabel(assembly) {
  const ids = assembly.selection?.ids || []
  const layer = (assembly.layers || []).find((item) => ids.includes(item.id))
  const labels = {
    reference: 'Positionnement de référence',
    reprise: 'Positionnement repris automatiquement',
    historique: 'Positionnement historique compatible',
    a_verifier: 'Compatibilité à vérifier',
    premier_calage: 'Premier calage nécessaire',
  }
  if (!layer?.spatial?.statut) return 'Transformation spatiale non évaluée'
  return labels[layer.spatial.statut] || layer.spatial.statut
}
