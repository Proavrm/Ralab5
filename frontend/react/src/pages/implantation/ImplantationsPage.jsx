import { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Eye, EyeOff } from 'lucide-react'
import { PointGlyph } from '@/components/implantation/GraphicViewport'
import GraphicViewport from '@/components/implantation/GraphicViewport'
import { AffaireSelectControl, useImplantationAffaire } from '@/components/implantation/ImplantationFrame'
import ImplantationReturnLink from '@/components/implantation/ImplantationReturnLink'
import ImplantationWorkspace from '@/components/implantation/ImplantationWorkspace'
import PointImplantationPanel from '@/components/implantation/PointImplantationPanel'
import { assemblyBounds, groupById, noteContentSize, transformPoint, worldMatrix } from '@/lib/implantation/assemblyModel'
import { assemblyFromDocument } from '@/lib/implantation/assemblyPersistence'
import { formatWorkingDistance, measureFigure } from '@/lib/implantation/measureDisplay'
import { publishedViewportLayers, shownImplantations } from '@/lib/implantation/publishedView'
import { formatCoordinate } from '@/lib/implantation/graphicStyle'
import { selectPublished } from '@/lib/implantation/publishedSelection'
import { symbolById } from '@/lib/implantation/symbolLibrary'
import {
  associatePoint,
  createPoint,
  deletePoint,
  listPoints,
  listPublications,
  openPublishedRevision,
  pmtImplantationContext,
  prepareImplantationRestitution,
  updatePoint,
} from '@/services/implantationApi'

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
  const [viewState, setViewState] = useState({ zoomPercent: 100, scale: 1 })
  const [measure, setMeasure] = useState([])
  const [publishedAssembly, setPublishedAssembly] = useState(null)
  const [points, setPoints] = useState([])
  const [selectedPointId, setSelectedPointId] = useState(null)
  const [hiddenIds, setHiddenIds] = useState(() => new Set())
  const [pointError, setPointError] = useState('')
  const [pointNotice, setPointNotice] = useState('')
  const [saving, setSaving] = useState(false)
  const [historyVersion, setHistoryVersion] = useState(0)
  const pointsRef = useRef(points)
  const graphicSave = useRef(null)
  const dragOrigin = useRef(null)
  const historyRef = useRef({ past: [], future: [] })
  const measureRef = useRef(measure)
  pointsRef.current = points
  measureRef.current = measure

  const publicationsQuery = useQuery({
    queryKey: ['implantation-publications', affaireUid],
    queryFn: () => listPublications(affaireUid),
    enabled: Boolean(affaireUid),
  })
  const publications = Array.isArray(publicationsQuery.data) ? publicationsQuery.data : []
  const choice = useMemo(() => selectPublished({
    publications,
    representationId: Number(requestedRepresentation) || null,
    revisionId: Number(requestedRevision) || null,
  }), [publications, requestedRepresentation, requestedRevision])
  const selectedGroup = choice.groups.find((group) => group.representationId === choice.representationId) || null
  const pmtQuery = useQuery({
    queryKey: ['implantation-pmt', feuilleId],
    queryFn: () => pmtImplantationContext(feuilleId),
    enabled: Boolean(feuilleId),
  })
  useEffect(() => {
    const affaireId = pmtQuery.data?.affaire_id
    if (affaireId) affaireState.select(affaireId)
  }, [pmtQuery.data?.affaire_id])
  useEffect(() => {
    if (!publicationsQuery.isSuccess) return
    const representation = choice.representationId ? String(choice.representationId) : ''
    const revision = choice.revisionId ? String(choice.revisionId) : ''
    if (representation === requestedRepresentation && revision === requestedRevision) return
    const next = new URLSearchParams(params)
    if (representation) next.set('representation', representation)
    else next.delete('representation')
    if (revision) next.set('revision', revision)
    else next.delete('revision')
    setParams(next, { replace: true })
  }, [publicationsQuery.isSuccess, choice.representationId, choice.revisionId, requestedRepresentation, requestedRevision, params, setParams])
  const revisionQuery = useQuery({
    queryKey: ['implantation-revision', choice.revisionId],
    queryFn: () => openPublishedRevision(choice.revisionId),
    enabled: Boolean(choice.revisionId),
  })
  const pointsQuery = useQuery({
    queryKey: ['implantation-points', choice.representationId],
    queryFn: () => listPoints(choice.representationId),
    enabled: Boolean(choice.representationId),
  })
  useEffect(() => {
    if (revisionQuery.data) setPublishedAssembly(assemblyFromDocument(revisionQuery.data))
  }, [revisionQuery.data])
  useEffect(() => {
    if (Array.isArray(pointsQuery.data)) setPoints(pointsQuery.data)
  }, [pointsQuery.data])
  useEffect(() => {
    historyRef.current = { past: [], future: [] }
    setHistoryVersion((value) => value + 1)
    setHiddenIds(new Set())
    setSelectedPointId(null)
    setMeasure([])
  }, [choice.representationId])

  const shown = useMemo(() => shownImplantations(points, hiddenIds), [points, hiddenIds])
  const selectedPoint = points.find((point) => point.id === selectedPointId) || null
  const factor = publishedAssembly?.calibration?.factor > 0 ? publishedAssembly.calibration.factor : null
  const ready = Boolean(choice.revisionId)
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
    const next = new URLSearchParams(params)
    if (representationId) next.set('representation', String(representationId))
    else next.delete('representation')
    if (revisionId) next.set('revision', String(revisionId))
    else next.delete('revision')
    setParams(next, { replace: true })
  }

  function chooseRepresentation(representationId) {
    const group = choice.groups.find((item) => item.representationId === representationId)
    choosePublication(representationId, group?.revisions.at(-1)?.revisionId || null)
  }

  function toggleHidden(pointId) {
    setHiddenIds((current) => {
      const next = new Set(current)
      if (next.has(pointId)) next.delete(pointId)
      else next.add(pointId)
      return next
    })
  }

  function onMeasure(layerId, event, local) {
    if (tool !== 'mesure' || event.button !== 0 || !local || !publishedAssembly) return
    const layer = publishedAssembly.layers.find((item) => item.id === layerId)
    if (!layer) return
    const point = transformPoint(worldMatrix(layer, groupById(publishedAssembly, layer.groupId)), local.x, local.y)
    setMeasure((current) => [...current, point].slice(-3))
  }

  async function placePoint(world) {
    if (!choice.representationId) {
      setPointError('Aucune représentation publiée : l’implantation n’est pas créée.')
      return
    }
    if (saving) return
    setSaving(true)
    try {
      const created = await createPoint(choice.representationId, {
        x: world.x,
        y: world.y,
        identification: `P${pointsRef.current.length + 1}`,
        symbole: 'cercle',
        couleur: '#003170',
        etat: 'previsionnel',
      })
      setPoints((current) => [...current, created])
      setSelectedPointId(created.id)
      setPointError('')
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
            identification: placed.identification,
            symbole: placed.symbole,
            couleur: placed.couleur,
            etat: placed.etat,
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
      setPointError(error.message || 'Le sondage n’a pas été associé.')
    } finally {
      setSaving(false)
    }
  }

  async function removePoint(point) {
    if (point.objet_kind) {
      setPointError('Ce point est associé à un sondage.')
      return
    }
    if (!window.confirm(`Supprimer le point ${point.identification || ''} ?`.trim())) return
    const snapshot = { ...point }
    setSaving(true)
    try {
      await deletePoint(point.id)
      setPoints((current) => current.filter((item) => item.id !== point.id))
      setSelectedPointId((current) => (current === point.id ? null : current))
      setPointError('')
      pushHistory({
        async undo() {
          const again = await createPoint(choice.representationId, {
            x: snapshot.x,
            y: snapshot.y,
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
    if (!feuilleId || !choice.revisionId) return
    setSaving(true)
    try {
      const saved = await prepareImplantationRestitution(feuilleId, choice.revisionId)
      setPointError('')
      setPointNotice(`Restitution enregistrée, révision publiée n° ${saved.revision_numero}.`)
    } catch (error) {
      setPointNotice('')
      setPointError(error.message || 'La restitution n’a pas été enregistrée.')
    } finally {
      setSaving(false)
    }
  }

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

  return (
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
                <option key={revision.revisionId} value={revision.revisionId}>{`Publiée n° ${revision.numero}`}</option>
              ))}
            </select>
          </label>
        </div>
      )}
      toolbar={(
        <>
          <BarButton pressed={tool === 'select'} disabled={!ready} title="Sélectionner une implantation" onClick={() => setTool('select')}>Sélection</BarButton>
          <BarButton pressed={tool === 'move'} disabled={!ready} title="Déplacer l’implantation sélectionnée" onClick={() => setTool('move')}>Déplacement</BarButton>
          <BarButton pressed={tool === 'pan'} disabled={!ready} title="Déplacer la vue, sans modifier le plan" onClick={() => setTool('pan')}>Vue</BarButton>
          <span className="mx-1 h-4 w-px bg-border" />
          <BarButton disabled={!ready} title="Zoom avant" onClick={() => viewportRef.current?.zoomIn()}>Zoom +</BarButton>
          <BarButton disabled={!ready} title="Zoom arrière" onClick={() => viewportRef.current?.zoomOut()}>Zoom −</BarButton>
          <BarButton disabled={!ready} title="Ajuster le plan publié à la fenêtre" onClick={() => viewportRef.current?.fit()}>Ajuster</BarButton>
          <BarButton pressed={viewState.overview} disabled={!ready} title="Vue d’ensemble" onClick={() => viewportRef.current?.toggleOverview()}>Vue d’ensemble</BarButton>
          <BarButton disabled={!ready} title="Plein écran" onClick={() => viewportRef.current?.toggleFullscreen()}>Plein écran</BarButton>
          <span className="mx-1 h-4 w-px bg-border" />
          <BarButton pressed={tool === 'mesure'} disabled={!ready} title="Mesurer une distance ou un angle, sans modifier le fond" onClick={() => setTool('mesure')}>Mesurer</BarButton>
          <BarButton pressed={tool === 'point'} disabled={!ready} title="Ajouter une implantation sur le plan publié" onClick={() => setTool('point')}>Ajouter une implantation</BarButton>
          <BarButton disabled={measure.length === 0} title="Effacer les mesures temporaires" onClick={() => setMeasure([])}>Effacer</BarButton>
          <BarButton disabled={!canUndo || saving} title="Annuler la dernière implantation" onClick={() => { void runHistory('undo') }}>Annuler</BarButton>
          <BarButton disabled={!canRedo || saving} title="Rétablir l’implantation annulée" onClick={() => { void runHistory('redo') }}>Rétablir</BarButton>
        </>
      )}
      left={(
        <div className="flex min-h-0 flex-1 flex-col">
          <PanelTitle onCollapse={() => setLeftOpen(false)}>Implantations</PanelTitle>
          <ul className="min-h-0 flex-1 overflow-auto px-2 py-2">
            {points.length === 0 ? <li className="px-1 py-2 text-[13px] text-text-muted">Aucune implantation dans ce référentiel.</li> : null}
            {points.map((point) => {
              const hidden = hiddenIds.has(point.id)
              const active = point.id === selectedPointId
              return (
                <li key={point.id} className={`mb-1 flex items-center gap-2 rounded px-2 py-1.5 ${active ? 'bg-[#e7eef8]' : 'bg-white'}`}>
                  <button type="button" className="flex min-w-0 flex-1 items-center gap-2 text-left" onClick={() => setSelectedPointId(point.id)}>
                    <PointGlyph symbol={point.symbole} color={point.couleur} realized={point.etat === 'realise'} selected={active} />
                    <span className="min-w-0">
                      <span className="block truncate text-[13px] font-semibold text-[#172033]">{point.identification || 'Sans nom'}</span>
                      <span className="block truncate text-[11px] text-text-muted">{point.client_key} · {symbolById(point.symbole).label} · {point.etat === 'realise' ? 'Réalisée' : 'Prévisionnelle'}</span>
                    </span>
                  </button>
                  <button
                    type="button"
                    title={hidden ? 'Afficher l’implantation' : 'Masquer l’implantation'}
                    aria-pressed={!hidden}
                    className="grid h-6 w-6 shrink-0 place-items-center rounded text-[#003170] hover:bg-[#e7eef8]"
                    onClick={() => toggleHidden(point.id)}
                  >
                    {hidden ? <EyeOff size={14} /> : <Eye size={14} />}
                  </button>
                </li>
              )
            })}
          </ul>
        </div>
      )}
      center={(
        <GraphicViewport
          ref={viewportRef}
          key={choice.revisionId || 'sans-publication'}
          layers={ready ? publishedViewportLayers(publishedAssembly) : []}
          contentBounds={assemblyBounds(publishedAssembly || { layers: [] })}
          autoFit
          tool={ready ? tool : 'select'}
          showNames={false}
          fullscreenTarget={workspaceRef}
          onState={setViewState}
          onLayerPointerDown={tool === 'mesure' ? onMeasure : undefined}
          onLayerContentSize={(id, width, height) => setPublishedAssembly((current) => (current ? noteContentSize(current, id, width, height) : current))}
          implantations={shown}
          selectedImplantationId={selectedPointId || ''}
          onSelectImplantation={setSelectedPointId}
          onPlaceImplantation={tool === 'point' ? placePoint : undefined}
          onMoveImplantation={movePoint}
          measures={measure}
          metricFactor={factor}
          instruction={tool === 'point' ? 'Cliquez sur le plan publié pour ajouter une implantation.' : ''}
          notice={pointError}
          label={selected ? 'Aucune représentation publiée pour cette affaire.' : 'Sélectionnez une affaire.'}
        />
      )}
      right={(
        <div className="flex min-h-0 flex-1 flex-col overflow-auto">
          <PanelTitle onCollapse={() => setRightOpen(false)}>Propriétés</PanelTitle>
          {selectedPoint ? (
            <PointImplantationPanel
              points={points}
              selectedId={selectedPointId}
              showRevision={false}
              showList={false}
              onChange={changePoint}
              onDelete={removePoint}
              sondages={pmtQuery.data?.sondages || []}
              onAssociate={feuilleId ? linkSondage : null}
              onPrepare={feuilleId ? prepareRestitution : null}
              error={pointError}
              notice={pointNotice}
              saving={saving}
            />
          ) : (
            <p className="px-3 py-3 text-[13px] text-text-muted">Sélectionnez une implantation pour afficher ses propriétés et ses associations.</p>
          )}
        </div>
      )}
      status={(
        <>
          <span className="min-w-0 truncate">{choice.referentielId ? `Référentiel n° ${choice.referentielId}` : 'Aucun référentiel publié'}</span>
          <span className="min-w-0 truncate">{selectedPoint ? `X ${formatCoordinate(selectedPoint.x)} · Y ${formatCoordinate(selectedPoint.y)}` : (measureText || 'Coordonnées —')}</span>
          <span className="min-w-0 truncate">{factor ? `Calibration ${reading(factor)} m/px` : 'Calibration absente'}</span>
          <span>Zoom {viewState.zoomPercent ?? 100} %</span>
          <span>{saving ? 'Enregistrement…' : pointError ? 'Non enregistré' : 'Enregistré'}</span>
        </>
      )}
    />
  )
}
