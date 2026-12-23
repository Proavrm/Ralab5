import { useEffect, useState } from 'react'
import { useParams, useSearchParams } from 'react-router-dom'
import RapportConclusionBlock from '@/components/rapports/RapportConclusionBlock'
import RapportFooter from '@/components/rapports/RapportFooter'
import RapportHeader from '@/components/rapports/RapportHeader'
import RapportToolbar from '@/components/rapports/RapportToolbar'
import RapportPageShell from '@/components/rapports/RapportPageShell'
import RapportPrintMeta from '@/components/rapports/RapportPrintMeta'
import RapportRevisionBanner from '@/components/rapports/RapportRevisionBanner'
import { parseRes } from '@/components/essais/essaiFormUi'
import { essaisApi } from '@/services/api'
import { reportNavigationTargets } from '@/lib/detailNavigation'
import { consultedReportIsApproved, officialReportSignature } from '@/lib/rapportOfficialActions'
import { buildLaboratoryHeaderLine, buildRapportSiteTitle } from '@/lib/rapportLabHeader'
import RapportHistoricalUnavailable from '@/components/rapports/RapportHistoricalUnavailable'
import {
  buildValidationReportId,
  formatRevisionDateFr,
  hydrateEssaiFromRevision,
  isMissingHistoricalRevision,
  isUnvalidatedStatus,
  todayPrintDateFr,
  useHistoricalReport,
} from '@/lib/rapportRevision'
import { useReportAutoPrint } from '@/lib/reportAutoPrint'
import { applyReportDocumentTitle, reportFilenameFromConsultation } from '@/lib/reportFilename'
import '@/styles/rapport-nge.css'
import '@/styles/rapport-de.css'

export function valueOrEmpty(value) {
  if (value == null || String(value).trim() === '') return ''
  return String(value)
}

export function formatDateFr(value) {
  const raw = String(value || '').trim()
  const iso = raw.match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (iso) return `${iso[3]}/${iso[2]}/${iso[1]}`
  return raw
}

export function formatNumber(value) {
  if (value == null || value === '') return ''
  const num = Number(String(value).replace(',', '.'))
  if (!Number.isFinite(num)) return String(value)
  return new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 3 }).format(num)
}

