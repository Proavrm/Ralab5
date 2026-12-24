import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import Button from '@/components/ui/Button'
import EssaiCorrectionBanner from '@/components/essais/EssaiCorrectionBanner'
import EssaiLifecycleBar from '@/components/essais/EssaiLifecycleBar'
import { getFeuilleValidationInfo, isFeuilleRapportLocked } from '@/lib/essaiValidation'
import { LABO_ESSAIS_PATH, resolveReturnTo } from '@/lib/detailNavigation'
import { persistTerrainFeuille } from '@/lib/terrainFeuilleFromIntervention'
import { feuillesTerrainApi } from '@/services/api'
import EssaiQuickSwitcher from '@/components/essais/EssaiQuickSwitcher'
import { WorksheetMain, WorksheetPageShell, WorksheetSubbar, WorksheetTopbar } from '@/components/layout/FicheLayout'
import { feuilleHeaderIdentity } from '@/lib/feuilleHeaderIdentity'

function resolveFeuilleUid(paramsUid, searchParams) {
  const fromPath = String(paramsUid || '').trim()
  if (fromPath && fromPath !== 'new') return fromPath
  return String(searchParams.get('feuille_uid') || searchParams.get('source_uid') || '').trim()
}

export default function FeuilleTerrainPointsShell({
  code,
  title,
  subtitle = '',
  defaultNorme = '',
  Form,
  initialPayload = {},
  serializePayload = (value) => value,
  unwrapPayload = (value) => value,
  heroFromPayload,
  renderLifecycle = null,
}) {
  const navigate = useNavigate()
  const params = useParams()
  const [searchParams] = useSearchParams()
  const normalizedCode = String(code || '').trim().toUpperCase()
  const routeBase = `/modeles/${normalizedCode.toLowerCase()}`
  const uid = resolveFeuilleUid(params.uid, searchParams)
  const interventionId = Number.parseInt(searchParams.get('intervention_id') || '', 10)
  const hasIntervention = Number.isInteger(interventionId) && interventionId > 0
  const returnTo = resolveReturnTo(searchParams, hasIntervention ? `/interventions/${interventionId}` : LABO_ESSAIS_PATH)

  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)
  const [feuilleData, setFeuilleData] = useState(null)
  const [payload, setPayload] = useState(initialPayload)
  const [savedSnapshot, setSavedSnapshot] = useState('')
  const currentSnapshot = useMemo(() => JSON.stringify(payload || {}), [payload])
  const hasUnsavedChanges = Boolean(savedSnapshot) && currentSnapshot !== savedSnapshot
  const validationInfo = useMemo(
    () => getFeuilleValidationInfo({ payload, ...(feuilleData || {}) }),
    [feuilleData, payload],
  )
  const locked = Boolean(feuilleData?.lifecycle_locked) || isFeuilleRapportLocked(validationInfo)
  const hero = heroFromPayload ? heroFromPayload(payload) : null
  const feuilleRef = String(feuilleData?.reference || (uid ? `#${uid}` : ''))
  const feuilleLinks = useMemo(() => ({
    interventionId: String(feuilleData?.intervention_id || payload?.intervention_id || interventionId || ''),
    demandeId: String(feuilleData?.demande_id || payload?.demande_id || ''),
    campagneId: String(
      feuilleData?.campagne_id
      || feuilleData?.campaign_id
      || payload?.campagne_id
      || payload?.campaign_id
      || '',
    ),
  }), [feuilleData, payload, interventionId])

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        setLoading(true)
        setError('')
        if (!uid) {
          setFeuilleData(null)
          setPayload(serializePayload(unwrapPayload(initialPayload)))
          setSavedSnapshot('')
          setLoading(false)
          return
        }
        const data = await feuillesTerrainApi.get(uid)
        if (cancelled) return
        if (String(data?.code_feuille || '').trim().toUpperCase() !== normalizedCode) {
          throw new Error(`Cette feuille terrain n’est pas une feuille ${normalizedCode}.`)
        }
        const loadedPayload = data?.payload && typeof data.payload === 'object' ? data.payload : {}
        const hydrated = unwrapPayload(loadedPayload, { essaiId: String(uid), feuille: data })
        setFeuilleData(data)
        setPayload(hydrated)
        setSavedSnapshot(JSON.stringify(hydrated || {}))
      } catch (err) {
        if (!cancelled) setError(err?.message || `Impossible de charger la feuille ${normalizedCode}.`)
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => { cancelled = true }
  }, [uid, hasIntervention, interventionId, normalizedCode])

  async function persistPayload(nextPayload) {
    if (saving) return false
    if (!uid && !hasIntervention) {
      setResult({ type: 'err', msg: 'Créez cette feuille depuis une intervention pour l’enregistrer.' })
      return false
    }
    setSaving(true)
    try {
      const serialized = serializePayload(nextPayload)
      const persisted = await persistTerrainFeuille({
        uid,
        interventionId,
        code: normalizedCode,
        label: title,
        payload: serialized,
        dateFeuille: serialized.date_essai || serialized.header?.test_date || feuilleData?.date_feuille || searchParams.get('date_feuille') || '',
        operateur: serialized.operateur || serialized.header?.operator || feuilleData?.operateur || searchParams.get('operateur') || '',
      })
      if (persisted.created) {
        const query = new URLSearchParams()
        if (returnTo) query.set('return_to', returnTo)
        navigate(`${routeBase}/${encodeURIComponent(persisted.feuilleUid)}${query.toString() ? `?${query}` : ''}`, { replace: true })
      }
      const returned = persisted.saved?.payload
      const stored = returned && typeof returned === 'object'
        ? serializePayload(unwrapPayload(returned))
        : serialized
      setPayload(stored)
      setSavedSnapshot(JSON.stringify(stored || {}))
      setResult({ type: 'ok', msg: `Feuille ${normalizedCode} enregistrée.` })
      return true
    } catch (err) {
      setResult({ type: 'err', msg: err?.message || 'Enregistrement impossible.' })
      return false
    } finally {
      setSaving(false)
    }
  }

  async function handleSave() {
    if (uid && !hasUnsavedChanges) {
      setResult({ type: 'ok', msg: `Feuille ${normalizedCode} inchangée. Le résultat historique est conservé.` })
      return true
    }
    return persistPayload(payload)
  }

  function openReport() {
    if (!uid) return
    const query = new URLSearchParams()
    query.set('mode', 'work')
    query.set('source_kind', 'feuille_terrain')
    query.set('source_family', 'terrain')
    query.set('source_uid', String(uid))
    query.set('feuille_uid', String(uid))
    if (feuilleLinks.demandeId) query.set('demande_id', feuilleLinks.demandeId)
    if (feuilleLinks.interventionId) query.set('intervention_id', feuilleLinks.interventionId)
    if (feuilleLinks.campagneId) query.set('campagne_id', feuilleLinks.campagneId)
    const currentFeuille = `${routeBase}/${encodeURIComponent(String(uid))}${searchParams.toString() ? `?${searchParams.toString()}` : ''}`
    query.set('return_to', currentFeuille)
    navigate(`/rapports/${normalizedCode.toLowerCase()}/view?${query.toString()}`)
  }

  function navTarget(path, id) {
    const normalized = String(id || '').trim()
    return normalized ? `${path}/${encodeURIComponent(normalized)}` : ''
  }

  function renderContextButton(label, path, id) {
    const target = navTarget(path, id)
    return (
      <Button
        key={label}
        variant="secondary"
        size="sm"
        disabled={!target}
        onClick={() => (target ? navigate(target) : null)}
      >
        {label}
      </Button>
    )
  }

  if (loading) {
    return (
      <WorksheetPageShell>
        <div className="py-10 text-center text-sm text-text-muted">Chargement feuille {normalizedCode}...</div>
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
        onBack={() => navigate(returnTo)}
        eyebrow="Feuille essai"
        title={title || `Feuille ${normalizedCode}`}
        subtitle={feuilleRef || subtitle || defaultNorme || undefined}
        identity={feuilleHeaderIdentity(feuilleData)}
      >
        {renderContextButton('Demande', '/demandes', feuilleLinks.demandeId)}
        {renderContextButton('Intervention', '/interventions', feuilleLinks.interventionId)}
        <Button
          variant="secondary"
          size="sm"
          disabled={!feuilleLinks.campagneId}
          onClick={() => {
            const campaignId = String(feuilleLinks.campagneId || '').trim()
            if (!campaignId) return
            const query = returnTo ? `?return_to=${encodeURIComponent(returnTo)}` : ''
            navigate(`/campagnes/${encodeURIComponent(campaignId)}${query}`)
          }}
        >
          Campagne
        </Button>
      </WorksheetTopbar>

      <WorksheetSubbar>
        <EssaiQuickSwitcher
          identity={uid ? `feuille:${uid}` : ''}
          code={normalizedCode}
          chantier={feuilleData?.affaire_chantier || feuilleData?.chantier || ''}
          dirty={hasUnsavedChanges}
          onSave={handleSave}
        />
        <div className="ml-auto flex flex-wrap items-center justify-end gap-2">
          {uid ? (
            typeof renderLifecycle === 'function' ? renderLifecycle({
              payload,
              feuille: feuilleData,
              validation: validationInfo,
              hasUnsavedChanges,
              persistPayload,
              reportId: `${normalizedCode}:${uid}`,
              reload: async () => {
                const data = await feuillesTerrainApi.get(uid)
                setFeuilleData(data)
                return data
              },
            }) : (
              <EssaiLifecycleBar
                placement="bar"
                validation={validationInfo}
                lifecycle={feuilleData}
                reportId={`${normalizedCode}:${uid}`}
                documentIdentity={{
                  chrono: feuilleData?.reference || uid,
                  indice: feuilleData?.working_revision || 1,
                  affaireRalab: feuilleData?.affaire_reference || '',
                  affaireNge: feuilleData?.affaire_nge || '',
                  chantier: feuilleData?.affaire_chantier || feuilleData?.chantier || '',
                }}
                onReload={async () => {
                  const data = await feuillesTerrainApi.get(uid)
                  setFeuilleData(data)
                }}
              />
            )
          ) : null}
          <Button variant="primary" size="sm" onClick={handleSave} disabled={saving || locked || (!uid && !hasIntervention) || (Boolean(uid) && !hasUnsavedChanges)}>
            {saving ? 'Enregistrement…' : 'Enregistrer'}
          </Button>
          <Button variant="secondary" size="sm" onClick={openReport} disabled={!uid}>Imprimer / Rapport</Button>
        </div>
      </WorksheetSubbar>

      <WorksheetMain>
        {!uid ? (
          <div className="rounded-lg border border-[#dbe1ea] bg-white px-4 py-3 text-sm text-text-muted">
            Feuille {normalizedCode} non enregistrée. La saisie reste locale et n’est pas écrite en base. Ouvrez une référence existante ou créez-la depuis une intervention.
          </div>
        ) : null}
        {uid && hasUnsavedChanges ? (
          <div className="rounded-lg border border-[#e7c98a] bg-[#fff8e6] px-4 py-2 text-[12px] text-[#6b4e16]">
            Modifications non enregistrées.
          </div>
        ) : null}
        <EssaiCorrectionBanner
          validation={validationInfo}
          essaiLabel={`essai ${normalizedCode}`}
          reportId={uid ? `${normalizedCode}:${uid}` : ''}
          onReload={async () => {
            if (!uid) return
            const data = await feuillesTerrainApi.get(uid)
            setFeuilleData(data)
          }}
        />
        {hero?.value != null ? (
          <div className="w-fit rounded-lg border border-[#b5d88a] bg-[#eaf3de] px-5 py-3 text-center">
            <div className="text-[26px] font-bold leading-none text-[#3b6d11]">{hero.value}</div>
            <div className="mt-1 text-[11px] font-medium text-[#5a8f30]">{hero.label}</div>
          </div>
        ) : null}
        {Form ? (
          <Form
            res={payload}
            onChange={setPayload}
            readOnly={locked}
            feuille={feuilleData}
            norme={String(feuilleData?.norme || '').trim() || defaultNorme}
            interventionId={feuilleLinks.interventionId}
            validatedBy={feuilleData?.validated_by || ''}
          />
        ) : null}
        {result ? (
          <div className={`rounded-lg border px-3 py-2 text-xs ${result.type === 'ok' ? 'border-[#b6d98b] bg-[#eaf3de] text-[#3b6d11]' : 'border-[#f0a0a0] bg-[#fcebeb] text-[#a32d2d]'}`}>
            {result.msg}
          </div>
        ) : null}
      </WorksheetMain>
    </WorksheetPageShell>
  )
}
