import { useEffect, useState } from 'react'
import { rapportsValidationApi } from '@/services/api'
import { FALLBACK_BY_CODE, buildLaboratoryHeaderLine } from '@/lib/rapportLabHeader'

export function parseRevisionNo(searchParams) {
  const raw = String(searchParams?.get?.('revision') || searchParams?.get?.('revision_no') || '').trim()
  if (!raw) return null
  const value = Number(raw)
  return Number.isInteger(value) && value > 0 ? value : null
}

export function todayPrintDateFr(now = new Date()) {
  const day = String(now.getDate()).padStart(2, '0')
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const year = String(now.getFullYear())
  return `${day}/${month}/${year}`
}

export function formatRevisionDateFr(value) {
  const raw = String(value || '').trim()
  const iso = raw.match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (iso) return `${iso[3]}/${iso[2]}/${iso[1]}`
  return raw
}

export function buildValidationReportId({ kind, code, subjectId } = {}) {
  const id = String(subjectId || '').trim()
  if (!id) return ''
  const family = String(kind || '').trim().toLowerCase()
  const type = String(code || '').trim().toUpperCase()
  if (family === 'pmt' || type === 'PMT') return `PMT:${id}`
  if (family === 'tv' || type === 'TV') return `TV:${id}`
  if (family === 'feuille' || ['DE', 'SC', 'SO', 'VC', 'DF', 'PL', 'PLD', 'WES', 'FWD', 'ADH', 'ACO', 'PA', 'PER'].includes(type)) {
    return `${type || 'SC'}:${id}`
  }
  return `ESSAI:${id}`
}

export function unwrapRevisionSnapshot(revision) {
  const payload = revision?.payload && typeof revision.payload === 'object' && !Array.isArray(revision.payload)
    ? revision.payload
    : {}
  if (payload.subject_row || payload.related || payload.captured_at) {
    return payload
  }
  const view = revision?.report_view && typeof revision.report_view === 'object' ? revision.report_view : null
  if (view) {
    return {
      subject_row: view.subject_row || {},
      payload: view.resultats || {},
      related: view.related || {},
      photos: view.photos || [],
      context: view.context || revision.context || {},
      equipment_snapshots: revision.equipment_snapshots || [],
      norme_snapshot: revision.norme_snapshot || {},
    }
  }
  return {
    subject_row: {},
    payload,
    related: {},
    photos: [],
    context: revision?.context || {},
    equipment_snapshots: revision?.equipment_snapshots || [],
    norme_snapshot: revision?.norme_snapshot || {},
  }
}

function withUid(row) {
  if (!row || typeof row !== 'object') return row
  const id = row.uid ?? row.id
  return id == null ? row : { ...row, uid: id, id }
}

function hydrateNestedPoint(point) {
  const mapped = withUid(point) || {}
  const couches = Array.isArray(mapped.couches)
    ? mapped.couches.map((couche) => {
      const next = withUid(couche) || {}
      return {
        ...next,
        prelevements: Array.isArray(next.prelevements) ? next.prelevements.map(withUid) : [],
      }
    })
    : []
  return { ...mapped, couches }
}

export function historicalPhotoArchiveUrl(sha256, { reportId, revisionNo } = {}) {
  const digest = String(sha256 || '').trim().toLowerCase()
  const id = String(reportId || '').trim()
  if (!digest || !id) return ''
  const params = new URLSearchParams()
  params.set('report_id', id)
  const revision = Number(revisionNo)
  if (Number.isInteger(revision) && revision > 0) {
    params.set('revision', String(revision))
  }
  return `/api/photos/archive/${digest}?${params.toString()}`
}

export function historicalPhotoGallery(snapshot, context = {}) {
  const photos = Array.isArray(snapshot?.photos) ? snapshot.photos : []
  const reportId = context.reportId || context.report_id || ''
  const revisionNo = context.revisionNo || context.revision || null
  return photos
    .filter((item) => item && typeof item === 'object' && item.kind !== 'metadata')
    .map((item) => {
      const digest = String(item.sha256 || '').trim().toLowerCase()
      const storedName = String(item.stored_name || '').trim()
      const missing = Boolean(item.missing) || !digest
      const url = missing ? '' : historicalPhotoArchiveUrl(digest, { reportId, revisionNo })
      return {
        stored_name: storedName,
        original_name: String(item.original_name || storedName),
        is_primary: Boolean(item.is_primary),
        sha256: digest,
        missing: missing || !url,
        filename: storedName,
        url,
        archive_url: url,
      }
    })
}