export default function RapportLaboShell({
  code,
  subtitle,
  standardLabel,
  documentCode,
  children,
}) {
  const params = useParams()
  const [searchParams] = useSearchParams()
  const essaiId = String(params.essaiId || searchParams.get('essai_id') || searchParams.get('source_uid') || '').trim()
  const reportId = buildValidationReportId({ kind: 'essai', code, subjectId: essaiId })
  const historicalState = useHistoricalReport(searchParams, reportId)
  const sheetPath = essaiId ? `/modeles/${String(code || '').toLowerCase()}/${encodeURIComponent(essaiId)}` : `/modeles/${String(code || '').toLowerCase()}`
  const { returnTarget, feuilleTarget } = reportNavigationTargets(searchParams, sheetPath)
  const returnTo = returnTarget || sheetPath
  const [essai, setEssai] = useState(null)
  const [res, setRes] = useState({})
  const [labs, setLabs] = useState([])
  const [loading, setLoading] = useState(Boolean(essaiId && /^\d+$/.test(essaiId)))
  const [error, setError] = useState('')

  useReportAutoPrint(searchParams, !loading && !historicalState.loading && !historicalState.error)
  useEffect(() => {
    if (loading || !essai) return undefined
    const filename = reportFilenameFromConsultation({
      feuille: essai,
      revision: historicalState.revision,
      historical: historicalState.historical,
      draft: !historicalState.historical && !['Validé technique', 'Émis'].includes(String(essai?.lifecycle_status || '').trim()),
      indice: historicalState.historical ? historicalState.revisionNo : (essai?.working_revision || 1),
    })
    document.body.dataset.rapportFilename = filename
    return applyReportDocumentTitle(filename)
  }, [loading, essai, historicalState.historical, historicalState.revision, historicalState.revisionNo, searchParams])

  useEffect(() => {
    let cancelled = false
    async function load() {
      if (historicalState.historical) {
        if (historicalState.loading) {
          setLoading(true)
          return
        }
        if (historicalState.error || !historicalState.revision) {
          setEssai(null)
          setRes({})
          setLabs([])
          setError(historicalState.error || `Version historique introuvable pour ${code}.`)
          setLoading(false)
          return
        }
        const hydrated = hydrateEssaiFromRevision(historicalState.revision)
        setEssai(hydrated)
        setRes(parseRes(hydrated?.resultats))
        setLabs([])
        setError('')
        setLoading(false)
        return
      }

      if (!essaiId || !/^\d+$/.test(essaiId)) {
        setLoading(false)
        return
      }
      setLoading(true)
      try {
        const [loaded, labsRaw] = await Promise.all([
          essaisApi.get(essaiId),
          fetch('/api/admin/labs', {
            headers: {
              Authorization: `Bearer ${localStorage.getItem('ralab_token') || ''}`,
            },
          }).then(async (response) => {
            if (!response.ok) return []
            const payload = await response.json()
            return payload?.laboratoires || payload || []
          }).catch(() => []),
        ])
        if (cancelled) return
        setEssai(loaded)
        setRes(parseRes(loaded?.resultats))
        setLabs(Array.isArray(labsRaw) ? labsRaw : [])
        setError('')
      } catch (err) {
        if (cancelled) return
        setError(err?.message || `Impossible de charger le rapport ${code}.`)
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    load()
    return () => { cancelled = true }
  }, [essaiId, code, historicalState.historical, historicalState.loading, historicalState.error, historicalState.revision])

  const siteTitle = buildRapportSiteTitle({
    chantier: essai?.chantier,
    localisation: essai?.localisation || essai?.echantillon_localisation,
    designation: essai?.designation,
    reference: essai?.ech_ref || essai?.echantillon_reference,
  })
  const laboratory = historicalState.historical
    ? (historicalState.laboratoryLine || buildLaboratoryHeaderLine(essai?.labo_code || '', []))
    : buildLaboratoryHeaderLine(essai?.labo_code || 'AUV', labs)
  const comments = valueOrEmpty(essai?.observations || res?.observations)
  const approvalContext = {
    historical: historicalState.historical,
    revision: historicalState.revision,
    status: essai?.lifecycle_status || essai?.rapport_status || res?.rapport_status,
    validatedBy: essai?.validated_by,
  }
  const signature = officialReportSignature(approvalContext)
  const resolvedStandardLabel = typeof standardLabel === 'function'
    ? standardLabel({ essai, res, historical: historicalState.historical })
    : (historicalState.historical && essai?.norme
      ? `(${essai.norme}${essai.norme_edition ? ` — ${essai.norme_edition}` : ''})`
      : standardLabel)
  const unvalidated = !historicalState.historical && isUnvalidatedStatus(essai?.lifecycle_status || essai?.rapport_status || res?.rapport_status)
  if (!loading && isMissingHistoricalRevision(historicalState)) {
    return (
      <RapportHistoricalUnavailable
        error={historicalState.error || error}
        revisionNo={historicalState.revisionNo}
        reportReference={essaiId ? `${code}-${essaiId}` : code}
        feuilleTarget={returnTo}
      />
    )
  }
  const revisionMeta = {
    historical: historicalState.historical,
    revisionNo: historicalState.revisionNo,
    validatedAt: historicalState.revision?.validated_at,
    validatedBy: historicalState.revision?.validated_by_label || historicalState.revision?.validated_by_email,
    limitations: historicalState.limitations,
  }

  return (
    <RapportPageShell
      toolbar={(
        <RapportToolbar
          reportReference={essaiId ? `${code}-${essaiId}` : code}
          returnTarget={returnTarget}
          feuilleTarget={feuilleTarget}
          distributionAllowed={consultedReportIsApproved(approvalContext)}
        />
      )}
    >
      <div className="rapport-de-paper-stack">
        {loading ? <div className="rapport-de-inline-alert">Chargement du rapport {code}…</div> : null}
        {error ? <div className="rapport-de-inline-alert rapport-de-inline-alert-warning">{error}</div> : null}
        <main className="rapport-page rapport-page-a4 rapport-de-page" id={`rapport-${code.toLowerCase()}-printable`}>
          <div className="rapport-print-frame rapport-de-frame rapport-annex-frame">
            <RapportRevisionBanner
              historical={historicalState.historical}
              unvalidated={unvalidated}
              revisionNo={revisionMeta.revisionNo}
              validatedAt={revisionMeta.validatedAt}
              validatedBy={revisionMeta.validatedBy}
              limitations={revisionMeta.limitations}
              error={historicalState.error}
            />
            <RapportHeader
              reportTypeLabel={`${code} n°`}
              reportNumber={essai?.reference || essai?.ech_ref || essaiId}
              chronoNumber={essai?.reference || essai?.ech_ref || essaiId}
              affaireNumber={essai?.affaire_ref || essai?.affaire_reference || essai?.demande_ref}
              editionDate={formatDateFr(essai?.date_fin || essai?.date_debut)}
              siteTitle={siteTitle}
              laboratory={laboratory}
              subtitle={subtitle}
              standardLabel={resolvedStandardLabel}
            />
            <div className="rapport-annex-body">
              {typeof children === 'function' ? children({ essai, res, historical: historicalState.historical, revisionMeta }) : children}
            </div>
            <RapportConclusionBlock
              controlLabel="Contrôle"
              conformityLabel="Résultats transmis"
              name={signature.name}
              functionName={signature.functionName}
              visa={signature.visa}
              comments={comments}
              signatures={essai?.document_signatures || res?.document_signatures}
              revisionNo={historicalState.historical ? historicalState.revisionNo : (essai?.working_revision || 1)}
            />
            <RapportPrintMeta
              revisionNo={revisionMeta.revisionNo}
              validatedAt={formatRevisionDateFr(revisionMeta.validatedAt)}
              printDate={todayPrintDateFr()}
            />
            <RapportFooter documentCode={documentCode} />
          </div>
        </main>
      </div>
    </RapportPageShell>
  )
}
