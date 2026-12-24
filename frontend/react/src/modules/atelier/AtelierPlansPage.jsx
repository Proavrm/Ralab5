import { useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import RaLabLoader from '@/components/common/RaLabLoader'
import RaLabTooltip from '@/components/common/RaLabTooltip'
import '@/components/common/ralabFeedback.css'
import { AffaireSelectControl, useImplantationAffaire } from '@/components/implantation/ImplantationFrame'
import { affairesApi, atelierPlansApi } from '@/services/api'
import AtelierChrome from './AtelierChrome'
import { Icon } from './atelierIcons'
import { canMove, computeCalage, localToWorld, worldToLocal } from './atelierGeometry'
import {
  boundedLocal,
  cropBox,
  emptyCalage,
  ensembleMembers,
  insideCrop,
  moveCalageHandle,
  movePending,
  placeCalagePoint,
} from './atelierInteraction'
import { bustSource, clearImageStore, syncSourceUrls } from './atelierImageStore'
import { LandmarkOverlay, LandmarkPanel } from './AtelierLandmarks'
import { refStyle } from './atelierSymbolCatalog'
import {
  abandonLandmarkState,
  canConfirmLandmark,
  fitViewKeepingRotation,
  landmarkHitRadiusPx,
  layerWorldCorners,
  libreSessionIds,
  contexteAtelier,
  sessionKeyFor,
  SESSION_LEGACY_KEY,
  zoomToHundred,
  texteRestaurationPublication,
  libelleEtatPlan,
  planEnLectureSeule,
  outilRepereAutorise,
  estReferenceGenerale,
  identifiantCalqueReferenceHerite,
  referenceCalagePersistable,
} from './atelierB21'
import './atelier.css'

const EMPTY_VUE = { zoom: 1, cx: 0, cy: 0, rotation: 0 }
const NAMES_KEY = 'ralab5.atelier.showNames'
const GRID_KEY = 'ralab5.atelier.showGrid'

function currentContexte() {
  return contexteAtelier(window.location.pathname)
}

function readSession(contexte = currentContexte()) {
  try {
    const stored = JSON.parse(sessionStorage.getItem(sessionKeyFor(contexte)) || 'null')
    if (stored) return stored
    const legacy = JSON.parse(sessionStorage.getItem(SESSION_LEGACY_KEY) || 'null')
    if (!legacy) return null
    if (contexte === 'libre') return legacy.libreMode || legacy.kind === 'libre' ? legacy : null
    return legacy.libreMode || legacy.kind === 'libre' ? null : legacy
  } catch {
    return null
  }
}

function writeSession(payload, contexte = currentContexte()) {
  try {
    const key = sessionKeyFor(contexte)
    if (payload) sessionStorage.setItem(key, JSON.stringify(payload))
    else sessionStorage.removeItem(key)
  } catch {
    /* Session facultative. */
  }
}

function displayNumber(value, digits = 2) {
  const number = Number(value)
  if (!Number.isFinite(number)) return ''
  return number.toFixed(digits)
}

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

function formatFr(value, digits) {
  return Number(value).toLocaleString('fr-FR', { maximumFractionDigits: digits, minimumFractionDigits: 0 })
}

function scaleMark(zoom) {
  const z = Number(zoom) || 1
  const target = 80 / z
  const magnitude = 10 ** Math.floor(Math.log10(Math.max(target, 1e-8)))
  const nice = [1, 2, 5, 10].map((step) => step * magnitude).reduce((best, item) => (
    Math.abs(best - target) < Math.abs(item - target) ? best : item
  ))
  return { text: `${formatFr(nice, 3)} px`, width: `${nice * z}px` }
}

function sourceOf(doc, sourceId) {
  return doc?.sources?.find((item) => item.id === sourceId)
}

function formatPublicationDate(value) {
  if (!value) return 'date inconnue'
  const date = value instanceof Date ? value : new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  const day = date.toLocaleDateString('fr-FR', { day: '2-digit', month: '2-digit', year: 'numeric' })
  const time = date.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
  return `${day} à ${time}`
}

function authorLabel(entry, fallback = '—') {
  return entry?.created_by_name || entry?.auteur_nom || entry?.auteur || entry?.created_by || fallback
}

function visualLayers(list) {
  return [...(list || [])].sort((a, b) => {
    const order = (Number(a.ordre) || 0) - (Number(b.ordre) || 0)
    return order !== 0 ? order : (Number(a.id) || 0) - (Number(b.id) || 0)
  })
}

function shiftSelectRange(list, fromId, toId) {
  const rows = visualLayers(list)
  const from = rows.findIndex((item) => item.id === fromId)
  const to = rows.findIndex((item) => item.id === toId)
  if (from < 0 || to < 0) return [toId]
  const [a, b] = from < to ? [from, to] : [to, from]
  return rows.slice(a, b + 1).map((item) => item.id)
}

function referenceEtatLabel(etat) {
  if (etat === 'a_jour') return 'À jour'
  if (etat === 'mise_a_jour_disponible') return 'Mise à jour disponible'
  if (etat === 'a_mettre_a_jour' || etat === 'aucune') return 'Référence à établir'
  if (etat === 'incompatible') return 'Incompatible'
  return etat || '—'
}

export default function AtelierPlansPage() {
  const location = useLocation()
  const contexteRoute = contexteAtelier(location.pathname)
  const affaireState = useImplantationAffaire()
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
  const [cropPan, setCropPan] = useState(false)
  const [vue, setVue] = useState(EMPTY_VUE)
  const [size, setSize] = useState({ w: 800, h: 600 })
  const [historyTick, setHistoryTick] = useState(0)
  const [expanded, setExpanded] = useState({})
  const [menu, setMenu] = useState(null)
  const [leftCollapsed, setLeftCollapsed] = useState(false)
  const [rightCollapsed, setRightCollapsed] = useState(false)
  const [showNames, setShowNames] = useState(() => {
    try { return localStorage.getItem(NAMES_KEY) !== '0' } catch { return true }
  })
  const [showGrid, setShowGrid] = useState(() => {
    try { return localStorage.getItem(GRID_KEY) !== '0' } catch { return true }
  })
  const [fullscreen, setFullscreen] = useState(false)
  const [toast, setToast] = useState('')
  const [measureType, setMeasureType] = useState('distance')
  const [sourcesOpen, setSourcesOpen] = useState(false)
  const [planImages, setPlanImages] = useState([])
  const [saved, setSaved] = useState(false)
  const [savedAt, setSavedAt] = useState('')
  const [dirty, setDirty] = useState(false)
  const [info, setInfo] = useState(null)
  const [bootDone, setBootDone] = useState(false)
  const [loading, setLoading] = useState(null)
  const [loadSummary, setLoadSummary] = useState(null)
  const [selectedIds, setSelectedIds] = useState([])
  const [pickRole, setPickRole] = useState('')
  const [displayMenu, setDisplayMenu] = useState(false)
  const [publishBusy, setPublishBusy] = useState(false)
  const [persistedAt, setPersistedAt] = useState('')
  const [libreMode, setLibreMode] = useState(() => contexteAtelier(window.location.pathname) === 'libre')
  const [openLibreIds, setOpenLibreIdsState] = useState([])
  const [libreCatalogOpen, setLibreCatalogOpen] = useState(false)
  const [consultRevision, setConsultRevision] = useState(null)
  const [consultDisplay, setConsultDisplay] = useState({ layers: {}, refVisible: null })
  const [restoreOrigins, setRestoreOrigins] = useState({})
  const [associationPrep, setAssociationPrep] = useState(null)
  const [planOptLevel, setPlanOptLevel] = useState(100)
  const [opacityDraft, setOpacityDraft] = useState(null)
  const [libreCatalogQuery, setLibreCatalogQuery] = useState('')
  function setOpenLibreIds(next) {
    setOpenLibreIdsState((current) => {
      const value = typeof next === 'function' ? next(current) : next
      openLibreIdsRef.current = value
      return value
    })
  }
  const libreDocsRef = useRef({})
  const libreSessionsRef = useRef({})
  const openLibreIdsRef = useRef([])
  const metierDocRef = useRef(null)
  const metierSessionRef = useRef(null)
  const pendingImportRef = useRef(null)
  const pendingUrlAffaireRef = useRef('')
  const toastTimer = useRef(0)
  const interactionGenRef = useRef(0)
  const rootRef = useRef(null)
  const imageInput = useRef(null)
  const jsonInput = useRef(null)
  const stageRef = useRef(null)
  const coordRef = useRef(null)
  const dragRef = useRef(null)
  const consultRevisionRef = useRef(null)
  const associationPrepRef = useRef(null)
  const planIdRef = useRef(null)
  const vueRef = useRef(EMPTY_VUE)
  const docRef = useRef(null)
  const undoRef = useRef([])
  const spacePan = useRef(false)
  const redoRef = useRef([])
  const spatialUndoRef = useRef([])
  const spatialRedoRef = useRef([])
  const lastHistoryRef = useRef('b1')
  const [landmarkName, setLandmarkName] = useState('')
  const [landmarkDraft, setLandmarkDraft] = useState(null)
  const [landmarkEditing, setLandmarkEditing] = useState(null)
  const [landmarkSelected, setLandmarkSelected] = useState(null)
  const [landmarkMoving, setLandmarkMoving] = useState(false)
  const [landmarkStyle, setLandmarkStyle] = useState(() => refStyle())
  const [viewRotate, setViewRotate] = useState(null)
  const localUndo = useRef([])
  const localRedo = useRef([])
  const sizeRef = useRef(size)
  const fitPending = useRef(false)
  sizeRef.current = size
  planIdRef.current = planId
  vueRef.current = vue
  docRef.current = doc
  consultRevisionRef.current = consultRevision
  associationPrepRef.current = associationPrep

  const plan = doc?.plans?.find((item) => item.id === planId) || null
  const readingPublication = Boolean(consultRevision)
  const archivedPlan = Boolean(plan?.archive)
  const lectureSeule = planEnLectureSeule({ readingPublication, archive: archivedPlan })
  const preparingAssociation = Boolean(associationPrep && plan && Number(associationPrep.planId) === Number(plan.id))
  const layers = visualLayers(
    readingPublication
      ? (consultRevision.calques || []).map((layer) => (
        consultDisplay.layers[layer.id] === undefined ? layer : { ...layer, visible: consultDisplay.layers[layer.id] }
      ))
      : preparingAssociation
        ? (associationPrep.calques || []).filter((layer) => !layer.reprise)
        : (plan?.brouillon?.calques || []),
  )
  const referenceLayers = readingPublication
    ? (consultRevision.reference || [])
    : preparingAssociation
      ? (associationPrep.reference || [])
      : (plan?.brouillon?.reference || [])
  const layer = layers.find((item) => item.id === layerId) || null
  const fixe = Boolean(
    readingPublication
      ? consultRevision.referentiel_fixe
      : (plan?.brouillon?.referentiel_fixe || (doc?.referentiel?.etat === 'fixe' && plan?.kind === 'general')),
  )
  const shown = layers.map((item) => {
    if (!override) return item
    if (override.group) {
      const patch = override.group[item.id]
      return patch ? { ...item, ...patch } : item
    }
    return override.id === item.id ? { ...item, ...override } : item
  })
  const mobile = shown.find((item) => String(item.id) === String(calage.mobile))
  const inheritedReferenceId = identifiantCalqueReferenceHerite(calage.reference)
  const reference = estReferenceGenerale(calage.reference)
    ? (inheritedReferenceId
      ? referenceLayers.find((item) => String(item.id) === String(inheritedReferenceId))
      : referenceLayers[0])
    : shown.find((item) => String(item.id) === String(calage.reference)) || referenceLayers.find((item) => String(item.id) === String(calage.reference))
  const screen = viewFromVue(vue, size)
  const cropping = mode === 'crop' && Boolean(cropDraft)

  async function refreshList() {
    setEspaces(await atelierPlansApi.list())
  }

  async function openDoc(next, options = {}) {
    if (!next?.espace) return null
    const incoming = Number(next.espace.write_version || 0)
    const current = Number(docRef.current?.espace?.write_version || 0)
    if (
      !options.force
      && docRef.current?.espace?.id === next.espace.id
      && incoming
      && current
      && incoming < current
    ) {
      return docRef.current
    }
    const keep = options.planId ?? planIdRef.current
    const chosen = next.plans.find((item) => item.id === keep)
      || next.plans.find((item) => !item.archive)
      || next.plans[0]
    if (associationPrep && Number(associationPrep.planId) !== Number(chosen?.id)) {
      setAssociationPrep(null)
    }
    const summaryItems = []
    if (options.track) {
      setLoading({
        message: options.track.message || 'Chargement…',
        progress: options.track.progress ?? null,
        blocking: options.track.blocking !== false,
      })
    }
    setDoc(next)
    setPlanId(chosen?.id || null)
    if (!options.preserveView) {
      const savedVue = chosen?.vue
      const valid = savedVue && Number(savedVue.zoom) > 0
      if (valid) {
        setVue(savedVue)
        summaryItems.push('Vue de travail restaurée.')
      } else {
        fitPending.current = true
        setVue(EMPTY_VUE)
      }
      setLayerId(chosen?.brouillon?.calques?.[0]?.id ?? null)
      setSelectedIds([])
      setMessage('')
      setToast('')
      setPublishBusy(false)
    }
    const images = await syncSourceUrls(
      next.sources,
      (id, niveau) => atelierPlansApi.imageUrl(id, niveau),
      {
        onProgress: (info) => {
          if (!options.track) return
          setLoading({
            message: info.message,
            progress: next.sources.length ? (info.current / next.sources.length) * 100 : null,
            blocking: options.track.blocking !== false,
          })
        },
      },
    )
    setUrls(images)
    if (options.track) {
      if (next.espace?.kind === 'affaire') summaryItems.unshift('Affaire ouverte.')
      else if (next.espace?.kind === 'libre') summaryItems.unshift(`Plan libre « ${next.espace.nom} » ouvert.`)
      summaryItems.push(`${next.sources.length} document${next.sources.length > 1 ? 's' : ''} récupéré${next.sources.length > 1 ? 's' : ''}.`)
      const layerCount = chosen?.brouillon?.calques?.length || 0
      summaryItems.push(`${layerCount} calque${layerCount > 1 ? 's' : ''} chargé${layerCount > 1 ? 's' : ''}.`)
      setLoading(null)
      setLoadSummary({ title: 'Chargement terminé', items: summaryItems })
    }
    if (options.markPersisted) {
      setDirty(false)
      setSaved(true)
      setPersistedAt(new Date().toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' }))
    }
    if (next.espace?.kind === 'libre') {
      libreDocsRef.current[next.espace.id] = next
      setLibreMode(true)
      setOpenLibreIds((current) => (current.includes(next.espace.id) ? current : [...current, next.espace.id]))
    } else {
      // Contexte métier : sortir explicitement du mode libre pour éviter un chrome libre sans document.
      setLibreMode(false)
    }
    const nextLibreMode = next.espace?.kind === 'libre'
    const nextOpenLibreIds = nextLibreMode
      ? Array.from(new Set([...(openLibreIdsRef.current || []), next.espace.id]))
      : []
    if (nextLibreMode) openLibreIdsRef.current = nextOpenLibreIds
    writeSession({
      espaceId: next.espace?.id || null,
      planId: chosen?.id || null,
      kind: next.espace?.kind || null,
      affaireUid: next.espace?.affaire_rst_id || affaireState.selected?.uid || null,
      libreMode: nextLibreMode,
      openLibreIds: nextOpenLibreIds,
      restoreOrigins,
    })
  }

  function snapshotLibreSession(espaceId) {
    if (!espaceId) return
    libreSessionsRef.current[espaceId] = {
      planId,
      layerId,
      selectedIds: [...selectedIds],
      vue: { ...vue },
      calage: structuredClone(calage),
      mode,
      dirty,
      saved,
      savedAt,
      persistedAt,
      undo: undoRef.current.slice(),
      redo: redoRef.current.slice(),
      localUndo: localUndo.current.slice(),
      localRedo: localRedo.current.slice(),
      override: override ? structuredClone(override) : null,
      cropDraft: cropDraft ? { ...cropDraft } : null,
    }
  }

  function restoreLibreSession(espaceId) {
    const session = libreSessionsRef.current[espaceId]
    if (!session) return false
    setPlanId(session.planId)
    setLayerId(session.layerId)
    setSelectedIds(session.selectedIds || [])
    setVue(session.vue || EMPTY_VUE)
    setCalage(session.calage || emptyCalage())
    setMode(session.mode || 'select')
    setDirty(Boolean(session.dirty))
    setSaved(Boolean(session.saved))
    setSavedAt(session.savedAt || '')
    setPersistedAt(session.persistedAt || '')
    setOverride(session.override || null)
    setCropDraft(session.cropDraft || null)
    undoRef.current = session.undo || []
    redoRef.current = session.redo || []
    localUndo.current = session.localUndo || []
    localRedo.current = session.localRedo || []
    setHistoryTick((value) => value + 1)
    return true
  }

  async function activateLibreEspace(espaceId, preferredPlanId = null) {
    if (consultationExclusive()) {
      refuseConsultationExclusive()
      return
    }
    if (!espaceId) return
    if (mode === 'crop' && cropDraft) {
      setInfo({
        title: 'Recadrage en cours',
        text: 'Terminer ou annuler le recadrage avant de changer de plan.',
      })
      return
    }
    if (mode === 'calage' && (calage.pairs.length || calage.pending || calage.draftPair || calage.applied)) {
      setInfo({
        title: 'Calage en cours',
        text: 'Une opération de calage est en cours. Validez ou annulez avant de changer de plan.',
      })
      return
    }
    if (doc?.espace?.kind === 'libre' && doc.espace.id !== espaceId) {
      snapshotLibreSession(doc.espace.id)
    }
    let next = libreDocsRef.current[espaceId]
    if (!next) {
      next = await atelierPlansApi.open(espaceId)
    }
    const restored = Boolean(libreSessionsRef.current[espaceId])
    await openDoc(next, {
      preserveView: restored,
      planId: preferredPlanId || libreSessionsRef.current[espaceId]?.planId,
      markPersisted: true,
      track: restored ? undefined : { message: 'Ouverture du plan…' },
    })
    if (restored) restoreLibreSession(espaceId)
    setLibreMode(true)
    setOpenLibreIds((current) => (current.includes(espaceId) ? current : [...current, espaceId]))
  }

  function closeLibreEspace(espaceId) {
    setMenu(null)
    if (doc?.espace?.id === espaceId) {
      const remaining = openLibreIds.filter((id) => id !== espaceId)
      delete libreDocsRef.current[espaceId]
      delete libreSessionsRef.current[espaceId]
      openLibreIdsRef.current = remaining
      setOpenLibreIds(remaining)
      if (remaining.length) {
        activateLibreEspace(remaining[remaining.length - 1])
      } else {
        setDoc(null)
        setPlanId(null)
        setLayerId(null)
        setSelectedIds([])
        setLibreMode(true)
        writeSession({
          libreMode: true,
          openLibreIds: [],
          espaceId: null,
          planId: null,
          kind: 'libre',
        })
      }
      return
    }
    delete libreDocsRef.current[espaceId]
    delete libreSessionsRef.current[espaceId]
    const remaining = openLibreIdsRef.current.filter((id) => id !== espaceId)
    openLibreIdsRef.current = remaining
    setOpenLibreIds(remaining)
    writeSession({
      espaceId: doc?.espace?.id || null,
      planId: plan?.id || null,
      kind: 'libre',
      libreMode: true,
      openLibreIds: remaining,
    })
  }

  function guardProvisional(action) {
    if (mode === 'crop' && cropDraft) {
      setInfo({
        title: 'Recadrage en cours',
        text: 'Terminer ou annuler le recadrage avant de changer de plan.',
        actions: [
          { label: 'Rester', run: () => {} },
          { label: 'Annuler le recadrage', primary: true, run: () => { setCropDraft(null); setMode('select'); action() } },
        ],
      })
      return
    }
    if (mode === 'calage' && (calage.pairs.length || calage.pending || calage.draftPair || calage.applied)) {
      setInfo({
        title: 'Calage en cours',
        text: 'Une opération de calage est en cours. Validez, annulez ou revenez à Sélection avant de changer de plan.',
      })
      return
    }
    action()
  }

  useEffect(() => {
    let cancelled = false
    async function boot() {
      try {
        const rows = await atelierPlansApi.list()
        if (cancelled) return
        setEspaces(rows)
        const session = readSession(contexteAtelier(window.location.pathname))
        const urlAffaire = String(new URLSearchParams(window.location.search).get('affaire') || '').trim()
        const restoreLibre = contexteAtelier(window.location.pathname) === 'libre'
        if (restoreLibre) {
          const ids = libreSessionIds(session || {})
          const kept = []
          for (const id of ids) {
            try {
              const opened = await atelierPlansApi.open(id)
              if (cancelled) return
              libreDocsRef.current[id] = opened
              kept.push(id)
            } catch {
              /* Un plan libre disparu n'empêche pas de restaurer les autres. */
            }
          }
          openLibreIdsRef.current = kept
          setOpenLibreIds(kept)
          const activeId = kept.includes(session.espaceId) ? session.espaceId : kept[0]
          if (activeId) {
            try {
              await openDoc(libreDocsRef.current[activeId], {
                preserveView: false,
                planId: activeId === session.espaceId ? session.planId : null,
                markPersisted: true,
                track: { message: 'Ouverture du plan…', blocking: true },
              })
              setOpenLibreIds(kept)
              if (session.mode) setMode(session.mode)
              if (session.vue) setVue(session.vue)
              writeSession({
                espaceId: activeId,
                planId: activeId === session.espaceId ? session.planId : libreDocsRef.current[activeId]?.plans?.[0]?.id || null,
                kind: 'libre',
                libreMode: true,
                openLibreIds: kept,
                mode: session.mode || 'select',
                vue: session.vue || null,
                landmarkSelectedId: session.landmarkSelectedId || null,
              })
            } catch (error) {
              if (cancelled) return
              setLibreMode(true)
              setDoc(null)
              setPlanId(null)
              setMessage(error.message || 'Plan libre introuvable.')
              writeSession({
                libreMode: true,
                openLibreIds: kept.filter((id) => id !== activeId),
                espaceId: null,
                planId: null,
                kind: 'libre',
              })
            }
          } else {
            setLibreMode(true)
          }
        } else if (session?.espaceId && (!urlAffaire || session?.kind !== 'libre')) {
          setLibreMode(false)
          const next = await atelierPlansApi.open(session.espaceId)
          if (cancelled) return
          await openDoc(next, {
            preserveView: false,
            planId: session.planId,
            markPersisted: true,
            track: { message: 'Ouverture du plan…', blocking: true },
          })
          if (session.affaireUid) affaireState.select(String(session.affaireUid))
          else if (urlAffaire) affaireState.select(urlAffaire)
          if (session.mode) setMode(session.mode)
          if (session.layerId != null) setLayerId(session.layerId)
          if (session.selectedIds) setSelectedIds(session.selectedIds)
          if (session.vue) setVue(session.vue)
          if (session.restoreOrigins) setRestoreOrigins(session.restoreOrigins)
          if (session.consult?.planId && session.consult?.revisionId) {
            try {
              const payload = await atelierPlansApi.readPublication(session.consult.planId, session.consult.revisionId)
              setPlanId(Number(payload.plan_id || session.consult.planId))
              setConsultRevision(payload)
              setMode('select')
              if (session.vue) setVue(session.vue)
              if (session.layerId != null) setLayerId(session.layerId)
              if (session.selectedIds) setSelectedIds(session.selectedIds)
            } catch {
              setConsultRevision(null)
            }
          } else if (session.landmarkSelectedId) {
            const found = (next.spatial?.reperes || []).find((item) => item.id === session.landmarkSelectedId)
            if (found) {
              setLandmarkSelected(found)
              setLandmarkName(found.nom)
              setLandmarkStyle(refStyle(found.style))
            }
          }
        } else if (urlAffaire && contexteAtelier(window.location.pathname) !== 'libre') {
          setLibreMode(false)
          pendingUrlAffaireRef.current = urlAffaire
        }
      } catch (error) {
        if (!cancelled) setMessage(error.message)
      } finally {
        if (!cancelled) setBootDone(true)
      }
    }
    boot()
    return () => {
      cancelled = true
      clearImageStore()
    }
  }, [])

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
      if (event.key === 'Escape' && viewRotate) {
        event.preventDefault()
        setVue((current) => ({ ...current, rotation: viewRotate.origin }))
        setViewRotate(null)
        return
      }
      if (event.key === 'Escape' && mode === 'crop') {
        event.preventDefault()
        setCropDraft(null)
        setCropPan(false)
        setMode('select')
        return
      }
      if (event.key === 'Escape' && mode === 'landmark') {
        event.preventDefault()
        abandonLandmark()
        setMode('select')
        return
      }
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'a' && mode === 'select') {
        event.preventDefault()
        const ids = visualLayers(layers).map((item) => item.id)
        setSelectedIds(ids)
        if (ids.length) setLayerId(ids[0])
        return
      }
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'z') {
        if (mode === 'crop') {
          event.preventDefault()
          return
        }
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
    function onBlur() {
      spacePan.current = false
      stageRef.current?.classList.remove('space-pan')
      if (dragRef.current?.kind === 'pan' || dragRef.current?.kind === 'crop-handle' || dragRef.current?.kind === 'crop') {
        /* Conserve le rectangle provisoire ; libère seulement le déplacement bloqué. */
      }
      if (dragRef.current && (dragRef.current.kind === 'pan' || dragRef.current.kind === 'split')) {
        dragRef.current = null
      }
    }
    window.addEventListener('keydown', onKey)
    window.addEventListener('keyup', onKeyUp)
    window.addEventListener('blur', onBlur)
    document.addEventListener('visibilitychange', onBlur)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('keyup', onKeyUp)
      window.removeEventListener('blur', onBlur)
      document.removeEventListener('visibilitychange', onBlur)
    }
  })

  useEffect(() => {
    if (!bootDone || !doc || !plan) return undefined
    const timer = window.setTimeout(() => {
      if (!lectureSeule && !preparingAssociation) {
        atelierPlansApi.view(plan.id, vueRef.current).catch(() => {})
      }
      const kind = doc.espace?.kind || null
      writeSession({
        espaceId: doc.espace?.id || null,
        planId: plan.id,
        kind,
        affaireUid: doc.espace?.affaire_rst_id || affaireState.selected?.uid || null,
        libreMode: kind === 'libre',
        openLibreIds: kind === 'libre' ? openLibreIds : [],
        mode,
        vue,
        layerId,
        selectedIds,
        landmarkSelectedId: landmarkSelected?.id || null,
        restoreOrigins,
        consult: consultRevision ? { planId: consultRevision.plan_id, revisionId: consultRevision.id } : null,
      })
    }, 700)
    return () => window.clearTimeout(timer)
  }, [bootDone, doc?.espace?.id, plan?.id, vue.zoom, vue.cx, vue.cy, vue.rotation, openLibreIds, mode, layerId, selectedIds, landmarkSelected?.id, lectureSeule, preparingAssociation, restoreOrigins, consultRevision?.id, consultRevision?.plan_id])

  // Une seule ouverture métier depuis l’URL si le boot n’a pas déjà restauré un document.
  useEffect(() => {
    if (!bootDone || libreMode || doc) return undefined
    const pending = pendingUrlAffaireRef.current || String(affaireState.selected?.uid || '').trim()
    if (!pending) return undefined
    pendingUrlAffaireRef.current = ''
    let cancelled = false
    ;(async () => {
      try {
        if (!cancelled) await selectAffaire(pending)
      } catch {
        /* selectAffaire / apply notifient déjà l’erreur */
      }
    })()
    return () => { cancelled = true }
  }, [bootDone, libreMode, doc, affaireState.selected?.uid])

  useEffect(() => {
    try { localStorage.setItem(NAMES_KEY, showNames ? '1' : '0') } catch { /* ignore */ }
  }, [showNames])

  useEffect(() => {
    try { localStorage.setItem(GRID_KEY, showGrid ? '1' : '0') } catch { /* ignore */ }
  }, [showGrid])

  useEffect(() => {
    if (!fitPending.current || !doc || !plan || !urls || !size.w) return
    const ready = (plan.brouillon?.calques || []).every((entry) => urls[entry.source_id] || urls[String(entry.source_id)])
    if (!ready && (plan.brouillon?.calques || []).length) return
    fitPending.current = false
    fitView()
  }, [doc, plan, urls, size.w, size.h])

  async function apply(work, options = {}) {
    if ((consultRevisionRef.current || plan?.archive) && !options.allowConsult && !options.allowReadOnly) {
      const text = consultRevisionRef.current
        ? 'Consultation en lecture seule. Retournez au brouillon pour modifier.'
        : 'Archivé — Lecture seule. Réactiver le plan pour le modifier.'
      notify(text, { duration: 4200 })
      throw new Error(text)
    }
    if (associationPrepRef.current && !options.allowPrep) {
      const text = 'Préparation de l’association en cours. Valider ou annuler avant toute autre modification.'
      notify(text, { duration: 4200 })
      throw new Error(text)
    }
    try {
      const next = await work()
      await openDoc(next, {
        preserveView: options.preserveView !== false,
        planId: options.planId,
        track: options.track,
        markPersisted: options.markPersisted,
        force: options.force,
      })
      clearTransientFeedback()
      return next
    } catch (error) {
      if (!options.silent) notify(error.message, { duration: 4200 })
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

  async function commit(work, options = {}) {
    if ((consultRevisionRef.current || plan?.archive) && !options.allowReadOnly) {
      const text = consultRevisionRef.current
        ? 'Consultation en lecture seule. Retournez au brouillon pour modifier.'
        : 'Archivé — Lecture seule. Réactiver le plan pour le modifier.'
      notify(text)
      throw new Error(text)
    }
    if (associationPrepRef.current && !options.allowPrep) {
      const text = 'Préparation de l’association en cours. Valider ou annuler avant toute autre modification.'
      notify(text)
      throw new Error(text)
    }
    const snap = snapshot()
    const next = await apply(work, { markPersisted: true, allowPrep: options.allowPrep, allowReadOnly: options.allowReadOnly })
    setDirty(false)
    setSaved(true)
    const stamp = new Date()
    setPersistedAt(stamp.toISOString())
    setSavedAt(stamp.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit', second: '2-digit' }))
    if (snap) undoRef.current.push(snap)
    redoRef.current = []
    spatialRedoRef.current = []
    lastHistoryRef.current = 'b1'
    setHistoryTick((value) => value + 1)
    return next
  }

  function rememberLocal() {
    localUndo.current.push({ calage: structuredClone(calage), override: override ? { ...override } : null })
    localRedo.current = []
    setHistoryTick((value) => value + 1)
  }

  function resetLandmarkDraft() {
    abandonLandmark()
  }

  function abandonLandmark() {
    const current = landmarkSelected
      ? (currentReperes().find((item) => item.id === landmarkSelected.id) || landmarkSelected)
      : null
    const next = abandonLandmarkState(current)
    setLandmarkDraft(next.draft)
    setLandmarkEditing(next.editing)
    setLandmarkMoving(next.moving)
    setLandmarkSelected(next.selected)
    setLandmarkName(next.nom)
    setLandmarkStyle(next.selected ? refStyle(next.selected.style) : refStyle())
  }

  function selectLandmark(item) {
    if (!item) return
    setLandmarkSelected(item)
    setLandmarkEditing(null)
    setLandmarkMoving(false)
    setLandmarkDraft(null)
    setLandmarkName(item.nom)
    setLandmarkStyle(refStyle(item.style))
  }

  function editLandmark(item) {
    if (!item || lectureSeule || preparingAssociation) return
    setLandmarkSelected(item)
    setLandmarkEditing(item)
    setLandmarkMoving(false)
    setLandmarkDraft({ x: item.x, y: item.y })
    setLandmarkName(item.nom)
    setLandmarkStyle(refStyle(item.style))
  }

  function moveLandmark(item) {
    if (!item || lectureSeule || preparingAssociation) return
    setLandmarkSelected(item)
    setLandmarkEditing(item)
    setLandmarkMoving(true)
    setLandmarkDraft({ x: item.x, y: item.y })
    setLandmarkName(item.nom)
    setLandmarkStyle(refStyle(item.style))
  }

  function currentReperes() {
    if (readingPublication) return consultRevision?.spatial?.reperes || []
    return doc?.spatial?.reperes || []
  }

  function pointOnCurrentPlan(world) {
    const pool = [...shown, ...referenceLayers]
    return pool.some((entry) => {
      if (!entry?.validated && plan?.kind !== 'general') return false
      const source = sourceOf(doc, entry.source_id)
      return insideCrop(worldToLocal(world, entry), cropBox(entry, source))
    })
  }

  async function confirmLandmark() {
    if (lectureSeule || preparingAssociation) {
      notify(archivedPlan ? 'Archivé — Lecture seule. Réactiver le plan pour le modifier.' : (preparingAssociation ? 'Préparation de l’association en cours. Valider ou annuler avant toute autre modification.' : 'Consultation en lecture seule. Retournez au brouillon pour modifier.'))
      return
    }
    if (!fixe) {
      notify('Fixer la position du Plan général, ou le publier.')
      return
    }
    const editing = landmarkEditing || (landmarkMoving ? landmarkSelected : null)
    const position = landmarkMoving || !editing
      ? landmarkDraft
      : { x: editing.x, y: editing.y }
    if (!position || !pointOnCurrentPlan(position)) {
      notify('Positionner le repère sur le plan.')
      return
    }
    const nom = landmarkName.trim()
    if (!nom) {
      notify('Renseigner une identification.')
      return
    }
    if (!canConfirmLandmark({
      nom,
      draft: position,
      editing,
      moving: landmarkMoving,
      selected: landmarkSelected,
    })) {
      return
    }
    const writeVersion = doc?.espace?.write_version
    const avant = editing
    try {
      const next = await apply(() => (
        avant
          ? atelierPlansApi.updateRepere(avant.id, {
            write_version: writeVersion,
            plan_id: plan.id,
            nom,
            x: position.x,
            y: position.y,
            style: landmarkStyle,
          })
          : atelierPlansApi.createRepere(plan.id, {
            write_version: writeVersion,
            nom,
            x: position.x,
            y: position.y,
            style: landmarkStyle,
          })
      ), { markPersisted: true })
      const connus = new Set((doc?.spatial?.reperes || []).map((item) => item.id))
      const apres = (next?.spatial?.reperes || []).find((item) => (
        avant ? item.id === avant.id : !connus.has(item.id)
      ))
      spatialUndoRef.current.push({
        type: avant ? 'update' : 'create',
        plan_id: plan.id,
        avant: avant || null,
        apres,
      })
      spatialRedoRef.current = []
      lastHistoryRef.current = 'spatial'
      const saved = (next?.spatial?.reperes || []).find((item) => item.id === apres?.id) || apres
      setLandmarkSelected(saved || null)
      setLandmarkEditing(null)
      setLandmarkMoving(false)
      setLandmarkDraft(null)
      setLandmarkName(saved?.nom || '')
      setLandmarkStyle(saved ? refStyle(saved.style) : refStyle())
      setHistoryTick((value) => value + 1)
    } catch (error) {
      notify(error.message)
    }
  }

  async function performDeleteLandmark(item) {
    try {
      const avant = { ...item, style: item.style || {} }
      await apply(() => atelierPlansApi.deleteRepere(item.id, doc?.espace?.write_version, plan?.id), { markPersisted: true })
      spatialUndoRef.current.push({ type: 'delete', plan_id: plan.id, avant, apres: null })
      spatialRedoRef.current = []
      lastHistoryRef.current = 'spatial'
      if (landmarkSelected?.id === item.id || landmarkEditing?.id === item.id) {
        setLandmarkSelected(null)
        setLandmarkEditing(null)
        setLandmarkMoving(false)
        setLandmarkDraft(null)
        setLandmarkName('')
        setLandmarkStyle(refStyle())
      }
      setHistoryTick((value) => value + 1)
    } catch (error) {
      notify(error.message)
    }
  }

  function deleteLandmark(item) {
    if (lectureSeule || preparingAssociation) {
      notify(archivedPlan ? 'Archivé — Lecture seule. Réactiver le plan pour le modifier.' : (preparingAssociation ? 'Préparation de l’association en cours. Valider ou annuler avant toute autre modification.' : 'Consultation en lecture seule. Retournez au brouillon pour modifier.'))
      return
    }
    const libre = doc?.espace?.kind === 'libre'
    const scope = libre
      ? `Le repère « ${item.nom} » sera supprimé de l’espace libre « ${doc?.espace?.nom || 'plan libre'} ».`
      : `Le repère « ${item.nom} » sera supprimé de l’ensemble des plans de travail partageant le même référentiel.`
    setInfo({
      title: 'Supprimer le repère',
      text: `${scope}\nLes publications historiques restent inchangées.\nVous pourrez annuler cette opération.`,
      actions: [
        { label: 'Annuler', run: () => {} },
        { label: 'Supprimer', primary: true, run: () => performDeleteLandmark(item) },
      ],
    })
  }

  async function undo() {
    if (mode === 'crop' || lectureSeule || preparingAssociation) return
    if (lastHistoryRef.current === 'spatial' && spatialUndoRef.current.length && !localUndo.current.length) {
      const operation = spatialUndoRef.current[spatialUndoRef.current.length - 1]
      try {
        await apply(() => atelierPlansApi.undoRepere(doc.espace.id, {
          write_version: doc.espace.write_version,
          operation,
        }), { markPersisted: true })
        spatialUndoRef.current.pop()
        spatialRedoRef.current.push(operation)
        lastHistoryRef.current = (spatialUndoRef.current.length || spatialRedoRef.current.length) ? 'spatial' : 'b1'
        setHistoryTick((value) => value + 1)
      } catch (error) {
        notify(error.message)
      }
      return
    }
    if (localUndo.current.length) {
      localRedo.current.push({ calage: structuredClone(calage), override: override ? structuredClone(override) : null })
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
    if (mode === 'crop' || lectureSeule || preparingAssociation) return
    if (spatialRedoRef.current.length && !localRedo.current.length && lastHistoryRef.current !== 'b1') {
      const operation = spatialRedoRef.current[spatialRedoRef.current.length - 1]
      try {
        await apply(() => atelierPlansApi.redoRepere(doc.espace.id, {
          write_version: doc.espace.write_version,
          operation,
        }), { markPersisted: true })
        spatialRedoRef.current.pop()
        spatialUndoRef.current.push(operation)
        setHistoryTick((value) => value + 1)
      } catch (error) {
        notify(error.message)
      }
      return
    }
    if (localRedo.current.length) {
      localUndo.current.push({ calage: structuredClone(calage), override: override ? structuredClone(override) : null })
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

  function ask(title, fields, onAccept, options = {}) {
    setDialog({
      title,
      fields: (fields || []).map((field) => ({
        ...field,
        autoComplete: field.autoComplete || 'off',
        autoCorrect: field.autoCorrect || 'off',
        spellCheck: field.spellCheck ?? false,
      })),
      onAccept,
      deferClose: Boolean(options.deferClose),
      error: '',
      fieldErrors: {},
      busy: false,
    })
  }

  function affaireLabel(row) {
    const reference = String(row?.reference || '').trim()
    const chantier = String(row?.chantier || '').trim()
    if (reference && chantier) return `${reference} · ${chantier}`
    return reference || chantier || `Affaire ${row?.uid || row?.id || ''}`
  }

  function refuseConsultationExclusive(text = 'Consultation historique exclusive. Utiliser « Retour au brouillon » pour reprendre l’édition ou changer de contexte.') {
    notify(text)
  }

  function consultationExclusive() {
    return Boolean(consultRevisionRef.current)
  }

  async function selectAffaire(uid) {
    if (consultationExclusive()) {
      refuseConsultationExclusive()
      return
    }
    const value = uid ? String(uid) : ''
    affaireState.select(value)
    if (!value) {
      setDoc(null)
      setPlanId(null)
      setLibreMode(false)
      writeSession(null)
      return
    }
    // Retour métier : ne pas conserver un chrome libre pendant le chargement.
    setLibreMode(false)
    setLibreCatalogOpen(false)
    const row = affaireState.affaires.find((item) => String(item.uid) === value)
      || (await affairesApi.get(value).catch(() => null))
    if (!row) {
      setMessage('Affaire introuvable.')
      return
    }
    const affaireRstId = Number(row.uid ?? row.id)
    if (!Number.isFinite(affaireRstId) || affaireRstId < 1) {
      setMessage('Identifiant d’affaire manquant.')
      return
    }
    const label = affaireLabel(row)
    const next = await apply(() => atelierPlansApi.createAffaire(affaireRstId, label), {
      preserveView: false,
      track: { message: "Ouverture de l'affaire…" },
      markPersisted: true,
    })
    setDirty(false)
    setSaved(true)
    await refreshList()
    notify(`Affaire ouverte : ${next.espace.nom}`)
  }

  function snapshotMetierContext() {
    if (doc?.espace?.kind !== 'affaire') return
    metierDocRef.current = doc
    metierSessionRef.current = {
      planId,
      layerId,
      selectedIds: [...selectedIds],
      vue: { ...vue },
      mode,
      urls: { ...urls },
      dirty,
      saved,
      savedAt,
      persistedAt,
    }
  }

  function clearActiveDocumentView() {
    setDoc(null)
    setPlanId(null)
    setLayerId(null)
    setSelectedIds([])
    setUrls({})
    setOverride(null)
    setOpacityDraft(null)
    setCropDraft(null)
    setCalage(emptyCalage())
    setConsultRevision(null)
    setMode('select')
    setDirty(false)
    setSaved(false)
  }

  async function enterLibre() {
    if (consultationExclusive()) {
      refuseConsultationExclusive()
      return
    }
    if (libreMode || doc?.espace?.kind === 'libre') {
      if (doc?.espace?.kind === 'libre') snapshotLibreSession(doc.espace.id)
      clearActiveDocumentView()
      setLibreMode(false)
      writeSession(null)
      affaireState.select('')
      const metier = metierDocRef.current
      if (metier?.espace?.kind === 'affaire') {
        const session = metierSessionRef.current
        await openDoc(metier, {
          preserveView: Boolean(session?.vue),
          planId: session?.planId,
          markPersisted: true,
          force: true,
        })
        if (session?.vue) setVue(session.vue)
        if (session?.layerId != null) setLayerId(session.layerId)
        if (session?.selectedIds) setSelectedIds(session.selectedIds)
        notify('Retour à l’affaire.')
        return
      }
      notify('Retour à la sélection d’affaire.')
      return
    }
    snapshotMetierContext()
    clearActiveDocumentView()
    setLibreMode(true)
    affaireState.select('')
    writeSession({ libreMode: true, openLibreIds: [...openLibreIds], espaceId: null, planId: null, kind: 'libre' })
    if (openLibreIds.length) {
      await activateLibreEspace(openLibreIds[openLibreIds.length - 1])
    }
  }

  async function createLibrePlan() {
    if (lectureSeule) {
      notify(archivedPlan ? 'Archivé — Lecture seule. Réactiver le plan pour le modifier.' : 'Consultation en lecture seule. Retournez au brouillon pour modifier.')
      return
    }
    ask('Nouveau plan libre', [{ name: 'nom', label: 'Nom du plan', autoComplete: 'off' }], async (values) => {
      if (doc?.espace?.kind === 'libre') snapshotLibreSession(doc.espace.id)
      const next = await apply(() => atelierPlansApi.create(values.nom), {
        preserveView: false,
        track: { message: 'Ouverture du plan…' },
        markPersisted: true,
        silent: true,
      })
      setDirty(false)
      setSaved(true)
      await refreshList()
      notify(`Plan libre créé : ${next.espace.nom}`)
    }, { deferClose: true })
  }

  function openLibreCatalog() {
    if (consultationExclusive()) {
      refuseConsultationExclusive()
      return
    }
    setLibreCatalogQuery('')
    setLibreCatalogOpen(true)
  }

  function confirmDeleteLibre(espaceId, nom, calques = 0) {
    const id = Number(espaceId)
    if (!Number.isFinite(id) || id < 1) return
    setMenu(null)
    clearTransientFeedback()
    setInfo({
      title: 'Supprimer le plan libre',
      text: 'Supprimer le plan libre "' + (nom || 'sans nom') + '" ? Cette opération supprime le plan et ses données propres. Les documents utilisés dans d’autres plans sont conservés.\n\nCalques concernés : ' + String(Number(calques) || 0) + '.',
      confirmLabel: 'Supprimer le plan',
      stackAboveCatalog: libreCatalogOpen,
      onConfirm: async () => {
        setLoading({ message: 'Suppression du plan…', progress: null, blocking: true })
        try {
          await atelierPlansApi.deleteEspace(id, true)
          closeLibreEspace(id)
          delete libreDocsRef.current[id]
          delete libreSessionsRef.current[id]
          await refreshList()
          notify('Plan libre supprimé : ' + (nom || id))
        } catch (error) {
          notify(error.message || 'Suppression impossible.')
        } finally {
          setLoading(null)
        }
      },
    })
  }

  async function createMetierPlan() {
    if (lectureSeule) {
      notify(archivedPlan ? 'Archivé — Lecture seule. Réactiver le plan pour le modifier.' : 'Consultation en lecture seule. Retournez au brouillon pour modifier.')
      return
    }
    if (!doc || doc.espace.kind !== 'affaire') {
      notify('Sélectionner une affaire avant de créer un plan.')
      return
    }
    ask('Nouveau plan', [{ name: 'nom', label: 'Nom du plan' }], async (values) => {
      await apply(() => atelierPlansApi.createPlan(doc.espace.id, values.nom))
      await refreshList()
    })
  }

  async function openSourcesPicker() {
    if (lectureSeule) {
      notify(archivedPlan ? 'Archivé — Lecture seule. Réactiver le plan pour le modifier.' : 'Consultation en lecture seule. Retournez au brouillon pour modifier.')
      return
    }
    setSourcesOpen(true)
    setPlanImages([])
    if (doc?.espace?.kind !== 'affaire') return
    const uid = doc.espace.affaire_rst_id || affaireState.selected?.uid
    if (!uid) return
    try {
      const payload = await affairesApi.listPlanImages(uid)
      setPlanImages(Array.isArray(payload?.files) ? payload.files : (Array.isArray(payload) ? payload : []))
    } catch (error) {
      setMessage(error.message)
    }
  }

  async function attachPlanImage(file) {
    if (!doc || !plan) return
    const storedPath = String(file.path || file.stored_path || file.chemin || '').trim()
    if (!storedPath) {
      setMessage('Chemin du plan manquant.')
      return
    }
    const preferred = file.name || file.nom || storedPath.split('/').pop() || 'Plan'
    const send = async (nom) => {
      const next = await apply(() => atelierPlansApi.importFromPlan(doc.espace.id, storedPath, nom))
      await attachImportedSource(next, nom)
      notify(`Calque ajouté : ${nom}`)
    }
    try {
      await send(preferred)
      setSourcesOpen(false)
    } catch (error) {
      if (error.status !== 409) {
        setMessage(error.message)
        return
      }
      ask('Nom déjà utilisé', [{ name: 'nom', label: 'Nouveau nom du document', value: preferred }], async (values) => {
        await send(values.nom)
        setSourcesOpen(false)
      })
    }
  }

  async function attachImportedSource(next, preferredName) {
    const source = [...(next.sources || [])].reverse().find((item) => item.nom === preferredName)
      || next.sources?.[next.sources.length - 1]
    const target = next.plans.find((item) => item.id === planIdRef.current) || next.plans[0]
    if (!source || !target) return next
    const updated = await apply(() => atelierPlansApi.addLayer(target.id, source.id, source.nom), { planId: target.id })
    const last = updated.plans.find((item) => item.id === target.id)?.brouillon?.calques?.at(-1)
    if (last) setLayerId(last.id)
    setDirty(true)
    setSaved(false)
    return updated
  }

  async function importImage(event) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    if (lectureSeule) {
      notify(archivedPlan ? 'Archivé — Lecture seule. Réactiver le plan pour le modifier.' : 'Consultation en lecture seule. Retournez au brouillon pour modifier.')
      return
    }
    if (!doc) {
      notify('Ouvrir une affaire ou l’implantation libre avant d’importer une image.')
      return
    }
    const media = mediaOf(file)
    if (!media) {
      setMessage('Image PNG, JPEG, WEBP ou GIF requise.')
      return
    }
    const imageSize = await readImage(file)
    const send = async (nom) => {
      const next = await apply(() => atelierPlansApi.importImage(doc.espace.id, file, nom, imageSize.width, imageSize.height, media))
      await attachImportedSource(next, nom)
      notify(`Image importée : ${nom}`)
    }
    try {
      await send(file.name)
    } catch (error) {
      if (error.status !== 409) return
      ask('Nom déjà utilisé', [{ name: 'nom', label: 'Nouveau nom du document', value: file.name }], async (values) => {
        await send(values.nom)
      })
    }
  }

  async function addLayer(source) {
    if (!plan) return
    ask('Calque', [{ name: 'nom', label: 'Nom du calque', value: source.nom }], async (values) => {
      await commit(() => atelierPlansApi.addLayer(plan.id, source.id, values.nom))
    })
  }

  function guardCropLeave(action) {
    if (!(mode === 'crop' && cropDraft)) {
      action()
      return
    }
    setInfo({
      title: 'Recadrage en cours',
      text: 'Un recadrage est en cours. Vous devez l’appliquer ou l’annuler avant de quitter cette opération.',
      actions: [
        { label: 'Appliquer', primary: true, run: async () => {
          if (!layer || !cropDraft) return
          await commit(() => atelierPlansApi.crop(layer.id, cropDraft))
          setCropDraft(null)
          setCropPan(false)
          setMode('select')
          action()
        } },
        { label: 'Annuler le recadrage', run: () => {
          setCropDraft(null)
          setCropPan(false)
          setMode('select')
          action()
        } },
        { label: 'Rester dans le recadrage', run: () => {} },
      ],
    })
  }

  function selectPlan(next) {
    guardProvisional(() => {
      if (consultRevision && Number(next.id) !== Number(consultRevision.plan_id)) {
        refuseConsultationExclusive()
        return
      }
      if (next.id === planId) {
        setLayerId(null)
        setMode('select')
        return
      }
      if (associationPrep) setAssociationPrep(null)
      if (consultRevision) {
        refuseConsultationExclusive()
        return
      }
      if (plan && !lectureSeule && !preparingAssociation) {
        atelierPlansApi.view(plan.id, vueRef.current).catch(() => {})
      }
      setPlanId(next.id)
      setLayerId(null)
      setSelectedIds([])
      setOverride(null)
      setCalage(emptyCalage())
      setCropDraft(null)
      setCropPan(false)
      setMode('select')
      setToast('')
      setMessage('')
      const savedVue = next.vue
      if (savedVue && Number(savedVue.zoom) > 0) setVue(savedVue)
      else {
        fitPending.current = true
        setVue(EMPTY_VUE)
      }
    })
  }

  function activerOutilVue() {
    setRightCollapsed(false)
    if (mode === 'pan') {
      setMessage('')
      return
    }
    enterMode('pan')
  }

  function enterMode(next) {
    if (lectureSeule && next !== 'select' && next !== 'pan') {
      notify(archivedPlan ? 'Archivé — Lecture seule. Réactiver le plan pour le modifier.' : 'Consultation en lecture seule. Retournez au brouillon pour modifier.')
      return
    }
    if (next === 'landmark' && !outilRepereAutorise({ lectureSeule, preparingAssociation })) {
      notify(preparingAssociation
        ? 'Préparation de l’association en cours. Seuls la navigation et le calage des calques propres sont autorisés.'
        : (archivedPlan ? 'Archivé — Lecture seule. Réactiver le plan pour le modifier.' : 'Consultation en lecture seule. Retournez au brouillon pour modifier.'))
      return
    }
    if (preparingAssociation && next !== 'select' && next !== 'pan' && next !== 'calage') {
      notify('Préparation de l’association en cours. Seuls la navigation et le calage des calques propres sont autorisés.')
      return
    }
    if ((next === 'calage' || next === 'crop') && (!plan || !layers.length)) {
      notify(next === 'calage' ? 'Ajouter un calque avant de caler.' : 'Sélectionner un calque avant de recadrer.')
      return
    }
    if (next === 'crop' && !layer) {
      notify('Sélectionner un calque avant de recadrer.')
      return
    }
    const chosen = next === mode ? 'select' : next
    if (mode === 'landmark' && chosen !== 'landmark') abandonLandmark()
    if (viewRotate && chosen !== mode) setViewRotate(null)
    if (mode === 'crop' && cropDraft && chosen !== 'crop') {
      guardCropLeave(() => enterMode(chosen === mode ? 'select' : chosen))
      return
    }
    if (mode === 'calage' && chosen === 'pan') {
      setMode('pan')
      setMessage('')
      return
    }
    if (mode === 'calage' && chosen !== 'calage' && chosen !== 'pan') {
      setCalage(emptyCalage())
      setOverride(null)
      localUndo.current = []
      localRedo.current = []
    }
    if (mode === 'pan' && chosen === 'calage' && (calage.pairs.length || calage.pending || calage.result)) {
      setMode('calage')
      setMessage('')
      return
    }
    if (chosen !== 'crop') setCropPan(false)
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
        : (preparingAssociation && referenceLayers[0] ? `ref:${referenceLayers[0].id}` : 'reference')
      setCalage(emptyCalage(referenceId, mobileId))
      setOverride(null)
    }
    setMode(chosen)
    setMessage('')
  }

  function pointerInViewBox(event) {
    const svg = stageRef.current.querySelector('svg.stage')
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
    if (node.dataset.layerRole === 'reference') {
      if (calage.reference === 'reference') return 'reference'
      if (estReferenceGenerale(calage.reference)) return calage.reference
      return preparingAssociation ? `ref:${node.dataset.layerId}` : node.dataset.layerId
    }
    return node.dataset.layerId
  }

  function layerFor(target) {
    if (target === 'reference') return referenceLayers[0]
    const inheritedId = identifiantCalqueReferenceHerite(target)
    if (inheritedId) return referenceLayers.find((item) => String(item.id) === String(inheritedId))
    return shown.find((item) => String(item.id) === String(target))
      || referenceLayers.find((item) => String(item.id) === String(target))
  }

  function calageMeta() {
    const inheritedId = identifiantCalqueReferenceHerite(calage.reference)
    const refMembers = calage.reference === 'reference'
      ? referenceLayers
      : inheritedId
        ? referenceLayers.filter((item) => String(item.id) === String(inheritedId))
        : ensembleMembers(
          shown.find((item) => String(item.id) === String(calage.reference))
            || referenceLayers.find((item) => String(item.id) === String(calage.reference)),
          [...shown, ...referenceLayers],
        )
    const mobileMembers = ensembleMembers(mobile, shown)
    const referenceIds = new Set(refMembers.flatMap((item) => [String(item.id), `ref:${item.id}`]))
    if (estReferenceGenerale(calage.reference)) {
      referenceIds.add('reference')
      referenceIds.add(String(calage.reference))
    }
    return {
      referenceIds,
      mobileIds: new Set(mobileMembers.map((item) => String(item.id))),
    }
  }

  function acceptPoint(target, world, clickedHint = null) {
    const meta = calageMeta()
    const clicked = clickedHint
      || (meta.referenceIds.has(String(target))
        ? (layerFor(target)
          || referenceLayers.find((item) => String(item.id) === String(target))
          || shown.find((item) => String(item.id) === String(target)))
        : layerFor(target))
    const source = sourceOf(doc, clicked?.source_id)
    if (!clicked || !source) return
    const local = worldToLocal(world, clicked)
    if (!insideCrop(local, cropBox(clicked, source))) {
      setMessage('Le point est hors du recadrage.')
      return
    }
    const onMobile = meta.mobileIds.has(String(clicked.id)) || String(target) === String(calage.mobile)
    const native = onMobile ? worldToLocal(world, mobile || clicked) : local
    const routed = estReferenceGenerale(calage.reference) && (meta.referenceIds.has(String(clicked.id)) || meta.referenceIds.has(String(target)))
      ? (identifiantCalqueReferenceHerite(calage.reference) ? calage.reference : 'reference')
      : String(clicked.id)
    rememberLocal()
    const placed = placeCalagePoint(calage, routed, world, native, meta)
    if (placed.message) {
      localUndo.current.pop()
      setMessage(placed.message)
      return
    }
    if (placed.clearedPreview) setOverride(null)
    setCalage(placed.calage)
    setMessage('')
  }

  function pointerAngle(event) {
    const rect = stageRef.current?.getBoundingClientRect()
    if (!rect) return 0
    return Math.atan2(event.clientY - (rect.top + rect.height / 2), event.clientX - (rect.left + rect.width / 2)) * 180 / Math.PI
  }

  function onPointerDown(event) {
    if (event.target.closest('.split')) return
    if (event.button !== 0 && event.button !== 1) return
    if (viewRotate && event.button === 0) {
      setViewRotate({ origin: viewRotate.origin, startRotation: vue.rotation || 0, startAngle: pointerAngle(event) })
      dragRef.current = { kind: 'view-rotate', sx: event.clientX, sy: event.clientY }
      return
    }
    const handle = event.target.closest('[data-handle]')
    const cropHandle = event.target.closest('[data-crop-handle]')
    const layerNode = event.target.closest('[data-layer-id]')
    stageRef.current?.setPointerCapture?.(event.pointerId)
    interactionGenRef.current += 1
    if (lectureSeule && mode !== 'pan' && !(event.button === 1 || spacePan.current)) {
      if (mode === 'select') {
        const world = eventWorld(event)
        const near = currentReperes().find((item) => Math.hypot(item.x - world.x, item.y - world.y) * screen.z < landmarkHitRadiusPx(screen.z))
        if (near) {
          selectLandmark(near)
          return
        }
        if (layerNode && layerNode.dataset.layerRole !== 'reference') {
          const id = Number(layerNode.dataset.layerId)
          setLayerId(id)
          setSelectedIds([id])
          return
        }
        if (layerNode && layerNode.dataset.layerRole === 'reference') {
          setLayerId('reference')
          return
        }
      }
      if (mode === 'select' || mode === 'crop' || mode === 'calage' || mode === 'landmark') {
        dragRef.current = { kind: 'pan', sx: event.clientX, sy: event.clientY, screen: { ...screen } }
        return
      }
    }
    if (event.button === 1 || mode === 'pan' || spacePan.current || (mode === 'crop' && cropPan)) {
      dragRef.current = { kind: 'pan', sx: event.clientX, sy: event.clientY, screen: { ...screen } }
      return
    }
    if (mode === 'landmark') {
      const world = eventWorld(event)
      const near = currentReperes().find((item) => Math.hypot(item.x - world.x, item.y - world.y) * screen.z < landmarkHitRadiusPx(screen.z))
      if (lectureSeule) {
        if (near) selectLandmark(near)
        return
      }
      if (!fixe) {
        notify('Utiliser le bouton Fixer le référentiel ou Publier.')
        return
      }
      if (!pointOnCurrentPlan(world)) {
        notify('Choisir un point sur un plan calé.')
        return
      }
      if (near && !landmarkMoving) {
        if (landmarkEditing && near.id === landmarkSelected?.id) return
        if (landmarkEditing || (landmarkDraft && !landmarkSelected)) abandonLandmark()
        selectLandmark(near)
        return
      }
      if (landmarkEditing && !landmarkMoving) return
      if (landmarkSelected && !landmarkMoving) {
        setLandmarkSelected(null)
        setLandmarkName('')
        setLandmarkStyle(refStyle())
        setLandmarkDraft(null)
        return
      }
      setLandmarkDraft({ x: world.x, y: world.y })
      dragRef.current = { kind: 'landmark', sx: event.clientX, sy: event.clientY }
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
    if (mode === 'crop' && layer && cropHandle) {
      dragRef.current = {
        kind: 'crop-handle',
        corner: cropHandle.dataset.cropHandle,
        start: { ...cropDraft },
        origin: worldToLocal(eventWorld(event), layer),
      }
      return
    }
    if (mode === 'crop' && layer) {
      dragRef.current = { kind: 'crop', start: worldToLocal(eventWorld(event), layer) }
      return
    }
    if (mode === 'calage' && layerNode && event.altKey) {
      const id = Number(layerNode.dataset.layerId)
      const chosen = shown.find((item) => item.id === id) || referenceLayers.find((item) => item.id === id)
      const meta = calageMeta()
      if (chosen && meta.mobileIds.has(String(chosen.id))) {
        const members = ensembleMembers(chosen, shown)
        dragRef.current = {
          kind: 'calage-move',
          id: chosen.id,
          sx: event.clientX,
          sy: event.clientY,
          members: members.map((item) => ({ id: item.id, x: item.x, y: item.y })),
          moved: false,
        }
        return
      }
      setMessage('Le document de référence ne peut pas être déplacé pendant le calage.')
      return
    }
    if (mode === 'select' && layerNode && layerNode.dataset.layerRole !== 'reference') {
      const id = Number(layerNode.dataset.layerId)
      const chosen = layers.find((item) => item.id === id)
      if (event.ctrlKey || event.metaKey) {
        setLayerId(id)
        setSelectedIds((current) => current.includes(id) ? current.filter((item) => item !== id) : [...current, id])
        return
      }
      if (event.shiftKey && layerId != null) {
        setSelectedIds(shiftSelectRange(layers, layerId, id))
        setLayerId(id)
        return
      }
      setLayerId(id)
      setSelectedIds([id])
      if (chosen && canMove(chosen, layers, fixe && plan?.kind === 'general')) {
        const members = chosen.validated && chosen.composante && !(fixe && plan?.kind === 'general')
          ? layers.filter((item) => item.composante === chosen.composante)
          : [chosen]
        dragRef.current = {
          kind: 'layer',
          id,
          sx: event.clientX,
          sy: event.clientY,
          origin: { x: chosen.x, y: chosen.y },
          members: members.map((item) => ({ id: item.id, x: item.x, y: item.y })),
          x: chosen.x,
          y: chosen.y,
          moved: false,
        }
        return
      }
    }
    if (mode === 'select' && !layerNode) {
      const rect = stageRef.current?.getBoundingClientRect()
      if (rect) {
        dragRef.current = {
          kind: 'marquee',
          sx: event.clientX,
          sy: event.clientY,
          x0: event.clientX - rect.left,
          y0: event.clientY - rect.top,
          x1: event.clientX - rect.left,
          y1: event.clientY - rect.top,
        }
        return
      }
    }
    dragRef.current = {
      kind: 'click',
      sx: event.clientX,
      sy: event.clientY,
      target: targetOf(layerNode),
      layerId: layerNode ? Number(layerNode.dataset.layerId) : null,
      role: layerNode?.dataset.layerRole || '',
    }
  }

  function onPointerMove(event) {
    const coords = coordRef.current
    if (coords && stageRef.current) {
      try {
        const world = eventWorld(event)
        coords.textContent = `X ${formatFr(world.x, 1)} · Y ${formatFr(world.y, 1)} px`
      } catch {
        /* Le plan n'est pas encore mesuré. */
      }
    }
    const drag = dragRef.current
    if (!drag || drag.kind === 'split' || drag.kind === 'split-handle' || drag.kind === 'split-handle-done' || drag.kind === 'tree') return
    if (drag.kind === 'pan') {
      const nextScreen = { ...drag.screen, x: drag.screen.x + event.clientX - drag.sx, y: drag.screen.y + event.clientY - drag.sy }
      setVue(vueFromView(nextScreen, sizeRef.current))
      return
    }
    if (drag.kind === 'view-rotate' && viewRotate) {
      const delta = pointerAngle(event) - viewRotate.startAngle
      setVue((current) => ({ ...current, rotation: viewRotate.startRotation + delta }))
      return
    }
    if (drag.kind === 'landmark') {
      if (!landmarkMoving && landmarkEditing) return
      const world = eventWorld(event)
      if (pointOnCurrentPlan(world) && (landmarkMoving || !landmarkEditing)) {
        setLandmarkDraft({ x: world.x, y: world.y })
      }
      return
    }
    if (Math.hypot(event.clientX - drag.sx, event.clientY - drag.sy) < 4 && drag.kind !== 'crop-handle') return
    drag.moved = true
    const world = eventWorld(event)
    if (drag.kind === 'marquee') {
      const rect = stageRef.current?.getBoundingClientRect()
      if (!rect) return
      drag.x1 = event.clientX - rect.left
      drag.y1 = event.clientY - rect.top
      setOverride({ marquee: { x0: drag.x0, y0: drag.y0, x1: drag.x1, y1: drag.y1 } })
      return
    }
    if (drag.kind === 'layer' || drag.kind === 'calage-move') {
      const delta = worldFromScreen({ x: event.clientX - drag.sx, y: event.clientY - drag.sy }, { ...screen, x: 0, y: 0 })
      if (drag.kind === 'layer') {
        drag.x = drag.origin.x + delta.x
        drag.y = drag.origin.y + delta.y
      }
      if (drag.members.length > 1 || drag.kind === 'calage-move') {
        const group = {}
        drag.members.forEach((member) => {
          group[member.id] = { x: member.x + delta.x, y: member.y + delta.y }
        })
        setOverride({ group })
      } else {
        setOverride({ id: drag.id, x: drag.x, y: drag.y })
      }
    } else if (drag.kind === 'crop-handle' && layer && drag.start) {
      const local = worldToLocal(world, layer)
      const source = sourceOf(doc, layer.source_id)
      let { x, y, w, h } = drag.start
      const right = x + w
      const bottom = y + h
      if (drag.corner.includes('w')) x = Math.max(0, Math.min(right - 1, local.x))
      if (drag.corner.includes('n')) y = Math.max(0, Math.min(bottom - 1, local.y))
      if (drag.corner.includes('e')) w = Math.max(1, Math.min(source.largeur - x, local.x - x))
      if (drag.corner.includes('s')) h = Math.max(1, Math.min(source.hauteur - y, local.y - y))
      if (drag.corner.includes('w')) w = right - x
      if (drag.corner.includes('n')) h = bottom - y
      setCropDraft({ x, y, w, h })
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
    if (!drag || drag.kind === 'split' || drag.kind === 'split-handle' || drag.kind === 'split-handle-done' || drag.kind === 'tree') return
    dragRef.current = null
    if (drag.kind === 'handle' && !drag.moved) localUndo.current.pop()
    if (drag.kind === 'marquee') {
      const xMin = Math.min(drag.x0, drag.x1)
      const xMax = Math.max(drag.x0, drag.x1)
      const yMin = Math.min(drag.y0, drag.y1)
      const yMax = Math.max(drag.y0, drag.y1)
      setOverride(null)
      if (Math.hypot(drag.x1 - drag.x0, drag.y1 - drag.y0) < 6) {
        setSelectedIds([])
        setLayerId(null)
        return
      }
      const hits = shown.filter((entry) => {
        if (entry.visible === false) return false
        const source = sourceOf(doc, entry.source_id)
        const crop = cropBox(entry, source)
        const corners = [
          localToWorld({ x: crop.x, y: crop.y }, entry),
          localToWorld({ x: crop.x + crop.w, y: crop.y }, entry),
          localToWorld({ x: crop.x + crop.w, y: crop.y + crop.h }, entry),
          localToWorld({ x: crop.x, y: crop.y + crop.h }, entry),
        ].map((point) => {
          const turned = rotate(point, screen.r)
          return { x: turned.x * screen.z + screen.x, y: turned.y * screen.z + screen.y }
        })
        const minX = Math.min(...corners.map((point) => point.x))
        const maxX = Math.max(...corners.map((point) => point.x))
        const minY = Math.min(...corners.map((point) => point.y))
        const maxY = Math.max(...corners.map((point) => point.y))
        return maxX >= xMin && minX <= xMax && maxY >= yMin && minY <= yMax
      })
      const ids = hits.map((entry) => entry.id)
      setSelectedIds(ids)
      setLayerId(ids[0] ?? null)
      return
    }
    if (drag.kind === 'landmark') {
      if (!landmarkMoving && landmarkEditing) return
      const world = eventWorld(event)
      if (pointOnCurrentPlan(world) && (landmarkMoving || !landmarkEditing)) {
        setLandmarkDraft({ x: world.x, y: world.y })
      }
      return
    }
    if (drag.kind === 'view-rotate') {
      dragRef.current = null
      return
    }
    if (drag.kind === 'click' && Math.hypot(event.clientX - drag.sx, event.clientY - drag.sy) < 6) {
      if (mode === 'select') {
        if (drag.role === 'reference') setLayerId('reference')
        else setLayerId(drag.layerId || (drag.target ? Number(drag.target) : null))
      } else if (mode === 'calage') {
        const hint = drag.layerId
          ? (shown.find((item) => item.id === drag.layerId) || referenceLayers.find((item) => item.id === drag.layerId))
          : null
        if (pickRole && hint) {
          if (pickRole === 'reference') {
            const refId = drag.role === 'reference' && plan?.kind !== 'general'
              ? (preparingAssociation ? `ref:${hint.id}` : 'reference')
              : String(hint.id)
            if (String(refId) === String(calage.mobile)) {
              setMessage('La référence et le mobile doivent être distincts.')
            } else {
              setCalage(emptyCalage(refId, calage.mobile))
              setOverride(null)
              setMessage('Référence sélectionnée.')
            }
          } else {
            if (drag.role === 'reference' && estReferenceGenerale(calage.reference)) {
              setMessage('Le Plan général ne peut pas être le document mobile.')
            } else if (String(hint.id) === String(calage.reference) || `ref:${hint.id}` === String(calage.reference)) {
              setMessage('La référence et le mobile doivent être distincts.')
            } else {
              setCalage(emptyCalage(calage.reference, String(hint.id)))
              setOverride(null)
              setMessage('Document mobile sélectionné.')
            }
          }
          setPickRole('')
          return
        }
        acceptPoint(drag.target, eventWorld(event), hint)
      }
      return
    }
    if (drag.kind === 'calage-move' && drag.moved) {
      // Déplacement provisoire uniquement — restauré à l'annulation du calage.
      setMessage('Déplacement provisoire de l’ensemble mobile. Annuler le calage pour restaurer.')
      return
    }
    if (drag.kind === 'layer' && drag.moved) {
      if (lectureSeule) {
        setOverride(null)
        return
      }
      const delta = { x: drag.x - drag.origin.x, y: drag.y - drag.origin.y }
      const members = drag.members || [{ id: drag.id, x: drag.origin.x, y: drag.origin.y }]
      const token = interactionGenRef.current
      if (preparingAssociation) {
        setAssociationPrep((current) => ({
          ...current,
          calques: (current.calques || []).map((item) => {
            const member = members.find((row) => Number(row.id) === Number(item.id))
            return member ? { ...item, x: member.x + delta.x, y: member.y + delta.y } : item
          }),
        }))
        setOverride(null)
        return
      }
      commit(async () => {
        let next = docRef.current
        for (const member of members) {
          next = await atelierPlansApi.transform(member.id, 'x', member.x + delta.x)
          next = await atelierPlansApi.transform(member.id, 'y', member.y + delta.y)
        }
        return next
      }).then(() => {
        if (interactionGenRef.current === token) setOverride(null)
      }).catch(() => {
        if (interactionGenRef.current === token) setOverride(null)
      })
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

  function splitLocal(event, svg) {
    const point = svg.createSVGPoint()
    point.x = event.clientX
    point.y = event.clientY
    const mapped = point.matrixTransform(svg.getScreenCTM().inverse())
    return { x: mapped.x, y: mapped.y }
  }

  function onSplitWheel(event, side, item) {
    event.stopPropagation()
    const box = splitBox(side, item)
    const local = splitLocal(event, event.currentTarget)
    const factor = Math.exp(event.deltaY * 0.0015)
    const width = Math.max(15, Math.min(8000, box[2] * factor))
    const ratio = width / box[2]
    const next = [local.x + (box[0] - local.x) * ratio, local.y + (box[1] - local.y) * ratio, width, box[3] * ratio]
    setCalage({ ...calage, views: { ...calage.views, [side]: { id: item.id, box: next } } })
  }

  function onSplitPointerDown(event, side, item) {
    if (event.button !== 0 && event.button !== 1) return
    const box = splitBox(side, item)
    const local = splitLocal(event, event.currentTarget)
    const handle = event.target.closest('[data-handle]')
    const panning = event.button === 1 || spacePan.current || mode === 'pan'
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
    const local = splitLocal(event, drag.svg)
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
    const local = splitLocal(event, drag.svg)
    const node = event.target.closest?.('[data-layer-id]')
    const members = drag.side === 'ref'
      ? (estReferenceGenerale(calage.reference)
        ? (identifiantCalqueReferenceHerite(calage.reference)
          ? referenceLayers.filter((item) => String(item.id) === String(identifiantCalqueReferenceHerite(calage.reference)))
          : referenceLayers)
        : ensembleMembers(drag.item, [...shown, ...referenceLayers]))
      : ensembleMembers(drag.item, shown)
    let clicked = drag.item
    if (node) {
      const found = members.find((item) => String(item.id) === String(node.dataset.layerId))
      if (found) clicked = found
    }
    const offset = { x: clicked.x - drag.item.x, y: clicked.y - drag.item.y }
    const localOnClicked = { x: local.x - offset.x, y: local.y - offset.y }
    const source = sourceOf(doc, clicked.source_id)
    const crop = cropBox(clicked, source)
    if (!insideCrop(localOnClicked, crop)) {
      setMessage('Le point est hors du recadrage.')
      return
    }
    const world = localToWorld(localOnClicked, clicked)
    const target = drag.side === 'ref'
      ? (estReferenceGenerale(calage.reference) ? calage.reference : String(clicked.id))
      : String(calage.mobile)
    const native = drag.side === 'mobile' ? localOnClicked : worldToLocal(world, mobile || clicked)
    rememberLocal()
    const placed = placeCalagePoint({ ...calage, split: true }, target, world, native, calageMeta())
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
      const members = ensembleMembers(mobile, shown)
      if (members.length > 1) {
        let working = members.map((item) => ({ ...item }))
        for (const key of ['x', 'y', 'rotation', 'scale']) {
          // Appliquer la similitude à l'ensemble solidaire comme le backend.
          const target = working.find((item) => String(item.id) === String(calage.mobile))
          const origin = { x: target.x, y: target.y, rotation: target.rotation, scale: target.scale }
          const value = result[key]
          working = working.map((item) => {
            if (key === 'x' || key === 'y') {
              const delta = value - origin[key]
              return { ...item, [key]: item[key] + delta }
            }
            if (key === 'rotation') {
              const angle = ((value - origin.rotation) * Math.PI) / 180
              const dx = item.x - origin.x
              const dy = item.y - origin.y
              return {
                ...item,
                x: origin.x + Math.cos(angle) * dx - Math.sin(angle) * dy,
                y: origin.y + Math.sin(angle) * dx + Math.cos(angle) * dy,
                rotation: item.rotation + (value - origin.rotation),
              }
            }
            const ratio = Math.max(0.01, value) / Math.max(0.01, origin.scale)
            const dx = item.x - origin.x
            const dy = item.y - origin.y
            return {
              ...item,
              x: origin.x + dx * ratio,
              y: origin.y + dy * ratio,
              scale: item.scale * ratio,
            }
          })
        }
        const group = {}
        working.forEach((item) => { group[item.id] = { x: item.x, y: item.y, rotation: item.rotation, scale: item.scale } })
        setOverride({ group })
      } else {
        setOverride({ id: Number(calage.mobile), x: result.x, y: result.y, rotation: result.rotation, scale: result.scale })
      }
      setCalage({ ...calage, result, applied: true, split: false })
      setMessage('Aperçu provisoire : vérifier le recouvrement avant de valider. Les transformations ne sont pas encore enregistrées.')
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
    const persisted = referenceCalagePersistable(calage.reference, (preparingAssociation ? associationPrep.reference : referenceLayers).map((item) => item.id))
    const referenceId = persisted.reference_id
    if (preparingAssociation) {
      const result = calage.result
      setAssociationPrep((current) => ({
        ...current,
        calques: (current.calques || []).map((item) => (
          Number(item.id) === Number(calage.mobile)
            ? { ...item, x: result.x, y: result.y, rotation: result.rotation, scale: result.scale, validated: true, locked: true }
            : item
        )),
        calages: [
          ...(current.calages || []).filter((item) => Number(item.mobile_id) !== Number(calage.mobile)),
          {
            mobile_id: Number(calage.mobile),
            reference_id: persisted.reference_id,
            reference_plan_general: persisted.reference_plan_general,
            pairs,
            x: result.x,
            y: result.y,
            rotation: result.rotation,
            scale: result.scale,
            rms: result.rms || 0,
          },
        ],
      }))
      setCalage(emptyCalage())
      setOverride(null)
      setPickRole('')
      setMode('select')
      notify('Calage provisoire enregistré dans la préparation. Valider l’association pour le conserver.')
      return
    }
    await commit(() => atelierPlansApi.calage(plan.id, { mobile_id: Number(calage.mobile), reference_id: referenceId, pairs }))
    setCalage(emptyCalage())
    setOverride(null)
    setPickRole('')
    setMode('select')
    localUndo.current = []
    localRedo.current = []
    notify('Calage validé. Retour à la sélection.')
  }

  function cancelCalage() {
    setCalage(emptyCalage())
    setOverride(null)
    setPickRole('')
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
    const croppingLayer = mode === 'crop' && ((role === 'reference' ? layerId === 'reference' : entry.id === layerId)) && cropDraft
    const clip = croppingLayer
      ? { x: 0, y: 0, w: source.largeur, h: source.hauteur }
      : (entry.crop || { x: 0, y: 0, w: source.largeur, h: source.hauteur })
    const labelBox = croppingLayer ? cropDraft : clip
    const inCalage = mode === 'calage'
    const isMobile = inCalage && String(entry.id) === String(calage.mobile)
    const isReference = inCalage && (
      (estReferenceGenerale(calage.reference) && role === 'reference' && (
        calage.reference === 'reference' || String(identifiantCalqueReferenceHerite(calage.reference)) === String(entry.id)
      ))
      || String(entry.id) === String(calage.reference)
    )
    const multi = selectedIds.includes(entry.id)
    const chosen = role === 'reference' ? layerId === 'reference' : (entry.id === layerId || multi)
    const stroke = isMobile ? '#d5a226' : isReference ? '#31865e' : (role === 'reference' ? '#31865e' : chosen ? '#003170' : '#8195ac')
    const labelScale = 1 / (Math.max(screen.z, 0.025) * Math.max(Number(entry.scale) || 1, 0.025))
    const label = `${role === 'reference' ? 'Réf. · ' : ''}${entry.nom || source.nom || ''}`
    const maxLabelWidth = Math.max(36, (labelBox.w / labelScale) - 8)
    const approxChar = 7
    const maxChars = Math.max(4, Math.floor((maxLabelWidth - 16) / approxChar))
    const shortLabel = label.length > maxChars ? `${label.slice(0, Math.max(1, maxChars - 1))}…` : label
    const labelWidth = Math.min(maxLabelWidth, Math.max(48, shortLabel.length * approxChar + 17))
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
        <image
          href={urls[entry.source_id] || urls[String(entry.source_id)]}
          width={source.largeur}
          height={source.hauteur}
          clipPath={croppingLayer ? undefined : `url(#clip-${role}-${entry.id})`}
          preserveAspectRatio="none"
          opacity={croppingLayer ? 0.35 : 1}
        />
        {croppingLayer ? (
          <g>
            <clipPath id={`crop-keep-${entry.id}`}>
              <rect x={cropDraft.x} y={cropDraft.y} width={cropDraft.w} height={cropDraft.h} />
            </clipPath>
            <image
              href={urls[entry.source_id] || urls[String(entry.source_id)]}
              width={source.largeur}
              height={source.hauteur}
              clipPath={`url(#crop-keep-${entry.id})`}
              preserveAspectRatio="none"
            />
          </g>
        ) : null}
        <rect x={labelBox.x} y={labelBox.y} width={labelBox.w} height={labelBox.h} fill="none" stroke={stroke} strokeWidth={chosen || isMobile || isReference ? 2 : 1} vectorEffect="non-scaling-stroke" pointerEvents="none" />
        {showNames ? (
          <g transform={`translate(${labelBox.x + 4 * labelScale} ${labelBox.y + 4 * labelScale}) scale(${labelScale})`} pointerEvents="none">
            <title>{label}</title>
            <rect width={labelWidth} height="21" rx="4" fill={stroke} />
            <text x="8" y="14.5" fontSize="11" fill="white" fontWeight="600">{shortLabel}</text>
          </g>
        ) : null}
        {croppingLayer ? (
          <g pointerEvents="all">
            <rect x={cropDraft.x} y={cropDraft.y} width={cropDraft.w} height={cropDraft.h} fill="#0b4b9512" stroke="#003170" strokeDasharray="6 4" strokeWidth="2" vectorEffect="non-scaling-stroke" />
            {[['nw', cropDraft.x, cropDraft.y], ['ne', cropDraft.x + cropDraft.w, cropDraft.y], ['se', cropDraft.x + cropDraft.w, cropDraft.y + cropDraft.h], ['sw', cropDraft.x, cropDraft.y + cropDraft.h]].map(([corner, x, y]) => (
              <circle key={corner} data-crop-handle={corner} cx={x} cy={y} r={5 / (screen.z * Math.max(Number(entry.scale) || 1, 0.025))} fill="white" stroke="#003170" strokeWidth="2" vectorEffect="non-scaling-stroke" />
            ))}
          </g>
        ) : null}
      </g>
    )
  }

  function marker(point, label, color, handle, side, unitPerPx = null) {
    if (!point) return null
    // Taille constante à l'écran : indépendante du zoom vue, du zoom côte à côte et de l'échelle calque.
    const scale = unitPerPx != null && unitPerPx > 0 ? unitPerPx : (1 / Math.max(screen.z, 0.025))
    return (
      <g key={`${side}-${label}`} transform={`translate(${point.x} ${point.y}) scale(${scale})`} data-handle={handle} data-side={side}>
        <circle r="7" fill="white" stroke={color} strokeWidth="2.25" />
        <text x="10" y="-10" fill={color} fontSize="13" fontWeight="700">{label}</text>
      </g>
    )
  }

  function notify(text, options = {}) {
    const value = String(text || '')
    setMessage('')
    setToast(value)
    if (toastTimer.current) window.clearTimeout(toastTimer.current)
    const delay = options.sticky ? 0 : (options.duration || 3200)
    if (!delay) return
    toastTimer.current = window.setTimeout(() => {
      setToast((current) => (current === value ? '' : current))
    }, delay)
  }

  function clearTransientFeedback() {
    setMessage('')
    setToast('')
    if (toastTimer.current) window.clearTimeout(toastTimer.current)
  }

  function liveOpacity(targetId, fallback) {
    if (opacityDraft && opacityDraft.id === targetId) return opacityDraft.value / 100
    if (override?.group?.[targetId]?.opacity != null) return override.group[targetId].opacity
    if (override && override.id === targetId && override.opacity != null) return override.opacity
    return fallback
  }

  function beginOpacityDraft(targetId, percent, kind = 'layer') {
    if (lectureSeule) return
    interactionGenRef.current += 1
    const value = Math.max(10, Math.min(100, Number(percent) || 100))
    setOpacityDraft({ id: targetId, value, kind })
    if (kind === 'reference') setOverride({ id: 'reference', opacity: value / 100 })
    else setOverride({ id: targetId, opacity: value / 100 })
  }

  function finishOpacityDraft() {
    const draft = opacityDraft
    if (!draft || lectureSeule) {
      setOpacityDraft(null)
      return
    }
    const token = interactionGenRef.current
    const value = draft.value / 100
    setOpacityDraft(null)
    const work = draft.kind === 'reference'
      ? () => atelierPlansApi.referenceView(plan.id, { visible: plan.brouillon?.ref_visible !== false, opacite: value })
      : () => atelierPlansApi.display(draft.id, { opacity: value })
    commit(work).then(() => {
      if (interactionGenRef.current === token) setOverride(null)
    }).catch(() => {
      if (interactionGenRef.current === token) setOverride(null)
    })
  }


  function openMenu(event, items) {
    event.stopPropagation()
    const rect = event.currentTarget.getBoundingClientRect()
    setMenu({ x: Math.max(8, rect.left), y: rect.bottom + 4, items })
  }

  function restoreLayers(nextLayers) {
    return commit(() => atelierPlansApi.restore(plan.id, {
      referentiel_fixe: Boolean(plan.brouillon?.referentiel_fixe),
      layers: nextLayers.map((item, index) => ({ ...item, ordre: index })),
      calages: plan.brouillon?.calages || [],
    }))
  }

  function startTreeDrag(event, entry, index, list, planItem) {
    event.preventDefault()
    event.stopPropagation()
    if (lectureSeule || preparingAssociation) return
    if (planItem.id !== plan?.id) selectPlan(planItem)
    dragRef.current = {
      kind: 'tree',
      id: entry.id,
      from: index,
      list: list.map((item) => item.id),
      planId: planItem.id,
      preview: null,
    }
    const root = event.currentTarget.closest('.layers') || event.currentTarget.parentElement
    root?.querySelectorAll('[data-tree-layer]').forEach((node) => {
      node.classList.toggle('tree-dragging', Number(node.dataset.treeLayer) === entry.id)
    })
    const move = (ev) => {
      const target = document.elementFromPoint(ev.clientX, ev.clientY)?.closest('[data-tree-layer]')
      root?.querySelectorAll('[data-tree-layer]').forEach((node) => node.classList.remove('tree-drop'))
      if (!target || Number(target.dataset.planId) !== planItem.id) return
      const to = Number(target.dataset.treeIndex)
      if (!Number.isFinite(to)) return
      target.classList.add('tree-drop')
      if (to === dragRef.current.from) return
      const next = list.slice()
      const [row] = next.splice(dragRef.current.from, 1)
      next.splice(to, 0, row)
      dragRef.current.from = to
      dragRef.current.preview = next
      root?.querySelectorAll('[data-tree-layer]').forEach((node, position) => {
        node.classList.toggle('tree-dragging', next[position]?.id === entry.id)
      })
    }
    const stop = () => {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', stop)
      root?.querySelectorAll('[data-tree-layer]').forEach((node) => {
        node.classList.remove('tree-dragging', 'tree-drop')
      })
      const preview = dragRef.current?.preview
      dragRef.current = null
      if (preview) restoreLayers(preview)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', stop)
  }

  function applyTransformField(layerIdValue, key, raw) {
    const value = Number(raw)
    if (!Number.isFinite(value)) return
    if (preparingAssociation) {
      setAssociationPrep((current) => ({
        ...current,
        calques: (current.calques || []).map((item) => (
          Number(item.id) === Number(layerIdValue) ? { ...item, [key]: value } : item
        )),
      }))
      return
    }
    commit(() => atelierPlansApi.transform(layerIdValue, key, value))
  }

  function fitView() {
    const entries = [
      ...(plan?.brouillon?.ref_visible ? referenceLayers : []),
      ...shown.filter((entry) => entry.visible),
    ]
    if (!entries.length || !doc) {
      setVue((current) => ({ ...current, zoom: 1, cx: 0, cy: 0 }))
      return
    }
    const corners = entries.flatMap((entry) => layerWorldCorners(entry, sourceOf(doc, entry.source_id)))
    setVue((current) => fitViewKeepingRotation(corners, size, current.rotation))
  }

  function startResize(side, event) {
    event.preventDefault()
    const start = event.clientX
    const name = side === 'left' ? '--left' : '--right'
    const current = parseFloat(getComputedStyle(rootRef.current).getPropertyValue(name)) || (side === 'left' ? 300 : 314)
    const move = (ev) => {
      const delta = side === 'left' ? ev.clientX - start : start - ev.clientX
      rootRef.current.style.setProperty(name, `${Math.max(220, Math.min(520, current + delta))}px`)
    }
    const stop = () => {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', stop)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', stop)
  }

  const panelMeta = {
    select: ['Propriétés', 'settings'],
    pan: ['Vue', 'hand'],
    crop: ['Recadrage', 'crop'],
    calage: ['Calage', 'calage'],
    measure: ['Mesures', 'ruler'],
    landmark: ['Repères terrain', 'coord'],
    calibrate: ['Calibration métrique', 'scale'],
  }[mode] || ['Propriétés', 'settings']
  const movable = layer ? canMove(layer, layers, fixe && plan?.kind === 'general') : false
  const zoomLabel = `${Math.round((vue.zoom || 1) * 100)} %`
  const scale = scaleMark(vue.zoom)

  // Nomenclature V18.7 : R = référence, M = mobile (pas P).
  const pairMarks = mode === 'calage' && !calage.split && mobile ? calage.pairs.flatMap((pair, index) => [
    marker(pair.a, `R${index + 1}`, '#2d8b63', String(index), 'ref'),
    marker(pair.native ? localToWorld(pair.native, mobile) : pair.b, `M${index + 1}`, '#bb8d1b', String(index), 'mobile'),
  ]) : []

  function planActions(item, espaceId = null) {
    const libreMeta = espaces.find((row) => row.id === (espaceId || doc?.espace?.id))
    const isLibrePlan = libreMode || doc?.espace?.kind === 'libre' || libreMeta?.kind === 'libre'
    const actions = [
      {
        action: 'rename',
        icon: 'edit',
        label: 'Renommer',
        run: () => {
          setMenu(null)
          if (!isLibrePlan) {
            notify('Le nom du plan se choisit à la création.')
            return
          }
          const targetId = espaceId || doc?.espace?.id
          ask('Renommer le plan libre', [{ name: 'nom', label: 'Nom du plan', value: libreMeta?.nom || doc?.espace?.nom || item.nom || '', autoComplete: 'off' }], async (values) => {
            const next = await apply(() => atelierPlansApi.renameEspace(targetId, values.nom), { preserveView: true, markPersisted: true, silent: true })
            await refreshList()
            notify('Plan renommé : ' + next.espace.nom)
          })
        },
      },
      { action: 'open', icon: 'folder', label: 'Ouvrir le plan', run: () => { setMenu(null); if (espaceId && doc?.espace?.id !== espaceId) activateLibreEspace(espaceId, item.id); else selectPlan(item) } },
      { action: 'add', icon: 'plus', label: (libreMode || doc?.espace?.kind === 'libre') ? 'Importer des plans' : 'Ajouter des calques', disabled: lectureSeule || preparingAssociation, run: () => { setMenu(null); if (lectureSeule || preparingAssociation) return; if (espaceId && doc?.espace?.id !== espaceId) activateLibreEspace(espaceId, item.id).then(() => openSourcesPicker()); else { selectPlan(item); openSourcesPicker() } } },
    ]
    if (isLibrePlan) {
      actions.push({
        action: 'close',
        icon: 'x',
        label: 'Fermer le plan',
        run: () => { setMenu(null); closeLibreEspace(espaceId || doc?.espace?.id) },
      })
      actions.push({
        action: 'delete',
        icon: 'x',
        label: 'Supprimer le plan',
        run: () => confirmDeleteLibre(espaceId || doc?.espace?.id, libreMeta?.nom || doc?.espace?.nom || item.nom, libreMeta?.calques ?? (item.brouillon?.calques || []).length),
      })
    } else {
      actions.push({
        action: 'history',
        icon: 'clock',
        label: 'Publications',
        run: () => {
          setMenu(null)
          showPublicationsHistory(item)
        },
      })
      if (item.kind === 'specifique') {
        actions.push({
          action: item.archive ? 'reactivate' : (item.publications?.length ? 'archive' : 'delete'),
          icon: 'x',
          label: item.archive ? 'Réactiver le plan' : (item.publications?.length ? 'Archiver le plan' : 'Supprimer le plan'),
          disabled: readingPublication && !item.archive,
          run: () => {
            setMenu(null)
            if (readingPublication && !item.archive) {
              notify('Consultation en lecture seule. Retournez au brouillon pour modifier.')
              return
            }
            confirmPlanSpecifiqueAction(item)
          },
        })
      }
    }
    return actions
  }

  function showPublicationsHistory(item) {
    if (consultationExclusive()) {
      refuseConsultationExclusive('Consultation historique exclusive. Revenir au brouillon avant d’ouvrir une autre publication.')
      return
    }
    const rows = item.publications || []
    if (!rows.length) {
      setInfo({ title: 'Historique des publications', text: 'Aucune publication.' })
      return
    }
    setInfo({
      title: 'Historique des publications',
      body: (
        <div className="stack">
          {rows.map((entry) => (
            <div key={entry.id} className="source-row" style={{ alignItems: 'flex-start', flexDirection: 'column', gap: 6 }}>
              <div className="row" style={{ width: '100%' }}>
                <strong>Révision {entry.numero}{entry.derniere ? ' · dernière' : ''}</strong>
                <span className="spacer" />
                <span className="muted">{formatPublicationDate(entry.created_at || entry.date)}</span>
              </div>
              <div className="row small" style={{ width: '100%' }}>
                <span className="muted">Auteur</span>
                <span className="spacer" />
                <strong>{authorLabel(entry)}</strong>
              </div>
              {entry.plan_general_numero != null ? (
                <div className="row small" style={{ width: '100%' }}>
                  <span className="muted">Révision générale associée</span>
                  <span className="spacer" />
                  <strong>Rév. {entry.plan_general_numero}</strong>
                </div>
              ) : null}
              <div className="row" style={{ width: '100%', gap: 8 }}>
                <button type="button" className="btn small" onClick={() => consultPublication(item.id, entry.id)}>Consulter</button>
                {item.archive || readingPublication ? null : (
                  <button type="button" className="btn small" onClick={() => confirmRestorePublication(item, entry)}>Restaurer</button>
                )}
              </div>
            </div>
          ))}
        </div>
      ),
    })
  }

  async function consultPublication(targetPlanId, revisionId) {
    if (consultRevisionRef.current && Number(consultRevisionRef.current.id) !== Number(revisionId)) {
      refuseConsultationExclusive('Consultation historique exclusive. Revenir au brouillon avant d’ouvrir une autre publication.')
      return
    }
    setInfo(null)
    setLoading({ message: 'Ouverture de la publication…', progress: null, blocking: true })
    try {
      const payload = await atelierPlansApi.readPublication(targetPlanId, revisionId)
      const publishedPlanId = Number(payload.plan_id || targetPlanId)
      if (associationPrepRef.current) {
        associationPrepRef.current = null
        setAssociationPrep(null)
      }
      setPlanId(publishedPlanId)
      setExpanded((current) => ({
        ...current,
        [`${doc?.espace?.id || ''}:${publishedPlanId}`]: true,
      }))
      setMode('select')
      setCalage(emptyCalage())
      setOverride(null)
      setOpacityDraft(null)
      setCropDraft(null)
      setConsultRevision(payload)
      setConsultDisplay({ layers: {}, refVisible: null })
      const first = (payload.calques || [])[0]
      setLayerId(first?.id ?? null)
      setSelectedIds(first?.id ? [first.id] : [])
      writeSession({
        espaceId: docRef.current?.espace?.id || null,
        planId: publishedPlanId,
        kind: docRef.current?.espace?.kind || null,
        affaireUid: docRef.current?.espace?.affaire_rst_id || affaireState.selected?.uid || null,
        libreMode: docRef.current?.espace?.kind === 'libre',
        openLibreIds: docRef.current?.espace?.kind === 'libre' ? openLibreIds : [],
        mode: 'select',
        vue: vueRef.current,
        layerId: first?.id ?? null,
        selectedIds: first?.id ? [first.id] : [],
        restoreOrigins,
        consult: { planId: publishedPlanId, revisionId: payload.id },
      })
      notify('Consultation — Révision ' + payload.numero + ' — Lecture seule')
    } catch (error) {
      notify(error.message || 'Consultation impossible.')
    } finally {
      setLoading(null)
    }
  }

  function exitPublicationConsult() {
    const draftPlan = docRef.current?.plans?.find((item) => Number(item.id) === Number(consultRevisionRef.current?.plan_id || planIdRef.current))
    setConsultRevision(null)
    consultRevisionRef.current = null
    setConsultDisplay({ layers: {}, refVisible: null })
    setOverride(null)
    setOpacityDraft(null)
    setMode('select')
    if (draftPlan?.id) setPlanId(draftPlan.id)
    const savedVue = draftPlan?.vue
    if (savedVue && Number(savedVue.zoom) > 0) setVue(savedVue)
    writeSession({
      espaceId: docRef.current?.espace?.id || null,
      planId: draftPlan?.id || planIdRef.current,
      kind: docRef.current?.espace?.kind || null,
      affaireUid: docRef.current?.espace?.affaire_rst_id || affaireState.selected?.uid || null,
      libreMode: docRef.current?.espace?.kind === 'libre',
      openLibreIds: docRef.current?.espace?.kind === 'libre' ? openLibreIds : [],
      mode: 'select',
      vue: savedVue || vueRef.current,
      restoreOrigins,
      consult: null,
    })
    notify(draftPlan?.archive
      ? 'Retour au brouillon. Archivé — Lecture seule. Réactiver le plan pour le modifier.'
      : 'Retour au brouillon.')
  }
  async function confirmRestorePublication(item, entry) {
    if (item.archive || readingPublication) {
      notify(item.archive ? 'Archivé — Lecture seule. Réactiver le plan pour le modifier.' : 'Consultation en lecture seule. Retournez au brouillon pour modifier.')
      return
    }
    let preview
    try {
      preview = await atelierPlansApi.previewRestorePublication(item.id, entry.id, doc?.espace?.write_version)
    } catch (error) {
      notify(error.message || 'Prévisualisation de restauration impossible.')
      return
    }
    if (preview.incompatibilites?.length) {
      setInfo({
        title: `Restaurer la révision ${entry.numero}`,
        text: `Restauration bloquée : ${preview.incompatibilites.join(' ')}`,
      })
      return
    }
    setInfo({
      title: `Restaurer la révision ${entry.numero}`,
      text: texteRestaurationPublication(preview, entry.numero),
      confirmLabel: 'Restaurer la révision',
      onConfirm: async () => {
        setLoading({ message: 'Restauration du brouillon…', progress: null, blocking: true })
        try {
          consultRevisionRef.current = null
          setConsultRevision(null)
          const next = await commit(
            () => atelierPlansApi.restorePublication(item.id, entry.id, true, preview.write_version),
          )
          const relu = await atelierPlansApi.open(next.espace.id)
          await openDoc(relu, { preserveView: true, planId: item.id, force: true, markPersisted: true })
          setRestoreOrigins((current) => ({ ...current, [item.id]: { numero: entry.numero, revisionId: entry.id } }))
          if (next?.restauration && next.restauration.snapshot_spatial === false) {
            notify(`Révision ${entry.numero} restaurée. L’état spatial historique n’avait pas été enregistré et n’a pas été restauré.`)
          } else {
            notify(`Révision ${entry.numero} restaurée dans le brouillon.`)
          }
        } catch (error) {
          notify(error.message || 'Restauration impossible.')
        } finally {
          setLoading(null)
        }
      },
    })
  }

  function cancelAssociationPrep() {
    associationPrepRef.current = null
    setAssociationPrep(null)
    setOverride(null)
    setCalage(emptyCalage())
    setMode('select')
    notify('Préparation annulée. L’état antérieur est rétabli.')
  }

  async function validateAssociationPrep() {
    const prep = associationPrepRef.current
    if (!prep) return
    const originaux = Object.fromEntries((prep.calagesOriginaux || []).map((item) => [Number(item.mobile_id), item]))
    const soumis = Object.fromEntries((prep.calages || []).map((item) => [Number(item.mobile_id), item]))
    const unresolved = (prep.calquesEtat || []).filter((item) => item.etat === 'a_verifier' || item.etat === 'incompatibilite')
    const missing = unresolved.find((item) => {
      const current = soumis[Number(item.id)]
      const original = originaux[Number(item.id)]
      if (!current) return true
      return JSON.stringify({
        x: current.x, y: current.y, rotation: current.rotation, scale: current.scale, pairs: current.pairs, reference_id: current.reference_id, reference_plan_general: current.reference_plan_general,
      }) === JSON.stringify({
        x: original?.x, y: original?.y, rotation: original?.rotation, scale: original?.scale, pairs: original?.pairs, reference_id: original?.reference_id, reference_plan_general: original?.reference_plan_general,
      })
    })
    if (missing) {
      notify(`${missing.nom} : recaler explicitement ce calque avant de valider l’association.`)
      return
    }
    try {
      const next = await commit(
        () => atelierPlansApi.validatePreparedGeneralRevision(prep.planId, {
          revision_id: prep.revisionId,
          confirm: true,
          write_version: prep.writeVersion,
          calques: (prep.calques || []).filter((layer) => !layer.reprise),
          calages: prep.calages || [],
        }),
        { allowPrep: true },
      )
      associationPrepRef.current = null
      setAssociationPrep(null)
      notify(`Association validée — Révision ${prep.numero}`)
      return next
    } catch (error) {
      notify(error.message || 'Validation de l’association impossible.')
    }
  }

  function choisirRevisionGenerale(item, ref) {
    const rows = ref.revisions || []
    setInfo({
      title: 'Changer la révision générale associée',
      body: (
        <div className="stack">
          {rows.map((entry) => (
            <button
              key={entry.id}
              type="button"
              className="btn wide"
              onClick={async () => {
                setInfo(null)
                try {
                  const preview = await atelierPlansApi.previewGeneralRevision(item.id, entry.id)
                  if (preview.incompatibilites_referentiel?.length) {
                    setInfo({
                      title: 'Association refusée',
                      text: preview.incompatibilites_referentiel.join(' '),
                    })
                    return
                  }
                  if (preview.preparation_requise) {
                    setInfo({
                      title: 'Préparer l’association',
                      text: `${(preview.recalages || []).join(' ')} La préparation affiche provisoirement le fond de la révision ${entry.numero} sans modifier l’association actuelle, le Plan général, les autres plans ni les publications. Aucun recalage automatique.`,
                      confirmLabel: 'Préparer l’association',
                      onConfirm: async () => {
                        const prepared = await atelierPlansApi.prepareGeneralRevision(item.id, entry.id)
                        setAssociationPrep({
                          planId: item.id,
                          revisionId: entry.id,
                          numero: prepared.numero,
                          lieeNumero: prepared.liee_numero,
                          reference: prepared.reference || [],
                          calques: (prepared.calques_propres || (plan?.brouillon?.calques || []).filter((layer) => !layer.reprise)).map((layer) => ({ ...layer })),
                          calages: (plan?.brouillon?.calages || prepared.calages || []).map((row) => ({ ...row })),
                          writeVersion: prepared.write_version,
                          diagnostic: prepared.diagnostic || null,
                          calquesEtat: prepared.calques_propres_etat || prepared.diagnostic?.calques_propres || [],
                          calagesOriginaux: (prepared.calages || []).map((row) => ({ ...row })),
                        })
                        notify(`Préparation de l’association — Révision ${prepared.numero}`)
                      },
                    })
                    return
                  }
                  if (!preview.compatible) {
                    setInfo({
                      title: 'Association refusée',
                      text: (preview.ecarts || []).join(' '),
                    })
                    return
                  }
                  setInfo({
                    title: 'Changer la révision générale associée',
                    text: `Les calques hérités du Plan général seront actualisés pour afficher le fond de la révision ${entry.numero}${entry.actuelle ? ' (actuellement associée)' : ''}${entry.derniere ? ' · dernière publication' : ''}. Les calques propres, leurs transformations, les coordonnées des repères, mesures et implantations restent inchangés. Aucun recalage automatique. Les autres plans et publications restent inchangés.`,
                    confirmLabel: 'Associer cette révision',
                    onConfirm: async () => {
                      await commit(() => atelierPlansApi.changeGeneralRevision(item.id, entry.id, true, doc?.espace?.write_version))
                      notify(`Révision générale ${entry.numero} associée.`)
                    },
                  })
                } catch (error) {
                  notify(error.message || 'Association impossible.')
                }
              }}
            >
              Révision {entry.numero}{entry.actuelle ? ' · actuellement associée' : ''}{entry.derniere ? ' · dernière publication' : ''}
            </button>
          ))}
        </div>
      ),
    })
  }

  async function confirmPlanSpecifiqueAction(item) {
    if (consultationExclusive()) {
      refuseConsultationExclusive()
      return
    }
    let etat
    try {
      etat = await atelierPlansApi.planState(item.id)
    } catch (error) {
      notify(error.message || 'État du plan indisponible.')
      return
    }
    if (etat.archive) {
      setInfo({
        title: 'Réactiver le plan',
        text: `Le plan « ${item.nom} » reviendra dans l’espace de travail courant. Ses publications restent inchangées.`,
        confirmLabel: 'Réactiver',
        onConfirm: async () => {
          await commit(() => atelierPlansApi.reactivatePlan(item.id, true), { allowReadOnly: true })
          notify('Plan réactivé.')
        },
      })
      return
    }
    if (etat.archivage_autorise) {
      setInfo({
        title: 'Archiver le plan',
        text: `Le plan « ${item.nom} » sera retiré de l’espace de travail courant. Ses publications et ses données seront conservées. Les repères partagés, essais, autres plans et documents sources restent inchangés.`,
        confirmLabel: 'Archiver',
        onConfirm: async () => {
          const next = await commit(() => atelierPlansApi.archivePlan(item.id, true))
          const fallback = (next?.plans || []).find((planItem) => planItem.kind === 'general')
            || (next?.plans || []).find((planItem) => !planItem.archive)
          if (fallback && planId === item.id) {
            await openDoc(next, { preserveView: true, planId: fallback.id, force: true, markPersisted: true })
          }
          notify('Plan archivé.')
        },
      })
      return
    }
    if (!etat.suppression_autorisee) {
      setInfo({
        title: 'Suppression bloquée',
        text: (etat.blocages || []).join(' ') || 'Ce plan ne peut pas être supprimé.',
      })
      return
    }
    setInfo({
      title: 'Supprimer le plan',
      text: `Le plan « ${item.nom} » n’a ni publication ni association bloquante. La suppression retire ce plan spécifique. Les repères partagés, essais, autres plans, publications et documents sources restent inchangés.`,
      confirmLabel: 'Supprimer',
      onConfirm: async () => {
        const next = await commit(() => atelierPlansApi.deletePlan(item.id, true))
        const fallback = (next?.plans || []).find((planItem) => planItem.kind === 'general')
          || (next?.plans || []).find((planItem) => !planItem.archive)
        if (fallback) {
          await openDoc(next, { preserveView: true, planId: fallback.id, force: true, markPersisted: true })
        }
        notify('Plan spécifique supprimé.')
      },
    })
  }

  async function applyOptimization(sourceIds, niveau, label) {
    if (lectureSeule) {
      notify(archivedPlan ? 'Archivé — Lecture seule. Réactiver le plan pour le modifier.' : 'Consultation en lecture seule. Retournez au brouillon pour modifier.')
      return
    }
    const ids = [...new Set((sourceIds || []).filter(Boolean))]
    if (!ids.length) {
      notify('Aucun document à optimiser.')
      return
    }
    setLoading({ message: label || 'Optimisation des documents…', progress: null, blocking: true })
    try {
      ids.forEach((id) => bustSource(id))
      const next = ids.length === 1
        ? await atelierPlansApi.setRepresentation(ids[0], niveau)
        : await atelierPlansApi.setRepresentationBatch(ids, niveau)
      await openDoc(next, { preserveView: true, markPersisted: true })
      const names = ids.map((id) => sourceOf(next, id)?.nom || `#${id}`).join(', ')
      notify(niveau === 100
        ? `Résolution originale restaurée (${ids.length} document${ids.length > 1 ? 's' : ''}).`
        : `Optimisation ${niveau} % appliquée · ${names}`)
      setLoadSummary({
        title: 'Optimisation terminée',
        items: [
          `${ids.length} document${ids.length > 1 ? 's' : ''} traité${ids.length > 1 ? 's' : ''}.`,
          niveau === 100 ? 'Résolution originale.' : `Niveau ${niveau} %.`,
          'Originaux, calages et coordonnées natives conservés.',
        ],
      })
    } catch (error) {
      notify(error.message || 'Optimisation impossible.')
    } finally {
      setLoading(null)
    }
  }

  function layerActions(entry, index, list) {
    if (lectureSeule) return []
    if (preparingAssociation) {
      return [
        { action: 'calage', icon: 'calage', label: entry.validated ? 'Recaler' : 'Caler', run: () => { setMenu(null); setLayerId(entry.id); enterMode('calage') } },
      ]
    }
    return [
      { action: 'rename', icon: 'edit', label: 'Renommer', run: () => { setMenu(null); ask('Renommer le calque', [{ name: 'nom', label: 'Nom', value: entry.nom }], (values) => commit(() => atelierPlansApi.renameLayer(entry.id, values.nom))) } },
      { action: 'up', icon: 'up', label: 'Monter', disabled: index === 0, run: () => { setMenu(null); const next = list.slice(); const [row] = next.splice(index, 1); next.splice(index - 1, 0, row); restoreLayers(next) } },
      { action: 'down', icon: 'down', label: 'Descendre', disabled: index === list.length - 1, run: () => { setMenu(null); const next = list.slice(); const [row] = next.splice(index, 1); next.splice(index + 1, 0, row); restoreLayers(next) } },
      { action: 'crop', icon: 'crop', label: 'Recadrer', run: () => { setMenu(null); setLayerId(entry.id); enterMode('crop') } },
      { action: 'calage', icon: 'calage', label: entry.validated ? 'Recaler' : 'Caler', run: () => { setMenu(null); setLayerId(entry.id); enterMode('calage') } },
      { action: 'uncalage', icon: 'x', label: 'Supprimer le calage', disabled: !entry.validated, run: () => {
        setMenu(null)
        setInfo({
          title: 'Supprimer le calage',
          text: 'La liaison spatiale sera retirée. Le document source et ses calques restent présents. Les documents dépendants du même ensemble peuvent perdre leur cohérence.',
          confirmLabel: 'Supprimer le calage',
          onConfirm: async () => {
            await commit(() => atelierPlansApi.removeCalage(plan.id, entry.id))
            setLayerId(entry.id)
            setSelectedIds([entry.id])
            setMode('select')
            setCalage(emptyCalage())
            setOverride(null)
          },
        })
      } },
      { action: 'reset', icon: 'fit', label: 'Réinitialiser les transformations', disabled: entry.validated && (fixe || entry.ancre), run: () => {
        setMenu(null)
        commit(() => atelierPlansApi.resetTransform(entry.id))
      } },
      { action: 'remove', icon: 'trash', label: 'Retirer du plan', run: () => { setMenu(null); restoreLayers(list.filter((row) => row.id !== entry.id)) } },
    ]
  }

  async function exportLibrePlan() {
    if (!doc || doc.espace?.kind !== 'libre') {
      notify('Ouvrir un plan libre avant d’exporter.')
      return
    }
    clearTransientFeedback()
    const defaultName = `${doc.espace.nom || 'plan-libre'}.json`
    let handle = null
    try {
      if (typeof window.showSaveFilePicker === 'function') {
        handle = await window.showSaveFilePicker({
          suggestedName: defaultName,
          types: [{ description: 'Projet RaLab JSON', accept: { 'application/json': ['.json'] } }],
        })
      }
    } catch (error) {
      if (error?.name === 'AbortError') return
      handle = null
    }
    setLoading({ message: 'Exportation du plan en cours…', progress: null, blocking: true })
    try {
      const blob = await atelierPlansApi.exportProjectBlob(doc.espace.id)
      if (handle) {
        const writable = await handle.createWritable()
        await writable.write(blob)
        await writable.close()
        notify(`Exportation terminée — ${handle.name || defaultName}`)
      } else {
        const url = URL.createObjectURL(blob)
        const link = document.createElement('a')
        link.href = url
        link.download = defaultName
        link.click()
        URL.revokeObjectURL(url)
        notify(`Exportation terminée — ${defaultName}`)
      }
    } catch (error) {
      if (error?.name === 'AbortError') return
      notify(error.message || 'Exportation impossible.')
    } finally {
      setLoading(null)
    }
  }

  async function importJsonFile(file) {
    if (lectureSeule) {
      notify(archivedPlan ? 'Archivé — Lecture seule. Réactiver le plan pour le modifier.' : 'Consultation en lecture seule. Retournez au brouillon pour modifier.')
      return
    }
    const previousDoc = doc
    const previousPlanId = planId
    const previousLibreIds = [...openLibreIds]
    try {
      clearTransientFeedback()
      setLoading({ message: 'Analyse du fichier JSON…', progress: null, blocking: true })
      const text = await file.text()
      const document = JSON.parse(text)
      setLoading(null)
      if (document?.schema !== 'ralab5-implantation' || !document?.current) {
        notify('Format de projet incompatible.')
        return
      }
      const assets = document.current.assets || {}
      const layersJson = document.current.plans?.[0]?.layers || []
      const defaultName = String(document.current.workspaceName || file.name.replace(/\.json$/i, '') || 'Plan libre').trim()

      const buildInternalConflicts = (renames = {}) => {
        const fields = []
        const seenAssets = new Map()
        Object.entries(assets).forEach(([key, asset]) => {
          const name = String(renames[key] || asset.name || '').trim()
          const low = name.toLowerCase()
          if (!name) {
            fields.push({ name: key, label: `Source « ${asset.name || key} » — nom manquant`, value: name })
            return
          }
          if (seenAssets.has(low)) {
            fields.push({ name: key, label: `Source en doublon dans le fichier — « ${name} »`, value: name })
            const previous = seenAssets.get(low)
            if (!fields.some((field) => field.name === previous)) {
              fields.unshift({
                name: previous,
                label: `Source en doublon dans le fichier — « ${assets[previous]?.name || previous} »`,
                value: String(renames[previous] || assets[previous]?.name || ''),
              })
            }
          }
          seenAssets.set(low, key)
        })
        const seenLayers = new Map()
        layersJson.forEach((layer) => {
          const key = String(layer.id || '')
          if (!key) return
          const name = String(renames[key] || layer.name || assets[layer.source]?.name || '').trim()
          const low = name.toLowerCase()
          if (!name) {
            fields.push({ name: key, label: `Calque « ${layer.name || key} » — nom manquant`, value: '' })
            return
          }
          if (seenLayers.has(low)) {
            fields.push({ name: key, label: `Calque en doublon dans le fichier — « ${name} »`, value: name })
          }
          seenLayers.set(low, key)
        })
        return fields
      }

      const runImport = async (workspaceName, renames = {}) => {
        const payload = structuredClone(document)
        payload.current.workspaceName = String(workspaceName || '').trim()
        setLoading({ message: 'Importation du plan…', progress: null, blocking: true })
        try {
          const next = await atelierPlansApi.importProject(payload, renames)
          await openDoc(next, {
            preserveView: false,
            track: { message: 'Ouverture du plan importé…' },
            markPersisted: true,
            force: true,
          })
          setDirty(false)
          setSaved(true)
          await refreshList()
          clearTransientFeedback()
          notify(`Plan importé : ${next.espace?.nom || workspaceName}`)
          setDialog(null)
          return next
        } catch (error) {
          setLoading(null)
          if (previousDoc) {
            await openDoc(previousDoc, { preserveView: true, planId: previousPlanId, force: true, markPersisted: true })
            setOpenLibreIds(previousLibreIds)
          }
          throw error
        } finally {
          setLoading(null)
        }
      }

      const openImportDialog = (workspaceName, renames = {}, errorText = '', focus = 'nom') => {
        const conflicts = buildInternalConflicts(renames)
        const fields = [
          { name: 'nom', label: 'Nom du plan libre', value: workspaceName, autoComplete: 'off' },
          ...conflicts.map((field) => ({ ...field, autoComplete: 'off' })),
        ]
        ask(
          conflicts.length ? 'Corriger les conflits du fichier JSON' : 'Importer un plan libre',
          fields,
          async (values) => {
            const nextName = String(values.nom || '').trim()
            const nextRenames = { ...renames }
            Object.keys(values).forEach((key) => {
              if (key === 'nom') return
              nextRenames[key] = String(values[key] || '').trim()
            })
            const remaining = buildInternalConflicts(nextRenames)
            if (remaining.length) {
              const err = new Error('Corriger les noms en doublon dans le fichier avant d’importer.')
              err.status = 409
              err.code = 'nom_source'
              err._importFields = { workspaceName: nextName, renames: nextRenames }
              throw err
            }
            try {
              await runImport(nextName, nextRenames)
            } catch (error) {
              if (error.status === 409 && (error.code === 'nom_espace' || /plan nommé/i.test(error.message || ''))) {
                error._importFields = { workspaceName: nextName, renames: nextRenames }
                error._field = 'nom'
                throw error
              }
              if (error.status === 409 && (error.code === 'nom_source' || error.code === 'nom_calque')) {
                error._importFields = { workspaceName: nextName, renames: nextRenames }
                throw error
              }
              notify(error.message || 'Importation impossible.')
              throw error
            }
          },
          { deferClose: true },
        )
        if (errorText) {
          setDialog((current) => (
            current
              ? {
                  ...current,
                  error: '',
                  fieldErrors: focus === 'nom' ? { nom: errorText } : { [focus]: errorText },
                }
              : current
          ))
        }
      }

      pendingImportRef.current = { openImportDialog }
      openImportDialog(defaultName, {})
    } catch (error) {
      setLoading(null)
      notify(error?.message || 'Fichier JSON illisible.')
    }
  }

  function openImportDialogRetry(workspaceName, renames, errorText, focus = 'nom') {
    const pending = pendingImportRef.current
    if (!pending?.openImportDialog) {
      notify(errorText || 'Importation impossible.')
      return
    }
    pending.openImportDialog(workspaceName, renames || {}, errorText || '', focus)
  }

  const libreTreeDocs = (libreMode || doc?.espace?.kind === 'libre')
    ? openLibreIds.map((id) => libreDocsRef.current[id]).filter((workspace) => workspace?.espace)
    : []
  const treePlans = (libreMode || doc?.espace?.kind === 'libre')
    ? (libreTreeDocs.length
      ? libreTreeDocs.flatMap((workspace) => (workspace.plans || []).map((item) => ({ item, workspace })))
      : [])
    : (doc?.espace ? (doc.plans || []).filter((item) => !item.archive).map((item) => ({ item, workspace: doc })) : [])

  const tree = treePlans.length ? treePlans.map(({ item, workspace }) => {
    const open = expanded[`${workspace.espace.id}:${item.id}`] !== false
    const consultingThis = readingPublication && Number(consultRevision.plan_id) === Number(item.id)
    const active = workspace.espace.id === doc?.espace?.id && (
      consultingThis || (!readingPublication && item.id === plan?.id)
    )
    const own = visualLayers(
      consultingThis
        ? (consultRevision.calques || []).map((layer) => (
          consultDisplay.layers[layer.id] === undefined ? layer : { ...layer, visible: consultDisplay.layers[layer.id] }
        ))
        : (preparingAssociation && item.id === plan?.id
          ? (associationPrep.calques || []).filter((layer) => !layer.reprise)
          : (item.brouillon?.calques || [])),
    )
    const displayName = workspace.espace.kind === 'libre'
      ? (workspace.espace.nom || item.nom)
      : item.nom
    return (
      <div key={`${workspace.espace.id}-${item.id}`} className={`tree-node${active ? ' active' : ''}`}>
        <div className="plan-row" onClick={() => {
          if (readingPublication && Number(item.id) !== Number(consultRevision.plan_id)) {
            refuseConsultationExclusive()
            return
          }
          if (workspace.espace.kind === 'libre' && workspace.espace.id !== doc?.espace?.id) activateLibreEspace(workspace.espace.id, item.id)
          else selectPlan(item)
        }}>
          <button type="button" className="iconbtn" title={open ? 'Replier' : 'Déplier'} onClick={(event) => { event.stopPropagation(); setExpanded((current) => ({ ...current, [`${workspace.espace.id}:${item.id}`]: !open })) }}><Icon name={open ? 'chevron-down' : 'chevron-right'} /></button>
          <span className="plan-symbol"><Icon name={workspace.espace.kind === 'libre' ? 'folder' : (item.kind === 'general' ? 'map' : 'folder')} /></span>
          <span className="plan-title ell" title={displayName}>{displayName}</span>
          <span className="count">{own.length}</span>
          <button type="button" className="iconbtn" title="Actions du plan" onClick={(event) => openMenu(event, planActions(item, workspace.espace.id))}><Icon name="more" /></button>
        </div>
        {open && (
          <div className="children">
            {workspace.espace.kind !== 'libre' && item.kind !== 'general' && (
              <div className={`layer ref${active && layerId === 'reference' ? ' selected' : ''}${(!readingPublication && item.brouillon?.ref_visible === false) || (consultingThis && consultDisplay.refVisible === false) ? ' hidden' : ''}`} onClick={() => { if (!active) selectPlan(item); if (readingPublication && Number(item.id) !== Number(consultRevision.plan_id)) return; setLayerId('reference'); setMode('select') }}>
                <button type="button" className="iconbtn" title="Afficher / masquer la référence" disabled={lectureSeule && !readingPublication} onClick={(event) => { event.stopPropagation(); if (consultingThis) { setConsultDisplay((current) => ({ ...current, refVisible: current.refVisible === false ? true : false })); return } if (!lectureSeule) commit(() => atelierPlansApi.referenceView(item.id, { visible: item.brouillon?.ref_visible === false, opacite: item.brouillon?.ref_opacite ?? 1 })) }}><Icon name={((consultingThis && consultDisplay.refVisible === false) || (!readingPublication && item.brouillon?.ref_visible === false)) ? 'eye-off' : 'eye'} /></button>
                <span className="layer-details"><div className="layer-name">Plan général — Référence liée</div><div className="layer-sub"><Icon name="link" /> {consultingThis && consultRevision.plan_general_numero != null ? (`Publication · Rév. ${consultRevision.plan_general_numero}`) : (preparingAssociation && item.id === plan?.id ? (`Révision cible · Rév. ${associationPrep.numero}`) : 'Présentation locale')}</div></span>
                <span title="Géométrie protégée" className="muted"><Icon name="lock" /></span>
              </div>
            )}
            {preparingAssociation && item.id === plan?.id ? (associationPrep.reference || []).map((entry) => (
              <div
                key={`prep-ref-${entry.id}`}
                className={`layer ref${mode === 'calage' && String(calage.reference) === `ref:${entry.id}` ? ' selected' : ''}`}
                title={entry.nom}
                onClick={() => {
                  setLayerId('reference')
                  if (mode === 'calage') {
                    setCalage(emptyCalage(`ref:${entry.id}`, calage.mobile))
                    setOverride(null)
                  }
                }}
              >
                <span className="layer-details">
                  <div className="layer-name ell">{entry.nom}</div>
                  <div className="layer-sub"><Icon name="lock" /> Calque fixe · révision cible {associationPrep.numero}</div>
                </span>
              </div>
            )) : null}
            {own.map((entry, index) => (
              <div
                key={entry.id}
                data-tree-layer={entry.id}
                data-tree-index={index}
                data-plan-id={item.id}
                className={`layer${active && (entry.id === layerId || selectedIds.includes(entry.id)) ? ' selected' : ''}${entry.visible === false ? ' hidden' : ''}`}
                title={entry.nom}
                onClick={(event) => {
                  if (workspace.espace.kind === 'libre' && workspace.espace.id !== doc?.espace?.id) {
                    activateLibreEspace(workspace.espace.id, item.id).then(() => {
                      setLayerId(entry.id)
                      setSelectedIds([entry.id])
                      setMode('select')
                    })
                    return
                  }
                  if (!active) selectPlan(item)
                  if (event.ctrlKey || event.metaKey) {
                    setLayerId(entry.id)
                    setSelectedIds((current) => current.includes(entry.id) ? current.filter((id) => id !== entry.id) : [...current, entry.id])
                  } else if (event.shiftKey && layerId != null) {
                    setSelectedIds(shiftSelectRange(own, layerId, entry.id))
                    setLayerId(entry.id)
                  } else {
                    setLayerId(entry.id)
                    setSelectedIds([entry.id])
                  }
                  setMode('select')
                }}
              >
                <button type="button" className="iconbtn" title="Visibilité" disabled={(!readingPublication && lectureSeule) || !active} onClick={(event) => { event.stopPropagation(); if (!active) return; if (readingPublication) { setConsultDisplay((current) => ({ ...current, layers: { ...current.layers, [entry.id]: entry.visible === false } })); return } if (!lectureSeule) commit(() => atelierPlansApi.display(entry.id, { visible: entry.visible === false })) }}><Icon name={entry.visible === false ? 'eye-off' : 'eye'} /></button>
                <span className="layer-details">
                  <div className="layer-name ell">{entry.nom}</div>
                  <div className="layer-sub"><span className="dot" style={{ color: entry.validated ? '#2a9367' : '#bd8b26' }} />{entry.validated ? (entry.origin ? 'Origine' : 'Calé') : 'À caler'}</div>
                </span>
                <button type="button" className="iconbtn" title={entry.validated ? 'Transformation protégée' : entry.locked ? 'Déverrouiller' : 'Verrouiller'} disabled={lectureSeule || preparingAssociation || entry.validated || !active} onClick={(event) => { event.stopPropagation(); restoreLayers(own.map((row) => row.id === entry.id ? { ...row, locked: !row.locked } : row)) }}><Icon name={entry.locked || entry.validated ? 'lock' : 'unlock'} /></button>
                <span className="drag" title="Glisser pour réordonner" onPointerDown={(event) => { if (active) startTreeDrag(event, entry, index, own, item) }}><Icon name="grip" /></span>
                <button type="button" className="iconbtn" title="Actions du calque" onClick={(event) => { if (!active) return; setLayerId(entry.id); openMenu(event, layerActions(entry, index, own)) }}><Icon name="more" /></button>
              </div>
            ))}
            {!own.length && (workspace.espace.kind === 'libre' || item.kind === 'general') ? <div className="tree-empty">Importer le premier document.</div> : null}
            {active && !lectureSeule && !preparingAssociation ? <button type="button" className="add-layer" onClick={() => openSourcesPicker()}><Icon name="plus" /> {(libreMode || workspace.espace.kind === 'libre') ? 'Importer des plans' : 'Ajouter des calques'}</button> : null}
          </div>
        )}
      </div>
    )
  }) : <div className="tree-empty">{(libreMode || doc) ? 'Créer ou ouvrir un plan.' : 'Sélectionner une affaire ou ouvrir l’implantation libre.'}</div>

  const multiSelected = mode === 'select' && !lectureSeule && selectedIds.length > 1
  const diagnosticPrep = associationPrep?.diagnostic || {}
  const etatsPrep = associationPrep?.calquesEtat || diagnosticPrep.calques_propres || []
  const prepBanner = preparingAssociation ? (
    <div className="intro prep-banner">
      <strong>Préparation de l’association — Révision {associationPrep.numero}</strong>
      <div className="name">Révision actuellement associée : {associationPrep.lieeNumero ?? '—'}</div>
      <p className="help">Le fond cible est affiché provisoirement. Recaler explicitement les calques propres si nécessaire. Aucune association définitive avant validation.</p>
      {(diagnosticPrep.modifications || []).length ? (
        <div className="stack">
          {(diagnosticPrep.modifications || []).map((text) => <p key={text} className="help">{text}</p>)}
        </div>
      ) : null}
      <div className="row">
        <button type="button" className="btn" onClick={cancelAssociationPrep}>Annuler</button>
        <button type="button" className="btn primary" onClick={validateAssociationPrep}>Valider l’association</button>
      </div>
    </div>
  ) : null
  const panelInner = preparingAssociation && mode !== 'calage' && mode !== 'pan' ? (
    <>
      <section className="section"><h3>Diagnostic de l’association</h3>
        {(diagnosticPrep.consequences || []).map((text) => <p key={text} className="help">{text}</p>)}
        {(diagnosticPrep.verifications || []).map((text) => <p key={text} className="help">{text}</p>)}
        {diagnosticPrep.referentiel_garanti === false ? <div className="notice warn">La cohérence du référentiel spatial ne peut pas être garantie.</div> : null}
      </section>
      <section className="section"><h3>Calques propres</h3>
        {etatsPrep.map((item) => (
          <div key={item.id} className="row small">
            <span className="muted">{item.nom}</span>
            <span className="spacer" />
            <strong>{item.libelle}</strong>
          </div>
        ))}
      </section>
      {layer ? (
        <section className="section"><h3>Calque en préparation</h3>
          <div className="row small"><span className="muted">Nom</span><span className="spacer" /><strong>{layer.nom}</strong></div>
          <div className="row small"><span className="muted">État</span><span className="spacer" /><strong>{etatsPrep.find((item) => Number(item.id) === Number(layer.id))?.libelle || (layer.validated ? 'Calé' : 'À caler')}</strong></div>
          <div className="row small"><span className="muted">Transformation</span><span className="spacer" /><strong>x {displayNumber(layer.x)} · y {displayNumber(layer.y)}</strong></div>
          <button type="button" className="btn wide" onClick={() => enterMode('calage')}>{layer.validated ? 'Recaler le document' : 'Caler le document'}</button>
        </section>
      ) : <p className="help">Sélectionner un calque propre pour vérifier le calage.</p>}
    </>
  ) : readingPublication ? (
    <>
      <div className="intro consult-banner">
        <strong>Consultation — Révision {consultRevision.numero}</strong>
        <div className="name">{consultRevision.plan_nom || plan?.nom || 'Plan'}</div>
        <span className="tag warn">Lecture seule</span>
      </div>
      <section className="section"><h3>Publication</h3>
        <div className="row small"><span className="muted">Date</span><span className="spacer" /><strong>{formatPublicationDate(consultRevision.created_at)}</strong></div>
        <div className="row small"><span className="muted">Auteur</span><span className="spacer" /><strong>{authorLabel(consultRevision)}</strong></div>
        {consultRevision.plan_general_numero != null ? (
          <div className="row small"><span className="muted">Révision générale associée</span><span className="spacer" /><strong>Rév. {consultRevision.plan_general_numero}</strong></div>
        ) : null}
        <div className="row small"><span className="muted">Calques</span><span className="spacer" /><strong>{(consultRevision.calques || []).length}</strong></div>
        <p className="help">Navigation autorisée. Aucune modification de la publication ni du brouillon.</p>
        <button type="button" className="btn primary wide" onClick={exitPublicationConsult}>Retour au brouillon</button>
      </section>
      {landmarkSelected ? (
        <section className="section"><h3>Repère consulté</h3>
          <div className="row small"><span className="muted">Identification</span><span className="spacer" /><strong>{landmarkSelected.nom}</strong></div>
          <div className="row small"><span className="muted">Position</span><span className="spacer" /><strong>{Number(landmarkSelected.x).toFixed(1)} · {Number(landmarkSelected.y).toFixed(1)}</strong></div>
        </section>
      ) : null}
      {layer ? (
        <section className="section"><h3>Calque consulté</h3>
          <div className="row small"><span className="muted">Nom</span><span className="spacer" /><strong>{layer.nom}</strong></div>
          <div className="row small"><span className="muted">Opacité</span><span className="spacer" /><strong>{Math.round((layer.opacity ?? 1) * 100)} %</strong></div>
          <div className="row small"><span className="muted">Transformation</span><span className="spacer" /><strong>x {displayNumber(layer.x)} · y {displayNumber(layer.y)}</strong></div>
          <div className="row small"><span className="muted">Rotation / échelle</span><span className="spacer" /><strong>{displayNumber(layer.rotation)}° · {displayNumber(layer.scale, 4)}</strong></div>
          <div className="row small"><span className="muted">Recadrage</span><span className="spacer" /><strong>{layer.crop ? 'Recadré' : 'Image entière'}</strong></div>
          <div className="row small"><span className="muted">Calage</span><span className="spacer" /><strong>{layer.validated ? 'Calé' : 'Non calé'}</strong></div>
        </section>
      ) : (
        <section className="section"><h3>Composition publiée</h3>
          {(consultRevision.calques || []).map((entry) => (
            <div key={entry.id} className="source-row">
              <span className="source-name">{entry.nom}</span>
              <span className="muted">x {displayNumber(entry.x)} · y {displayNumber(entry.y)}</span>
              {entry.validated ? <span className="tag ok">Calé</span> : <span className="tag warn">Non calé</span>}
            </div>
          ))}
        </section>
      )}
    </>
  ) : multiSelected ? (
    <>
      <div className="intro"><strong>Sélection multiple</strong><div className="name">{selectedIds.length} calques sélectionnés</div><span className="tag blue">Plan actif</span></div>
      <section className="section"><h3>Opérations communes</h3>
        <div className="field"><label>Résolution de travail</label>
          <select value={planOptLevel} onChange={(event) => setPlanOptLevel(Number(event.target.value))}>
            <option value={100}>Originale</option>
            <option value={75}>75 %</option>
            <option value={50}>50 %</option>
            <option value={25}>25 %</option>
          </select>
        </div>
        <button type="button" className="btn wide" onClick={() => applyOptimization(selectedIds.map((id) => layers.find((row) => row.id === id)?.source_id).filter(Boolean), planOptLevel, 'Optimisation des calques sélectionnés…')}>Appliquer aux calques sélectionnés ({selectedIds.length})</button>
        <p className="help">Les valeurs individuelles (position, rotation, échelle, opacité) ne sont pas représentées ici lorsqu’elles diffèrent entre calques.</p>
      </section>
    </>
  ) : mode === 'select' && !plan && (libreMode || doc?.espace?.kind === 'libre') ? (
    <div className="empty">Aucun plan libre ouvert. Ouvrir un plan depuis le catalogue ou en créer un nouveau.</div>
  ) : mode === 'select' && layerId === 'reference' ? (
    <>
      <div className="intro"><strong>Plan général</strong><div className="name">Référence spatiale partagée</div><span className="tag blue">Géométrie protégée</span></div>
      <section className="section"><h3>Présentation locale</h3>
        <label className="row"><input className="check" type="checkbox" disabled={lectureSeule} checked={plan?.brouillon?.ref_visible !== false} onChange={(event) => commit(() => atelierPlansApi.referenceView(plan.id, { visible: event.target.checked, opacite: plan.brouillon?.ref_opacite ?? 1 }))} /> Afficher le plan général</label>
        <div className="field"><label>Opacité {Math.round((opacityDraft?.kind === 'reference' ? opacityDraft.value / 100 : liveOpacity('reference', plan?.brouillon?.ref_opacite ?? 1)) * 100)} %</label><input className="range" type="range" min="10" max="100" disabled={lectureSeule} value={Math.round((opacityDraft?.kind === 'reference' ? opacityDraft.value / 100 : liveOpacity('reference', plan?.brouillon?.ref_opacite ?? 1)) * 100)} onChange={(event) => beginOpacityDraft('reference', event.target.value, 'reference')} onPointerUp={finishOpacityDraft} onPointerCancel={finishOpacityDraft} onBlur={finishOpacityDraft} /></div>
        <p className="help">Ces réglages ne modifient que l’affichage dans ce plan.</p>
      </section>
      <section className="section"><h3>Référentiel</h3><div className="notice"><Icon name="lock" /> La position, la rotation et l’échelle de la référence ne sont pas modifiables depuis ce plan.</div></section>
    </>
  ) : mode === 'select' && layer ? (
    <>
      <div className="intro"><strong>{layer.nom}</strong><div className="name">{sourceOf(doc, layer.source_id)?.nom || layer.nom}</div><span className={`tag ${layer.validated ? 'ok' : 'warn'}`}>{layer.validated ? 'Transformation protégée' : layer.locked ? 'Verrouillé' : 'À caler'}</span></div>
      <section className="section"><h3>Affichage</h3>
        <label className="row"><input className="check" type="checkbox" disabled={lectureSeule} checked={layer.visible !== false} onChange={(event) => commit(() => atelierPlansApi.display(layer.id, { visible: event.target.checked }))} /> Calque visible</label>
        <div className="field"><label>Opacité {Math.round(liveOpacity(layer.id, layer.opacity ?? 1) * 100)} %</label><input className="range" type="range" min="10" max="100" disabled={lectureSeule} value={Math.round(liveOpacity(layer.id, layer.opacity ?? 1) * 100)} onChange={(event) => beginOpacityDraft(layer.id, event.target.value, 'layer')} onPointerUp={finishOpacityDraft} onPointerCancel={finishOpacityDraft} onBlur={finishOpacityDraft} /></div>
      </section>
      <section className="section"><h3>Transformation</h3>
        <div className="fields">
          {[['Translation X', 'x'], ['Translation Y', 'y'], ['Rotation (°)', 'rotation'], ['Échelle', 'scale']].map(([label, key]) => {
            const live = override?.group?.[layer.id]?.[key] ?? (override && override.id === layer.id ? override[key] : null)
            const shownValue = live != null ? live : layer[key]
            return (
              <div className="field" key={key}>
                <label>{label}</label>
                <input
                  disabled={!movable || lectureSeule}
                  defaultValue={displayNumber(shownValue, key === 'scale' ? 4 : 2)}
                  key={`${layer.id}-${key}-${displayNumber(shownValue, key === 'scale' ? 4 : 2)}`}
                  step={key === 'scale' ? '0.01' : 'any'}
                  onBlur={(event) => applyTransformField(layer.id, key, event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter') {
                      event.preventDefault()
                      event.currentTarget.blur()
                    }
                  }}
                />
              </div>
            )
          })}
        </div>
        <p className="help">{movable ? 'Glisser le calque directement sur le plan pour le déplacer. Ajustement provisoire avant le calage.' : 'La transformation validée est protégée. Le recadrage reste indépendant.'}</p>
        {lectureSeule ? null : <button type="button" className="btn wide" onClick={() => { setMode('calage'); enterMode('calage') }}>{layer.validated ? 'Recaler le document' : 'Caler le document'}</button>}
        {!lectureSeule && layer.validated ? <button type="button" className="btn wide" onClick={() => setInfo({
          title: 'Supprimer le calage',
          text: 'Retire la liaison spatiale sans supprimer le document source.',
          confirmLabel: 'Supprimer le calage',
          onConfirm: async () => {
            const id = layer.id
            await commit(() => atelierPlansApi.removeCalage(plan.id, id))
            setLayerId(id)
            setSelectedIds([id])
            setMode('select')
            setCalage(emptyCalage())
            setOverride(null)
          },
        })}>Supprimer le calage</button> : null}
        {lectureSeule ? null : <button
          type="button"
          className="btn wide"
          disabled={layer.validated && (fixe || layer.ancre)}
          title={layer.validated && (fixe || layer.ancre) ? 'Transformations protégées par le référentiel fixé ou une ancre.' : 'Réinitialiser translation, rotation et échelle.'}
          onClick={() => commit(() => atelierPlansApi.resetTransform(layer.id))}
        >Réinitialiser les transformations</button>}
        {!lectureSeule && plan?.kind === 'general' && !layers.some((entry) => entry.validated) ? <button type="button" className="btn wide" onClick={() => commit(() => atelierPlansApi.fix(plan.id))}>Valider comme origine</button> : null}
        {(() => {
          const pending = layers.filter((entry) => !entry.validated).length
          const canFix = plan?.kind === 'general' && layer.validated && !plan.brouillon?.referentiel_fixe && pending === 0
          const why = pending > 0
            ? `${pending} document${pending > 1 ? 's' : ''} reste${pending > 1 ? 'nt' : ''} à caler.`
            : (!layer.validated ? 'Valider au moins un calage avant de fixer.' : (plan.brouillon?.referentiel_fixe ? 'Référentiel déjà fixé.' : ''))
          return !lectureSeule && plan?.kind === 'general' && !plan.brouillon?.referentiel_fixe ? (
            <button type="button" className="btn wide" disabled={!canFix} title={canFix ? 'Fixer la position du Plan général.' : why} onClick={() => commit(() => atelierPlansApi.fix(plan.id))}>Fixer le référentiel</button>
          ) : null
        })()}
      </section>
      <section className="section"><h3>Recadrage</h3>
        <div className="row"><span className="muted">État</span><span className="spacer" /><strong>{layer.crop ? 'Recadré' : 'Image entière'}</strong></div>
        {lectureSeule ? null : <button type="button" className="btn wide" onClick={() => enterMode('crop')}>Recadrer</button>}
        {lectureSeule ? null : <button type="button" className="btn wide" onClick={() => {
          const source = sourceOf(doc, layer.source_id)
          commit(() => atelierPlansApi.crop(layer.id, { x: 0, y: 0, w: source?.largeur || 1, h: source?.hauteur || 1 }))
        }}>Récupérer l’image entière</button>}
      </section>
      <section className="section"><h3>Document source</h3>
        {(() => {
          const source = sourceOf(doc, layer.source_id)
          const rep = source?.representation || {}
          const niveau = Number(rep.niveau || 100)
          return (
            <>
              <div className="row small"><span className="muted">Support</span><span className="spacer" />Image</div>
              <div className="row small"><span className="muted">Résolution originale</span><span className="spacer" />{source?.largeur || '—'} × {source?.hauteur || '—'} px</div>
              <div className="row small"><span className="muted">Résolution de travail</span><span className="spacer" />{rep.largeur || source?.largeur || '—'} × {rep.hauteur || source?.hauteur || '—'} px</div>
              <div className="row small"><span className="muted">Fichier original</span><span className="spacer" />{source?.octets != null ? `${Math.round(source.octets / 1024)} Ko` : '—'}</div>
              <div className="row small"><span className="muted">Représentation</span><span className="spacer" />{rep.octets != null ? `${Math.round(rep.octets / 1024)} Ko` : (niveau === 100 ? 'Originale' : `${niveau} %`)}</div>
              <div className="field"><label>Optimisation (dimensions)</label>
                <select
                  value={niveau}
                  disabled={lectureSeule}
                  onChange={async (event) => {
                    const value = Number(event.target.value)
                    setLoading({ message: 'Optimisation du document…', progress: null, blocking: true })
                    try {
                      bustSource(layer.source_id)
                      const next = await atelierPlansApi.setRepresentation(layer.source_id, value)
                      await openDoc(next, { preserveView: true, markPersisted: true })
                      notify(value === 100 ? 'Résolution originale restaurée.' : `Représentation ${value} % appliquée.`)
                    } catch (error) {
                      notify(error.message || 'Optimisation impossible.')
                    } finally {
                      setLoading(null)
                    }
                  }}
                >
                  <option value={100}>Originale</option>
                  <option value={75}>75 %</option>
                  <option value={50}>50 %</option>
                  <option value={25}>25 %</option>
                </select>
              </div>
              <p className="help">Le document original et les coordonnées natives restent la référence. L’optimisation ne crée pas une nouvelle source métier.</p>
            </>
          )
        })()}
      </section>
    </>
  ) : mode === 'select' && plan ? (
    <>
      <div className={`intro${archivedPlan ? ' archive-banner' : ''}`}>
        <strong>{doc?.espace?.kind === 'libre' ? (doc.espace.nom || plan.nom) : (plan?.nom || 'Plan')}</strong>
        <div className="name">{doc?.espace?.kind === 'libre' ? 'Espace de travail libre' : (plan.kind === 'general' ? 'Plan général' : 'Plan spécifique')}</div>
        {archivedPlan ? <span className="tag warn">Archivé — Lecture seule</span> : null}
        {archivedPlan && landmarkSelected ? (
          <div className="row small"><span className="muted">Repère consulté</span><span className="spacer" /><strong>{landmarkSelected.nom}</strong></div>
        ) : null}
        {doc?.espace?.kind === 'libre'
          ? <span className={`tag${fixe ? ' ok' : ' blue'}`}>{fixe ? 'Référentiel fixé' : 'Référentiel ouvert'}</span>
          : <span className="tag blue">{fixe ? 'Référentiel fixé' : (plan?.publications?.length ? `Rév. ${plan.publications.at(-1).numero} publiée` : 'Brouillon')}</span>}
      </div>
      <section className="section"><h3>État</h3>
        {doc?.espace?.kind !== 'libre' ? (
          <>
            <div className="row"><span className="muted">Dernière publication</span><span className="spacer" /><strong>{plan.publications?.length ? `Révision ${plan.publications.at(-1).numero}` : 'Aucune'}</strong></div>
            {restoreOrigins[plan.id]?.numero != null ? (
              <div className="row"><span className="muted">Brouillon restauré depuis</span><span className="spacer" /><strong>Révision {restoreOrigins[plan.id].numero}</strong></div>
            ) : null}
          </>
        ) : null}
        <div className="row"><span className="muted">Calques</span><span className="spacer" /><strong>{layers.length}</strong></div>
        <div className="row"><span className="muted">Documents calés</span><span className="spacer" /><strong>{layers.filter((entry) => entry.validated).length}</strong></div>
        <div className="row"><span className="muted">Documents à caler</span><span className="spacer" /><strong>{layers.filter((entry) => !entry.validated).length}</strong></div>
        <div className="row"><span className="muted">Référentiel spatial</span><span className="spacer" /><strong>{fixe ? 'Fixé' : (doc?.referentiel?.etat || 'Ouvert')}</strong></div>
        <div className="row"><span className="muted">Calibration métrique</span><span className="spacer" /><strong>Non calibré</strong></div>
        <div className="row"><span className="muted">Dernier enregistrement</span><span className="spacer" /><strong>{savedAt || persistedAt || '—'}</strong></div>
        {doc?.espace?.kind === 'libre'
          ? <p className="help">Plan libre indépendant. Pas de hiérarchie métier ni de publication.</p>
          : (plan.kind !== 'general' ? (
            <div className="notice">
              {(() => {
                const ref = plan.reference_generale
                if (!ref) return <p className="help">Référence liée au Plan général.</p>
                return (
                  <>
                    <div className="row small"><span className="muted">Révision générale liée</span><span className="spacer" /><strong>{ref.liee_numero != null ? `Rév. ${ref.liee_numero}` : 'Aucune'}</strong></div>
                    <div className="row small"><span className="muted">Dernière publiée</span><span className="spacer" /><strong>{ref.derniere_publiee_numero != null ? `Rév. ${ref.derniere_publiee_numero}` : '—'}</strong></div>
                    <div className="row small"><span className="muted">État de la référence</span><span className="spacer" /><strong>{referenceEtatLabel(ref.etat)}</strong></div>
                    {(ref.revisions || []).length && !lectureSeule ? (
                      <button type="button" className="btn wide" style={{ marginTop: 8 }} onClick={() => choisirRevisionGenerale(plan, ref)}>Changer la révision générale associée</button>
                    ) : null}
                  </>
                )
              })()}
            </div>
          ) : <p className="help">Référence spatiale commune de l’affaire.</p>)}
      </section>
      <section className="section"><h3>Optimisation des documents</h3>
        <div className="field"><label>Résolution de travail</label>
          <select value={planOptLevel} onChange={(event) => setPlanOptLevel(Number(event.target.value))}>
            <option value={100}>Originale</option>
            <option value={75}>75 %</option>
            <option value={50}>50 %</option>
            <option value={25}>25 %</option>
          </select>
        </div>
        <button
          type="button"
          className="btn wide"
          disabled={lectureSeule || !selectedIds.length}
          title={!selectedIds.length ? 'Sélectionner au moins un calque du plan actif pour appliquer l’optimisation.' : 'Optimiser les calques sélectionnés du plan actif.'}
          onClick={() => applyOptimization(selectedIds.map((id) => layers.find((row) => row.id === id)?.source_id).filter(Boolean), planOptLevel, 'Optimisation des calques sélectionnés…')}
        >Appliquer aux calques sélectionnés ({selectedIds.length || 0})</button>
        <button type="button" className="btn wide" disabled={lectureSeule} onClick={() => applyOptimization(layers.map((row) => row.source_id), planOptLevel, 'Optimisation de tous les calques du plan…')}>Appliquer à tous les calques du plan ({layers.length})</button>
        <p className="help">Les originaux, coordonnées natives, transformations, recadrages et calages restent inchangés. Aucune résolution réduite n’est imposée par défaut.</p>
      </section>
      <section className="section"><h3>Préparation</h3><p className="help">Sélectionner un calque dans l’arborescence ou sur le plan.</p></section>
    </>
  ) : mode === 'select' ? (
    <div className="empty">Ajouter le premier plan.</div>
  ) : mode === 'pan' ? (
    <>
      <div className="intro"><strong>Navigation</strong><div className="name">Les réglages de vue ne modifient pas les plans.</div></div>
      <section className="section"><h3>Cadrage</h3>
        <div className="row"><span>Zoom</span><span className="spacer" /><strong>{zoomLabel}</strong></div>
        <button type="button" className="btn wide" onClick={() => { activerOutilVue(); fitView() }}>Ajuster les calques visibles</button>
        <button type="button" className="btn wide" onClick={() => { activerOutilVue(); setVue((current) => zoomToHundred(current)) }}>Vue à 100 %</button>
        <p className="help">Molette pour zoomer autour du curseur. Glisser pour déplacer la vue. Espace + glisser fonctionne dans les autres outils.</p>
      </section>
    </>
  ) : mode === 'crop' && layer ? (
    <>
      <button type="button" className="btn wide" onClick={() => setCropPan((value) => !value)}>{cropPan ? 'Reprendre le recadrage' : 'Déplacer la vue sans quitter le recadrage'}</button>
      <div className="intro"><strong>{layer.nom}</strong><div className="name">Définir la partie visible du document</div><span className="tag blue">Non destructif</span></div>
      <section className="section"><h3>Zone de recadrage</h3>
        <p className="help">Tracer un rectangle sur le plan. Poignées aux coins pour ajuster. Espace + glisser ou le bouton ci-dessus pour déplacer la vue.</p>
        <div className="fields">
          {[['X (px)', 'x'], ['Y (px)', 'y'], ['Largeur (px)', 'w'], ['Hauteur (px)', 'h']].map(([label, key]) => (
            <div className="field" key={key}>
              <label>{label}</label>
              <input
                value={displayNumber(cropDraft?.[key] ?? layer.crop?.[key] ?? 0, 2)}
                onChange={(event) => setCropDraft({ ...(cropDraft || layer.crop || { x: 0, y: 0, w: 1, h: 1 }), [key]: Number(event.target.value) })}
                onKeyDown={(event) => {
                  if (event.key === 'Enter') event.currentTarget.blur()
                }}
              />
            </div>
          ))}
        </div>
        <div className="row small"><span className="muted">Dimensions</span><span className="spacer" /><strong>{displayNumber(cropDraft?.w || 0, 1)} × {displayNumber(cropDraft?.h || 0, 1)} px</strong></div>
        <button type="button" className="btn wide" onClick={() => { const source = sourceOf(doc, layer.source_id); setCropDraft({ x: 0, y: 0, w: source?.largeur || 1, h: source?.hauteur || 1 }) }}>Récupérer l’image entière</button>
        <div className="notice">Le document d’origine et son calage restent inchangés.</div>
      </section>
    </>
  ) : mode === 'calage' ? (
    <>
      <div className="intro"><strong>Caler un document</strong><div className="name">Repères homologues et validation spatiale</div></div>
      {preparingAssociation ? <p className="help">Le calage utilise la géométrie de la révision générale cible. Valider le calage l’enregistre seulement dans la préparation. « Valider l’association » reste une action distincte.</p> : null}
      <section className="section"><h3>Documents</h3>
        <div className="field"><label>Référence</label>
          <select value={calage.reference} onChange={(event) => { setOverride(null); setCalage(emptyCalage(event.target.value, calage.mobile)) }}>
            {plan?.kind !== 'general' && <option value="reference">Plan général — Référence</option>}
            {preparingAssociation ? (associationPrep.reference || []).map((entry) => <option key={`ref-${entry.id}`} value={`ref:${entry.id}`}>{entry.nom} · révision cible</option>) : null}
            {layers.filter((entry) => String(entry.id) !== String(calage.mobile)).map((entry) => <option key={entry.id} value={entry.id}>{entry.nom}</option>)}
          </select>
        </div>
        <div className="field"><label>Document mobile</label>
          <select value={calage.mobile} onChange={(event) => { setOverride(null); setCalage(emptyCalage(calage.reference === event.target.value ? '' : calage.reference, event.target.value)) }}>
            <option value="">Sélectionner</option>
            {layers.map((entry) => <option key={entry.id} value={entry.id}>{entry.nom}</option>)}
          </select>
        </div>
        <div className="row"><button type="button" className={`btn${calage.split ? ' primary' : ''}`} onClick={() => setCalage((current) => ({ ...current, split: !current.split }))}><Icon name="split" /> Côte à côte</button><span className="spacer" /><span className="tag">Similitude</span></div>
        <div className="row" style={{ gap: 8, marginTop: 8 }}>
          <button type="button" className={`btn small${pickRole === 'reference' ? ' primary' : ''}`} onClick={() => setPickRole((value) => value === 'reference' ? '' : 'reference')}>Choisir la référence</button>
          <button type="button" className={`btn small${pickRole === 'mobile' ? ' primary' : ''}`} onClick={() => setPickRole((value) => value === 'mobile' ? '' : 'mobile')}>Choisir le mobile</button>
        </div>
        <p className="help">Activer un bouton puis cliquer un calque sur le plan. Sans ce mode, le clic place un repère homologue.</p>
      </section>
      <section className="section"><h3>Repères homologues</h3>
        <div className="row"><strong>{calage.pairs.length} paire{calage.pairs.length === 1 ? '' : 's'}</strong><span className="spacer" /><button type="button" className="btn small" onClick={() => { rememberLocal(); setOverride(null); setCalage({ ...calage, pairs: [], pending: null, result: null, applied: false }) }}>Effacer</button></div>
        <p className="help">{calage.editing ? (calage.editing.side === 'ref' ? 'Cliquer la nouvelle position du repère de référence.' : 'Cliquer la nouvelle position du repère sur le document mobile.') : 'Commencer par la référence ou le mobile. Deux paires complètes au minimum. Alt + glisser pour déplacer provisoirement l’ensemble mobile.'}</p>
        {calage.pairs.map((pair, index) => (
          <div className="row small" key={index}>
            <span className="tag ok">R{index + 1}</span>
            <button type="button" className="btn small ghost" onClick={() => { rememberLocal(); setOverride(null); setCalage({ ...clearedResult(calage), editing: { index, side: 'ref' } }) }}>Ajuster</button>
            <span className="spacer" /><span>↔</span><span className="spacer" />
            <span className="tag warn">M{index + 1}</span>
            <button type="button" className="btn small ghost" onClick={() => { rememberLocal(); setOverride(null); setCalage({ ...clearedResult(calage), editing: { index, side: 'mobile' } }) }}>Ajuster</button>
            <button type="button" className="iconbtn" title="Supprimer la paire" onClick={() => { rememberLocal(); setOverride(null); setCalage({ ...clearedResult(calage), pairs: calage.pairs.filter((_, position) => position !== index) }) }}><Icon name="trash" /></button>
          </div>
        ))}
        <button type="button" className={`btn wide${calage.pairs.length >= 2 ? ' primary' : ''}`} onClick={previewCalage}>Calculer et prévisualiser</button>
      </section>
      <section className="section"><h3>Résultat</h3>
        {calage.result ? (
          <>
            <div className="fields">
              <div className="result"><span className="micro muted">Rotation</span><strong style={{ fontSize: 18 }}>{calage.result.rotation.toFixed(2)}°</strong></div>
              <div className="result"><span className="micro muted">Échelle</span><strong style={{ fontSize: 18 }}>{calage.result.scale.toFixed(4)}</strong></div>
            </div>
            <p className="help">Résidu graphique : {calage.result.rms.toFixed(2)} px.</p>
          </>
        ) : <p className="help">Le résultat apparaît après le calcul.</p>}
      </section>
    </>
  ) : mode === 'measure' ? (
    <>
      <div className="intro"><strong>Mesures</strong><div className="name">Mesures graphiques indépendantes</div><span className="tag warn">Non calibré</span></div>
      <section className="section"><h3>Type de mesure</h3>
        <div className="tabs">
          {[['distance', 'ruler', 'Distance'], ['polyline', 'polyline', 'Longueur'], ['angle', 'angle', 'Angle'], ['area', 'area', 'Surface'], ['coord', 'coord', 'Coordonnées']].map(([id, icon, label]) => (
            <button key={id} type="button" className={measureType === id ? 'active' : ''} onClick={() => setMeasureType(id)}><Icon name={icon} />{label}</button>
          ))}
        </div>
      </section>
      <section className="section"><h3>Mesure en cours</h3>
        <div className="result"><span className="micro muted">Distance</span><strong>—</strong><span className="small muted">0 point</span></div>
        <button type="button" className="btn wide" onClick={() => notify('Le calcul des mesures appartient au lot suivant.')}>Annuler le tracé</button>
      </section>
      <section className="section"><h3>Mesures du plan</h3><p className="help">Les mesures terminées apparaissent ici. Chaque distance démarre indépendamment de la précédente.</p></section>
    </>
  ) : mode === 'landmark' ? (
    <LandmarkPanel
      fixe={fixe}
      lectureSeule={lectureSeule || preparingAssociation}
      nom={landmarkName}
      draft={landmarkDraft}
      editing={landmarkEditing}
      moving={landmarkMoving}
      selected={landmarkSelected}
      reperes={currentReperes()}
      style={landmarkStyle}
      titreListe={doc?.espace?.kind === 'libre' ? 'Repères du plan libre' : 'Repères de l’affaire'}
      onNom={setLandmarkName}
      onConfirm={confirmLandmark}
      onCancel={resetLandmarkDraft}
      onSelect={selectLandmark}
      onEdit={editLandmark}
      onMove={moveLandmark}
      onDelete={deleteLandmark}
      onStyle={(patch) => setLandmarkStyle((current) => (patch ? refStyle({ ...current, ...patch }) : refStyle()))}
    />
  ) : (
    <>
      <div className="intro"><strong>Calibration métrique</strong><div className="name">Associer des cotes réelles à des distances graphiques</div><span className="tag warn">Référentiel non calibré</span></div>
      <section className="section"><h3>Distances de référence</h3>
        <p className="help">Cliquer les deux extrémités d’une cote. Répéter pour ajouter autant de distances indépendantes que nécessaire.</p>
        <button type="button" className="btn wide" onClick={() => notify('La calibration métrique appartient au lot suivant.')}>Nouvelle distance</button>
      </section>
      <section className="section"><h3>Ajustement</h3>
        <div className="result"><span className="micro muted">Facteur métrique calculé</span><strong>—</strong></div>
        <p className="help">Une distance suffit. Les distances de contrôle sont facultatives. La calibration est distincte du géoréférencement.</p>
      </section>
    </>
  )
  const panel = preparingAssociation ? <>{prepBanner}{panelInner}</> : panelInner

  const panelFoot = mode === 'crop' ? (
    <div className="row">
      <button type="button" className="btn" onClick={() => { setCropDraft(null); setCropPan(false); setMode('select') }}>Annuler</button>
      <button type="button" className="btn primary" onClick={() => commit(() => atelierPlansApi.crop(layer.id, cropDraft)).then(() => { setCropDraft(null); setCropPan(false); setMode('select') })}>Appliquer</button>
    </div>
  ) : mode === 'calage' ? (
    <div className="row">
      <button type="button" className="btn" onClick={cancelCalage}>Annuler</button>
      <button type="button" className="btn primary" onClick={validateCalage}>Valider</button>
    </div>
  ) : mode === 'measure' || mode === 'landmark' || mode === 'calibrate' ? (
    <button type="button" className="btn wide" onClick={() => { if (mode === 'landmark') abandonLandmark(); setMode('select') }}>{mode === 'calibrate' ? 'Fermer' : 'Terminer'}</button>
  ) : null

  const canvas = (
    <>
      <div className={`viewport${showGrid ? '' : ' no-grid'}${spacePan.current ? ' space-pan' : ''}`} data-tool={mode} ref={stageRef} onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp} onWheel={onWheel}>
        <svg className="stage" data-pairs={calage.pairs.length} viewBox={`0 0 ${size.w} ${size.h}`}>
          <g transform={`translate(${screen.x} ${screen.y}) scale(${screen.z}) rotate(${screen.r})`}>
            {(readingPublication ? (consultDisplay.refVisible ?? consultRevision.ref_visible) !== false : (plan?.brouillon?.ref_visible !== false)) && referenceLayers.map((entry) => drawImage({ ...entry, opacity: liveOpacity('reference', readingPublication ? (consultRevision.ref_opacite ?? entry.opacity) : (plan.brouillon.ref_opacite ?? entry.opacity)) }, 'reference'))}
            {[...shown].filter((entry) => entry.visible !== false).reverse().map((entry) => drawImage(entry, 'own'))}
            <LandmarkOverlay
              reperes={currentReperes()}
              draft={mode === 'landmark' ? landmarkDraft : null}
              draftName={landmarkName}
              draftStyle={landmarkStyle}
              editingId={landmarkMoving || landmarkEditing ? landmarkEditing?.id : null}
              selectedId={landmarkSelected?.id}
              zoom={screen.z}
              showNames={showNames}
            />
            {pairMarks}
            {calage.pending && marker(calage.pending, `R${calage.pairs.length + 1}`, '#2d8b63', 'pending', 'pending')}
            {calage.draftPair?.side === 'mobile' && mobile && marker(localToWorld(calage.draftPair.native, mobile), `M${calage.pairs.length + 1}`, '#bb8d1b', 'pending', 'pending')}
            {override?.marquee ? (
              <rect
                x={Math.min(override.marquee.x0, override.marquee.x1) / screen.z - screen.x / screen.z}
                y={Math.min(override.marquee.y0, override.marquee.y1) / screen.z - screen.y / screen.z}
                width={Math.abs(override.marquee.x1 - override.marquee.x0) / screen.z}
                height={Math.abs(override.marquee.y1 - override.marquee.y0) / screen.z}
                fill="#0b4b9520"
                stroke="#003170"
                strokeDasharray="4 3"
                strokeWidth={1 / screen.z}
                transform={`rotate(${-screen.r})`}
                pointerEvents="none"
              />
            ) : null}
          </g>
        </svg>
      </div>
      <div className={`split-overlay${calage.split ? ' show' : ''}`} onPointerMove={onSplitPointerMove} onPointerUp={onSplitPointerUp}>
        {calage.split && [['ref', reference, 'Référence'], ['mobile', mobile, 'Document mobile']].map(([side, item, title]) => {
          const members = side === 'ref'
            ? (estReferenceGenerale(calage.reference)
              ? (identifiantCalqueReferenceHerite(calage.reference)
                ? referenceLayers.filter((row) => String(row.id) === String(identifiantCalqueReferenceHerite(calage.reference)))
                : referenceLayers)
              : ensembleMembers(item, [...shown, ...referenceLayers]))
            : ensembleMembers(item, shown)
          const focus = item || members[0]
          const box = focus ? splitBox(side, focus) : [0, 0, 1, 1]
          const paneW = Math.max(240, (size.w || 800) / 2)
          const unitPerPx = box[2] / paneW
          const toFocusLocal = (world) => {
            const host = members.find((member) => {
              const local = worldToLocal(world, member)
              const source = sourceOf(doc, member.source_id)
              return source && insideCrop(local, cropBox(member, source))
            }) || focus
            const local = worldToLocal(world, host)
            return {
              x: local.x + (Number(host.x) - Number(focus.x)),
              y: local.y + (Number(host.y) - Number(focus.y)),
            }
          }
          const points = focus ? calage.pairs.map((pair, index) => ({
            index,
            point: side === 'mobile'
              ? (pair.native || worldToLocal(pair.b || pair.a, focus))
              : toFocusLocal(pair.a),
            pending: false,
          })) : []
          if (side === 'ref' && calage.pending && focus) {
            points.push({ index: calage.pairs.length, point: toFocusLocal(calage.pending), pending: true })
          }
          if (side === 'ref' && calage.draftPair?.side === 'ref' && focus) {
            points.push({ index: calage.pairs.length, point: toFocusLocal(calage.draftPair.world), pending: true })
          }
          if (side === 'mobile' && calage.draftPair?.side === 'mobile' && focus) {
            points.push({ index: calage.pairs.length, point: calage.draftPair.native, pending: true })
          }
          return (
            <div key={side} className={`split-pane${side === 'mobile' ? ' mobile' : ''}`}>
              <div className="split-head">{title} · {members.length > 1 ? `${members.length} calques` : (focus?.nom || 'Sélectionner un document')}<span className="spacer" /><button type="button" className="iconbtn" title="Ajuster ce document" onClick={() => setCalage({ ...calage, views: { ...calage.views, [side]: undefined } })}><Icon name="calage" /></button></div>
              {members.length ? (
                <div className="split-body">
                  <svg data-split-side={side} viewBox={box.join(' ')} onWheel={(event) => onSplitWheel(event, side, focus)} onPointerDown={(event) => onSplitPointerDown(event, side, focus)}>
                    {members.map((member) => {
                      const source = sourceOf(doc, member.source_id)
                      const crop = cropBox(member, source)
                      if (!source) return null
                      return (
                        <g key={`${side}-${member.id}`} data-layer-id={member.id} data-layer-role={side === 'ref' && estReferenceGenerale(calage.reference) ? 'reference' : 'own'}>
                          <clipPath id={`split-${side}-${member.id}`}><rect x={crop.x} y={crop.y} width={crop.w} height={crop.h} /></clipPath>
                          <image
                            href={urls[member.source_id] || urls[String(member.source_id)]}
                            width={source.largeur}
                            height={source.hauteur}
                            clipPath={`url(#split-${side}-${member.id})`}
                            transform={`translate(${member.x - focus.x} ${member.y - focus.y})`}
                            opacity={member.opacity}
                          />
                        </g>
                      )
                    })}
                    {points.map((point) => (
                      <g key={`${side}-${point.index}-${point.pending ? 'p' : 'k'}`} transform={`translate(${point.point.x} ${point.point.y}) scale(${unitPerPx})`}>
                        <circle data-handle={point.pending ? 'pending' : String(point.index)} data-side={point.pending ? 'pending' : side} r="7" fill="white" stroke={side === 'ref' ? '#21805b' : '#b58b25'} strokeWidth="2.25" />
                        <text x="10" y="-10" fontSize="13" fill="#003170" fontWeight="700">{side === 'ref' ? 'R' : 'M'}{point.index + 1}</text>
                      </g>
                    ))}
                  </svg>
                </div>
              ) : <div className="empty">Sélectionner un document</div>}
            </div>
          )
        })}
      </div>
    </>
  )

  const isLibre = libreMode || doc?.espace?.kind === 'libre'
  const isAffaire = !isLibre && doc?.espace?.kind === 'affaire'
  const planFixed = Boolean(fixe)
  const restoreOrigin = plan ? restoreOrigins[plan.id]?.numero : null
  const stateNote = preparingAssociation
    ? (`Préparation de l’association — Révision ${associationPrep.numero}`)
    : libelleEtatPlan({
      readingPublication,
      consultNumero: consultRevision?.numero,
      archive: archivedPlan,
      restoreOrigin,
      lastPublication: plan?.publications?.length ? plan.publications.at(-1).numero : null,
    }) || (dirty ? 'Modifications en cours' : saved ? null : (isLibre ? 'Plan libre' : 'Brouillon'))
  // Cause série 3 : isLibre pouvait être vrai (libreMode) avec doc === null → lecture de doc.espace plantait.
  const libreSlotName = doc?.espace?.kind === 'libre'
    ? (doc.espace.nom || 'Plan libre')
    : (isLibre ? 'Aucun plan ouvert' : '')
  const affaireSlot = isLibre ? (
    <div>
      <label>Plan libre</label>
      <div className="affaire-value"><Icon name="folder" /><span className="ell">{libreSlotName}</span></div>
    </div>
  ) : (
    <div style={readingPublication ? { pointerEvents: 'none', opacity: 0.72 } : undefined}>
      <AffaireSelectControl {...affaireState} select={selectAffaire} id="atelier-plans-affaire" tone="light" />
    </div>
  )

  return (
    <AtelierChrome
      rootRef={rootRef}
      fullscreen={fullscreen}
      isLibre={isLibre}
      affaireSlot={affaireSlot}
      planName={readingPublication
        ? (consultRevision.plan_nom || plan?.nom || '')
        : ((isLibre ? (doc?.espace?.nom || '') : (plan?.nom || '')) || '')}
      dirty={dirty}
      saved={saved}
      stateNote={stateNote}
      planFixed={planFixed}
      mode={mode}
      zoomLabel={zoomLabel}
      canUndo={!cropping && Boolean(localUndo.current.length || undoRef.current.length || spatialUndoRef.current.length)}
      canRedo={!cropping && Boolean(localRedo.current.length || redoRef.current.length || spatialRedoRef.current.length)}
      canAct={Boolean(plan) && !lectureSeule && !preparingAssociation}
      canCrop={Boolean(plan && layer) && !lectureSeule && !preparingAssociation}
      canCalage={Boolean(plan && layers.length) && !lectureSeule}
      canLandmark={outilRepereAutorise({ lectureSeule, preparingAssociation })}
      consultLocked={readingPublication}
      readOnly={lectureSeule}
      namesOn={showNames}
      gridOn={showGrid}
      leftCollapsed={leftCollapsed}
      rightCollapsed={rightCollapsed}
      panelTitle={panelMeta[0]}
      panelIcon={panelMeta[1]}
      canvasIcon={(readingPublication ? consultRevision.kind : plan?.kind) === 'general' ? 'map' : 'folder'}
      canvasTitle={readingPublication
        ? (consultRevision.plan_nom || plan?.nom || 'Consultation')
        : ((isLibre ? (doc?.espace?.nom || plan?.nom) : plan?.nom) || 'Aucun plan')}
      canvasTag={readingPublication
        ? <span className="tag warn">Lecture seule · rév. {consultRevision.numero}</span>
        : archivedPlan
        ? <span className="tag warn">Archivé — Lecture seule</span>
        : preparingAssociation
        ? <span className="tag warn">Préparation · Rév. {associationPrep.numero}</span>
        : (plan ? (isLibre
        ? <span className={`tag${planFixed ? ' ok' : ''}`}>{planFixed ? 'Référentiel fixé' : 'Référentiel ouvert'}</span>
        : <span className={`tag${planFixed || plan.publications?.length ? ' ok' : ''}`}>{planFixed ? 'Référentiel fixé' : (plan.publications?.length ? `Rév. ${plan.publications.at(-1).numero} publiée` : 'Brouillon')}</span>) : null)}
      canvasHint={readingPublication
        ? (`Consultation — Révision ${consultRevision.numero} — Lecture seule`)
        : archivedPlan
        ? 'Archivé — Lecture seule'
        : preparingAssociation
        ? (`Préparation de l’association — Révision ${associationPrep.numero} · Révision actuellement associée : ${associationPrep.lieeNumero ?? '—'}`)
        : (viewRotate ? (`Rotation libre · ${Number(vue.rotation || 0).toFixed(1)}°. Glisser pour orienter. Échap annule le geste.`) : mode === 'landmark' ? (landmarkMoving ? 'Déplacer le repère, puis enregistrer.' : landmarkSelected ? 'Repère sélectionné. Modifier ou Déplacer le repère pour changer son état.' : landmarkDraft ? 'Ajuster la position, puis confirmer dans le panneau.' : 'Cliquer pour positionner un repère provisoire, ou sélectionner un repère existant.') : mode === 'calage' ? (calage.split ? 'Placer les repères homologues dans les deux vues.' : 'Placer un point sur chaque document. Deux paires au minimum.') : mode === 'crop' ? (cropPan ? 'Glisser pour déplacer la vue. Reprendre le recadrage quand le cadrage convient.' : 'Tracer le rectangle. Poignées aux coins. Espace + glisser pour déplacer la vue.') : '')}
      footerRef={planFixed ? 'Référentiel fixé · non calibré' : 'Référentiel graphique · non calibré'}
      footerMode={{ icon: panelMeta[1], label: panelMeta[0] }}
      footerCoords="X — · Y —"
      footerCoordRef={coordRef}
      footerSelection={layerId === 'reference' ? 'Référence sélectionnée' : layer ? (sourceOf(doc, layer.source_id)?.nom || layer.nom) : 'Aucune sélection'}
      footerSaved={dirty ? 'Modifié' : (savedAt || persistedAt) ? `Enregistré à ${savedAt || persistedAt}` : 'Non enregistré'}
      scaleText={scale.text}
      scaleWidth={scale.width}
      tree={(
        <>
          {tree}
          {!isLibre && (doc?.plans || []).some((item) => item.archive) ? (
            <div className="stack" style={{ marginTop: 12 }}>
              <div className="tree-empty">Plans archivés</div>
              {(doc.plans || []).filter((item) => item.archive).map((item) => (
                <div key={item.id} className="archived-plan">
                  <button type="button" className="btn small plan-name" onClick={() => selectPlan(item)}>{item.nom}</button>
                  <div className="row">
                    <button type="button" className="btn small" onClick={() => showPublicationsHistory(item)}>Publications</button>
                    <button type="button" className="btn small" onClick={() => confirmPlanSpecifiqueAction(item)}>Réactiver</button>
                  </div>
                </div>
              ))}
            </div>
          ) : null}
        </>
      )}
      canvas={canvas}
      panel={panel}
      panelFoot={panelFoot}
      menu={menu}
      toast={toast}
      onMode={enterMode}
      onFit={() => { activerOutilVue(); fitView() }}
      onZoomOut={() => setVue((current) => ({ ...current, zoom: Math.max(0.025, current.zoom / 1.15) }))}
      onZoomIn={() => setVue((current) => ({ ...current, zoom: Math.min(15, current.zoom * 1.15) }))}
      onFull={() => setFullscreen((value) => !value)}
      onViewMenu={(event) => openMenu(event, [
        { action: 'fit', icon: 'fit', label: 'Ajuster les calques visibles', run: () => { setMenu(null); activerOutilVue(); fitView() } },
        { action: 'hundred', icon: 'fit', label: 'Vue à 100 %', run: () => { setMenu(null); activerOutilVue(); setVue((current) => zoomToHundred(current)) } },
        { action: 'left', icon: 'undo', label: 'Rotation −90°', run: () => { setMenu(null); activerOutilVue(); setVue((current) => ({ ...current, rotation: current.rotation - 90 })) } },
        { action: 'right', icon: 'redo', label: 'Rotation +90°', run: () => { setMenu(null); activerOutilVue(); setVue((current) => ({ ...current, rotation: current.rotation + 90 })) } },
        { action: 'angle', icon: 'angle', label: 'Angle de rotation…', run: () => { setMenu(null); activerOutilVue(); ask('Angle de la vue (°)', [{ name: 'angle', label: 'Angle', value: String(vue.rotation || 0) }], (values) => setVue((current) => ({ ...current, rotation: Number(values.angle) }))) } },
        { action: 'free', icon: 'angle', label: 'Rotation libre', run: () => { setMenu(null); activerOutilVue(); setViewRotate({ origin: vue.rotation || 0, startRotation: vue.rotation || 0, startAngle: 0 }) } },
        { action: 'reset', icon: 'fit', label: 'Orientation initiale', run: () => { setMenu(null); activerOutilVue(); setViewRotate(null); setVue((current) => ({ ...current, rotation: 0 })) } },
      ])}
      onUndo={undo}
      onRedo={redo}
      onPlanMenu={(event) => openMenu(event, isLibre ? [
        { action: 'new', icon: 'plus', label: 'Nouveau plan', disabled: lectureSeule, run: () => { setMenu(null); createLibrePlan() } },
        { action: 'open', icon: 'folder', label: 'Ouvrir un plan', run: () => { setMenu(null); openLibreCatalog() } },
        { action: 'saveas', icon: 'save', label: 'Enregistrer sous', disabled: lectureSeule, run: () => { setMenu(null); if (!doc || lectureSeule) return; ask('Enregistrer sous', [{ name: 'nom', label: 'Nom du plan', value: doc?.espace?.nom || '', autoComplete: 'off' }], async (values) => { if (doc?.espace?.kind === 'libre') snapshotLibreSession(doc.espace.id); const next = await apply(() => atelierPlansApi.saveAs(doc.espace.id, values.nom), { preserveView: false, silent: true }); await refreshList(); notify(`Copie créée : ${next.espace.nom}`) }, { deferClose: true }) } },
        { action: 'sep', icon: 'layer', label: '—', disabled: true, run: () => {} },
        { action: 'import', icon: 'folder', label: 'Importer un plan', disabled: lectureSeule, run: () => { setMenu(null); if (lectureSeule) return; jsonInput.current?.click() } },
        { action: 'export', icon: 'save', label: 'Exporter un plan', run: () => { setMenu(null); exportLibrePlan() } },
      ] : [
        { action: 'new', icon: 'plus', label: 'Nouveau plan', disabled: lectureSeule, run: () => { setMenu(null); createMetierPlan() } },
        { action: 'open', icon: 'folder', label: 'Ouvrir un plan', run: () => { setMenu(null); notify('Sélectionner le plan dans l’arborescence.') } },
        { action: 'saveas', icon: 'save', label: 'Enregistrer sous', disabled: lectureSeule, run: () => { setMenu(null); if (!doc || lectureSeule) return; ask('Enregistrer sous', [{ name: 'nom', label: 'Nom', value: doc.espace.nom }], async (values) => { const next = await apply(() => atelierPlansApi.saveAs(doc.espace.id, values.nom), { preserveView: false }); await refreshList(); notify(`Copie créée : ${next.espace.nom}`) }) } },
      ])}
      onFree={enterLibre}
      onImplants={() => {
        if (readingPublication) {
          refuseConsultationExclusive()
          return
        }
        notify('Les implantations de points appartiennent au lot suivant.')
      }}
      onImportImage={() => {
        if (lectureSeule) {
          notify(archivedPlan ? 'Archivé — Lecture seule. Réactiver le plan pour le modifier.' : 'Consultation en lecture seule. Retournez au brouillon pour modifier.')
          return
        }
        if (!doc) {
          notify('Sélectionner une affaire ou ouvrir un plan libre avant d’importer.')
          return
        }
        if (isAffaire) openSourcesPicker()
        else imageInput.current?.click()
      }}
      onLayout={() => notify('La mise en page appartient au lot suivant.')}
      onSave={() => {
        if (!plan || lectureSeule || preparingAssociation) return
        setLoading({ message: 'Enregistrement en cours…', progress: null, blocking: false })
        apply(() => atelierPlansApi.view(plan.id, vue), { markPersisted: true }).then(() => {
          setSaved(true)
          setDirty(false)
          const stamp = new Date().toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
          setSavedAt(stamp)
          setPersistedAt(stamp)
          setLoading(null)
          setLoadSummary({ title: 'Enregistrement terminé', items: ['Vue de travail enregistrée.', `Confirmé à ${stamp}.`] })
          notify('Enregistrement confirmé.')
        }).catch((error) => {
          setLoading(null)
          notify(error.message || 'Enregistrement impossible.')
        })
      }}
      onPublish={() => {
        if (!plan || publishBusy || lectureSeule || preparingAssociation) return
        const pending = layers.filter((entry) => !entry.validated).length
        if (pending > 0 && !(plan.kind === 'general' && layers.length === 1)) {
          setInfo({ title: 'Publication impossible', text: `${pending} document${pending > 1 ? 's' : ''} reste${pending > 1 ? 'nt' : ''} à caler.` })
          return
        }
        setInfo({
          title: 'Publier le plan',
          text: plan.kind === 'specifique'
            ? `La publication crée une révision en lecture seule.\nRévision générale utilisée : ${plan.reference_generale?.liee_numero != null ? `Rév. ${plan.reference_generale.liee_numero}` : 'non établie'}.`
            : 'La publication crée une révision en lecture seule du Plan général.',
          confirmLabel: 'Publier',
          onConfirm: async () => {
            if (publishBusy) return
            setPublishBusy(true)
            setLoading({ message: 'Publication en cours…', progress: null, blocking: true })
            try {
              const next = await apply(() => atelierPlansApi.publish(plan.id, ''), { markPersisted: true })
              setRestoreOrigins((current) => {
                const copy = { ...current }
                delete copy[plan.id]
                return copy
              })
              const published = next.plans?.find((item) => item.id === plan.id)?.publications?.at(-1)
              setLoadSummary({
                title: 'Publication terminée',
                items: [
                  `Plan « ${plan.nom} » publié.`,
                  published ? `Révision ${published.numero} créée.` : 'Révision créée.',
                ],
              })
              notify(published ? `Révision ${published.numero} publiée.` : 'Publication effectuée.')
            } catch (error) {
              const recover = error.code === 'reference_a_mettre_a_jour'
              setInfo({
                title: 'Publication bloquée',
                text: error.message || 'Publication impossible.',
                ...(recover ? {
                  confirmLabel: 'Récupérer la référence générale',
                  onConfirm: () => commit(() => atelierPlansApi.recover(plan.id, true)),
                } : {}),
              })
            } finally {
              setLoading(null)
              setPublishBusy(false)
            }
          },
        })
      }}
      onNewPlan={() => {
        if (isAffaire) createMetierPlan()
        else if (isLibre) createLibrePlan()
        else notify('Choisir une affaire ou ouvrir l’implantation libre.')
      }}
      onOpenCatalog={() => {
        if (isLibre) openLibreCatalog()
        else notify('Le catalogue concerne l’implantation libre.')
      }}
      onToggleLeft={() => setLeftCollapsed((value) => !value)}
      onToggleRight={() => setRightCollapsed((value) => !value)}
      onResize={startResize}
      publishBusy={publishBusy}
      onNames={(event) => openMenu(event, [
        { action: 'names', icon: 'layer', label: showNames ? 'Masquer les noms des calques' : 'Afficher les noms des calques', run: () => { setMenu(null); setShowNames((value) => !value) } },
      ])}
      onGrid={() => setShowGrid((value) => !value)}
      onCloseMenu={() => setMenu(null)}
      dialog={(
        <>
          <RaLabLoader
            open={Boolean(loading)}
            progress={loading?.progress}
            message={loading?.message || ''}
            summary={loadSummary}
            blocking={Boolean(loading?.blocking) || Boolean(loadSummary)}
            onSummaryDone={() => setLoadSummary(null)}
          />
          <input ref={imageInput} type="file" accept="image/png,image/jpeg,image/webp,image/gif" hidden onChange={importImage} />
          <input ref={jsonInput} type="file" accept="application/json,.json" hidden onChange={async (event) => { const file = event.target.files?.[0]; event.target.value = ''; if (file) await importJsonFile(file) }} />
          {dialog && (
            <div className="modal-backdrop dialog-modal">
              <form className="modal" onSubmit={async (event) => {
                event.preventDefault()
                const values = Object.fromEntries(new FormData(event.currentTarget).entries())
                const action = dialog.onAccept
                if (!dialog.deferClose) {
                  setDialog(null)
                  await action?.(values)
                  return
                }
                setDialog((current) => (current ? { ...current, busy: true, error: '', fieldErrors: {} } : current))
                try {
                  await action?.(values)
                  setDialog(null)
                } catch (error) {
                  const message = error?.message || 'Opération impossible.'
                  const importMeta = error?._importFields
                  if (importMeta) {
                    openImportDialogRetry(importMeta.workspaceName, importMeta.renames, message, error?._field || 'nom')
                    return
                  }
                  const fields = (dialog.fields || []).map((field) => ({
                    ...field,
                    value: values[field.name] ?? field.value ?? '',
                  }))
                  setDialog((current) => (
                    current
                      ? {
                          ...current,
                          busy: false,
                          fields,
                          error: '',
                          fieldErrors: { nom: message },
                        }
                      : current
                  ))
                }
              }}>
                <div className="modal-head"><h2>{dialog.title}</h2><span className="spacer" /><button type="button" className="iconbtn" onClick={() => setDialog(null)}><Icon name="x" /></button></div>
                <div className="modal-body">
                  {dialog.error && !Object.keys(dialog.fieldErrors || {}).length ? <p className="field-error">{dialog.error}</p> : null}
                  {dialog.fields.map((field) => (
                    <div className={`field${dialog.fieldErrors?.[field.name] ? ' has-error' : ''}`} key={field.name}>
                      <label>{field.label}</label>
                      <input
                        name={field.name}
                        defaultValue={field.value || ''}
                        required={field.required !== false}
                        autoComplete={field.autoComplete || 'off'}
                        autoCorrect={field.autoCorrect || 'off'}
                        spellCheck={field.spellCheck ?? false}
                        data-form-type="other"
                        data-lpignore="true"
                        disabled={dialog.busy}
                      />
                      {dialog.fieldErrors?.[field.name] ? <span className="field-error">{dialog.fieldErrors[field.name]}</span> : null}
                    </div>
                  ))}
                </div>
                <div className="modal-foot">
                  <button type="button" className="btn" disabled={dialog.busy} onClick={() => setDialog(null)}>Annuler</button>
                  <button type="submit" className="btn primary" disabled={dialog.busy}>{dialog.busy ? 'Validation…' : 'Valider'}</button>
                </div>
              </form>
            </div>
          )}
          {sourcesOpen && (
            <div className="modal-backdrop">
              <div className="modal">
                <div className="modal-head"><h2>{isLibre ? 'Importer des plans' : 'Ajouter des calques'}</h2><span className="spacer" /><button type="button" className="iconbtn" onClick={() => setSourcesOpen(false)}><Icon name="x" /></button></div>
                <div className="modal-body stack">
                  {isAffaire ? (
                    <>
                      <p className="help"><strong>1. Documents Plans de l’affaire</strong> — sources métier déjà présentes. Les documents déjà intégrés à l’atelier sont indiqués.</p>
                      {planImages.map((file) => {
                        const name = file.name || file.nom || file.stored_path
                        const integrated = (doc?.sources || []).some((source) => String(source.nom).toLowerCase() === String(name).toLowerCase())
                        return (
                          <button key={file.stored_path || file.path || file.name} type="button" className="source-row" onClick={() => attachPlanImage(file)}>
                            <span className="source-name">{name}</span>
                            {integrated ? <span className="tag">Déjà dans l’atelier</span> : null}
                          </button>
                        )
                      })}
                      {!planImages.length ? <p className="help">Aucun plan image dans l’affaire.</p> : null}
                      <div className="divider" />
                    </>
                  ) : null}
                  <p className="help"><strong>2. Documents déjà présents dans l’atelier</strong> — réutiliser une source existante pour créer un nouveau calque, sans duplication physique du fichier.</p>
                  {(doc?.sources || []).map((source) => (
                    <button key={source.id} type="button" className="source-row" onClick={() => { setSourcesOpen(false); addLayer(source) }}>
                      <span className="source-name">{source.nom}</span>
                      <span className="tag blue">Réutiliser</span>
                    </button>
                  ))}
                  {!doc?.sources?.length ? <p className="help">Aucun document source pour le moment.</p> : null}
                  {isLibre ? <button type="button" className="btn wide" onClick={() => imageInput.current?.click()}><Icon name="plus" /> Importer des plans</button> : null}
                </div>
                <div className="modal-foot"><button type="button" className="btn" onClick={() => setSourcesOpen(false)}>Fermer</button></div>
              </div>
            </div>
          )}
          {libreCatalogOpen && (
            <div className="modal-backdrop">
              <div className="modal">
                <div className="modal-head"><h2>Plans libres enregistrés</h2><span className="spacer" /><button type="button" className="iconbtn" onClick={() => setLibreCatalogOpen(false)}><Icon name="x" /></button></div>
                <div className="modal-body stack">
                  <p className="help">L’ouverture d’un plan ne ferme pas les autres plans déjà présents dans l’arborescence.</p>
                  <div className="field"><label>Rechercher</label><input value={libreCatalogQuery} onChange={(event) => setLibreCatalogQuery(event.target.value)} placeholder="Nom du plan" autoComplete="off" spellCheck={false} /></div>
                  {espaces.filter((item) => item.kind === 'libre').filter((item) => {
                    const q = libreCatalogQuery.trim().toLowerCase()
                    if (!q) return true
                    return String(item.nom || '').toLowerCase().includes(q)
                  }).map((item) => (
                    <div key={item.id} className="source-row" style={{ alignItems: 'center' }}>
                      <button
                        type="button"
                        className="source-row"
                        style={{ flex: 1, border: 0, background: 'transparent', textAlign: 'left' }}
                        onClick={async () => {
                          setLibreCatalogOpen(false)
                          if (openLibreIds.includes(item.id) && doc?.espace?.id === item.id) {
                            notify('Plan déjà actif : ' + item.nom)
                            return
                          }
                          await activateLibreEspace(item.id)
                          notify((openLibreIds.includes(item.id) ? 'Plan activé : ' : 'Plan ouvert : ') + item.nom)
                        }}
                      >
                        <span className="source-name">{item.nom}</span>
                        <span className="tag blue">{item.calques || 0} calque{(item.calques || 0) > 1 ? 's' : ''}</span>
                        <span className="muted">{formatPublicationDate(item.updated_at || item.created_at)}</span>
                        {item.created_by || item.created_by_name ? <span className="muted">{authorLabel(item)}</span> : null}
                        {openLibreIds.includes(item.id) ? <span className="tag ok">Ouvert</span> : null}
                      </button>
                      <button type="button" className="btn small" title="Supprimer le plan" onClick={() => confirmDeleteLibre(item.id, item.nom, item.calques || 0)}>Supprimer</button>
                    </div>
                  ))}
                  {!espaces.some((item) => item.kind === 'libre') ? <p className="help">Aucun plan libre enregistré.</p> : null}
                </div>
                <div className="modal-foot">
                  <button type="button" className="btn" onClick={() => setLibreCatalogOpen(false)}>Fermer</button>
                  <button type="button" className="btn primary" onClick={() => { setLibreCatalogOpen(false); createLibrePlan() }}>Nouveau plan</button>
                </div>
              </div>
            </div>
          )}
          {info && (
            <div className={`modal-backdrop${info.stackAboveCatalog ? " modal-stack-top" : ""}`}>
              <div className="modal">
                <div className="modal-head"><h2>{info.title}</h2><span className="spacer" /><button type="button" className="iconbtn" onClick={() => setInfo(null)}><Icon name="x" /></button></div>
                <div className="modal-body">
                  {info.text ? <p className="help" style={{ whiteSpace: 'pre-wrap' }}>{info.text}</p> : null}
                  {info.body || null}
                </div>
                <div className="modal-foot">
                  {(info.actions || []).map((action) => (
                    <button
                      key={action.label}
                      type="button"
                      className={`btn${action.primary ? ' primary' : ''}`}
                      onClick={async () => {
                        setInfo(null)
                        await action.run?.()
                      }}
                    >{action.label}</button>
                  ))}
                  {info.onConfirm ? (
                    <>
                      <button type="button" className="btn" onClick={() => setInfo(null)}>Annuler</button>
                      <button type="button" className="btn primary" onClick={async () => { const run = info.onConfirm; setInfo(null); await run?.() }}>{info.confirmLabel || 'Confirmer'}</button>
                    </>
                  ) : null}
                  {!info.actions?.length && !info.onConfirm ? <button type="button" className="btn" onClick={() => setInfo(null)}>Fermer</button> : null}
                </div>
              </div>
            </div>
          )}

          {/* consultation intégrée au panneau droit */}
        </>
      )}
    />
  )
}

function clearedResult(calage) {
  return { ...calage, result: null, applied: false }
}
