import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import Button from '@/components/ui/Button'
import DeFeuilleWorksheet from '@/components/de/DeFeuilleWorksheet'
import EssaiCorrectionBanner from '@/components/essais/EssaiCorrectionBanner'
import { applyDeComputedFields } from '@/lib/de/compute'
import {
  buildDeRuntimePayload,
  resolveDeDraftFromFeuille,
  toDeDraft,
} from '@/lib/de/runtime'
import EssaiLifecycleBar from '@/components/essais/EssaiLifecycleBar'
import { getFeuilleValidationInfo, isRecordLocked } from '@/lib/essaiValidation'
import { normalizePositionCodes } from '@/lib/positionCodes'
import { businessReturnPath } from '@/lib/detailNavigation'
import { equipmentNoLongerUsable } from '@/components/essais/TrialEquipmentSelect'
import { persistTerrainFeuille } from '@/lib/terrainFeuilleFromIntervention'
import { feuillesTerrainApi, qualiteApi } from '@/services/api'
import EssaiQuickSwitcher from '@/components/essais/EssaiQuickSwitcher'
import { WorksheetMain, WorksheetPageShell, WorksheetSubbar, WorksheetTopbar } from '@/components/layout/FicheLayout'
import { feuilleHeaderIdentity } from '@/lib/feuilleHeaderIdentity'

function resolveFeuilleUid(paramsUid, searchParams) {
  const fromPath = String(paramsUid || '').trim()
  if (fromPath) return fromPath
  return String(searchParams.get('feuille_uid') || searchParams.get('source_uid') || '').trim()
}

