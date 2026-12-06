import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Eye, EyeOff } from 'lucide-react'
import { PointGlyph } from '@/components/implantation/GraphicViewport'
import GraphicViewport from '@/components/implantation/GraphicViewport'
import { AffaireSelectControl, useImplantationAffaire } from '@/components/implantation/ImplantationFrame'
import ImplantationReturnLink from '@/components/implantation/ImplantationReturnLink'
import ImplantationWorkspace from '@/components/implantation/ImplantationWorkspace'
import { canOpenComposition, useCompositionWorkshop } from '@/components/implantation/CompositionAtelier'
import ImplantationFilters from '@/components/implantation/ImplantationFilters'
import PointConsultation from '@/components/implantation/PointConsultation'
import PointImplantationPanel from '@/components/implantation/PointImplantationPanel'
import { assemblyBounds, groupById, transformPoint, worldMatrix } from '@/lib/implantation/assemblyModel'
import {
  acceptRevisionPoints,
  createResponseGate,
  describeGraphicSnapshot,
  navigationFrameKey,
  rememberNativeSize,
  snapshotAssembly,
  spatialActionAllowed,
} from '@/lib/implantation/graphicSnapshot'
import { formatWorkingDistance, measureFigure } from '@/lib/implantation/measureDisplay'
import { publishedViewportLayers, shownImplantations } from '@/lib/implantation/publishedView'
import { formatCoordinate } from '@/lib/implantation/graphicStyle'
import PublicationDialog from '@/components/implantation/PublicationDialog'
import { filterChoices, filterImplantations } from '@/lib/implantation/implantationFilters'
import { publicationOptionLabel } from '@/lib/implantation/publicationLabel'
import { shownPointIdentification } from '@/lib/pointMetier'
import { groupPublications, selectPublished } from '@/lib/implantation/publishedSelection'
import {
  associatePoint,
  attachPointRevision,
  createPoint,
  deletePoint,
  describePublication,
  createSpecificPlan,
  designatePlanGeneral,
  designateSpatialReference,
  listAffairePoints,
  listPoints,
  listPublications,
  openPublishedRevision,
  pmtImplantationContext,
  prepareImplantationRestitution,
  readPlanGeneral,
  updatePoint,
} from '@/services/implantationApi'

const ESTABLISHED_SPATIAL = new Set(['reference', 'reprise', 'historique'])

function spatialListLabel(statut) {
  if (statut === 'premier_calage') return 'premier calage nécessaire'
  if (statut === 'a_verifier') return 'compatibilité à vérifier'
  return 'compatibilité non établie'
}

function pointName(point) {
  return shownPointIdentification(point) || 'Sans nom'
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

function PanelTitle({ children, onCollapse }) {
  return (
    <div className="flex items-center justify-between gap-2 border-b border-border px-3 py-2">
      <h2 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-text-muted">{children}</h2>
      {onCollapse ? (
        <button type="button" className="text-[11px] font-semibold text-nge" onClick={onCollapse}>Replier</button>
      ) : null}
    </div>
  )
}

function reading(value) {
  const number = Number(value)
  if (!Number.isFinite(number)) return '—'
  return new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 1 }).format(number)
}

function editingField(target) {
  const tag = target?.tagName
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target?.isContentEditable
}

