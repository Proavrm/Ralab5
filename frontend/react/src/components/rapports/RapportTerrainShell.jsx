import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useParams, useSearchParams } from 'react-router-dom'
import RapportConclusionBlock, { RapportSignatureReserve } from '@/components/rapports/RapportConclusionBlock'
import RapportFooter from '@/components/rapports/RapportFooter'
import RapportHeader from '@/components/rapports/RapportHeader'
import RapportToolbar from '@/components/rapports/RapportToolbar'
import RapportPageShell from '@/components/rapports/RapportPageShell'
import RapportPrintMeta from '@/components/rapports/RapportPrintMeta'
import RapportRevisionBanner from '@/components/rapports/RapportRevisionBanner'
import { authApi, feuillesTerrainApi } from '@/services/api'
import { reportNavigationTargets } from '@/lib/detailNavigation'
import { consultedReportIsApproved, officialReportSignature } from '@/lib/rapportOfficialActions'
import { reportModelStorageKey, resolveReportModel, usesSelfContainedReport } from '@/lib/reportModels'
import { publishReportPresentation } from '@/lib/reportViewBridge'
import { suppliedPlanOrientation } from '@/lib/concept03Annex'
import { canChooseReportModel } from '@/lib/essaiValidation'
import { readRapportEmbedParams } from '@/lib/rapportEmbedParams'
import RapportHistoricalUnavailable from '@/components/rapports/RapportHistoricalUnavailable'
import {
  buildValidationReportId,
  formatRevisionDateFr,
  consultFrozenRevision,
  hydrateFeuilleFromRevision,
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
  const parsed = Number(String(value).replace(',', '.'))
  if (!Number.isFinite(parsed)) return String(value)
  return new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 3 }).format(parsed)
}