export default function ModeleDEPage() {
  const navigate = useNavigate()
  const params = useParams()
  const [searchParams] = useSearchParams()
  const uid = resolveFeuilleUid(params.uid, searchParams)

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)
  const [feuilleRef, setFeuilleRef] = useState('')
  const [feuillePayload, setFeuillePayload] = useState({})
  const [feuilleData, setFeuilleData] = useState(null)
  const [draft, setDraft] = useState({ meta: {}, points_rows: [] })
  const [savedDraftSnapshot, setSavedDraftSnapshot] = useState('')
  const [equipmentOptions, setEquipmentOptions] = useState([])
  const [equipmentLoading, setEquipmentLoading] = useState(false)
  const [equipmentError, setEquipmentError] = useState('')

  const returnToRaw = String(searchParams.get('return_to') || '').trim()
  const returnTo = returnToRaw || businessReturnPath(searchParams, {
    parentPath: feuilleData?.intervention_id ? `/interventions/${feuilleData.intervention_id}` : '',
  })

  const feuilleLinks = useMemo(() => ({
    interventionId: String(
      feuilleData?.intervention_id
      || feuillePayload?.intervention_id
      || '',
    ),
    demandeId: String(feuilleData?.demande_id || feuillePayload?.demande_id || ''),
    campagneId: String(
      feuilleData?.campagne_id
      || feuilleData?.campaign_id
      || feuillePayload?.campagne_id
      || feuillePayload?.campaign_id
      || '',
    ),
  }), [feuilleData, feuillePayload])

  const currentDraftSnapshot = useMemo(() => JSON.stringify(draft || {}), [draft])
  const hasUnsavedChanges = Boolean(savedDraftSnapshot) && currentDraftSnapshot !== savedDraftSnapshot
  const validationInfo = useMemo(
    () => getFeuilleValidationInfo({ ...feuilleData, payload: feuillePayload }),
    [feuilleData, feuillePayload],
  )
  const isFormLocked = isRecordLocked(feuilleData, validationInfo)

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        setLoading(true)
        setError('')
        if (!uid || uid === 'new') {
          const empty = toDeDraft({})
          if (cancelled) return
          setFeuilleData(null)
          setFeuilleRef('Brouillon non enregistré')
          setFeuillePayload({})
          setDraft(empty)
          setSavedDraftSnapshot(JSON.stringify(empty))
          setSelectedFeuilleUid('')
          setLoading(false)
          return
        }
        const data = await feuillesTerrainApi.get(uid)
        if (cancelled) return
        if (String(data?.code_feuille || '').trim().toUpperCase() !== 'DE') {
          throw new Error('Cette feuille terrain n’est pas une feuille DE.')
        }
        const payload = data?.payload && typeof data.payload === 'object' ? data.payload : {}
        const hydratedDraft = resolveDeDraftFromFeuille({ ...data, payload })
        setFeuilleData(data)
        setFeuilleRef(String(data?.reference || `#${uid}`))
        setFeuillePayload(payload)
        setDraft(hydratedDraft)
        setSavedDraftSnapshot(JSON.stringify(hydratedDraft))
      } catch (e) {
        if (!cancelled) setError(e?.message || 'Impossible de charger la feuille DE.')
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => { cancelled = true }
  }, [uid])

  async function handleSave() {
    const interventionId = searchParams.get('intervention_id') || feuilleLinks.interventionId
    const unsaved = !uid || uid === 'new'
    if (!unsaved && !hasUnsavedChanges) {
      setResult({ type: 'ok', msg: 'Feuille DE inchangée. Le résultat historique est conservé.' })
      return true
    }
    const runtimeValues = buildDeRuntimePayload(draft)
    const snapshot = runtimeValues?.meta?.equipment_snapshot
    if (snapshot?.equipment_id) {
      try {
        const rows = await qualiteApi.equipmentCandidates.list('gammadensimetre', {
          interventionId,
        })
        const current = (Array.isArray(rows) ? rows : []).find((item) => item.equipment_id === snapshot.equipment_id)
        if (equipmentNoLongerUsable(snapshot, current)) {
          const keep = window.confirm("Le matériel sélectionné n'est plus utilisable actuellement. Enregistrer en conservant la situation figée lors de l'essai ?")
          if (!keep) return false
        }
      } catch {
        setResult({ type: 'err', msg: "Impossible de vérifier l'utilisabilité actuelle du gammadensimètre." })
        return false
      }
    }
    try {
      const nextPayload = {
        ...(feuillePayload && typeof feuillePayload === 'object' ? feuillePayload : {}),
        ...runtimeValues,
      }
      const persisted = await persistTerrainFeuille({
        uid,
        interventionId,
        code: 'DE',
        label: 'Densité enrobés',
        payload: nextPayload,
        dateFeuille: runtimeValues.meta?.date_essai || feuilleData?.date_feuille || '',
        operateur: runtimeValues.meta?.operateur || feuilleData?.operateur || '',
      })
      if (persisted.reference) setFeuilleRef(persisted.reference)
      if (persisted.created) {
        const query = new URLSearchParams()
        if (returnToRaw) query.set('return_to', returnToRaw)
        navigate(`/modeles/de/${encodeURIComponent(persisted.feuilleUid)}${query.toString() ? `?${query}` : ''}`, { replace: true })
      }
      setFeuillePayload(nextPayload)
      const savedDraft = toDeDraft(runtimeValues)
      setDraft(savedDraft)
      setSavedDraftSnapshot(JSON.stringify(savedDraft))
      setResult({ type: 'ok', msg: 'Feuille DE enregistrée.' })
      return true
    } catch (e) {
      setResult({ type: 'err', msg: e?.message || 'Enregistrement impossible.' })
      return false
    }
  }

  function openReport() {
    const params = new URLSearchParams()
    params.set('mode', 'work')
    params.set('source_kind', 'feuille_terrain')
    params.set('source_family', 'terrain')
    params.set('source_uid', String(uid || ''))
    params.set('feuille_uid', String(uid || ''))
    if (feuilleLinks.demandeId) params.set('demande_id', feuilleLinks.demandeId)
    if (feuilleLinks.interventionId) params.set('intervention_id', feuilleLinks.interventionId)
    if (feuilleLinks.campagneId) params.set('campagne_id', feuilleLinks.campagneId)
    params.set('return_to', `/modeles/de/${encodeURIComponent(String(uid || ''))}${searchParams.toString() ? `?${searchParams.toString()}` : ''}`)
    navigate(`/rapports/de/view?${params.toString()}`)
  }

  function handleMetaChange(key, value) {
    setDraft((prev) => {
      const prevMeta = { ...(prev?.meta || {}) }
      const nextMeta = { ...prevMeta, [key]: value }
      if (key !== 'mvre') return { ...prev, meta: nextMeta }
      const rows = Array.isArray(prev?.points_rows) ? prev.points_rows : []
      const nextRows = rows.map((row) => applyDeComputedFields(row, value, 'mvre'))
      return { ...prev, meta: nextMeta, points_rows: nextRows }
    })
  }

  function handleRowChange(index, key, value) {
    setDraft((prev) => {
      const rows = Array.isArray(prev?.points_rows) ? [...prev.points_rows] : []
      const nextRow = {
        ...(rows[index] || {}),
        [key]: key === 'position_codes' ? normalizePositionCodes(value) : value,
      }
      rows[index] = applyDeComputedFields(nextRow, prev?.meta?.mvre, key)
      return { ...prev, points_rows: rows }
    })
  }

  function handleAddRow() {
    setDraft((prev) => ({
      ...prev,
      points_rows: [
        ...(Array.isArray(prev?.points_rows) ? prev.points_rows : []),
        {
          id: Date.now(),
          point: '',
          profil: '',
          position_codes: [],
          masse_volumique: '',
          compacite_pct: '',
          vides_pct: '',
          observations: '',
        },
      ],
    }))
  }

  function handleRemoveRow(index) {
    setDraft((prev) => ({
      ...prev,
      points_rows: (Array.isArray(prev?.points_rows) ? prev.points_rows : []).filter((_, idx) => idx !== index),
    }))
  }

  function goBack() {
    navigate(returnTo)
  }

  function navTarget(path, id) {
    const normalized = String(id || '').trim()
    return normalized ? `${path}/${encodeURIComponent(normalized)}` : ''
  }

  function renderContextButton(label, path, id) {
    const target = navTarget(path, id)
    const hasId = Boolean(target)
    return (
      <Button
        key={label}
        variant="secondary"
        size="sm"
        disabled={!hasId}
        onClick={() => (hasId ? navigate(target) : null)}
      >
        {label}
      </Button>
    )
  }

  function openCampaignContext() {
    const campaignId = String(feuilleLinks.campagneId || '').trim()
    if (!campaignId) return
    const query = returnTo ? `?return_to=${encodeURIComponent(returnTo)}` : ''
    navigate(`/campagnes/${encodeURIComponent(campaignId)}${query}`)
  }

  if (loading) {
    return (
      <WorksheetPageShell>
        <div className="py-10 text-center text-sm text-text-muted">Chargement feuille DE...</div>
      </WorksheetPageShell>
    )
  }

  if (error) {
    return (
      <WorksheetPageShell>
        <div className="mx-auto max-w-[1280px] px-6 py-6">
          <div className="rounded-lg border border-[#f0a0a0] bg-[#fcebeb] px-4 py-3 text-sm text-[#a32d2d]">
            {error}
          </div>
        </div>
      </WorksheetPageShell>
    )
  }

  return (
    <WorksheetPageShell>
      <WorksheetTopbar
        backLabel="← Retour"
        onBack={goBack}
        eyebrow="Feuille essai"
        title="Feuille DE"
        subtitle={feuilleRef || undefined}
        identity={feuilleHeaderIdentity(feuilleData)}
      >
        {renderContextButton('Demande', '/demandes', feuilleLinks.demandeId)}
        {renderContextButton('Intervention', '/interventions', feuilleLinks.interventionId)}
        <Button
          variant="secondary"
          size="sm"
          disabled={!feuilleLinks.campagneId}
          onClick={openCampaignContext}
        >
          Campagne
        </Button>
      </WorksheetTopbar>

      <WorksheetSubbar>
        <EssaiQuickSwitcher
          identity={uid && uid !== 'new' ? `feuille:${uid}` : ''}
          code="DE"
          chantier={feuilleData?.affaire_chantier || feuilleData?.chantier || ''}
          dirty={hasUnsavedChanges}
          onSave={handleSave}
        />
        <div className="ml-auto flex flex-wrap items-center justify-end gap-2">
          <EssaiLifecycleBar
            placement="bar"
            validation={validationInfo}
            lifecycle={feuilleData}
            realDate={feuilleData?.payload?.meta?.date_essai || ''}
            reportId={uid ? `DE:${uid}` : ''}
            onReload={async () => {
              if (!uid || uid === 'new') return
              const data = await feuillesTerrainApi.get(uid)
              setFeuilleData(data)
            }}
          />
          <Button variant="primary" size="sm" onClick={handleSave} disabled={isFormLocked}>Enregistrer</Button>
          <Button variant="secondary" size="sm" onClick={openReport}>Imprimer / Rapport</Button>
        </div>
      </WorksheetSubbar>

      <WorksheetMain>
          <EssaiCorrectionBanner
            validation={validationInfo}
            essaiLabel="essai DE"
            reportId={uid ? `DE:${uid}` : ''}
            onReload={async () => {
              if (!uid || uid === 'new') return
              const data = await feuillesTerrainApi.get(uid)
              setFeuilleData(data)
            }}
          />
          <DeFeuilleWorksheet
            norme={String(feuilleData?.norme || '').trim() || 'NF P 98-241-1'}
            draft={draft}
            equipmentOptions={equipmentOptions}
            equipmentLoading={equipmentLoading}
            equipmentError={equipmentError}
            interventionId={feuilleLinks.interventionId}
            onMetaChange={handleMetaChange}
            onRowChange={handleRowChange}
            onAddRow={handleAddRow}
            onRemoveRow={handleRemoveRow}
            preserveStoredSummary={!hasUnsavedChanges}
          />

          {result ? (
            <div className={`rounded-lg border px-3 py-2 text-xs ${result.type === 'ok' ? 'border-[#b6d98b] bg-[#eaf3de] text-[#3b6d11]' : 'border-[#f0a0a0] bg-[#fcebeb] text-[#a32d2d]'}`}>
              {result.msg}
            </div>
          ) : null}
      </WorksheetMain>
    </WorksheetPageShell>
  )
}