export default function ImplantationsPage() {
  const navigate = useNavigate()
  const affaireState = useImplantationAffaire()
  const { selected } = affaireState
  const [params, setParams] = useSearchParams()
  const feuilleId = Number(params.get('feuille')) || null
  const requestedRepresentation = params.get('representation') || ''
  const requestedRevision = params.get('revision') || ''
  const affaireUid = selected?.uid
  const workspaceRef = useRef(null)
  const viewportRef = useRef(null)
  const [leftWidth, setLeftWidth] = useState(300)
  const [rightWidth, setRightWidth] = useState(320)
  const [leftOpen, setLeftOpen] = useState(true)
  const [rightOpen, setRightOpen] = useState(true)
  const [tool, setTool] = useState('select')
  const [pendingBusiness, setPendingBusiness] = useState(null)
  const pendingBusinessRef = useRef(null)
  pendingBusinessRef.current = pendingBusiness
  const [viewState, setViewState] = useState({ zoomPercent: 100, scale: 1 })
  const [measure, setMeasure] = useState([])
  const [points, setPoints] = useState([])
  const [selectedPointId, setSelectedPointId] = useState(null)
  const [hiddenIds, setHiddenIds] = useState(() => new Set())
  const [pointError, setPointError] = useState('')
  const [pointNotice, setPointNotice] = useState('')
  const [saving, setSaving] = useState(false)
  const [historyVersion, setHistoryVersion] = useState(0)
  const [publicationDialog, setPublicationDialog] = useState(null)
  const [publicationError, setPublicationError] = useState('')
  const pointsRef = useRef(points)
  const catalogRef = useRef({})
  const measuredRef = useRef({})
  const confirmedRef = useRef(new Set())
  const gateRef = useRef(createResponseGate())
  const tokenRef = useRef(null)
  const graphicAssemblyRef = useRef(null)
  const graphicStatusRef = useRef(null)
  const spatialReadyRef = useRef(false)
  const [catalogVersion, setCatalogVersion] = useState(0)
  const [resourceError, setResourceError] = useState('')
  const [resourceAttempt, setResourceAttempt] = useState(0)
  const [snapshotKeySeen, setSnapshotKeySeen] = useState('')
  const graphicSave = useRef(null)
  const dragOrigin = useRef(null)
  const historyRef = useRef({ past: [], future: [] })
  const measureRef = useRef(measure)
  pointsRef.current = points
  measureRef.current = measure

  const queryClient = useQueryClient()
  const viewMode = params.get('vue') === 'general' ? 'general' : 'revision'
  const filters = useMemo(() => ({
    assemblage: params.get('filtre_assemblage') || '',
    revision: params.get('filtre_revision') || '',
    campagne: params.get('filtre_campagne') || '',
    intervention: params.get('filtre_intervention') || '',
    feuille: params.get('filtre_feuille') || '',
    methodologie: params.get('filtre_methode') || '',
    etat: params.get('filtre_etat') || '',
    sansAssociation: params.get('filtre_sans_association') === '1',
    sansRevision: params.get('filtre_sans_revision') === '1',
  }), [params])
  const publicationsQuery = useQuery({
    queryKey: ['implantation-publications', affaireUid],
    queryFn: () => listPublications(affaireUid),
    enabled: Boolean(affaireUid),
  })
  const publications = Array.isArray(publicationsQuery.data) ? publicationsQuery.data : []
  const pmtQuery = useQuery({
    queryKey: ['implantation-pmt', feuilleId],
    queryFn: () => pmtImplantationContext(feuilleId),
    enabled: Boolean(feuilleId),
  })
  const sheetSelection = pmtQuery.data?.selection || null
  const choice = useMemo(() => {
    if (feuilleId && !requestedRevision && !requestedRepresentation) {
      const groups = groupPublications(publications)
      const storedRevision = Number(sheetSelection?.revision_id) || null
      if (!storedRevision) return { groups, representationId: null, revisionId: null, referentielId: null }
      const selected = selectPublished({
        publications,
        representationId: Number(sheetSelection.representation_id) || null,
        revisionId: storedRevision,
      })
      const kept = selected.groups.some((group) => group.revisions.some((item) => item.revisionId === storedRevision))
      return kept ? selected : { groups, representationId: null, revisionId: null, referentielId: null }
    }
    return selectPublished({
      publications,
      representationId: Number(requestedRepresentation) || null,
      revisionId: Number(requestedRevision) || null,
    })
  }, [feuilleId, publications, requestedRepresentation, requestedRevision, sheetSelection])
  const selectedGroup = choice.groups.find((group) => group.representationId === choice.representationId) || null
  const selectedRevision = (selectedGroup?.revisions || []).find((item) => item.revisionId === choice.revisionId) || null
  useEffect(() => {
    const affaireId = pmtQuery.data?.affaire_id
    if (affaireId) affaireState.select(affaireId)
  }, [pmtQuery.data?.affaire_id])
  useEffect(() => {
    if (!feuilleId || requestedRepresentation || requestedRevision) return
    if (!sheetSelection?.representation_id || !sheetSelection?.revision_id) return
    setParams((current) => {
      const next = new URLSearchParams(current)
      next.set('representation', String(sheetSelection.representation_id))
      next.set('revision', String(sheetSelection.revision_id))
      return next
    }, { replace: true })
  }, [feuilleId, requestedRepresentation, requestedRevision, sheetSelection, setParams])
  useEffect(() => {
    if (!publicationsQuery.isSuccess) return
    if (feuilleId && !requestedRevision && !requestedRepresentation) return
    const representation = choice.representationId ? String(choice.representationId) : ''
    const revision = choice.revisionId ? String(choice.revisionId) : ''
    if (representation === requestedRepresentation && revision === requestedRevision) return
    setParams((current) => {
      const next = new URLSearchParams(current)
      if (representation) next.set('representation', representation)
      else next.delete('representation')
      if (revision) next.set('revision', revision)
      else next.delete('revision')
      return next
    }, { replace: true })
  }, [publicationsQuery.isSuccess, choice.representationId, choice.revisionId, requestedRepresentation, requestedRevision, setParams])
  const affairePointsQuery = useQuery({
    queryKey: ['implantation-affaire-points', affaireUid],
    queryFn: () => listAffairePoints(affaireUid),
    enabled: Boolean(affaireUid),
  })
  const planQuery = useQuery({
    queryKey: ['implantation-plan-general', affaireUid],
    queryFn: () => readPlanGeneral(affaireUid),
    enabled: Boolean(affaireUid),
  })
  const affairePoints = Array.isArray(affairePointsQuery.data) ? affairePointsQuery.data : []
  const plan = planQuery.data && planQuery.data.revision_id ? planQuery.data : null
  const openedRevisionId = viewMode === 'general' ? plan?.revision_id : choice.revisionId
  const revisionQuery = useQuery({
    queryKey: ['implantation-revision', openedRevisionId],
    queryFn: () => openPublishedRevision(openedRevisionId),
    enabled: Boolean(openedRevisionId),
  })
  const pointsQuery = useQuery({
    queryKey: ['implantation-points', choice.representationId, choice.revisionId],
    queryFn: ({ queryKey }) => listPoints(queryKey[1], queryKey[2]).then((points) => ({
      representationId: Number(queryKey[1]),
      revisionId: Number(queryKey[2]),
      points: Array.isArray(points) ? points : [],
    })),
    enabled: viewMode === 'revision' && Boolean(choice.representationId && choice.revisionId),
  })
  const snapshotKey = `${viewMode}:${openedRevisionId || ''}`
  if (snapshotKey !== snapshotKeySeen) {
    setSnapshotKeySeen(snapshotKey)
    setPoints([])
    setSelectedPointId(null)
    setHiddenIds(new Set())
    setMeasure([])
    setResourceError('')
    setResourceAttempt(0)
    confirmedRef.current = new Set()
    historyRef.current = { past: [], future: [] }
    setHistoryVersion((value) => value + 1)
  }
  if (tokenRef.current?.key !== snapshotKey) {
    tokenRef.current = {
      key: snapshotKey,
      token: gateRef.current.issue({
        mode: viewMode,
        revisionId: openedRevisionId,
        representationId: viewMode === 'revision' ? choice.representationId : plan?.representation_id,
      }),
    }
  }
  const acceptedDocument = gateRef.current.accept(tokenRef.current?.token, revisionQuery.data?.revision_id)
    ? revisionQuery.data
    : null
  const graphicAssembly = useMemo(() => {
    if (!acceptedDocument) return null
    const assembly = snapshotAssembly(acceptedDocument, catalogRef.current, viewMode)
    let changed = false
    const layers = assembly.layers.map((layer) => {
      if (layer.contentWidth > 0 && layer.contentHeight > 0) return layer
      const size = measuredRef.current[`${assembly.snapshotRevisionId}|${layer.id}`]
      if (!size) return layer
      changed = true
      return { ...layer, contentWidth: size.width, contentHeight: size.height }
    })
    return changed ? { ...assembly, layers } : assembly
  }, [acceptedDocument, catalogVersion, viewMode])
  const resourcesPending = Boolean(graphicAssembly) && (graphicAssembly.layers || []).some((layer) => {
    if (layer.visible === false || layer.sourceUnavailable) return false
    return !confirmedRef.current.has(`${graphicAssembly.snapshotRevisionId}|${layer.resourceIdentity || layer.id}`)
  })
  const graphicStatus = describeGraphicSnapshot({
    mode: viewMode,
    requestedRevisionId: openedRevisionId,
    document: acceptedDocument,
    assembly: graphicAssembly,
    queryError: revisionQuery.isError && !revisionQuery.data,
    resourceError: Boolean(resourceError),
    resourcesPending,
  })
  const graphicReady = graphicStatus.availability === 'ready'
  const spatialReady = viewMode === 'revision' && spatialActionAllowed(graphicStatus)
  const frameKey = graphicReady ? navigationFrameKey(viewMode, openedRevisionId, graphicAssembly) : ''
  graphicAssemblyRef.current = graphicAssembly
  graphicStatusRef.current = graphicStatus
  spatialReadyRef.current = spatialReady
  useEffect(() => {
    const decision = acceptRevisionPoints({
      viewMode,
      payload: pointsQuery.data,
      isPlaceholderData: pointsQuery.isPlaceholderData,
      selectedRepresentationId: choice.representationId,
      selectedRevisionId: choice.revisionId,
      token: tokenRef.current?.token,
      gate: gateRef.current,
    })
    if (!decision.accept) return
    setPoints(decision.points)
  }, [pointsQuery.data, pointsQuery.isPlaceholderData, viewMode, choice.representationId, choice.revisionId])

  const filteredRevision = useMemo(() => filterImplantations(points, filters), [points, filters])
  const shown = useMemo(() => shownImplantations(filteredRevision, hiddenIds), [filteredRevision, hiddenIds])
  const compatiblePoints = useMemo(
    () => affairePoints.filter((point) => plan && point.referentiel_id === plan.referentiel_id && ESTABLISHED_SPATIAL.has(point.spatial_statut)),
    [affairePoints, plan],
  )
  const unverifiedSpatial = useMemo(
    () => filterImplantations(
      affairePoints.filter((point) => plan && point.referentiel_id === plan.referentiel_id && !ESTABLISHED_SPATIAL.has(point.spatial_statut)),
      filters,
    ),
    [affairePoints, plan, filters],
  )
  const generalShown = useMemo(() => filterImplantations(compatiblePoints, filters), [compatiblePoints, filters])
  const unpositionable = useMemo(
    () => filterImplantations(
      affairePoints.filter((point) => !plan || point.referentiel_id !== plan.referentiel_id),
      filters,
    ),
    [affairePoints, plan, filters],
  )
  const unattached = useMemo(() => affairePoints.filter((point) => !point.revision_id), [affairePoints])
  const choices = useMemo(() => filterChoices(affairePoints), [affairePoints])
  const viewportPoints = viewMode === 'general' ? generalShown : shown
  const backgroundReferentiel = viewMode === 'general' ? plan?.referentiel_id : choice.referentielId
  const unpositionableCount = affairePoints.filter((point) => backgroundReferentiel && point.referentiel_id !== backgroundReferentiel).length
  const displayedCount = viewportPoints.length
  const associationLabel = pmtQuery.data?.metier?.designation || 'Sondage existant'
  const implantedKeys = useMemo(() => new Set(
    points
      .filter((point) => point.objet_kind === 'pmt_ligne' && Number(point.feuille_id) === feuilleId)
      .map((point) => String(point.objet_cle)),
  ), [points, feuilleId])
  const selectedPoint = (viewMode === 'general' ? affairePoints : points).find((point) => point.id === selectedPointId) || null
  const factor = graphicAssembly?.calibration?.factor > 0 ? graphicAssembly.calibration.factor : null
  const viewReady = graphicReady
  const composition = useCompositionWorkshop({
    enabled: canOpenComposition(graphicStatus, { viewMode, feuilleId, revisionId: openedRevisionId }),
    context: {
      feuilleId,
      affaireId: selected?.uid ?? null,
      interventionReference: pmtQuery.data?.intervention_reference || '',
      representationId: choice.representationId,
      revisionId: openedRevisionId,
      referentielId: backgroundReferentiel,
      publicationLabel: selectedRevision ? publicationOptionLabel(selectedRevision) : '',
    },
    points: filteredRevision,
    bounds: viewReady && graphicAssembly ? assemblyBounds(graphicAssembly) : null,
  })
  const editing = spatialReady
  const coverLabel = graphicStatus.availability === 'loading'
    ? 'Chargement de la publication…'
    : graphicStatus.availability === 'error'
      ? (resourceError || 'La publication n’a pas pu être chargée.')
      : graphicStatus.availability === 'incomplete'
        ? 'Le fond graphique de cette publication n’est pas disponible.'
        : ''
  const canUndo = historyVersion >= 0 && historyRef.current.past.length > 0
  const canRedo = historyRef.current.future.length > 0

  function noteHistory() {
    setHistoryVersion((value) => value + 1)
  }

  function pushHistory(command) {
    historyRef.current.past.push(command)
    historyRef.current.future = []
    noteHistory()
  }

  function replacePoint(saved) {
    setPoints((current) => current.map((point) => (point.id === saved.id ? saved : point)))
  }

  function choosePublication(representationId, revisionId) {
    setParams((current) => {
      const next = new URLSearchParams(current)
      if (representationId) next.set('representation', String(representationId))
      else next.delete('representation')
      if (revisionId) next.set('revision', String(revisionId))
      else next.delete('revision')
      return next
    }, { replace: true })
  }

  function chooseRepresentation(representationId) {
    const group = choice.groups.find((item) => item.representationId === representationId)
    choosePublication(representationId, group?.revisions.at(-1)?.revisionId || null)
  }

  function setViewMode(mode) {
    setParams((current) => {
      const next = new URLSearchParams(current)
      next.set('vue', mode)
      return next
    }, { replace: true })
    setTool('select')
  }

  function setFilter(key, value) {
    const names = {
      assemblage: 'filtre_assemblage',
      revision: 'filtre_revision',
      campagne: 'filtre_campagne',
      intervention: 'filtre_intervention',
      feuille: 'filtre_feuille',
      methodologie: 'filtre_methode',
      etat: 'filtre_etat',
      sansAssociation: 'filtre_sans_association',
      sansRevision: 'filtre_sans_revision',
    }
    const stored = typeof value === 'boolean' ? (value ? '1' : '') : value
    setParams((current) => {
      const next = new URLSearchParams(current)
      if (stored) next.set(names[key], stored)
      else next.delete(names[key])
      return next
    }, { replace: true })
  }

  function selectPoint(pointId) {
    setSelectedPointId(pointId || null)
    setParams((current) => {
      const next = new URLSearchParams(current)
      if (pointId) next.set('point', String(pointId))
      else next.delete('point')
      return next
    }, { replace: true })
  }

  function openOrigin(point) {
    if (!point?.revision_id || !point.representation_id) return
    setParams((current) => {
      const next = new URLSearchParams(current)
      next.set('vue', 'revision')
      next.set('representation', String(point.representation_id))
      next.set('revision', String(point.revision_id))
      next.set('point', String(point.id))
      return next
    }, { replace: true })
    setTool('select')
  }

  async function createSpecificFromPublication() {
    if (!choice.revisionId || !affaireUid) return
    const name = window.prompt('Nom du plan spécifique', '')
    if (!name || !name.trim()) return
    setSaving(true)
    try {
      const created = await createSpecificPlan(choice.revisionId, name.trim())
      sessionStorage.setItem('ralab.implantation.assemblage', JSON.stringify({ affaireUid, id: created.id }))
      navigate(`/implantation/plans?affaire=${affaireUid}`)
    } catch (error) {
      setPointError(error.message || 'Le plan spécifique n’a pas été créé.')
    } finally {
      setSaving(false)
    }
  }

  async function designateCurrentReference() {
    if (!choice.revisionId) return
    setSaving(true)
    try {
      await designateSpatialReference(choice.revisionId)
      refreshCatalogue()
      setPointError('')
    } catch (error) {
      setPointError(error.message || 'La référence n’a pas été désignée.')
    } finally {
      setSaving(false)
    }
  }

  function refreshCatalogue() {
    void queryClient.invalidateQueries({ queryKey: ['implantation-affaire-points', affaireUid] })
    void queryClient.invalidateQueries({ queryKey: ['implantation-plan-general', affaireUid] })
  }

  function toggleHidden(pointId) {
    setHiddenIds((current) => {
      const next = new Set(current)
      if (next.has(pointId)) next.delete(pointId)
      else next.add(pointId)
      return next
    })
  }

  function rememberLayerSize(id, width, height) {
    const assembly = graphicAssemblyRef.current
    const status = graphicStatusRef.current
    if (!assembly || !status || Number(status.requestedRevisionId) !== Number(assembly.snapshotRevisionId)) return
    if (assembly.snapshotMode !== status.mode) return
    const layer = assembly.layers.find((item) => item.id === id)
    if (!layer) return
    let changed = false
    if (layer.resourceIdentity) {
      const next = rememberNativeSize(catalogRef.current, layer.resourceIdentity, width, height)
      if (next !== catalogRef.current) {
        catalogRef.current = next
        changed = true
      }
    } else {
      const measuredKey = `${assembly.snapshotRevisionId}|${id}`
      const current = measuredRef.current[measuredKey]
      if (!current || current.width !== width || current.height !== height) {
        measuredRef.current = { ...measuredRef.current, [measuredKey]: { width, height } }
        changed = true
      }
    }
    const mark = `${assembly.snapshotRevisionId}|${layer.resourceIdentity || id}`
    if (!confirmedRef.current.has(mark)) {
      confirmedRef.current.add(mark)
      changed = true
    }
    if (changed) setCatalogVersion((value) => value + 1)
  }

  function refuseUnsynced() {
    setPointError('La publication affichée n’est pas synchronisée. L’opération n’est pas exécutée.')
    return false
  }

  function retryGraphic() {
    setResourceError('')
    setResourceAttempt((value) => value + 1)
    void revisionQuery.refetch()
  }

  function onMeasure(layerId, event, local) {
    const assembly = graphicAssemblyRef.current
    if (tool !== 'mesure' || event.button !== 0 || !local || !assembly || graphicStatusRef.current?.availability !== 'ready') return
    const layer = assembly.layers.find((item) => item.id === layerId)
    if (!layer) return
    const point = transformPoint(worldMatrix(layer, groupById(assembly, layer.groupId)), local.x, local.y)
    setMeasure((current) => [...current, point].slice(-3))
  }

  async function placePoint(world) {
    if (!spatialReadyRef.current || !spatialActionAllowed(graphicStatusRef.current)) {
      refuseUnsynced()
      return
    }
    if (!choice.representationId || !choice.revisionId || viewMode !== 'revision') {
      setPointError('Aucune révision publiée : l’implantation n’est pas créée.')
      return
    }
    const started = tokenRef.current?.token?.id
    if (saving) return
    setSaving(true)
    const business = pendingBusinessRef.current
    try {
      const created = await createPoint(choice.representationId, business ? {
        x: world.x,
        y: world.y,
        revision_id: choice.revisionId,
        feuille_id: feuilleId,
        objet_cle: business.cle,
        symbole: 'cercle',
        couleur: '#003170',
        etat: business.previsionnel ? 'previsionnel' : 'realise',
      } : {
        x: world.x,
        y: world.y,
        revision_id: choice.revisionId,
        identification: `P${pointsRef.current.length + 1}`,
        symbole: 'cercle',
        couleur: '#003170',
        etat: 'previsionnel',
      })
      if (tokenRef.current?.token?.id !== started) return
      setPoints((current) => [...current, created])
      selectPoint(created.id)
      refreshCatalogue()
      setPointError('')
      if (business) {
        setPendingBusiness(null)
        setTool('select')
      }
      const placed = { ...created }
      pushHistory({
        async undo() {
          await deletePoint(placed.id)
          setPoints((current) => current.filter((point) => point.id !== placed.id))
          setSelectedPointId((current) => (current === placed.id ? null : current))
        },
        async redo() {
          const again = await createPoint(choice.representationId, {
            x: placed.x,
            y: placed.y,
            revision_id: placed.revision_id,
            identification: placed.identification,
            symbole: placed.symbole,
            couleur: placed.couleur,
            etat: placed.etat,
            feuille_id: placed.feuille_id,
            objet_cle: placed.objet_cle,
          })
          placed.id = again.id
          setPoints((current) => [...current, again])
          setSelectedPointId(again.id)
        },
      })
    } catch (error) {
      setPointError(error.message || 'Le point n’a pas été ajouté.')
    } finally {
      setSaving(false)
    }
  }

  async function movePoint(id, coords, commitMove) {
    if (!spatialReadyRef.current || !spatialActionAllowed(graphicStatusRef.current)) {
      if (commitMove) {
        if (dragOrigin.current?.id === id) replacePoint(dragOrigin.current)
        dragOrigin.current = null
        refuseUnsynced()
      }
      return
    }
    const started = tokenRef.current?.token?.id
    if (!commitMove) {
      if (!dragOrigin.current || dragOrigin.current.id !== id) {
        const current = pointsRef.current.find((point) => point.id === id)
        if (current) dragOrigin.current = { ...current }
      }
      setPoints((current) => current.map((point) => (point.id === id ? { ...point, x: coords.x, y: coords.y } : point)))
      return
    }
    const before = dragOrigin.current?.id === id ? dragOrigin.current : pointsRef.current.find((point) => point.id === id)
    dragOrigin.current = null
    setPoints((current) => current.map((point) => (point.id === id ? { ...point, x: coords.x, y: coords.y } : point)))
    if (saving || !before || (before.x === coords.x && before.y === coords.y)) return
    setSaving(true)
    try {
      const saved = await updatePoint(id, { ...before, x: coords.x, y: coords.y })
      if (tokenRef.current?.token?.id !== started) return
      replacePoint(saved)
      setPointError('')
      const previous = { ...before }
      pushHistory({
        async undo() {
          replacePoint(await updatePoint(previous.id, previous))
        },
        async redo() {
          replacePoint(await updatePoint(previous.id, { ...previous, x: coords.x, y: coords.y }))
        },
      })
    } catch (error) {
      replacePoint(before)
      setPointError(error.message || 'Le déplacement n’a pas été enregistré.')
    } finally {
      setSaving(false)
    }
  }

  function changePoint(point, patch) {
    if ((Object.prototype.hasOwnProperty.call(patch, 'x') || Object.prototype.hasOwnProperty.call(patch, 'y')) && !spatialActionAllowed(graphicStatusRef.current)) {
      refuseUnsynced()
      return
    }
    const pending = graphicSave.current?.id === point.id ? graphicSave.current : null
    const next = { ...(pending ? pending.next : point), ...patch }
    const previous = pending ? pending.previous : { ...point }
    replacePoint(next)
    if (pending?.timer) clearTimeout(pending.timer)
    const timer = setTimeout(() => {
      graphicSave.current = null
      void persistPointChange(previous, next)
    }, 400)
    graphicSave.current = { id: point.id, previous, next, timer }
  }

  async function persistPointChange(previous, next) {
    if ((previous.x !== next.x || previous.y !== next.y) && !spatialActionAllowed(graphicStatusRef.current)) {
      refuseUnsynced()
      return
    }
    setSaving(true)
    try {
      const saved = await updatePoint(previous.id, next)
      replacePoint(saved)
      setPointError('')
      pushHistory({
        async undo() {
          replacePoint(await updatePoint(previous.id, previous))
        },
        async redo() {
          replacePoint(await updatePoint(previous.id, saved))
        },
      })
    } catch (error) {
      replacePoint(previous)
      setPointError(error.message || 'La modification n’a pas été enregistrée.')
    } finally {
      setSaving(false)
    }
  }

  async function linkSondage(point, cle) {
    if (!feuilleId) return
    const previous = { ...point }
    setSaving(true)
    try {
      const saved = await associatePoint(point.id, { feuille_id: feuilleId, objet_cle: cle })
      replacePoint(saved)
      setPointError('')
      pushHistory({
        async undo() {
          const restored = previous.objet_cle
            ? await associatePoint(previous.id, { feuille_id: previous.feuille_id, objet_cle: previous.objet_cle })
            : await associatePoint(previous.id, { feuille_id: feuilleId, objet_cle: '' })
          replacePoint(restored)
        },
        async redo() {
          replacePoint(await associatePoint(point.id, { feuille_id: feuilleId, objet_cle: cle }))
        },
      })
    } catch (error) {
      setPointError(error.message || 'L’association métier n’a pas été enregistrée.')
    } finally {
      setSaving(false)
    }
  }

  async function removePoint(point) {
    if (point.objet_kind) {
      setPointError('Ce point est associé à un sondage.')
      return
    }
    if (!window.confirm(`Supprimer le point ${pointName(point)} ?`.trim())) return
    const snapshot = { ...point }
    setSaving(true)
    try {
      await deletePoint(point.id)
      setPoints((current) => current.filter((item) => item.id !== point.id))
      setSelectedPointId((current) => (current === point.id ? null : current))
      refreshCatalogue()
      setPointError('')
      pushHistory({
        async undo() {
          const again = await createPoint(choice.representationId, {
            x: snapshot.x,
            y: snapshot.y,
            revision_id: snapshot.revision_id,
            identification: snapshot.identification,
            symbole: snapshot.symbole,
            couleur: snapshot.couleur,
            etat: snapshot.etat,
          })
          snapshot.id = again.id
          setPoints((current) => [...current, again])
          setSelectedPointId(again.id)
        },
        async redo() {
          await deletePoint(snapshot.id)
          setPoints((current) => current.filter((item) => item.id !== snapshot.id))
          setSelectedPointId((current) => (current === snapshot.id ? null : current))
        },
      })
    } catch (error) {
      setPointError(error.message || 'Le point n’a pas été supprimé.')
    } finally {
      setSaving(false)
    }
  }

  async function runHistory(direction) {
    const source = direction === 'undo' ? historyRef.current.past : historyRef.current.future
    const command = source.pop()
    if (!command || saving) {
      if (command) source.push(command)
      return
    }
    const target = direction === 'undo' ? historyRef.current.future : historyRef.current.past
    setSaving(true)
    try {
      await command[direction]()
      target.push(command)
      setPointError('')
    } catch (error) {
      source.push(command)
      setPointError(error.message || 'L’opération n’a pas abouti.')
    } finally {
      setSaving(false)
      noteHistory()
    }
  }

  async function prepareRestitution() {
    if (!spatialActionAllowed(graphicStatusRef.current)) {
      refuseUnsynced()
      return
    }
    const revisionId = Number(feuilleId && sheetSelection?.revision_id ? sheetSelection.revision_id : choice.revisionId) || null
    if (!feuilleId || !revisionId) return
    setSaving(true)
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
      const followsSheet = sheetSelection?.revision_id && Number(sheetSelection.revision_id) !== Number(choice.revisionId)
        ? ' La publication affichée dans l’atelier n’a pas remplacé la sélection de la feuille.'
        : ''
      setPointNotice(`Restitution enregistrée, ${label}.${excluded}${followsSheet}`)
    } catch (error) {
      setPointNotice('')
      setPointError(error.message || 'La restitution n’a pas été enregistrée.')
    } finally {
      setSaving(false)
    }
  }

  async function savePlan(representationId, revisionId) {
    if (!affaireUid || !representationId || !revisionId) return
    setSaving(true)
    try {
      await designatePlanGeneral(affaireUid, { representation_id: Number(representationId), revision_id: Number(revisionId) })
      refreshCatalogue()
      setPointError('')
      setPointNotice('Plan général enregistré.')
    } catch (error) {
      setPointError(error.message || 'Le plan général n’a pas été enregistré.')
    } finally {
      setSaving(false)
    }
  }

  async function confirmAttach(point, revisionId) {
    setSaving(true)
    try {
      const saved = await attachPointRevision(point.id, Number(revisionId))
      refreshCatalogue()
      void queryClient.invalidateQueries({ queryKey: ['implantation-points'] })
      setPointError('')
      setPointNotice(`${pointName(saved)} rattachée. Les coordonnées et l’association métier sont inchangées.`)
    } catch (error) {
      setPointError(error.message || 'Le rattachement n’a pas été enregistré.')
    } finally {
      setSaving(false)
    }
  }

  useEffect(() => {
    const requested = Number(params.get('point')) || null
    if (!requested) return
    const pool = viewMode === 'general' ? affairePoints : points
    if (pool.some((point) => point.id === requested)) setSelectedPointId(requested)
  }, [viewMode, points, affairePoints, params])

  useEffect(() => {
    function onKey(event) {
      if (editingField(event.target)) return
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'z' && !event.shiftKey) {
        event.preventDefault()
        void runHistory('undo')
        return
      }
      if ((event.ctrlKey || event.metaKey) && (event.key.toLowerCase() === 'y' || (event.key.toLowerCase() === 'z' && event.shiftKey))) {
        event.preventDefault()
        void runHistory('redo')
        return
      }
      if (event.key === 'Escape' && measureRef.current.length) {
        event.preventDefault()
        setMeasure((current) => current.slice(0, -1))
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [saving])

  const figure = measureFigure(measure)
  const measureText = measure.length
    ? [figure.distance != null ? formatWorkingDistance(figure.distance, factor) : '', figure.angle ? `${reading(figure.angle.degrees)} °` : ''].filter(Boolean).join(' · ')
    : ''

  async function renamePublication(values) {
    if (!publicationDialog?.revisionId) return
    setSaving(true)
    setPublicationError('')
    try {
      await describePublication(publicationDialog.revisionId, values)
      await queryClient.invalidateQueries({ queryKey: ['implantation-publications', affaireUid] })
      await queryClient.invalidateQueries({ queryKey: ['implantation-plan-general', affaireUid] })
      await queryClient.invalidateQueries({ queryKey: ['implantation-affaire-points', affaireUid] })
      await queryClient.invalidateQueries({ queryKey: ['implantation-points'] })
      setPublicationDialog(null)
    } catch (error) {
      setPublicationError(error.message || 'Le nom n’a pas été enregistré.')
    } finally {
      setSaving(false)
    }
  }

  function askPublicationName(revision, assemblageName) {
    if (!revision) return
    setPublicationError('')
    setPublicationDialog({
      revisionId: revision.revisionId,
      numero: revision.numero,
      nom: revision.publication_nom || '',
      description: revision.description || '',
      assemblageName,
    })
  }

  return (
    <>
    <ImplantationWorkspace
      workspaceRef={workspaceRef}
      title="Implantations"
      leftLabel="Implantations"
      rightLabel="Propriétés"
      leftWidth={leftWidth}
      rightWidth={rightWidth}
      setLeftWidth={setLeftWidth}
      setRightWidth={setRightWidth}
      leftOpen={leftOpen}
      rightOpen={rightOpen}
      setLeftOpen={setLeftOpen}
      setRightOpen={setRightOpen}
      affaire={(
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <ImplantationReturnLink />
          <div className="min-w-[220px] flex-1">
            <AffaireSelectControl {...affaireState} id="implantation-atelier-affaire" tone="light" />
          </div>
          <button type="button" className={`rounded px-2 py-1 text-[12px] ${viewMode === 'revision' ? 'bg-white text-[#172033]' : 'text-white'}`} onClick={() => setViewMode('revision')}>Par révision</button>
          <button type="button" className={`rounded px-2 py-1 text-[12px] ${viewMode === 'general' ? 'bg-white text-[#172033]' : 'text-white'}`} onClick={() => setViewMode('general')}>Plan général</button>
          {viewMode === 'revision' ? (
          <>
          <label className="flex items-center gap-1 text-[12px] text-white">
            Assemblage
            <select
              aria-label="Assemblage publié"
              className="max-w-[220px] rounded bg-white px-2 py-1 text-[13px] text-[#172033]"
              value={choice.representationId || ''}
              disabled={!choice.groups.length}
              onChange={(event) => chooseRepresentation(Number(event.target.value))}
            >
              {choice.groups.length === 0 ? <option value="">Aucune publication</option> : null}
              {choice.groups.map((group) => (
                <option key={group.representationId} value={group.representationId}>{group.name}</option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-1 text-[12px] text-white">
            Révision
            <select
              aria-label="Révision publiée"
              className="rounded bg-white px-2 py-1 text-[13px] text-[#172033]"
              value={choice.revisionId || ''}
              disabled={!selectedGroup}
              onChange={(event) => choosePublication(choice.representationId, Number(event.target.value))}
            >
              {(selectedGroup?.revisions || []).map((revision) => (
                <option key={revision.revisionId} value={revision.revisionId}>{publicationOptionLabel(revision)}</option>
              ))}
            </select>
            <button type="button" className="rounded bg-white px-2 py-1 text-[12px] text-[#172033] disabled:opacity-50" disabled={!selectedRevision} onClick={() => askPublicationName(selectedRevision, selectedGroup?.name || '')}>Nom</button>
            <button type="button" className="rounded bg-white px-2 py-1 text-[12px] text-[#172033] disabled:opacity-50" disabled={!choice.revisionId || saving} title="Reprend le référentiel, les documents et leurs transformations, sans recopier les implantations" onClick={() => { void createSpecificFromPublication() }}>Plan spécifique</button>
            <button type="button" className="rounded bg-white px-2 py-1 text-[12px] text-[#172033] disabled:opacity-50" disabled={!choice.revisionId || saving} title="Désigne cette publication comme référence, sans réécrire ses points ni ses matrices" onClick={() => { void designateCurrentReference() }}>Référence</button>
          </label>
          </>
          ) : (
            <PlanGeneralControl plan={plan} groups={choice.groups} saving={saving} onDesignate={savePlan} onRename={askPublicationName} />
          )}
        </div>
      )}
      toolbar={(
        <>
          {composition.open ? composition.toolbar : null}
          {composition.open ? null : <BarButton pressed={tool === 'select'} disabled={!viewReady} title="Sélectionner une implantation" onClick={() => setTool('select')}>Sélection</BarButton>}
          {composition.open ? null : <BarButton pressed={tool === 'move'} disabled={!editing} title="Déplacer l’implantation sélectionnée" onClick={() => setTool('move')}>Déplacement</BarButton>}
          {composition.open ? null : <BarButton pressed={tool === 'pan'} disabled={!viewReady} title="Déplacer la vue, sans modifier le plan" onClick={() => setTool('pan')}>Vue</BarButton>}
          <span className="mx-1 h-4 w-px bg-border" />
          {composition.open ? <BarButton disabled={!viewReady} title="Zoom de consultation, sans modifier le facteur de restitution" onClick={() => viewportRef.current?.zoomIn()}>Consultation +</BarButton> : null}
          {composition.open ? <BarButton disabled={!viewReady} title="Zoom de consultation, sans modifier le facteur de restitution" onClick={() => viewportRef.current?.zoomOut()}>Consultation −</BarButton> : null}
          {composition.open ? null : <BarButton disabled={!viewReady} title="Zoom avant" onClick={() => viewportRef.current?.zoomIn()}>Zoom +</BarButton>}
          {composition.open ? null : <BarButton disabled={!viewReady} title="Zoom arrière" onClick={() => viewportRef.current?.zoomOut()}>Zoom −</BarButton>}
          {composition.open ? null : <BarButton disabled={!viewReady} title="Ajuster le plan publié à la fenêtre" onClick={() => viewportRef.current?.fit()}>Ajuster</BarButton>}
          {composition.open ? null : <BarButton pressed={viewState.overview} disabled={!viewReady} title="Vue d’ensemble" onClick={() => viewportRef.current?.toggleOverview()}>Vue d’ensemble</BarButton>}
          {composition.open ? null : <BarButton disabled={!viewReady} title="Plein écran" onClick={() => viewportRef.current?.toggleFullscreen()}>Plein écran</BarButton>}
          <span className="mx-1 h-4 w-px bg-border" />
          {composition.open ? null : <BarButton pressed={tool === 'mesure'} disabled={!viewReady} title="Mesurer une distance ou un angle, sans modifier le fond" onClick={() => setTool('mesure')}>Mesurer</BarButton>}
          {composition.open ? null : <BarButton pressed={tool === 'point' && !pendingBusiness} disabled={!editing} title="Ajouter une implantation libre sur la révision publiée" onClick={() => { setPendingBusiness(null); setTool('point') }}>Ajouter une implantation</BarButton>}
          {composition.open ? null : <BarButton disabled={measure.length === 0} title="Effacer les mesures temporaires" onClick={() => setMeasure([])}>Effacer</BarButton>}
          {composition.open ? null : <BarButton disabled={!editing || !canUndo || saving} title="Annuler la dernière implantation" onClick={() => { void runHistory('undo') }}>Annuler</BarButton>}
          {composition.open ? null : <BarButton disabled={!editing || !canRedo || saving} title="Rétablir l’implantation annulée" onClick={() => { void runHistory('redo') }}>Rétablir</BarButton>}
          {composition.open ? null : <BarButton disabled={!composition.allowed} title="Préparer la restitution sur la publication synchronisée, sans enregistrer" onClick={composition.enter}>Restitution rapport</BarButton>}
        </>
      )}
      left={composition.open ? composition.left : (
        <div className="flex min-h-0 flex-1 flex-col">
          <PanelTitle onCollapse={() => setLeftOpen(false)}>{viewMode === 'general' ? 'Plan général' : 'Révision'}</PanelTitle>
          <p className="border-b border-border px-3 py-1.5 text-[11px] text-text-muted">
            {affairePoints.length} implantation{affairePoints.length > 1 ? 's' : ''} · {displayedCount} affichée{displayedCount > 1 ? 's' : ''} · {unpositionableCount} non positionnable{unpositionableCount > 1 ? 's' : ''}
          </p>
          <ImplantationFilters filters={filters} choices={choices} onChange={setFilter} />
          <ul className="min-h-0 flex-1 overflow-auto px-2 py-2">
            {(viewMode === 'general' ? generalShown : filteredRevision).length === 0 ? (
              <li className="px-1 py-2 text-[13px] text-text-muted">
                {viewMode === 'general' ? 'Aucune implantation compatible avec ce fond.' : 'Aucune implantation sur cette révision.'}
              </li>
            ) : null}
            {(viewMode === 'general' ? generalShown : filteredRevision).map((point) => {
              const hidden = hiddenIds.has(point.id)
              const active = point.id === selectedPointId
              return (
                <li key={point.id} className={`mb-1 flex items-center gap-2 rounded px-2 py-1.5 ${active ? 'bg-[#e7eef8]' : 'bg-white'}`}>
                  <button type="button" className="flex min-w-0 flex-1 items-center gap-2 text-left" onClick={() => selectPoint(point.id)}>
                    <PointGlyph symbol={point.symbole} color={point.couleur} realized={point.etat === 'realise'} selected={active} />
                    <span className="min-w-0">
                      <span className="block truncate text-[13px] font-semibold text-[#172033]">{pointName(point)}</span>
                      <span className="block truncate text-[11px] text-text-muted">{point.representation_nom || point.client_key} · {publicationOptionLabel(point) || 'sans révision'}</span>
                    </span>
                  </button>
                  {viewMode === 'revision' ? (
                    <button
                      type="button"
                      title={hidden ? 'Afficher l’implantation' : 'Masquer l’implantation'}
                      aria-pressed={!hidden}
                      className="grid h-6 w-6 shrink-0 place-items-center rounded text-[#003170] hover:bg-[#e7eef8]"
                      onClick={() => toggleHidden(point.id)}
                    >
                      {hidden ? <EyeOff size={14} /> : <Eye size={14} />}
                    </button>
                  ) : null}
                </li>
              )
            })}
          </ul>
          {viewMode === 'general' ? (
            <section className="max-h-40 overflow-auto border-t border-border px-3 py-2">
              <h3 className="text-[12px] font-semibold text-[#172033]">Compatibilité non établie</h3>
              <p className="text-[11px] text-text-muted">Ces implantations restent accessibles. Leurs coordonnées ne sont pas modifiées ni projetées.</p>
              {unverifiedSpatial.length === 0 ? <p className="py-1 text-[12px] text-text-muted">Aucune.</p> : null}
              {unverifiedSpatial.map((point) => (
                <button key={point.id} type="button" className="block w-full truncate py-1 text-left text-[12px] text-[#172033]" onClick={() => selectPoint(point.id)}>
                  {pointName(point)} · {spatialListLabel(point.spatial_statut)}
                </button>
              ))}
            </section>
          ) : null}
          {viewMode === 'general' ? (
            <section className="max-h-40 overflow-auto border-t border-border px-3 py-2">
              <h3 className="text-[12px] font-semibold text-[#172033]">Non positionnables</h3>
              <p className="text-[11px] text-text-muted">Autre référentiel : elles ne sont pas projetées sur ce fond.</p>
              {unpositionable.length === 0 ? <p className="py-1 text-[12px] text-text-muted">Aucune.</p> : null}
              {unpositionable.map((point) => (
                <button key={point.id} type="button" className="block w-full truncate py-1 text-left text-[12px] text-[#172033]" onClick={() => selectPoint(point.id)}>
                  {pointName(point)} · référentiel n° {point.referentiel_id}
                </button>
              ))}
            </section>
          ) : null}
          <UnattachedSection
            points={unattached}
            publications={publications}
            saving={saving}
            onSelect={selectPoint}
            onAttach={confirmAttach}
          />
        </div>
      )}
      center={(
        <GraphicViewport
          ref={viewportRef}
          key={`${snapshotKey}-${resourceAttempt}`}
          layers={graphicAssembly ? publishedViewportLayers(graphicAssembly) : []}
          contentBounds={viewReady ? assemblyBounds(graphicAssembly) : null}
          autoFit={Boolean(frameKey)}
          tool={composition.open ? composition.tool : (editing ? tool : 'select')}
          wheelMode={composition.wheelMode}
          onCompositionWheel={composition.onWheel}
          onPlanDrag={composition.onPlanDrag}
          overlay={composition.overlay}
          showNames={false}
          fullscreenTarget={workspaceRef}
          onState={setViewState}
          onLayerPointerDown={viewReady && tool === 'mesure' ? onMeasure : undefined}
          onLayerContentSize={rememberLayerSize}
          onResourceError={setResourceError}
          coverLabel={coverLabel}
          onRetry={graphicStatus.availability === 'error' ? retryGraphic : null}
          implantations={composition.open ? [] : (viewReady ? viewportPoints : [])}
          selectedImplantationId={selectedPointId || ''}
          onSelectImplantation={selectPoint}
          onPlaceImplantation={composition.open ? undefined : (editing && tool === 'point' ? placePoint : undefined)}
          onMoveImplantation={composition.open ? undefined : (editing ? movePoint : undefined)}
          measures={measure}
          metricFactor={factor}
          instruction={viewReady && tool === 'point' ? (pendingBusiness ? `Cliquez sur le plan pour implanter ${pointName(pendingBusiness)}.` : 'Cliquez sur le plan publié pour ajouter une implantation.') : ''}
          notice={pointError || (pointNotice.includes('exclues') ? pointNotice : '')}
          label={viewMode === 'general' && !plan ? 'Désignez une révision publiée comme plan général.' : (selected ? 'Aucune représentation publiée pour cette affaire.' : 'Sélectionnez une affaire.')}
        />
      )}
      right={composition.open ? composition.right : (
        <div className="flex min-h-0 flex-1 flex-col overflow-auto">
          <PanelTitle onCollapse={() => setRightOpen(false)}>Propriétés</PanelTitle>
          {viewMode === 'revision' && feuilleId ? (
            <BusinessPointList
              label={associationLabel}
              interventionReference={pmtQuery.data?.intervention_reference || ''}
              rows={pmtQuery.data?.sondages || []}
              implantedKeys={implantedKeys}
              pendingKey={pendingBusiness?.cle || ''}
              onChoose={(row) => {
                if (!spatialReadyRef.current) {
                  refuseUnsynced()
                  return
                }
                setPendingBusiness(row)
                setTool('point')
                setPointError('')
              }}
              onPrepare={prepareRestitution}
              preparing={saving}
              spatialLocked={!spatialReady}
            />
          ) : null}
          {viewMode === 'general' && selectedPoint ? (
            <PointConsultation point={selectedPoint} onOpenOrigin={openOrigin} />
          ) : null}
          {viewMode === 'revision' && selectedPoint ? (
            <PointImplantationPanel
              points={points}
              selectedId={selectedPointId}
              showRevision={false}
              showList={false}
              onChange={changePoint}
              onDelete={removePoint}
              sondages={pmtQuery.data?.sondages || []}
              associationLabel={associationLabel}
              onAssociate={feuilleId ? linkSondage : null}
              onPrepare={feuilleId ? prepareRestitution : null}
              spatialLocked={!spatialReady}
              error={pointError}
              notice={pointNotice}
              saving={saving}
            />
          ) : viewMode === 'revision' ? (
            <p className="px-3 py-3 text-[13px] text-text-muted">{feuilleId ? 'Sélectionnez un point métier, puis cliquez sur le plan. Une implantation libre reste possible avec l’outil du bandeau.' : 'Sélectionnez une implantation pour afficher ses propriétés et ses associations.'}</p>
          ) : selectedPoint ? null : (
            <p className="px-3 py-3 text-[13px] text-text-muted">Sélectionnez une implantation pour consulter son origine. Le plan général ne crée ni ne déplace de point.</p>
          )}
        </div>
      )}
      status={(
        <>
          <span className="min-w-0 truncate">{backgroundReferentiel ? `Référentiel n° ${backgroundReferentiel}` : 'Aucun référentiel publié'}</span>
          <span className="min-w-0 truncate">{selectedPoint ? `X ${formatCoordinate(selectedPoint.x)} · Y ${formatCoordinate(selectedPoint.y)}` : (measureText || 'Coordonnées —')}</span>
          <span className="min-w-0 truncate">{factor ? `Calibration ${reading(factor)} m/px` : 'Calibration absente'}</span>
          <span>Zoom consultation {viewState.zoomPercent ?? 100} %</span>
          {composition.status ? <span className="min-w-0 truncate">{composition.status}</span> : null}
          <span>{saving ? 'Enregistrement…' : pointError ? 'Non enregistré' : graphicStatus.availability === 'loading' ? 'Chargement…' : graphicStatus.availability === 'error' || graphicStatus.availability === 'incomplete' ? 'Fond indisponible' : 'Enregistré'}</span>
        </>
      )}
    />
    <PublicationDialog
      open={Boolean(publicationDialog)}
      mode="edit"
      assemblageName={publicationDialog?.assemblageName || ''}
      numero={publicationDialog?.numero}
      initialName={publicationDialog?.nom || ''}
      initialDescription={publicationDialog?.description || ''}
      error={publicationError}
      busy={saving}
      onCancel={() => setPublicationDialog(null)}
      onConfirm={(values) => { void renamePublication(values) }}
    />
    </>
  )
}

function PlanGeneralControl({ plan, groups, saving, onDesignate, onRename }) {
  const [representationId, setRepresentationId] = useState(plan?.representation_id || groups[0]?.representationId || '')
  const [revisionId, setRevisionId] = useState(plan?.revision_id || '')
  const group = groups.find((item) => item.representationId === Number(representationId)) || null
  useEffect(() => {
    if (!plan) return
    setRepresentationId(plan.representation_id)
    setRevisionId(plan.revision_id)
  }, [plan])
  useEffect(() => {
    if (plan || representationId || !groups.length) return
    setRepresentationId(groups[0].representationId)
    setRevisionId(groups[0].revisions.at(-1)?.revisionId || '')
  }, [groups, plan, representationId])
  const chosen = group?.revisions.find((item) => item.revisionId === Number(revisionId))
  return (
    <div className="flex flex-wrap items-center gap-1 text-[12px] text-white">
      <span>{plan ? publicationOptionLabel(plan, { suffix: plan.nom }) : 'Aucun plan général'}</span>
      <select aria-label="Représentation du plan général" className="max-w-[180px] rounded bg-white px-2 py-1 text-[13px] text-[#172033]" value={representationId || ''} onChange={(event) => { setRepresentationId(Number(event.target.value)); setRevisionId('') }}>
        {groups.map((item) => <option key={item.representationId} value={item.representationId}>{item.name}</option>)}
      </select>
      <select aria-label="Révision du plan général" className="rounded bg-white px-2 py-1 text-[13px] text-[#172033]" value={revisionId || ''} onChange={(event) => setRevisionId(Number(event.target.value))}>
        <option value="">Révision</option>
        {(group?.revisions || []).map((item) => <option key={item.revisionId} value={item.revisionId}>{publicationOptionLabel(item)}</option>)}
      </select>
      <button type="button" className="rounded bg-white px-2 py-1 text-[12px] text-[#172033] disabled:opacity-50" disabled={!chosen} onClick={() => onRename?.(chosen, group?.name || '')}>Nom</button>
      <button type="button" className="rounded bg-white px-2 py-1 text-[12px] text-[#172033] disabled:opacity-50" disabled={saving || !representationId || !revisionId} onClick={() => onDesignate(representationId, revisionId)}>
        {plan ? 'Remplacer le plan général' : 'Désigner le plan général'}
      </button>
      {chosen ? <span className="text-[11px]">{publicationOptionLabel(chosen)}</span> : null}
    </div>
  )
}

function UnattachedSection({ points, publications, saving, onSelect, onAttach }) {
  const [drafts, setDrafts] = useState({})
  const [pending, setPending] = useState(null)
  return (
    <section className="max-h-52 overflow-auto border-t border-border px-3 py-2">
      <h3 className="text-[12px] font-semibold text-[#172033]">Implantations sans révision</h3>
      {points.length === 0 ? <p className="py-1 text-[12px] text-text-muted">Aucune.</p> : null}
      {points.map((point) => {
        const options = publications.filter((item) => item.referentiel_id === point.referentiel_id)
        const selected = drafts[point.id] || ''
        const option = options.find((item) => item.revision_id === Number(selected))
        const confirming = pending === point.id && option
        return (
          <div key={point.id} className="mt-2 rounded border border-border px-2 py-1.5">
            <button type="button" className="block max-w-full truncate text-left text-[13px] font-semibold text-[#172033]" onClick={() => onSelect(point.id)}>{pointName(point)}</button>
            <p className="text-[11px] text-text-muted">Référentiel n° {point.referentiel_id} · X {formatCoordinate(point.x)} · Y {formatCoordinate(point.y)}</p>
            <select aria-label={`Révision pour ${pointName(point)}`} className="mt-1 w-full rounded border border-border px-1 py-1 text-[12px]" value={selected} onChange={(event) => { setDrafts((current) => ({ ...current, [point.id]: event.target.value })); setPending(null) }}>
              <option value="">Choisir une révision</option>
              {options.map((item) => <option key={item.revision_id} value={item.revision_id}>{publicationOptionLabel(item, { suffix: item.nom })}</option>)}
            </select>
            {confirming ? <p className="mt-1 text-[11px] text-[#172033]">Rattacher à « {option.nom} », {publicationOptionLabel(option)}. Les coordonnées et l’association métier restent inchangées.</p> : null}
            <button type="button" className="mt-1 rounded border border-border px-2 py-1 text-[12px] disabled:opacity-50" disabled={!option || saving} onClick={() => { if (!confirming) { setPending(point.id); return }; void onAttach(point, option.revision_id) }}>
              {confirming ? 'Confirmer le rattachement' : 'Rattacher'}
            </button>
          </div>
        )
      })}
    </section>
  )
}

function BusinessPointList({ label, interventionReference = '', rows, implantedKeys, pendingKey, onChoose, onPrepare, preparing = false, spatialLocked = false }) {
  const remaining = rows.filter((row) => !implantedKeys.has(String(row.cle))).length
  return (
    <section className="border-b border-border px-3 py-2">
      <div className="flex items-start justify-between gap-2">
        <div className="text-[12px] font-semibold text-[#172033]">{label}</div>
        {onPrepare ? (
          <button type="button" className="shrink-0 rounded border border-border px-2 py-1 text-[12px] disabled:opacity-50" disabled={preparing || spatialLocked} onClick={onPrepare}>
            Préparer la restitution
          </button>
        ) : null}
      </div>
      {interventionReference ? <p className="mt-0.5 text-[11px] text-text-muted">Intervention {interventionReference}</p> : null}
      <p className="mt-0.5 text-[11px] text-text-muted">
        {rows.length === 0 ? 'Aucun point métier sur cette feuille.' : `${rows.length - remaining} implanté${rows.length - remaining > 1 ? 's' : ''} · ${remaining} restant${remaining > 1 ? 's' : ''}`}
      </p>
      {rows.length ? (
        <ul className="mt-2 max-h-48 overflow-auto">
          {rows.map((row) => {
            const implanted = implantedKeys.has(String(row.cle))
            const pending = pendingKey === row.cle
            return (
              <li key={row.cle} className={`mb-1 flex items-center justify-between gap-2 rounded px-2 py-1.5 ${pending ? 'bg-[#e7eef8]' : 'bg-white'}`}>
                <span className="min-w-0">
                  <span className="block truncate text-[13px] font-semibold text-[#172033]">{pointName(row)}</span>
                  <span className="block text-[11px] text-text-muted">{implanted ? 'Déjà implanté' : 'À implanter'}</span>
                </span>
                <button
                  type="button"
                  className="shrink-0 rounded border border-border px-2 py-1 text-[12px] disabled:opacity-50"
                  disabled={implanted || spatialLocked}
                  onClick={() => onChoose(row)}
                >
                  {pending ? 'Cliquez sur le plan' : 'Implanter'}
                </button>
              </li>
            )
          })}
        </ul>
      ) : null}
    </section>
  )
}