function collectLimitations(revision, snapshot) {
  const listed = Array.isArray(revision?.report_view?.limitations) ? [...revision.report_view.limitations] : []
  const photos = Array.isArray(snapshot.photos) ? snapshot.photos : []
  const hashed = photos.filter((item) => item && String(item.sha256 || '').trim() && item.kind !== 'metadata')
  const missing = photos.filter((item) => item && (item.missing || (item.kind === 'photo' && !String(item.sha256 || '').trim())))
  const metadataOnly = photos.filter((item) => item && item.kind === 'metadata')
  if (missing.length) {
    listed.push(
      'Une ou plusieurs photographies de cette version sont introuvables sur le serveur. Aucun fichier de remplacement n’a été inventé.',
    )
  } else if (metadataOnly.length && !hashed.length) {
    listed.push(
      'Les photographies de cette version n’ont pas de référence immuable. La galerie vivante n’est pas utilisée pour les remplacer.',
    )
  }
  const equipment = revision?.equipment_snapshots || snapshot.equipment_snapshots
  if (!Array.isArray(equipment) || !equipment.length) {
    listed.push("Aucun snapshot d'équipement n'était enregistré dans cette version.")
  }
  const norme = revision?.norme_snapshot || snapshot.norme_snapshot || {}
  if (!String(revision?.norme_code || norme?.code || '').trim()) {
    listed.push("La norme n'était pas renseignée dans le snapshot de cette version.")
  }
  return Array.from(new Set(listed.filter(Boolean)))
}

export function historicalLaboratoryLine(laboCode) {
  return buildLaboratoryHeaderLine(laboCode, [])
}

export function hydrateEssaiFromRevision(revision) {
  const snapshot = unwrapRevisionSnapshot(revision)
  const row = snapshot.subject_row && typeof snapshot.subject_row === 'object' ? snapshot.subject_row : {}
  const context = revision?.context && typeof revision.context === 'object'
    ? revision.context
    : (snapshot.context || {})
  const resultats = snapshot.payload && typeof snapshot.payload === 'object' ? snapshot.payload : {}
  return {
    ...row,
    uid: row.uid ?? row.id,
    resultats,
    affaire_ref: revision?.affaire_reference || context.affaire_reference || row.affaire_ref,
    affaire_reference: revision?.affaire_reference || context.affaire_reference || row.affaire_reference,
    demande_ref: revision?.demande_reference || context.demande_reference || row.demande_ref,
    demande_reference: revision?.demande_reference || context.demande_reference || row.demande_reference,
    intervention_ref: context.intervention_reference || row.intervention_ref,
    intervention_reference: context.intervention_reference || row.intervention_reference,
    labo_code: revision?.labo_code || context.labo_code || row.labo_code,
    chantier: context.chantier || row.chantier,
    client: context.affaire_client || row.client,
    echantillon_reference: context.echantillon_reference || row.echantillon_reference || row.ech_ref,
    ech_ref: context.echantillon_reference || row.ech_ref || row.echantillon_reference,
    designation: row.designation,
    localisation: row.localisation || row.echantillon_localisation,
    echantillon_localisation: row.echantillon_localisation || row.localisation,
    operateur: revision?.operateur || row.operateur,
    date_debut: revision?.date_realisation || row.date_debut || row.date_essai,
    date_fin: row.date_fin || revision?.date_realisation,
    norme: revision?.norme_code || snapshot.norme_snapshot?.code || row.norme,
    norme_edition: revision?.norme_edition || snapshot.norme_snapshot?.edition,
    type_essai: revision?.type_essai || row.type_essai,
    reference: revision?.reference || row.reference,
    validated_at: revision?.validated_at,
    validated_by: revision?.validated_by_label || revision?.validated_by_email,
    revision_no: revision?.revision_no,
    historical: true,
  }
}

export function hydrateFeuilleFromRevision(revision) {
  const snapshot = unwrapRevisionSnapshot(revision)
  const row = snapshot.subject_row && typeof snapshot.subject_row === 'object' ? snapshot.subject_row : {}
  const context = revision?.context && typeof revision.context === 'object'
    ? revision.context
    : (snapshot.context || {})
  const payload = snapshot.payload && typeof snapshot.payload === 'object' ? snapshot.payload : {}
  const relatedPoints = Array.isArray(snapshot.related?.points) ? snapshot.related.points.map(hydrateNestedPoint) : []
  return {
    ...row,
    uid: row.uid ?? row.id,
    payload,
    resultats_json: payload,
    points: relatedPoints,
    affaire_ref: revision?.affaire_reference || context.affaire_reference || row.affaire_ref,
    affaire_reference: revision?.affaire_reference || context.affaire_reference,
    demande_ref: revision?.demande_reference || context.demande_reference || row.demande_ref,
    demande_id: context.demande_id || row.demande_id,
    intervention_id: context.intervention_id || row.intervention_id,
    intervention_reference: context.intervention_reference,
    labo_code: revision?.labo_code || context.labo_code || row.labo_code,
    chantier: context.chantier || row.chantier,
    client: context.affaire_client || row.client,
    operateur: revision?.operateur || row.operateur,
    date_feuille: revision?.date_realisation || row.date_feuille,
    reference: revision?.reference || row.reference,
    validated_at: revision?.validated_at,
    validated_by: revision?.validated_by_label || revision?.validated_by_email,
    revision_no: revision?.revision_no,
    historical: true,
  }
}

