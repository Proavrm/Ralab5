import React, { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import EquipmentMultiSelect, { OperatorCompetenceNote } from '@/components/essais/EquipmentMultiSelect'
import { qualiteApi } from '@/services/api'
import EssaiCorrectionBanner from '@/components/essais/EssaiCorrectionBanner'
import EssaiLifecycleBar from '@/components/essais/EssaiLifecycleBar'
import { getPmtValidationInfo, isRecordLocked } from '@/lib/essaiValidation'
import Button from '../../components/ui/Button'
import Input from '../../components/ui/Input'
import FtpTrialAssociation from '@/components/ftp/FtpTrialAssociation'
import OperatorRoster from '@/components/terrain/OperatorRoster'
import EssaiQuickSwitcher from '@/components/essais/EssaiQuickSwitcher'
import { WorksheetMain, WorksheetPageShell, WorksheetSubbar, WorksheetTopbar } from '@/components/layout/FicheLayout'
import { feuilleHeaderIdentity } from '@/lib/feuilleHeaderIdentity'
import { meanCriterionDetail } from '@/lib/pmt/criterionPresentation'
import { businessReturnPath, buildPathWithReturnTo } from '@/lib/detailNavigation'
import { buildImplantationAtelierPath } from '@/lib/implantation/atelierNavigation'
import { pmtImplantationContext, prepareImplantationRestitution } from '@/services/implantationApi'
import { persistTerrainFeuille } from '@/lib/terrainFeuilleFromIntervention'
import { feuillesTerrainApi } from '../../services/api'
import { allocateBusinessPoint } from '@/lib/businessPointAllocation'
import {
  commitSignedEquipment,
  competenceLines,
  evaluationContext,
  combineOperatorEntries,
  signedEquipmentRecord,
  submissionWarnings,
} from '@/lib/equipmentSelection'
import { createDefaultPmtDraft } from '../../lib/pmt/draft'
import { clearObsoletePmtLocalDrafts, emptyPmtCriteria, PMT_CRITERION_SOURCES } from '@/lib/terrainPreparation'
import { emptyForecastPmtRow } from '@/lib/pmt/forecast'
import {
  PMT_ACQUISITION,
  inferPmtAcquisition,
  integratePmtPoint,
  pmtCriteriaSignals,
} from '@/lib/pmt/engine'
import { normalizePmtRuntimeValues } from '../../lib/pmt/normalize'
import { publicationOptionLabel } from '@/lib/implantation/publicationLabel'
import { businessPointLabel } from '@/lib/pointMetier'
import { presentStoredSummary } from '@/lib/storedResults'
import { pmtPreparationNoticeVisible } from '@/lib/pmt/reportPresentation'

function hydratePmtDraft(values) {
  const source = values && typeof values === 'object' ? values : {}
  const storedResume = source.resume && typeof source.resume === 'object' && !Array.isArray(source.resume)
    ? source.resume
    : null
  const normalized = normalizePmtRuntimeValues(source)
  return storedResume ? { ...normalized, resume: storedResume } : normalized
}
import { individualPmtForDisplay, sanitizePmtNumberFieldInput, summarizePmtRows } from '../../lib/pmt/compute'
import { pmtConstatTargets, writeConstat } from '@/lib/constatVisuel'
import { normalizePositionCodes } from '../../lib/positionCodes'

function cleanModelReference(value) {
  let text = String(value || '').trim()
  if (!text) return ''
  const suffixPattern = /\s*[-·]\s*(Brouillon|Approuv[eé])$/i
  while (suffixPattern.test(text)) text = text.replace(suffixPattern, '').trim()
  return text
}

const TONE_CLASS = {
  manual: 'border-l-4 border-l-[#7fc998] bg-[#f7fcf9]',
  hierarchy: 'border-l-4 border-l-[#f0b35a] bg-[#fffaf2]',
  neutral: 'border-l-4 border-l-transparent bg-bg',
}

function conclusionLabel(value) {
  if (value === 'conforme') return 'Conforme'
  if (value === 'non_conforme') return 'Non conforme'
  if (value === 'non_applicable') return 'Non applicable'
  if (value === 'provisoire') return 'Synthèse provisoire'
  return 'Non évaluée'
}

function criterionDetail(criterion, judgement) {
  if (!criterion?.actif) return 'Non applicable'
  const state = conclusionLabel(judgement?.etat)
  const threshold = criterion.pmt_min_mm || criterion.pmt_moyenne_min_mm || criterion.seuil_pmt_mm || criterion.nombre || ''
  const reached = judgement?.atteints == null ? '' : ` · ${judgement.atteints} mesures atteignent le seuil`
  const share = judgement?.proportion == null ? '' : ` · ${formatResult(judgement.proportion, '%')}`
  const origin = [criterion.source, criterion.reference].filter(Boolean).join(' · ')
  return [state, threshold ? `seuil ${threshold}` : 'seuil absent', reached, share, origin].filter(Boolean).join(' · ')
}

function formatResult(value, unit) {
  if (value == null || value === '') return ''
  const numeric = Number(value)
  if (Number.isFinite(numeric)) {
    return `${numeric.toLocaleString('fr-FR', { maximumFractionDigits: 2 })}${unit ? ` ${unit}` : ''}`
  }
  return `${value}${unit ? ` ${unit}` : ''}`
}

const ACQUISITION_OPTIONS = [
  { id: PMT_ACQUISITION.DIAMETERS, label: 'Diamètres individuels' },
  { id: PMT_ACQUISITION.MEAN, label: 'Diamètre moyen saisi' },
  { id: PMT_ACQUISITION.DIRECT, label: 'PMT saisie' },
]

function Row({ label, value, tone = 'manual', plain = false }) {
  const toneClass = TONE_CLASS[tone] || TONE_CLASS.manual
  return (
    <div className={plain ? 'flex flex-col gap-1' : `rounded-lg px-3 py-2 ${toneClass}`}>
      <span className={plain ? 'text-[12px] text-text-muted' : 'block text-[10px] font-medium uppercase tracking-wide text-text-muted'}>{label}</span>
      <span className={plain
        ? `text-sm ${value ? 'text-text' : 'italic text-text-muted'}`
        : `mt-1 block text-[13px] font-medium ${value ? 'text-text' : 'font-normal italic text-text-muted'}`}>
        {value || '—'}
      </span>
    </div>
  )
}

function sourceOptions(current) {
  const known = PMT_CRITERION_SOURCES.some((item) => item.value === current)
  return (
    <>
      <option value="">À préciser</option>
      {current && !known ? <option value={current}>{current}</option> : null}
      {PMT_CRITERION_SOURCES.map((item) => (
        <option key={item.value} value={item.value}>{item.label}</option>
      ))}
    </>
  )
}

function Select({ value, onChange, readOnly = false, children, className = '' }) {
  return (
    <select
      value={value || ''}
      onChange={(event) => onChange(event.target.value)}
      disabled={readOnly}
      className={`w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm outline-none focus:border-nge disabled:cursor-not-allowed disabled:opacity-70 ${className}`}
    >
      {children}
    </select>
  )
}

function Textarea({ value, onChange, rows = 3, readOnly = false }) {
  return (
    <textarea
      value={value || ''}
      onChange={(event) => onChange(event.target.value)}
      rows={rows}
      readOnly={readOnly}
      className="w-full resize-y rounded-lg border border-border bg-bg px-3 py-2 text-sm outline-none focus:border-nge disabled:cursor-not-allowed disabled:opacity-70 read-only:cursor-default read-only:opacity-80"
    />
  )
}

function NumericInput({ value, onChange, readOnly, className = '' }) {
  return (
    <Input
      value={value ?? ''}
      onChange={onChange}
      readOnly={readOnly}
      className={`min-w-[95px] text-right tabular-nums ${className}`}
    />
  )
}

function PositionSelect({ value, onChange, readOnly }) {
  const codes = normalizePositionCodes(value)
  const current = codes.length === 1 ? codes[0] : ''
  return (
    <select
      value={codes.length > 1 ? codes.join('+') : current}
      disabled={readOnly}
      onChange={(event) => {
        const next = event.target.value
        onChange(next === 'G' || next === 'A' || next === 'D' ? [next] : [])
      }}
      className="w-full rounded-lg border border-border bg-white px-2 py-1.5 text-sm outline-none focus:border-[#003170] disabled:opacity-70"
    >
      <option value="">—</option>
      {codes.length > 1 ? <option value={codes.join('+')}>{codes.join(' / ')}</option> : null}
      <option value="G">G</option>
      <option value="A">A</option>
      <option value="D">D</option>
    </select>
  )
}

function StructureCard({ title, description, right, children }) {
  return (
    <div className="rounded-xl border border-border bg-surface shadow-sm overflow-hidden">
      <div className="flex items-start justify-between gap-3 border-b border-border bg-bg px-4 py-3">
        <div className="min-w-0">
          <div className="text-[11px] font-bold uppercase tracking-wide text-text-muted">{title}</div>
          {description ? <p className="mt-1 text-[11px] text-text-muted">{description}</p> : null}
        </div>
        {right ? <div className="shrink-0">{right}</div> : null}
      </div>
      <div className="p-4">{children}</div>
    </div>
  )
}

function FieldBox({ label, tone = 'manual', children, full = false, plain = false, hint = '', span = '' }) {
  const spanClass = span || (full ? 'md:col-span-2' : '')
  return (
    <div className={plain
      ? `${spanClass} flex flex-col gap-1`
      : `${spanClass} rounded-lg px-3 py-2 ${TONE_CLASS[tone] || TONE_CLASS.manual}`}>
      <label className={plain ? 'text-[12px] text-text-muted' : 'mb-1 block text-[10px] font-medium uppercase tracking-wide text-text-muted'}>{label}</label>
      {children}
      {hint ? <span className="text-[11px] text-text-muted">{hint}</span> : null}
    </div>
  )
}

function proposedHint(meta, key) {
  const heritage = Array.isArray(meta?.valeurs_heritees) ? meta.valeurs_heritees : []
  return heritage.includes(key) ? 'Proposé par la préparation' : ''
}

function frenchDate(value) {
  const match = String(value || '').match(/^(\d{4})-(\d{2})-(\d{2})$/)
  return match ? `${match[3]}/${match[2]}/${match[1]}` : ''
}

function dateEssaiHint(meta, stored, planned) {
  const proposed = proposedHint(meta, 'date_essai')
  if (proposed) return proposed
  if (!stored && planned) return `Date prévisionnelle ${frenchDate(planned)}. Elle n'est pas la date d'essai.`
  return ''
}

export default function ModelePMTPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const params = useParams()
  const [searchParams] = useSearchParams()
  const feuilleUid = String(params.uid || '').trim()
  const [result, setResult] = useState(null)
  const [selectedEssaiRef, setSelectedEssaiRef] = useState('')
  const [selectedEssaiId, setSelectedEssaiId] = useState('')
  const [pmtValidationMeta, setPmtValidationMeta] = useState({
    statut: '',
    validationComment: '',
    correctionReasons: [],
    lifecycle_locked: false,
    lifecycle_status: '',
    working_revision: 1,
  })
  const autoOpenDone = useRef(false)
  const [saving, setSaving] = useState(false)
  const [reference, setReference] = useState('')
  const [sheetRecord, setSheetRecord] = useState(null)
  const [draft, setDraft] = useState(createDefaultPmtDraft())
  const [restitutionNotice, setRestitutionNotice] = useState('')
  const [savedSnapshot, setSavedSnapshot] = useState('')

  const isModelLocked = Boolean(pmtValidationMeta.lifecycle_locked) || isRecordLocked(pmtValidationMeta, getPmtValidationInfo(pmtValidationMeta))
  const [extraDiameterColumns, setExtraDiameterColumns] = useState(0)
  const liveSummary = useMemo(
    () => summarizePmtRows(draft?.points_rows || [], draft?.meta?.criteres, {
      surfaces: draft?.preparation?.surfaces,
      commonVolume: draft?.meta?.volume_materiau_mm3,
    }),
    [draft]
  )
  const criteriaSignals = useMemo(
    () => pmtCriteriaSignals(draft?.meta, draft?.preparation?.surfaces),
    [draft]
  )
  const sheetCriteria = useMemo(() => {
    const base = emptyPmtCriteria()
    const current = draft?.meta?.criteres && typeof draft.meta.criteres === 'object' ? draft.meta.criteres : {}
    return {
      individuel: { ...base.individuel, ...(current.individuel || {}) },
      moyenne: { ...base.moyenne, ...(current.moyenne || {}) },
      statistique: { ...base.statistique, ...(current.statistique || {}) },
    }
  }, [draft])
  const historicalThreshold = String(draft?.meta?.criteria_pmt_min || '').trim()
  const currentSnapshot = useMemo(() => JSON.stringify({
    reference: String(reference || ''),
    draft: draft || {},
  }), [reference, draft])
  const hasUnsavedChanges = Boolean(savedSnapshot) && currentSnapshot !== savedSnapshot
  const summary = presentStoredSummary(draft?.resume, liveSummary, !hasUnsavedChanges)
  const computedConformite = liveSummary?.conformite || 'non_evaluee'
  const validationInfo = useMemo(
    () => getPmtValidationInfo(pmtValidationMeta),
    [pmtValidationMeta],
  )

  function applyLoadedPmtEssai(data) {
    setPmtValidationMeta({
      statut: String(data?.lifecycle_status || data?.statut || ''),
      operational_status: String(data?.statut || ''),
      lifecycle_status: String(data?.lifecycle_status || data?.rapport_status || data?.statut || ''),
      validation_comment: String(data?.validation_comment || ''),
      validationComment: String(data?.validation_comment || ''),
      correction_reasons: Array.isArray(data?.correction_reasons) ? data.correction_reasons : [],
      correctionReasons: Array.isArray(data?.correction_reasons) ? data.correction_reasons : [],
      correction_requested_by: String(data?.correction_requested_by || ''),
      correction_requested_at: String(data?.correction_requested_at || ''),
      technician_reply: String(data?.technician_reply || ''),
      technician_replied_at: String(data?.technician_replied_at || ''),
      technician_replied_by: String(data?.technician_replied_by || ''),
      lifecycle_locked: Boolean(data?.lifecycle_locked),
      working_revision: Number(data?.working_revision || 1),
      validated_by: String(data?.validated_by || ''),
      validated_at: String(data?.validated_at || ''),
    })
  }

  async function reloadPmt() {
    const id = String(feuilleUid || selectedEssaiId || '').trim()
    if (!id) return
    const data = await feuillesTerrainApi.get(id)
    applyLoadedPmtEssai(data)
  }

  useEffect(() => {
    clearObsoletePmtLocalDrafts()
  }, [])

  useEffect(() => {
    if (feuilleUid && feuilleUid !== 'new') return
    const nextDraft = createDefaultPmtDraft()
    setReference('')
    setDraft(nextDraft)
    setSelectedEssaiRef('')
    setSelectedEssaiId('')
    setPmtValidationMeta({ statut: '', validationComment: '', correctionReasons: [] })
    setSavedSnapshot(JSON.stringify({ reference: '', draft: nextDraft }))
  }, [feuilleUid])

  useEffect(() => {
    const legacyId = String(searchParams.get('essai_id') || searchParams.get('pmt_essai_id') || '').trim()
    if (!feuilleUid && legacyId) {
      setResult({
        type: 'err',
        message: 'Cet identifiant n’est pas une feuille terrain PMT. Ouvrez la feuille depuis l’intervention.',
      })
    }
  }, [feuilleUid, searchParams])

  useEffect(() => {
    if (!feuilleUid || feuilleUid === 'new') {
      setSheetRecord(null)
      return undefined
    }
    let cancelled = false
    ;(async () => {
      try {
        const data = await feuillesTerrainApi.get(feuilleUid)
        if (cancelled) return
        if (String(data?.code_feuille || '').trim().toUpperCase() !== 'PMT') {
          setResult({ type: 'err', message: 'Cet identifiant n’est pas une feuille PMT.' })
          return
        }
        const payload = data?.payload && typeof data.payload === 'object' ? data.payload : {}
        const hydratedDraft = hydratePmtDraft({
          ...payload,
          meta: {
            ...(payload.meta && typeof payload.meta === 'object' ? payload.meta : {}),
            demande_id: data?.demande_id || payload?.meta?.demande_id || '',
            intervention_id: data?.intervention_id || payload?.meta?.intervention_id || '',
            campaign_id: data?.campagne_id || data?.campaign_id || payload?.meta?.campaign_id || '',
          },
        })
        const nextRef = cleanModelReference(data?.reference || '')
        setSelectedEssaiId(String(data?.uid || feuilleUid))
        setSelectedEssaiRef(nextRef)
        applyLoadedPmtEssai(data)
        setReference(nextRef)
        setSheetRecord(data)
        setDraft(hydratedDraft)
        setSavedSnapshot(JSON.stringify({ reference: String(nextRef || ''), draft: hydratedDraft }))
        setResult({ type: 'ok', message: `Feuille PMT chargée: ${nextRef || feuilleUid}` })
      } catch (e) {
        if (!cancelled) setResult({ type: 'err', message: e?.message || 'Ouverture de la feuille PMT impossible.' })
      }
    })()
    return () => { cancelled = true }
  }, [feuilleUid])

  async function persistPmtDraft(nextDraft) {
    if (saving) return false
    const id = String(feuilleUid || selectedEssaiId || '').trim()
    const interventionId = searchParams.get('intervention_id') || nextDraft?.meta?.intervention_id || ''
    const normalized = normalizePmtRuntimeValues(nextDraft)
    setSaving(true)
    try {
        const persisted = await persistTerrainFeuille({
          uid: id,
          interventionId,
          code: 'PMT',
          label: 'Profondeur de macrotexture',
          payload: normalized,
          dateFeuille: normalized?.meta?.date_essai || '',
          operateur: normalized?.meta?.operateur || '',
        })
        const nextReference = persisted.reference || reference
        const returned = persisted.saved?.payload
        const storedDraft = returned && typeof returned === 'object'
          ? hydratePmtDraft({
            ...returned,
            meta: {
              ...(returned.meta && typeof returned.meta === 'object' ? returned.meta : {}),
              demande_id: persisted.saved?.demande_id || returned?.meta?.demande_id || '',
              intervention_id: persisted.saved?.intervention_id || returned?.meta?.intervention_id || '',
              campaign_id: persisted.saved?.campagne_id || returned?.meta?.campaign_id || '',
            },
          })
          : normalized
        setDraft(storedDraft)
        setSelectedEssaiId(String(persisted.feuilleUid))
        if (nextReference) setReference(cleanModelReference(nextReference))
        setSavedSnapshot(JSON.stringify({ reference: String(cleanModelReference(nextReference) || ''), draft: storedDraft }))
        if (persisted.created) {
          const query = new URLSearchParams(searchParams)
          query.delete('vierge')
          query.delete('essai_id')
          query.delete('pmt_essai_id')
          navigate(`/modeles/pmt/${encodeURIComponent(persisted.feuilleUid)}${query.toString() ? `?${query}` : ''}`, { replace: true })
        }
        setResult({ type: 'ok', message: `Feuille PMT enregistrée: ${nextReference || persisted.feuilleUid}` })
        return true
    } catch (e) {
      setResult({ type: 'err', message: e?.message || 'Enregistrement PMT impossible.' })
      return false
    } finally {
      setSaving(false)
    }
  }

  async function handleSaveModel() {
    if (saving) return false
    const id = String(feuilleUid || selectedEssaiId || '').trim()
    if (id && id !== 'new' && !hasUnsavedChanges) {
      setResult({ type: 'ok', message: 'Feuille PMT inchangée. Le résultat historique est conservé.' })
      return true
    }
    return persistPmtDraft(draft)
  }

  async function freezePmtEquipment() {
    if (isModelLocked) return 'unchanged'
    return commitSignedEquipment(
      draft?.meta?.equipement_utilise,
      equipmentCandidates,
      evaluation,
      (next) => persistPmtDraft({
        ...draft,
        meta: {
          ...(draft?.meta || {}),
          equipement_utilise: next,
        },
      }),
    )
  }

  function patchCriterion(key, patch) {
    setDraft((prev) => {
      const base = emptyPmtCriteria()
      const current = prev?.meta?.criteres && typeof prev.meta.criteres === 'object' ? prev.meta.criteres : {}
      const next = {
        ...current,
        individuel: { ...base.individuel, ...(current.individuel || {}) },
        moyenne: { ...base.moyenne, ...(current.moyenne || {}) },
        statistique: { ...base.statistique, ...(current.statistique || {}) },
      }
      const numericKeys = new Set(['pmt_min_mm', 'pmt_moyenne_min_mm', 'seuil_pmt_mm', 'proportion_min_pct'])
      const sanitized = { ...patch }
      Object.entries(sanitized).forEach(([field, fieldValue]) => {
        if (numericKeys.has(field)) sanitized[field] = sanitizePmtNumberFieldInput(fieldValue)
      })
      next[key] = { ...next[key], ...sanitized }
      return normalizePmtRuntimeValues({
        ...prev,
        meta: { ...(prev?.meta || {}), criteres: next },
      })
    })
  }

  function patchConstat(target, slot, value) {
    setDraft((prev) => {
      if (target.grain === 'surface') {
        const surfaces = (Array.isArray(prev?.preparation?.surfaces) ? prev.preparation.surfaces : []).map((surface) => (
          String(surface?.id || '') === target.id ? writeConstat(surface, { [slot]: value }) : surface
        ))
        return normalizePmtRuntimeValues({
          ...prev,
          preparation: { ...(prev?.preparation || {}), surfaces },
        })
      }
      return normalizePmtRuntimeValues({
        ...prev,
        meta: writeConstat(prev?.meta, { [slot]: value }),
      })
    })
  }

  function handleMetaChange(key, value) {
    if (key === 'acquisition_pmt') {
      setDraft((prev) => ({
        ...prev,
        meta: { ...(prev?.meta || {}), acquisition_pmt: value },
      }))
      return
    }
    const numericMetaKeys = new Set(['volume_materiau_mm3', 'criteria_pmt_min', 'epaisseur_couche_cm'])
    const nextValue = numericMetaKeys.has(key) ? sanitizePmtNumberFieldInput(value) : value
    setDraft((prev) => normalizePmtRuntimeValues({
      ...prev,
      meta: {
        ...(prev?.meta || {}),
        [key]: nextValue,
        valeurs_heritees: (Array.isArray(prev?.meta?.valeurs_heritees) ? prev.meta.valeurs_heritees : []).filter((item) => item !== key),
      },
    }))
  }

  function handleRowChange(index, key, value) {
    setDraft((prev) => {
      const rows = Array.isArray(prev?.points_rows) ? [...prev.points_rows] : []
      const row = { ...(rows[index] || {}) }
      const historical = inferPmtAcquisition(row) === PMT_ACQUISITION.HISTORICAL
      let measure = false
      if (key === 'diametre_moyen_tache_mm') {
        if (!historical) {
          row.acquisition = PMT_ACQUISITION.MEAN
          row.diametre_moyen_saisi_mm = sanitizePmtNumberFieldInput(value)
          measure = true
        }
      } else if (key === 'profondeur_macrotexture_mm') {
        if (!historical) {
          row.acquisition = PMT_ACQUISITION.DIRECT
          row.pmt_saisie_mm = sanitizePmtNumberFieldInput(value)
          measure = true
        }
      } else if (key === 'position_codes') {
        row.position_codes = normalizePositionCodes(value)
      } else if (key === 'volume_specifique_mm3') {
        row.volume_specifique_mm3 = sanitizePmtNumberFieldInput(value)
        measure = !historical
      } else if (key === 'diametres_mm') {
        if (!historical) {
          row.acquisition = PMT_ACQUISITION.DIAMETERS
          row.diametres_mm = Array.isArray(value) ? value : []
          measure = true
        }
      } else if (key === 'observations') {
        row.observations = value
        row.observation = value
      } else {
        row[key] = value
      }
      rows[index] = measure ? integratePmtPoint(row, prev?.meta?.volume_materiau_mm3) : row
      return normalizePmtRuntimeValues({ ...prev, points_rows: rows })
    })
  }

  async function handleAddRow() {
    const id = String(feuilleUid || selectedEssaiId || '').trim()
    const numbered = await allocateBusinessPoint(id && id !== 'new' ? id : '', { point: '' }, { field: 'point' })
    setDraft((prev) => {
      const rows = Array.isArray(prev?.points_rows) ? prev.points_rows : []
      const row = {
        ...emptyForecastPmtRow(rows.length),
        id: Date.now(),
        point: numbered.point || '',
        numero_permanent: numbered.numero_permanent ?? null,
      }
      if (numbered.allocation) row.allocation = 'pending'
      return normalizePmtRuntimeValues({
        ...prev,
        points_rows: [...rows, row],
      })
    })
  }

  function handleRemoveRow(index) {
    setDraft((prev) => normalizePmtRuntimeValues({
      ...prev,
      points_rows: (Array.isArray(prev?.points_rows) ? prev.points_rows : []).filter((_, idx) => idx !== index),
    }))
  }

  function handleOpenRapport() {
    const params = new URLSearchParams()
    params.set('mode', 'work')
    const feuilleId = String(feuilleUid || selectedEssaiId || '').trim()
    if (feuilleId) {
      params.set('source_kind', 'feuille_terrain')
      params.set('source_uid', feuilleId)
      params.set('feuille_uid', feuilleId)
    }
    params.set('source_ref', String(reference || selectedEssaiRef || ''))
    if (draft?.meta?.demande_id) params.set('demande_id', String(draft.meta.demande_id))
    if (draft?.meta?.intervention_id) params.set('intervention_id', String(draft.meta.intervention_id))
    if (draft?.meta?.campaign_id || draft?.meta?.campagne_id) {
      params.set('campaign_id', String(draft?.meta?.campaign_id || draft?.meta?.campagne_id))
    }
    params.set('return_to', `${location.pathname}${location.search}`)
    navigate(`/rapports/pmt/view?${params.toString()}`)
  }

  function goBack() {
    const parentPath = draft?.meta?.intervention_id ? `/interventions/${draft.meta.intervention_id}` : ''
    navigate(businessReturnPath(searchParams, { parentPath }))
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
        onClick={() => hasId ? navigate(target) : null}
      >
        {label}
      </Button>
    )
  }

  const sheetMode = draft?.meta?.acquisition_pmt || PMT_ACQUISITION.DIAMETERS
  const showIndividualDiameters = sheetMode === PMT_ACQUISITION.DIAMETERS
  const showMeanColumn = sheetMode === PMT_ACQUISITION.DIAMETERS || sheetMode === PMT_ACQUISITION.MEAN
  const meanEditable = sheetMode === PMT_ACQUISITION.MEAN
  const pmtEditable = sheetMode === PMT_ACQUISITION.DIRECT
  const storedDiameterCount = (draft?.points_rows || []).reduce((max, row) => (
    Math.max(max, Array.isArray(row?.diametres_mm) ? row.diametres_mm.length : 0)
  ), 0)
  const diameterColumns = showIndividualDiameters ? Math.max(4, extraDiameterColumns, storedDiameterCount) : 0
  const showSpecificVolume = sheetMode !== PMT_ACQUISITION.DIRECT && (
    (draft?.points_rows || []).some((row) => String(row?.volume_specifique_mm3 ?? '').trim() !== '')
  )
  const measureColumnCount = 6 + diameterColumns + (showMeanColumn ? 1 : 0) + (showSpecificVolume ? 1 : 0)
  const operatorNames = Array.isArray(draft?.meta?.operateurs) && draft.meta.operateurs.length
    ? draft.meta.operateurs.map((item) => String(item || '').trim()).filter(Boolean)
    : String(draft?.meta?.operateur || sheetRecord?.operateur || '').split(',').map((item) => item.trim()).filter(Boolean)
  const recordedIdentities = Array.isArray(draft?.meta?.operateur_identites) ? draft.meta.operateur_identites : []
  const plannedIdentities = Array.isArray(draft?.preparation?.techniciens_prevus_identites) ? draft.preparation.techniciens_prevus_identites : []
  const operatorIdentityRows = combineOperatorEntries(operatorNames, recordedIdentities.length ? recordedIdentities : plannedIdentities)
    .map((item) => ({ ...item, display_name: item.label }))
  const plan = Array.isArray(draft?.preparation?.surfaces) ? draft.preparation.surfaces[0] : null
  const constatTargets = pmtConstatTargets(draft)
  const dateEssaiStockee = String(draft?.meta?.date_essai || '')
  const dateDebutPrevue = String(draft?.preparation?.date_prevue || '').match(/\d{4}-\d{2}-\d{2}/)?.[0] || ''
  const dateEssaiAffichee = dateEssaiStockee
  const evaluation = evaluationContext({ dateEssai: dateEssaiStockee, datePrevue: dateDebutPrevue })
  const equipmentInterventionId = Number(searchParams.get('intervention_id') || draft?.meta?.intervention_id || draft?.intervention_id) || null
  const equipmentDemandeId = Number(draft?.meta?.demande_id) || null
  const competenceEmails = operatorIdentityRows.map((item) => item.email).filter(Boolean)
  const { data: competence } = useQuery({
    queryKey: ['competency-situation', 'PMT', evaluation.onDate, evaluation.evaluationScope, competenceEmails.join('|')],
    queryFn: () => qualiteApi.competencySituation.get({
      method: 'PMT',
      onDate: evaluation.onDate,
      evaluationScope: evaluation.evaluationScope,
      emails: competenceEmails,
    }),
    enabled: Boolean(feuilleUid),
  })
  const { data: equipmentCandidates = [] } = useQuery({
    queryKey: ['equipment-candidates', 'macrotexture', '', null, equipmentInterventionId, equipmentDemandeId, evaluation.onDate || '', evaluation.evaluationScope || ''],
    queryFn: () => qualiteApi.equipmentCandidates.list('macrotexture', {
      interventionId: equipmentInterventionId,
      demandeId: equipmentDemandeId,
      onDate: evaluation.onDate,
      evaluationScope: evaluation.evaluationScope,
    }),
    enabled: Boolean(equipmentInterventionId || equipmentDemandeId),
    staleTime: 60 * 1000,
  })
  const feuilleImplantationId = Number(sheetRecord?.id || sheetRecord?.uid || feuilleUid)
  const implantationContextQuery = useQuery({
    queryKey: ['implantation-pmt', feuilleImplantationId],
    queryFn: () => pmtImplantationContext(feuilleImplantationId),
    enabled: Number.isInteger(feuilleImplantationId) && feuilleImplantationId > 0,
    retry: false,
  })
  const implantationPublications = useMemo(() => {
    const groups = new Map()
    ;(implantationContextQuery.data?.publications || []).forEach((item) => {
      const current = groups.get(item.representation_id)
      if (!current || Number(item.numero) > Number(current.numero)) groups.set(item.representation_id, item)
    })
    return [...groups.values()]
  }, [implantationContextQuery.data])
  const competenceNotes = competenceLines(competence, operatorIdentityRows)
  const dateEssaiHintText = dateEssaiHint(draft?.meta, dateEssaiStockee, dateDebutPrevue)
  const sectionAffiche = String(draft?.meta?.section_controlee || draft?.meta?.emplacement || plan?.identification || '')
  const formuleAffiche = String(draft?.meta?.numero_formule || plan?.reference_formulation || '')
  const produitAffiche = String(draft?.meta?.produit_controle || plan?.nature_revetement || plan?.type_enrobe || '')
  const coucheAffiche = String(draft?.meta?.couche || plan?.couche || '')
  const miseEnOeuvreAffiche = String(draft?.meta?.date_mise_en_oeuvre || plan?.date_mise_en_oeuvre || '')

  return (
    <WorksheetPageShell>
      <WorksheetTopbar
        backLabel="← Retour"
        onBack={goBack}
        eyebrow="Feuille essai"
        title="Feuille PMT"
        subtitle={cleanModelReference(reference) || selectedEssaiRef || 'PMT'}
        identity={feuilleHeaderIdentity(sheetRecord)}
      >
        {renderContextButton('Demande', '/demandes', draft?.meta?.demande_id)}
        {renderContextButton('Intervention', '/interventions', draft?.meta?.intervention_id)}
        {renderContextButton('Campagne', '/campagnes', draft?.meta?.campagne_id || draft?.meta?.campaign_id)}
      </WorksheetTopbar>

      <WorksheetSubbar>
        <EssaiQuickSwitcher
          identity={feuilleUid && feuilleUid !== 'new' ? `feuille:${feuilleUid}` : ''}
          code="PMT"
          chantier={sheetRecord?.affaire_chantier || sheetRecord?.chantier || ''}
          dirty={hasUnsavedChanges}
          onSave={handleSaveModel}
        />
        <div className="ml-auto flex flex-wrap items-center justify-end gap-2">
          <EssaiLifecycleBar
            placement="bar"
            validation={validationInfo}
            lifecycle={pmtValidationMeta}
            reportId={selectedEssaiId ? `PMT:${selectedEssaiId}` : ''}
            onReload={reloadPmt}
            enableDocumentSignatures
            dirty={hasUnsavedChanges}
            prepareSignature={async () => {
              const outcome = await freezePmtEquipment()
              if (outcome === false) return false
              if (outcome === 'saved') return 'clean'
              return hasUnsavedChanges ? true : 'clean'
            }}
            designatedRedacteur={draft?.document_signatures?.redacteur?.email || draft?.redacteur?.email || ''}
            signedRealisation={(draft?.document_signatures?.applicable?.realisation || []).map((item) => item.signature_display_name || item.email).filter(Boolean).join(', ')}
            beforeSubmit={async () => {
              const outcome = await freezePmtEquipment()
              if (outcome === false) {
                window.alert("L'instantané métrologique de la date d'essai n'a pas pu être enregistré.")
                return false
              }
              const equipment = signedEquipmentRecord(draft?.meta?.equipement_utilise, equipmentCandidates, evaluation)
              const warnings = submissionWarnings(equipment, equipmentCandidates, competence, operatorIdentityRows)
              if (!warnings.length) return true
              return window.confirm(`${warnings.join('\n')}\n\nSoumettre quand même à validation ?`)
            }}
          />
          <Button variant="primary" size="sm" onClick={() => { void handleSaveModel() }} disabled={isModelLocked || saving}>{saving ? 'Enregistrement…' : 'Enregistrer'}</Button>
          <Button variant="secondary" size="sm" onClick={handleOpenRapport}>Imprimer / Rapport</Button>
        </div>
      </WorksheetSubbar>

      <WorksheetMain>
      {pmtPreparationNoticeVisible({
        prepared: draft?.preparation?.code === 'PMT',
        conformity: computedConformite,
        status: validationInfo.status,
      }) ? (
        <p className="text-[12px] text-text-muted">
          Préparation de la feuille. Les critères prévus ne sont pas encore évalués.
        </p>
      ) : null}
      <EssaiCorrectionBanner
        validation={validationInfo}
        essaiLabel="essai PMT"
        reportId={selectedEssaiId ? `PMT:${selectedEssaiId}` : ''}
        onReload={reloadPmt}
      />

      <div className="flex flex-col gap-4">
          <StructureCard title="Identification" description="Données de réalisation de l’essai ou de l’intervention.">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div className="flex flex-col gap-1">
                <span className="text-[12px] text-text-muted">Norme</span>
                <span className="text-sm text-text">{String(draft?.meta?.norme || '').trim() || 'NF EN 13036-1'}</span>
              </div>
              <FieldBox plain label="Date essai" hint={dateEssaiHintText}>
                <Input
                  type={/^\d{4}-\d{2}-\d{2}$/.test(dateEssaiAffichee) || !dateEssaiAffichee ? 'date' : 'text'}
                  value={dateEssaiAffichee}
                  onChange={(event) => handleMetaChange('date_essai', event.target.value)}
                  readOnly={isModelLocked}
                />
              </FieldBox>
              <FieldBox plain label="Opérateurs" hint={proposedHint(draft?.meta, 'operateur')}>
                <OperatorRoster
                  names={operatorNames}
                  identities={recordedIdentities.length ? recordedIdentities : plannedIdentities}
                  disabled={isModelLocked}
                  plannedNames={String(draft?.preparation?.technicien_prevu || '')}
                  signedNames={(draft?.document_signatures?.applicable?.realisation || []).map((item) => item.signature_display_name || item.email).filter(Boolean).join(', ')}
                  onChange={(identities) => {
                    const labels = identities.map((item) => item.display_name).filter(Boolean)
                    setDraft((prev) => normalizePmtRuntimeValues({
                      ...prev,
                      meta: {
                        ...(prev?.meta || {}),
                        operateurs: labels,
                        operateur: labels.join(', '),
                        operateur_identites: identities,
                        valeurs_heritees: (Array.isArray(prev?.meta?.valeurs_heritees) ? prev.meta.valeurs_heritees : []).filter((item) => item !== 'operateur'),
                      },
                    }))
                  }}
                />
                <OperatorCompetenceNote lines={competenceNotes} />
              </FieldBox>
              <FieldBox plain label="Matériel utilisé" hint={proposedHint(draft?.meta, 'equipement_utilise')}>
                <EquipmentMultiSelect
                  role="macrotexture"
                  value={draft?.meta?.equipement_utilise || null}
                  interventionId={equipmentInterventionId}
                  demandeId={equipmentDemandeId}
                  onDate={evaluation.onDate}
                  evaluationScope={evaluation.evaluationScope}
                  disabled={isModelLocked}
                  placeholder="Ajouter un kit ou un matériel du parc"
                  onChange={(next) => {
                    setDraft((prev) => normalizePmtRuntimeValues({
                      ...prev,
                      meta: {
                        ...(prev?.meta || {}),
                        equipement_utilise: next,
                        valeurs_heritees: (Array.isArray(prev?.meta?.valeurs_heritees) ? prev.meta.valeurs_heritees : []).filter((item) => item !== 'equipement_utilise'),
                      },
                    }))
                  }}
                />
              </FieldBox>
              <FieldBox plain label="Conditions météo"><Input value={String(draft?.meta?.conditions_meteo || '')} onChange={(event) => handleMetaChange('conditions_meteo', event.target.value)} readOnly={isModelLocked} /></FieldBox>
              <FieldBox plain label="Section contrôlée" full hint={proposedHint(draft?.meta, 'section_controlee')}><Input value={sectionAffiche} onChange={(event) => handleMetaChange('section_controlee', event.target.value)} readOnly={isModelLocked} /></FieldBox>
            </div>
          </StructureCard>

          <StructureCard title="Produit / chantier">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              <FtpTrialAssociation
                profile="pmt"
                values={{
                  ...(draft?.meta || {}),
                  numero_formule: formuleAffiche,
                  produit_controle: produitAffiche,
                }}
                readOnly={isModelLocked}
                onApply={(patch) => setDraft((prev) => normalizePmtRuntimeValues({
                  ...prev,
                  meta: {
                    ...(prev?.meta || {}),
                    ...patch,
                    valeurs_heritees: (Array.isArray(prev?.meta?.valeurs_heritees) ? prev.meta.valeurs_heritees : []).filter((item) => !Object.prototype.hasOwnProperty.call(patch, item)),
                  },
                }))}
              />
              <FieldBox plain label="Lieu de fabrication">
                <Input value={draft?.meta?.lieu_fabrication || ''} onChange={(event) => handleMetaChange('lieu_fabrication', event.target.value)} readOnly={isModelLocked} />
              </FieldBox>
              <FieldBox plain label="Numéro formule" hint={proposedHint(draft?.meta, 'numero_formule')}>
                <Input value={formuleAffiche} onChange={(event) => handleMetaChange('numero_formule', event.target.value)} readOnly={isModelLocked} />
              </FieldBox>
              <FieldBox plain label="Produit contrôlé" hint={proposedHint(draft?.meta, 'produit_controle')}>
                <Input value={produitAffiche} onChange={(event) => handleMetaChange('produit_controle', event.target.value)} readOnly={isModelLocked} />
              </FieldBox>
              <FieldBox plain label="Désignation de l’enrobé">
                <Input value={String(draft?.meta?.designation_enrobe || '')} onChange={(event) => handleMetaChange('designation_enrobe', event.target.value)} readOnly={isModelLocked} />
              </FieldBox>
              <FieldBox plain label="Granularité">
                <Input value={String(draft?.meta?.granularite || '')} onChange={(event) => handleMetaChange('granularite', event.target.value)} readOnly={isModelLocked} />
              </FieldBox>
              {draft?.meta?.ftp_lien ? null : (
                <>
                  <FieldBox plain label="Référence FTP">
                    <Input value={String(draft?.meta?.ftp_identifiant || '')} onChange={(event) => handleMetaChange('ftp_identifiant', event.target.value)} readOnly={isModelLocked} />
                  </FieldBox>
                  <FieldBox plain label="Version publiée">
                    <Input value={String(draft?.meta?.ftp_version || '')} onChange={(event) => handleMetaChange('ftp_version', event.target.value)} readOnly={isModelLocked} />
                  </FieldBox>
                </>
              )}
              <FieldBox plain label="Couche" hint={proposedHint(draft?.meta, 'couche')}><Input value={coucheAffiche} onChange={(event) => handleMetaChange('couche', event.target.value)} readOnly={isModelLocked} /></FieldBox>
              <FieldBox plain label="Épaisseur couche (cm)"><Input value={String(draft?.meta?.epaisseur_couche_cm || '')} onChange={(event) => handleMetaChange('epaisseur_couche_cm', event.target.value)} readOnly={isModelLocked} /></FieldBox>
              <FieldBox plain label="Date mise en œuvre" hint={proposedHint(draft?.meta, 'date_mise_en_oeuvre')}><Input type={/^\d{4}-\d{2}-\d{2}$/.test(miseEnOeuvreAffiche) || !miseEnOeuvreAffiche ? 'date' : 'text'} value={miseEnOeuvreAffiche} onChange={(event) => handleMetaChange('date_mise_en_oeuvre', event.target.value)} readOnly={isModelLocked} /></FieldBox>
              <FieldBox plain label="Atelier mise en œuvre"><Input value={String(draft?.meta?.atelier_mise_en_oeuvre || '')} onChange={(event) => handleMetaChange('atelier_mise_en_oeuvre', event.target.value)} readOnly={isModelLocked} /></FieldBox>
              <FieldBox plain label="Implantation" full>
                <div className="flex flex-wrap items-center gap-2">
                  <Select
                    value={plan?.representation_id || ''}
                    onChange={(value) => {
                      const chosen = implantationPublications.find((item) => String(item.representation_id) === String(value))
                      setDraft((prev) => {
                        const surfaces = Array.isArray(prev?.preparation?.surfaces) ? prev.preparation.surfaces : []
                        if (!surfaces.length) return prev
                        return normalizePmtRuntimeValues({
                          ...prev,
                          preparation: {
                            ...(prev?.preparation || {}),
                            surfaces: surfaces.map((surface, index) => (index === 0 ? {
                              ...surface,
                              representation_id: chosen ? chosen.representation_id : '',
                              revision_id: chosen ? chosen.revision_id : '',
                            } : surface)),
                          },
                        })
                      })
                    }}
                    readOnly={isModelLocked}
                    className="min-w-[16rem] flex-1"
                  >
                    <option value="">Sélectionner une représentation publiée</option>
                    {plan?.representation_id && !implantationPublications.some((item) => String(item.representation_id) === String(plan.representation_id)) ? (
                      <option value={plan.representation_id}>{plan.libelle || `Représentation ${plan.representation_id}`}</option>
                    ) : null}
                    {implantationPublications.map((item) => (
                      <option key={item.representation_id} value={item.representation_id}>{publicationOptionLabel(item, { suffix: item.nom })}</option>
                    ))}
                  </Select>
                  <Button
                    size="sm"
                    variant="primary"
                    disabled={isModelLocked || !plan?.representation_id || !plan?.revision_id || !implantationContextQuery.data?.affaire_id}
                    onClick={() => {
                      const open = async () => {
                        if (hasUnsavedChanges) {
                          const saved = await handleSaveModel()
                          if (!saved) return
                        }
                        navigate(buildPathWithReturnTo(
                          buildImplantationAtelierPath({
                            affaireId: implantationContextQuery.data.affaire_id,
                            representationId: plan.representation_id,
                            revisionId: plan.revision_id,
                            feuilleId: feuilleImplantationId,
                          }),
                          `${location.pathname}${location.search}`,
                        ))
                      }
                      void open()
                    }}
                  >
                    Ouvrir l’implantation
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={isModelLocked || !plan?.revision_id || !feuilleImplantationId}
                    onClick={() => {
                      const prepare = async () => {
                        setRestitutionNotice('')
                        try {
                          await prepareImplantationRestitution(feuilleImplantationId, plan.revision_id)
                          setRestitutionNotice('Restitution du rapport préparée pour la publication sélectionnée sur la feuille.')
                        } catch (error) {
                          setRestitutionNotice(error?.message || 'La restitution n’a pas été préparée.')
                        }
                      }
                      void prepare()
                    }}
                  >
                    Préparer la restitution
                  </Button>
                </div>
                {restitutionNotice ? <p className="mt-1 text-[11px] text-text-muted">{restitutionNotice}</p> : null}
                {plan?.plan_reference ? (
                  <p className="mt-1 text-[11px] text-text-muted">Plan historique conservé : {plan.plan_reference}</p>
                ) : null}
              </FieldBox>
            </div>
            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[640px] text-sm">
                <thead>
                  <tr className="text-xs text-text-muted">
                    {constatTargets.some((item) => item.grain === 'surface') ? <th className="px-2 py-2 text-left font-medium">Surface</th> : null}
                    <th className="px-2 py-2 text-left font-medium">Description visuelle</th>
                    <th className="px-2 py-2 text-left font-medium">État apparent</th>
                    <th className="px-2 py-2 text-left font-medium">Anomalies visibles</th>
                  </tr>
                </thead>
                <tbody>
                  {constatTargets.map((target) => (
                    <tr className="border-t border-border" key={target.grain === 'surface' ? target.id || target.libelle : 'fiche'}>
                      {target.grain === 'surface' ? <td className="px-2 py-1.5 align-middle">{target.libelle}</td> : null}
                      <td className="px-2 py-1.5 align-middle">
                        <Input value={target.constat.description} onChange={(event) => patchConstat(target, 'description', event.target.value)} readOnly={isModelLocked} />
                      </td>
                      <td className="px-2 py-1.5 align-middle">
                        <Input value={target.constat.etat_apparent} onChange={(event) => patchConstat(target, 'etat_apparent', event.target.value)} readOnly={isModelLocked} />
                      </td>
                      <td className="px-2 py-1.5 align-middle">
                        <Input value={target.constat.anomalies} onChange={(event) => patchConstat(target, 'anomalies', event.target.value)} readOnly={isModelLocked} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </StructureCard>

          <StructureCard title="Points de mesure PMT">
            <div className="mb-4 flex flex-wrap items-end gap-8">
              <label className="flex min-w-[16rem] flex-1 flex-col gap-1">
                <span className="text-sm text-text">Mode d'acquisition</span>
                <Select
                  value={sheetMode}
                  onChange={(value) => handleMetaChange('acquisition_pmt', value)}
                  readOnly={isModelLocked}
                >
                  {ACQUISITION_OPTIONS.map((item) => (
                    <option key={item.id} value={item.id}>{item.label}</option>
                  ))}
                </Select>
              </label>
              <label className="flex w-56 flex-col gap-1">
                <span className="text-sm text-text">Volume (mm³)</span>
                <NumericInput
                  value={draft?.meta?.volume_materiau_mm3}
                  onChange={(event) => handleMetaChange('volume_materiau_mm3', event.target.value)}
                  readOnly={isModelLocked}
                  className="min-w-0"
                />
              </label>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px] text-sm">
                <thead>
                  <tr className="text-xs text-text-muted">
                    <th className="px-2 py-2 text-left font-medium">N°</th>
                    <th className="px-2 py-2 text-left font-medium">Profil</th>
                    <th className="w-24 px-2 py-2 text-left font-medium">G/A/D</th>
                    {showIndividualDiameters ? Array.from({ length: diameterColumns }, (_, diameterIndex) => (
                      <th key={`d-${diameterIndex}`} className="w-20 px-1 py-2 text-center font-medium">
                        D{diameterIndex + 1}
                        {diameterIndex === diameterColumns - 1 && !isModelLocked ? (
                          <button type="button" className="ml-1 text-[#003170]" onClick={() => setExtraDiameterColumns(diameterColumns + 1)} aria-label="Ajouter un diamètre">+</button>
                        ) : null}
                      </th>
                    )) : null}
                    {showMeanColumn ? <th className="w-24 px-2 py-2 text-center font-medium">Ø moy.</th> : null}
                    <th className="w-24 px-2 py-2 text-center font-medium">PMT</th>
                    {showSpecificVolume ? <th className="w-24 px-2 py-2 text-center font-medium">Vol.</th> : null}
                    <th className="px-2 py-2 text-left font-medium">Observation</th>
                    <th className="w-10 px-2 py-2" />
                  </tr>
                </thead>
                <tbody>
                  {(draft?.points_rows || []).length ? (draft?.points_rows || []).map((row, index) => {
                    const historical = inferPmtAcquisition(row) === PMT_ACQUISITION.HISTORICAL
                    const diameters = Array.isArray(row?.diametres_mm) ? row.diametres_mm : []
                    const calculatedMean = row?.diametre_moyen_calcule_mm || (historical ? row?.diametre_moyen_tache_mm : '')
                    const storedPoint = String(row?.point || '')
                    const pointLabel = businessPointLabel({
                      method: 'PMT',
                      interventionReference: sheetRecord?.intervention_reference,
                      point: storedPoint,
                    })
                    return (
                      <tr key={row?.id || index} className="border-t border-border">
                        <td className="px-2 py-1.5 align-middle">
                          {pointLabel !== storedPoint ? (
                            <div className="whitespace-nowrap text-[12px] font-semibold text-[#172033]">{pointLabel}</div>
                          ) : null}
                          <Input
                            aria-label={pointLabel !== storedPoint ? `Numéro enregistré de ${pointLabel}` : 'Numéro du point'}
                            value={storedPoint}
                            onChange={(event) => handleRowChange(index, 'point', event.target.value)}
                            readOnly
                            className="min-w-[4.5rem]"
                          />
                        </td>
                        <td className="px-2 py-1.5 align-middle">
                          <Input value={String(row?.profil || '')} onChange={(event) => handleRowChange(index, 'profil', event.target.value)} readOnly={isModelLocked} />
                        </td>
                        <td className="px-2 py-1.5 align-middle">
                          <PositionSelect value={row?.position_codes} onChange={(value) => handleRowChange(index, 'position_codes', value)} readOnly={isModelLocked} />
                        </td>
                        {showIndividualDiameters ? Array.from({ length: diameterColumns }, (_, diameterIndex) => (
                          <td key={`${row?.id || index}-d-${diameterIndex}`} className="px-1 py-1.5 align-middle">
                            {historical ? (
                              <span className="block text-center tabular-nums">{formatResult(diameters[diameterIndex]) || '—'}</span>
                            ) : (
                              <NumericInput
                                value={diameters[diameterIndex] ?? ''}
                                readOnly={isModelLocked}
                                className="min-w-0 px-2 text-center"
                                onChange={(event) => {
                                  const next = Array.from({ length: Math.max(diameters.length, diameterIndex + 1) }, (_, slot) => diameters[slot] ?? '')
                                  next[diameterIndex] = sanitizePmtNumberFieldInput(event.target.value)
                                  handleRowChange(index, 'diametres_mm', next)
                                }}
                              />
                            )}
                          </td>
                        )) : null}
                        {showMeanColumn ? (
                          <td className="px-2 py-1.5 align-middle">
                            {meanEditable && !historical ? (
                              <NumericInput
                                value={row?.diametre_moyen_saisi_mm}
                                onChange={(event) => handleRowChange(index, 'diametre_moyen_tache_mm', event.target.value)}
                                readOnly={isModelLocked}
                                className="min-w-0 text-center"
                              />
                            ) : (
                              <span className="block text-center tabular-nums">{formatResult(showIndividualDiameters ? calculatedMean : (row?.diametre_moyen_saisi_mm || row?.diametre_moyen_tache_mm)) || '—'}</span>
                            )}
                          </td>
                        ) : null}
                        <td className="px-2 py-1.5 align-middle">
                          {pmtEditable && !historical ? (
                            <NumericInput
                              value={row?.pmt_saisie_mm}
                              onChange={(event) => handleRowChange(index, 'profondeur_macrotexture_mm', event.target.value)}
                              readOnly={isModelLocked}
                              className="min-w-0 text-center"
                            />
                          ) : (
                            <span className="block text-center tabular-nums">{formatResult(individualPmtForDisplay(row, draft?.meta?.volume_materiau_mm3)) || '—'}</span>
                          )}
                        </td>
                        {showSpecificVolume ? (
                          <td className="px-2 py-1.5 align-middle">
                            <NumericInput
                              value={row?.volume_specifique_mm3}
                              title="Volume spécifique de ce point (mm³)"
                              onChange={(event) => handleRowChange(index, 'volume_specifique_mm3', event.target.value)}
                              readOnly={isModelLocked || historical}
                              className="min-w-0 text-center"
                            />
                          </td>
                        ) : null}
                        <td className="px-2 py-1.5 align-middle">
                          <Input value={String(row?.observations || '')} onChange={(event) => handleRowChange(index, 'observations', event.target.value)} readOnly={isModelLocked} />
                        </td>
                        <td className="px-2 py-1.5 text-center align-middle">
                          <button type="button" className="text-red-500 disabled:opacity-40" onClick={() => handleRemoveRow(index)} disabled={isModelLocked} aria-label="Supprimer">
                            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                              <path d="M4 7h16M9 7V5h6v2M8 7l1 12h6l1-12" />
                            </svg>
                          </button>
                        </td>
                      </tr>
                    )
                  }) : (
                    <tr>
                      <td colSpan={measureColumnCount} className="px-3 py-6 text-center text-sm text-text-muted">Aucun point.</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
            <div className="mt-3">
              <button type="button" className="text-sm font-medium text-[#003170] disabled:opacity-40" onClick={handleAddRow} disabled={isModelLocked}>+ Ajouter un point</button>
            </div>
            <div className="mt-4 flex flex-wrap items-baseline gap-x-6 gap-y-1 text-sm">
              <span className="whitespace-nowrap"><span className="text-text-muted">Mesures exploitables</span> {liveSummary?.points ? String(liveSummary.points) : '—'}</span>
              <span className="whitespace-nowrap"><span className="text-text-muted">Profondeur macrotexture générale</span> {formatResult((liveSummary?.synthese_unique ? summary : liveSummary)?.profondeur_macrotexture_generale_mm, 'mm') || '—'}</span>
              <span className="whitespace-nowrap"><span className="text-text-muted">PMT mini</span> {formatResult((liveSummary?.synthese_unique ? summary : liveSummary)?.min_pmt_mm, 'mm') || '—'}</span>
              <span className="whitespace-nowrap"><span className="text-text-muted">PMT maxi</span> {formatResult((liveSummary?.synthese_unique ? summary : liveSummary)?.max_pmt_mm, 'mm') || '—'}</span>
              <span className="whitespace-nowrap"><span className="text-text-muted">Écart-type expérimental</span> {liveSummary?.synthese_unique
                ? (liveSummary?.ecart_type_mm == null ? (liveSummary?.points ? 'Absent, n < 2' : '—') : formatResult(liveSummary.ecart_type_mm, 'mm'))
                : 'Par surface'}</span>
            </div>
            {!liveSummary?.synthese_unique ? (
              <div className="mt-2 space-y-1 text-xs text-slate-600">
                {(liveSummary?.par_surface || []).filter((surface) => surface.mesures > 0).map((surface) => (
                  <div key={surface.id}>
                    Surface {surface.id}
                    {' '}· {surface.mesures} mesures
                    {' '}· moyenne {formatResult(surface.moyenne, 'mm') || '—'}
                    {' '}· mini {formatResult(surface.minimum, 'mm') || '—'}
                    {' '}· maxi {formatResult(surface.maximum, 'mm') || '—'}
                    {' '}· écart-type {surface.ecart_type == null ? 'absent, n < 2' : formatResult(surface.ecart_type, 'mm')}
                  </div>
                ))}
              </div>
            ) : null}
            {liveSummary?.recommandation_54 ? (
              <p className="mt-2 text-xs text-slate-600">Recommandation NF EN 13036-1 §5.4 : moins de quatre mesures ponctuelles sur une surface. Cette indication n'empêche pas la conclusion contractuelle.</p>
            ) : null}
            {liveSummary?.synthese_unique && liveSummary?.ecart_type_convention ? (
              <p className="mt-2 text-xs text-slate-500">Écart-type expérimental, diviseur n − 1.</p>
            ) : null}
            {draft?.meta?.statistiques_historiques ? (
              <p className="mt-2 text-xs text-slate-600">
                Statistiques historiques conservées :
                {' '}moyenne {String(draft.meta.statistiques_historiques.pmt_moyenne_mm ?? '')}
                {' '}mm, mini {String(draft.meta.statistiques_historiques.pmt_min_mm ?? '')}
                {' '}mm, maxi {String(draft.meta.statistiques_historiques.pmt_max_mm ?? '')}
                {' '}mm, écart-type {String(draft.meta.statistiques_historiques.pmt_ecart_type_mm ?? '')}
                {' '}mm. Le résumé affiché reste celui enregistré tant que les profondeurs ne sont pas modifiées.
              </p>
            ) : null}
          </StructureCard>

          <StructureCard title="Critères / conclusion" description="Objectifs et conclusion du contrôle.">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-sm">
                <thead>
                  <tr className="text-xs text-text-muted">
                    <th className="px-2 py-2 text-left font-medium">Activation</th>
                    <th className="px-2 py-2 text-left font-medium">Désignation</th>
                    <th className="px-2 py-2 text-left font-medium">Seuil</th>
                    <th className="px-2 py-2 text-left font-medium">Proportion</th>
                    <th className="px-2 py-2 text-left font-medium">Source</th>
                    <th className="px-2 py-2 text-left font-medium">Référence documentaire</th>
                  </tr>
                </thead>
                <tbody>
                  <tr className="border-t border-border">
                    <td className="px-2 py-1.5 align-middle">
                      <input type="checkbox" checked={Boolean(sheetCriteria.individuel.actif)} disabled={isModelLocked} aria-label="Activer le seuil individuel" onChange={(event) => patchCriterion('individuel', { actif: event.target.checked })} />
                    </td>
                    <td className="px-2 py-1.5 align-middle">Seuil individuel minimal</td>
                    <td className="px-2 py-1.5 align-middle">
                      <Input
                        value={sheetCriteria.individuel.pmt_min_mm}
                        placeholder={historicalThreshold ? `Historique ${historicalThreshold}` : 'mm'}
                        onChange={(event) => patchCriterion('individuel', { pmt_min_mm: event.target.value })}
                        readOnly={isModelLocked}
                        className="min-w-[5.5rem]"
                      />
                    </td>
                    <td className="px-2 py-1.5 align-middle text-text-muted">—</td>
                    <td className="px-2 py-1.5 align-middle">
                      <Select value={sheetCriteria.individuel.source} onChange={(value) => patchCriterion('individuel', { source: value })} readOnly={isModelLocked}>
                        {sourceOptions(sheetCriteria.individuel.source)}
                      </Select>
                    </td>
                    <td className="px-2 py-1.5 align-middle">
                      <Input value={sheetCriteria.individuel.reference} onChange={(event) => patchCriterion('individuel', { reference: event.target.value })} readOnly={isModelLocked} />
                    </td>
                  </tr>
                  <tr className="border-t border-border">
                    <td className="px-2 py-1.5 align-middle">
                      <input type="checkbox" checked={Boolean(sheetCriteria.moyenne.actif)} disabled={isModelLocked} aria-label="Activer la moyenne minimale" onChange={(event) => patchCriterion('moyenne', { actif: event.target.checked })} />
                    </td>
                    <td className="px-2 py-1.5 align-middle">PMT moyenne minimale</td>
                    <td className="px-2 py-1.5 align-middle">
                      <Input value={sheetCriteria.moyenne.pmt_moyenne_min_mm} placeholder="mm" onChange={(event) => patchCriterion('moyenne', { pmt_moyenne_min_mm: event.target.value })} readOnly={isModelLocked} className="min-w-[5.5rem]" />
                    </td>
                    <td className="px-2 py-1.5 align-middle text-text-muted">—</td>
                    <td className="px-2 py-1.5 align-middle">
                      <Select value={sheetCriteria.moyenne.source} onChange={(value) => patchCriterion('moyenne', { source: value })} readOnly={isModelLocked}>
                        {sourceOptions(sheetCriteria.moyenne.source)}
                      </Select>
                    </td>
                    <td className="px-2 py-1.5 align-middle">
                      <Input value={sheetCriteria.moyenne.reference} onChange={(event) => patchCriterion('moyenne', { reference: event.target.value })} readOnly={isModelLocked} />
                    </td>
                  </tr>
                  <tr className="border-t border-border">
                    <td className="px-2 py-1.5 align-middle">
                      <input type="checkbox" checked={Boolean(sheetCriteria.statistique.actif)} disabled={isModelLocked} aria-label="Activer le critère statistique" onChange={(event) => patchCriterion('statistique', { actif: event.target.checked })} />
                    </td>
                    <td className="px-2 py-1.5 align-middle">Critère statistique</td>
                    <td className="px-2 py-1.5 align-middle">
                      <Input value={sheetCriteria.statistique.seuil_pmt_mm} placeholder="mm" onChange={(event) => patchCriterion('statistique', { seuil_pmt_mm: event.target.value })} readOnly={isModelLocked} className="min-w-[5.5rem]" />
                    </td>
                    <td className="px-2 py-1.5 align-middle">
                      <Input value={sheetCriteria.statistique.proportion_min_pct} placeholder="%" onChange={(event) => patchCriterion('statistique', { proportion_min_pct: event.target.value })} readOnly={isModelLocked} className="min-w-[5.5rem]" />
                    </td>
                    <td className="px-2 py-1.5 align-middle">
                      <Select value={sheetCriteria.statistique.source} onChange={(value) => patchCriterion('statistique', { source: value })} readOnly={isModelLocked}>
                        {sourceOptions(sheetCriteria.statistique.source)}
                      </Select>
                    </td>
                    <td className="px-2 py-1.5 align-middle">
                      <Input value={sheetCriteria.statistique.reference} onChange={(event) => patchCriterion('statistique', { reference: event.target.value })} readOnly={isModelLocked} />
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div className="mt-3 space-y-1 text-xs text-slate-700">
                <div>Individuel · {criterionDetail(liveSummary?.criteres?.individuel, liveSummary?.evaluation?.individuel)}</div>
                <div>Moyenne · {meanCriterionDetail(liveSummary?.criteres?.moyenne, liveSummary?.evaluation?.moyenne, liveSummary?.profondeur_macrotexture_generale_mm)}</div>
                <div>Proportion · {criterionDetail(liveSummary?.criteres?.statistique, liveSummary?.evaluation?.statistique)}{liveSummary?.criteres?.statistique?.actif && liveSummary?.criteres?.statistique?.proportion_min_pct ? ` · minimum ${liveSummary.criteres.statistique.proportion_min_pct} %` : ''}</div>
                {liveSummary?.criteres?.nombre_min_mesures ? (
                  <div>Nombre minimal contractuel · {criterionDetail(liveSummary.criteres.nombre_min_mesures, liveSummary.evaluation?.nombre_min_mesures)}</div>
                ) : null}
              </div>
              {criteriaSignals.length ? (
                <div className="mt-3 text-xs text-amber-800">
                  {criteriaSignals.map((signal) => <p key={signal.code}>{signal.message}</p>)}
                </div>
              ) : null}
              <div className="mt-3 flex flex-col gap-3">
              <FieldBox plain label="Définition complémentaire">
                <Input
                  value={String(draft?.meta?.criteria_definition || '')}
                  onChange={(event) => handleMetaChange('criteria_definition', event.target.value)}
                  readOnly={isModelLocked}
                />
              </FieldBox>
              <FieldBox plain label="Conclusion">
                <div className="grid min-w-0 grid-cols-1 gap-2 md:grid-cols-[220px_minmax(0,1fr)]">
                  <Select value={computedConformite} onChange={() => {}} readOnly>
                    <option value="non_evaluee">Non évaluée</option>
                    <option value="provisoire">Synthèse provisoire</option>
                    <option value="conforme">Conforme</option>
                    <option value="non_conforme">Non conforme</option>
                    <option value="non_applicable">Non applicable</option>
                  </Select>
                  <Input
                    value={String(draft?.meta?.conclusion_courte || '')}
                    onChange={(event) => handleMetaChange('conclusion_courte', event.target.value)}
                    readOnly={isModelLocked}
                    placeholder="Complément éventuel"
                    className="min-w-0 w-full"
                  />
                </div>
              </FieldBox>
              <FieldBox plain label="Commentaires">
                <Textarea
                  value={String(draft?.meta?.commentaires || '')}
                  onChange={(value) => handleMetaChange('commentaires', value)}
                  rows={3}
                  readOnly={isModelLocked}
                />
              </FieldBox>
              </div>
          </StructureCard>
      </div>

      {result ? (
        <div className={`rounded border px-3 py-2 text-sm ${result.type === 'ok' ? 'border-[#b6d98b] bg-[#eaf3de] text-[#3b6d11]' : 'border-[#f0a0a0] bg-[#fcebeb] text-[#a32d2d]'}`}>
          {result.message}
        </div>
      ) : null}
      </WorksheetMain>
    </WorksheetPageShell>
  )
}
