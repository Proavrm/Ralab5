import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { adminApi } from '@/services/api'
import { reportImplantationPages } from '@/lib/concept03Annex'
import Concept03AnnexPage from '@/components/rapports/Concept03AnnexPage'
import PmtImplantationFigure from '@/components/rapports/PmtImplantationFigure'
import { concept03ReportPageHtml, splitRowsByFit } from '@/lib/concept03Document'
import { publishReportPresentation } from '@/lib/reportViewBridge'
import { formatStoredNumber } from '@/lib/pmt/reportPresentation'
import '@/styles/rapport-concept03.css'

function shown(value) {
  return value != null && String(value).trim() !== ''
}

export default function RapportConcept03Pmt({
  report,
  signature = {},
  revisionLabel = '',
  validatedAt = '',
  unvalidated = false,
  planOrientation = 'portrait',
  feuilleId = null,
  implantationRestitution = null,
  onFrameOrientation = null,
}) {
  const rows = report?.rows || []
  const rootRef = useRef(null)
  const measureRef = useRef(null)
  const laboCode = String(report?.laboCode || '').trim().toUpperCase()
  const labQuery = useQuery({
    queryKey: ['report-labos'],
    queryFn: () => adminApi.labs.list(),
    retry: false,
  })
  const laboratories = labQuery.data?.laboratoires || []
  const laboratory = laboratories.find((item) => String(item?.code || '').trim().toUpperCase() === laboCode) || null
  const laboratoryName = laboratory
    ? `LABORATOIRE ${String(laboratory.name || laboratory.nom || '').trim()}`.replace(/\s+/g, ' ').trim()
    : 'LABORATOIRE'
  const model = useMemo(() => {
    const summaries = report?.surfaceSummaries || []
    const singleSummary = summaries.length === 1 ? summaries[0] : null
    const globalSummary = summaries.length <= 1 && report?.storedSummary ? {
      count: report.storedSummary.count,
      meanMm: report.storedSummary.meanMm,
      minMm: report.storedSummary.minMm,
      maxMm: report.storedSummary.maxMm,
      stdevMm: report.storedSummary.stdevMm ?? '',
    } : null
    return {
    reference: report?.reference || '',
    revisionLabel,
    affaire: report?.affaireNge || '',
    affaireRst: report?.affaireRst || '',
    demande: report?.demande || '',
    chantier: report?.chantier || '',
    testDate: report?.general?.testDate || '',
    operators: report?.general?.operators || '',
    weather: report?.general?.weatherConditions || '',
    section: report?.general?.controlledSection || '',
    layer: report?.general?.layer || '',
    thickness: report?.general?.layerThickness || '',
    product: report?.general?.controlledProduct || '',
    formula: report?.general?.formulaNumber || '',
    manufacturing: report?.general?.manufacturingLocation || '',
    implementationDate: report?.general?.implementationDate || '',
    workshop: report?.general?.implementationWorkshop || '',
    visuals: report?.constats || [],
    criteria: report?.criteria?.active || [],
    criteriaDefinition: report?.criteria?.definition || '',
    criteriaStandard: report?.criteria?.standard || '',
    norm: report?.criteria?.standard || 'NF EN 13036-1:2010',
    laboratoryName,
    laboratoryAddress: String(laboratory?.address || '').trim(),
    surfaceLabel: summaries.length === 1 ? (summaries[0].libelle || '') : '',
    summary: singleSummary || (summaries.length === 0 ? globalSummary : null),
    surfaceStats: summaries.length > 1 ? summaries.map((item) => ({ ...item, title: item.libelle ? `SURFACE ${item.libelle}` : 'SURFACE' })) : [],
    historicalNote: report?.historical
      ? `Statistiques historiques importées : ${shown(report.historical.count) ? `${formatStoredNumber(report.historical.count)} mesures` : ''}${shown(report.historical.meanMm) ? ` — moyenne ${formatStoredNumber(report.historical.meanMm)} mm` : ''}${shown(report.historical.note) ? ` — ${report.historical.note}` : ''}`
      : '',
    conclusionLabel: report?.conclusionLabel || '',
    provisional: report?.provisional,
    complement: report?.complement || '',
    comments: report?.comments || '',
    commonVolume: report?.volumeMm3 || '',
    showPointVolumes: Boolean(report?.showPointVolumes),
    validatorName: signature.name || '',
    validatedAt,
    documentSignatures: report?.documentSignatures || null,
    unvalidated,
    }
  }, [report, revisionLabel, validatedAt, unvalidated, signature.name, laboratoryName, laboratory?.address])
  const [chunks, setChunks] = useState(() => [{ rows, mode: 'final' }])
  const orientation = planOrientation === 'landscape' ? 'landscape' : 'portrait'
  const [planReference, setPlanReference] = useState('')
  const suppliedPlans = report?.implantationPages
  const planPages = reportImplantationPages(suppliedPlans).map((page) => ({ ...page, orientation }))

  useLayoutEffect(() => {
    const host = measureRef.current
    if (!host) return
    const measured = splitRowsByFit(rows, (chunk, index, mode) => {
      const page = document.createElement('section')
      page.className = 'page report'
      page.innerHTML = concept03ReportPageHtml(model, chunk, index, mode, 999, [{ point: 'P999' }])
      host.appendChild(page)
      const foot = page.querySelector('.footer')
      const bottom = page.getBoundingClientRect().bottom - parseFloat(getComputedStyle(page).paddingBottom)
      const ok = Boolean(foot) && foot.getBoundingClientRect().bottom <= bottom + 0.5
      page.remove()
      return ok
    })
    setChunks((current) => {
      const same = current.length === measured.length && current.every((chunk, index) => {
        const left = chunk.rows || []
        const right = measured[index].rows || []
        return left.length === right.length && chunk.mode === measured[index].mode
      })
      return same ? current : measured
    })
  }, [rows, model])

  const pages = chunks.length ? chunks : [{ rows: [], mode: 'final' }]
  const signatureIndex = pages.findIndex((chunk) => ['final', 'rest', 'signatures', 'afterStats'].includes(chunk.mode))
  const signaturePage = (signatureIndex >= 0 ? signatureIndex : pages.length - 1) + 1
  const documentTotal = pages.length + planPages.length

  useEffect(() => {
    publishReportPresentation({
      pages: documentTotal,
      model: 'concept03',
      orientation,
    })
  }, [documentTotal, orientation])

  return (
    <div className="concept03" ref={rootRef}>
      <div className="concept03-measure" ref={measureRef} />
      {pages.map((chunk, index) => {
        const chunkRows = chunk.rows || []
        const nextRows = pages[index + 1]?.rows || []
        return (
          <section
            className="page report"
            data-report-sheet=""
            key={`concept03-${index}`}
            dangerouslySetInnerHTML={{
              __html: concept03ReportPageHtml(model, chunkRows, index, chunk.mode || 'open', documentTotal, nextRows, signaturePage),
            }}
          />
        )
      })}
      {planPages.map((plan, index) => (
        <Concept03AnnexPage
          key={`plan-${index}`}
          orientation={plan.orientation || orientation}
          essaiCode="PMT"
          reference={model.reference}
          revisionLabel={model.revisionLabel}
          affaire={model.affaire}
          chantier={model.chantier}
          surface={plan.surface || model.surfaceLabel || report?.controlledSurface || ''}
          planReference={plan.planReference || planReference}
          testDate={model.testDate}
          affaireRst={model.affaireRst}
          demande={model.demande}
          signaturesPage={String(signaturePage)}
          pageNumber={String(pages.length + index + 1)}
          pageCount={String(documentTotal)}
          planSrc={plan.planSrc || ''}
          validatorName={(model.documentSignatures?.applicable?.validation || [])[0]?.signature_display_name || model.validatorName || ''}
          validatorRole={(model.documentSignatures?.applicable?.validation || [])[0]?.signature_role_title || ''}
        >
          <PmtImplantationFigure feuilleId={feuilleId} restitution={implantationRestitution} onFrameOrientation={onFrameOrientation} onPlanReference={setPlanReference} />
        </Concept03AnnexPage>
      ))}
    </div>
  )
}