export function hydratePmtFromRevision(revision) {
  const snapshot = unwrapRevisionSnapshot(revision)
  const feuilleLike = hydrateFeuilleFromRevision(revision)
  const relatedPoints = Array.isArray(snapshot.related?.points) ? snapshot.related.points.map(withUid) : []
  return {
    ...feuilleLike,
    points: relatedPoints,
    points_rows: relatedPoints,
    runtime_values: snapshot.payload || {},
    values: snapshot.payload || {},
  }
}

export function hydrateTvFromRevision(revision) {
  const snapshot = unwrapRevisionSnapshot(revision)
  const row = snapshot.subject_row && typeof snapshot.subject_row === 'object' ? snapshot.subject_row : {}
  const context = revision?.context && typeof revision.context === 'object'
    ? revision.context
    : (snapshot.context || {})
  const essais = Array.isArray(snapshot.related?.essais)
    ? snapshot.related.essais.map((essai) => withUid({
      ...essai,
      resultats: essai.resultats ?? essai.resultats_json,
    }))
    : []
  return {
    echantillon: {
      ...row,
      uid: row.uid ?? row.id,
      reference: context.echantillon_reference || row.reference,
      labo_code: revision?.labo_code || context.labo_code || row.labo_code,
      designation: row.designation,
      localisation: row.localisation,
      historical: true,
    },
    essais,
  }
}

export function isUnvalidatedStatus(status) {
  const value = String(status || '').trim()
  return !value || ['Brouillon', 'À valider', 'Correction demandée', 'En cours', 'Brouillon technique'].includes(value)
}

export async function loadReportRevision(reportId, revisionNo) {
  const revision = await rapportsValidationApi.revision(reportId, revisionNo)
  const snapshot = unwrapRevisionSnapshot(revision)
  return {
    revision,
    snapshot,
    limitations: collectLimitations(revision, snapshot),
    laboratoryLine: historicalLaboratoryLine(revision?.labo_code || snapshot.context?.labo_code),
  }
}

const EMPTY_HISTORICAL = {
  loading: false,
  historical: false,
  revisionNo: null,
  revision: null,
  snapshot: null,
  limitations: [],
  error: '',
  laboratoryLine: '',
}

export function useHistoricalReport(searchParams, reportId) {
  const revisionNo = parseRevisionNo(searchParams)
  const [state, setState] = useState(() => (
    revisionNo
      ? { ...EMPTY_HISTORICAL, loading: true, historical: true, revisionNo }
      : EMPTY_HISTORICAL
  ))

  useEffect(() => {
    const id = String(reportId || '').trim()
    if (!revisionNo || !id) {
      setState(EMPTY_HISTORICAL)
      return undefined
    }
    let cancelled = false
    setState({
      ...EMPTY_HISTORICAL,
      loading: true,
      historical: true,
      revisionNo,
    })
    loadReportRevision(id, revisionNo)
      .then((loaded) => {
        if (cancelled) return
        setState({
          loading: false,
          historical: true,
          revisionNo,
          revision: loaded.revision,
          snapshot: loaded.snapshot,
          limitations: loaded.limitations,
          error: '',
          laboratoryLine: loaded.laboratoryLine,
        })
      })
      .catch((err) => {
        if (cancelled) return
        const status = Number(err?.status || err?.response?.status)
        setState({
          loading: false,
          historical: true,
          revisionNo,
          revision: null,
          snapshot: null,
          limitations: [],
          error: status === 404
            ? `La version ${revisionNo} est introuvable.`
            : (err?.message || `Impossible de charger la version ${revisionNo}.`),
          laboratoryLine: '',
        })
      })
    return () => { cancelled = true }
  }, [revisionNo, reportId])

  return state
}

export function isMissingHistoricalRevision(state = {}) {
  return Boolean(state.historical && !state.loading && (state.error || !state.revision))
}

export { FALLBACK_BY_CODE }