export default function RapportTerrainShell({
  code,
  subtitle,
  standardLabel,
  documentCode,
  unwrapPayload = (value) => value,
  computePayload = (value) => value,
  conclusionFromPayload,
  resolveAffaireNumber,
  resolveEditionDate,
  resolveSiteTitle,
  splitDocument,
  modelChoices = [],
  renderAnnex = null,
  children,
}) {
  const params = useParams()
  const [searchParams, setSearchParams] = useSearchParams()
  const normalizedCode = String(code || '').trim().toUpperCase()
  const sourceFamily = String(searchParams.get('source_family') || searchParams.get('source_kind') || '').trim().toLowerCase()
  const isLabEssaiIdentifier = sourceFamily === 'essai'
  const feuilleUid = String(
    params.essaiId
    || searchParams.get('feuille_uid')
    || searchParams.get('source_uid')
    || searchParams.get('essai_id')
    || '',
  ).trim()
  const reportId = isLabEssaiIdentifier
    ? buildValidationReportId({ kind: 'essai', code: normalizedCode, subjectId: feuilleUid })
    : buildValidationReportId({ kind: 'feuille', code: normalizedCode, subjectId: feuilleUid })
  const historicalState = useHistoricalReport(searchParams, reportId)
  const feuillePath = feuilleUid
    ? `/modeles/${normalizedCode.toLowerCase()}/${encodeURIComponent(feuilleUid)}`
    : `/modeles/${normalizedCode.toLowerCase()}`
  const { returnTarget, feuilleTarget } = reportNavigationTargets(searchParams, feuillePath)
  const returnTo = returnTarget || feuillePath
  const [feuille, setFeuille] = useState(null)
  const [payload, setPayload] = useState({})
  const [loading, setLoading] = useState(Boolean(feuilleUid))
  const [error, setError] = useState('')
  const [limitations, setLimitations] = useState([])

  useReportAutoPrint(searchParams, !loading && !historicalState.loading && !historicalState.error)
  useEffect(() => {
    if (loading || !feuille) return undefined
    const filename = reportFilenameFromConsultation({
      feuille,
      revision: historicalState.revision,
      historical: historicalState.historical,
      draft: !historicalState.historical && !['Validé technique', 'Émis'].includes(String(feuille?.lifecycle_status || '').trim()),
      indice: historicalState.historical ? historicalState.revisionNo : (feuille?.working_revision || 1),
    })
    document.body.dataset.rapportFilename = filename
    return applyReportDocumentTitle(filename)
  }, [loading, feuille, historicalState.historical, historicalState.revision, historicalState.revisionNo, searchParams])

  useEffect(() => {
    let cancelled = false
    async function load() {
      if (isLabEssaiIdentifier) {
        setFeuille(null)
        setPayload({})
        setLimitations([])
        setError(
          `Cet identifiant correspond à un essai laboratoire (${normalizedCode}), pas à une feuille de terrain. `
          + 'Le rapport consulte uniquement les feuilles de terrain, sans créer de feuille fictive.',
        )
        setLoading(false)
        return
      }

      if (historicalState.historical) {
        if (historicalState.loading) {
          setLoading(true)
          return
        }
        if (historicalState.error || !historicalState.revision) {
          setFeuille(null)
          setPayload({})
          setError(historicalState.error || `Version historique introuvable pour ${normalizedCode}.`)
          setLimitations([])
          setLoading(false)
          return
        }
        const hydrated = hydrateFeuilleFromRevision(historicalState.revision)
        const raw = hydrated?.payload && typeof hydrated.payload === 'object' ? hydrated.payload : {}
        const unwrapped = unwrapPayload(raw, { essaiId: feuilleUid, feuille: hydrated, historical: true })
        const notes = [...(historicalState.limitations || [])]
        setFeuille(hydrated)
        setPayload(unwrapped)
        setLimitations(notes)
        setError('')
        setLoading(false)
        return
      }

      if (!feuilleUid) {
        setLoading(false)
        return
      }
      setLoading(true)
      try {
        const loaded = await feuillesTerrainApi.get(feuilleUid)
        if (cancelled) return
        const raw = loaded?.payload && typeof loaded.payload === 'object' ? loaded.payload : {}
        const unwrapped = unwrapPayload(raw, { essaiId: feuilleUid, feuille: loaded })
        setFeuille(loaded)
        setPayload(computePayload(unwrapped))
        setLimitations([])
        setError('')
      } catch (err) {
        if (cancelled) return
        setError(err?.message || `Impossible de charger le rapport ${normalizedCode}.`)
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    load()
    return () => { cancelled = true }
  }, [feuilleUid, normalizedCode, isLabEssaiIdentifier, historicalState.historical, historicalState.loading, historicalState.error, historicalState.revision])

  const headerDate = payload?.date_essai || payload?.header?.test_date || feuille?.date_feuille
  const defaultSiteTitle = payload?.partie_ouvrage
    || payload?.header?.site
    || payload?.header?.zone
    || payload?.section_controlee
    || feuille?.chantier
    || ''
  const headerContext = { feuille, payload, historical: historicalState.historical }
  const affaireNumber = resolveAffaireNumber
    ? resolveAffaireNumber(headerContext)
    : (payload?.header?.affaire_ref || feuille?.affaire_ref || feuille?.demande_ref)
  const editionDate = resolveEditionDate
    ? formatDateFr(resolveEditionDate(headerContext))
    : formatDateFr(headerDate)
  const siteTitle = resolveSiteTitle ? resolveSiteTitle(headerContext) : defaultSiteTitle
  const documentPages = typeof splitDocument === 'function' ? splitDocument(headerContext) : null
  const pages = Array.isArray(documentPages) && documentPages.length ? documentPages : [null]
  const conclusion = conclusionFromPayload
    ? conclusionFromPayload(payload, feuille)
    : {
      controlLabel: 'Contrôle',
      conformityLabel: payload?.conclusion || 'À compléter',
      name: payload?.operateur || payload?.header?.operator || feuille?.operateur || '',
      functionName: 'Technicien',
      comments: typeof payload?.conclusion === 'string' ? payload.conclusion : (payload?.conclusion?.comments || ''),
    }
  const approvalContext = {
    historical: historicalState.historical,
    revision: historicalState.revision,
    status: feuille?.lifecycle_status || payload?.rapport_status || payload?.validation_status,
    validatedBy: feuille?.validated_by,
  }
  const signature = officialReportSignature({
    ...approvalContext,
    signatures: payload?.document_signatures,
  })
  const embeddedValidation = readRapportEmbedParams(searchParams).isEmbed
  const comparisonPrint = modelChoices.length > 1
  const draftCircuit = String(searchParams.get('mode') || '').trim() === 'work' && !historicalState.historical
  const distributionAllowed = draftCircuit || comparisonPrint || consultedReportIsApproved(approvalContext) || embeddedValidation
  const requestedPlan = searchParams.get('plan')
  const suppliedPlan = suppliedPlanOrientation(payload?.implantation_pages || payload?.implantationPages)
  const [frameOrientation, setFrameOrientation] = useState('')
  const planOrientation = requestedPlan === 'landscape' || requestedPlan === 'portrait'
    ? requestedPlan
    : (suppliedPlan || frameOrientation || 'portrait')
  const frozenImplantation = historicalState.historical
    ? consultFrozenRevision(historicalState.revision).restitution
    : null
  const annexCount = typeof renderAnnex === 'function' ? 1 : 0
  const sheetCount = pages.length + annexCount
  const authorizationsQuery = useQuery({
    queryKey: ['my-authorizations'],
    queryFn: () => authApi.authorizations(),
    retry: false,
  })
  let actorEmail = ''
  if (typeof window !== 'undefined') {
    try {
      actorEmail = String(JSON.parse(window.localStorage.getItem('ralab_user') || 'null')?.email || '')
    } catch {
      actorEmail = ''
    }
  }
  const designatedRedacteur = payload?.redacteur?.email || payload?.document_signatures?.redacteur?.email || ''
  const modelChoiceAllowed = embeddedValidation || canChooseReportModel(authorizationsQuery.data, {
    actorEmail,
    designatedRedacteur,
  })
  const requestedModel = searchParams.get('modele')
    || (typeof window !== 'undefined' ? window.localStorage.getItem(reportModelStorageKey(reportId)) : '')
  const presentationModel = resolveReportModel({
    requested: requestedModel,
    code: normalizedCode,
  })
  const selfContainedReport = usesSelfContainedReport(presentationModel)
  function changePresentationModel(next) {
    if (!modelChoiceAllowed) return
    const model = resolveReportModel({ requested: next, code: normalizedCode })
    window.localStorage.setItem(reportModelStorageKey(reportId), model)
    const params = new URLSearchParams(searchParams)
    params.set('modele', model)
    setSearchParams(params, { replace: true })
  }
  function changePlanOrientation(next) {
    const params = new URLSearchParams(searchParams)
    params.set('plan', next === 'landscape' ? 'landscape' : 'portrait')
    setSearchParams(params, { replace: true })
  }
  useEffect(() => {
    if (loading || selfContainedReport || !annexCount) return undefined
    publishReportPresentation({
      pages: sheetCount,
      model: presentationModel,
      orientation: planOrientation,
    })
    return undefined
  }, [loading, presentationModel, selfContainedReport, annexCount, sheetCount, planOrientation])
  const unvalidated = !historicalState.historical && isUnvalidatedStatus(approvalContext.status)
  if (!loading && isMissingHistoricalRevision(historicalState)) {
    return (
      <RapportHistoricalUnavailable
        error={historicalState.error || error}
        revisionNo={historicalState.revisionNo}
        reportReference={reportId || normalizedCode}
        feuilleTarget={returnTo}
      />
    )
  }

  return (
    <RapportPageShell
      toolbar={(
        <RapportToolbar
          reportReference={reportId || normalizedCode}
          modelChoices={modelChoices}
          model={presentationModel}
          onModelChange={changePresentationModel}
          modelLocked={!modelChoiceAllowed}
          context={embeddedValidation ? 'validation' : 'consultation'}
          hideValidate={draftCircuit || String(approvalContext.status || '').trim() === 'Émis'}
          draftCircuit={draftCircuit}
          planOrientation={['PMT', 'PL', 'PLD', 'WES'].includes(normalizedCode) ? planOrientation : ''}
          onPlanOrientationChange={['PMT', 'PL', 'PLD', 'WES'].includes(normalizedCode) ? changePlanOrientation : null}
          returnTarget={returnTarget}
          feuilleTarget={feuilleTarget}
          distributionAllowed={distributionAllowed}
          printHint={draftCircuit || comparisonPrint ? "Aperçu de travail : aucun changement de statut, de validation ou d'émission." : ''}
        />
      )}
    >
      {selfContainedReport ? (
        <div className="rapport-de-paper-stack">
          {loading ? <div className="rapport-de-inline-alert">Chargement du rapport {normalizedCode}…</div> : null}
          {error ? <div className="rapport-de-inline-alert rapport-de-inline-alert-warning">{error}</div> : null}
          {typeof children === 'function'
            ? children({
              feuille,
              payload,
              historical: historicalState.historical,
              presentationModel,
              signature,
              revisionNo: historicalState.historical ? historicalState.revisionNo : feuille?.working_revision,
              validatedAt: formatRevisionDateFr(historicalState.revision?.validated_at),
              unvalidated,
              planOrientation,
              implantationRestitution: frozenImplantation,
              onFrameOrientation: setFrameOrientation,
              draftCircuit,
              page: null,
              pageIndex: 0,
              pageCount: 1,
            })
            : children}
        </div>
      ) : null}
      {selfContainedReport ? null : (
      <div className="rapport-de-paper-stack">
        {loading ? <div className="rapport-de-inline-alert">Chargement du rapport {normalizedCode}…</div> : null}
        {error ? <div className="rapport-de-inline-alert rapport-de-inline-alert-warning">{error}</div> : null}
        {pages.map((page, pageIndex) => {
          const isLastPage = pageIndex === pages.length - 1
          const showPmtConclusion = normalizedCode === 'PMT' ? pageIndex === 0 : isLastPage
          const body = typeof children === 'function'
            ? children({
              feuille,
              payload,
              historical: historicalState.historical,
              page,
              pageIndex,
              pageCount: sheetCount,
              planOrientation,
              implantationRestitution: frozenImplantation,
              onFrameOrientation: setFrameOrientation,
              draftCircuit,
            })
            : children
          return (
            <main
              data-report-sheet=""
              className="rapport-page rapport-page-a4 rapport-de-page"
              id={pages.length > 1
                ? `rapport-${normalizedCode.toLowerCase()}-printable-${pageIndex + 1}`
                : `rapport-${normalizedCode.toLowerCase()}-printable`}
              key={`rapport-${normalizedCode.toLowerCase()}-page-${pageIndex + 1}`}
            >
              <div className="rapport-print-frame rapport-de-frame">
                {draftCircuit ? <div className="rapport-draft-mark">BROUILLON</div> : null}
                <RapportRevisionBanner
                  historical={historicalState.historical}
                  unvalidated={unvalidated}
                  revisionNo={historicalState.revisionNo}
                  validatedAt={historicalState.revision?.validated_at}
                  validatedBy={historicalState.revision?.validated_by_label || historicalState.revision?.validated_by_email}
                  limitations={limitations}
                />
                <RapportHeader
                  reportTypeLabel={`${normalizedCode} n°`}
                  reportNumber={feuille?.reference || feuilleUid}
                  chronoNumber={feuille?.reference || feuilleUid}
                  affaireNumber={affaireNumber}
                  editionDate={editionDate}
                  siteTitle={siteTitle}
                  subtitle={subtitle}
                  standardLabel={typeof standardLabel === 'function' ? standardLabel({ feuille, payload, historical: historicalState.historical }) : standardLabel}
                />
                {sheetCount > 1 ? (
                  <div className="text-right text-[11px] text-text-muted">{`Page ${pageIndex + 1}/${sheetCount}`}</div>
                ) : null}
                {body}
                {showPmtConclusion ? (
                  <RapportConclusionBlock
                    controlLabel={conclusion.controlLabel || 'Contrôle'}
                    conformityLabel={conclusion.conformityLabel || ''}
                    comments={conclusion.comments || ''}
                    name={signature.name}
                    functionName={signature.functionName}
                    visa={signature.visa}
                    signatures={payload?.document_signatures}
                    revisionNo={historicalState.historical ? historicalState.revisionNo : (feuille?.working_revision || 1)}
                  />
                ) : (
                  <RapportSignatureReserve
                    name={signature.name}
                    functionName={signature.functionName}
                    visa={signature.visa}
                    compact={normalizedCode === 'PMT'}
                  />
                )}
                {isLastPage ? (
                  <RapportPrintMeta
                    revisionNo={historicalState.revisionNo}
                    validatedAt={formatRevisionDateFr(historicalState.revision?.validated_at)}
                    printDate={todayPrintDateFr()}
                  />
                ) : null}
                <RapportFooter documentCode={documentCode} />
              </div>
            </main>
          )
        })}
        {typeof renderAnnex === 'function' ? (
          <div className="concept03 concept03-annex-host">
            {renderAnnex({
              feuille,
              payload,
              signature,
              orientation: planOrientation,
              implantationRestitution: frozenImplantation,
              onFrameOrientation: setFrameOrientation,
              revisionNo: historicalState.historical ? historicalState.revisionNo : feuille?.working_revision,
              resultPageCount: pages.length,
              pageNumber: pages.length + 1,
              pageCount: sheetCount,
              draftCircuit,
            })}
          </div>
        ) : null}
      </div>
      )}
    </RapportPageShell>
  )
}
