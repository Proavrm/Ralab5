import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { adminApi } from '@/services/api'
import { reportImplantationPages } from '@/lib/concept03Annex'
import Concep04AnnexPage from '@/components/rapports/Concep04AnnexPage'
import PmtImplantationFigure from '@/components/rapports/PmtImplantationFigure'
import { concep04PageFits, concep04ReportPageHtml, splitRowsByFit } from '@/lib/concep04Document'
import { publishReportPresentation } from '@/lib/reportViewBridge'
import { formatStoredNumber } from '@/lib/pmt/reportPresentation'
import '@/styles/rapport-concep04.css'

function shown(value) {
  return value != null && String(value).trim() !== ''
}

export default function RapportConcep04Pmt({
  report,
  signature = {},
  revisionLabel = '',
  validatedAt = '',
  unvalidated = false,
  planOrientation = 'portrait',
  feuilleId = null,
  implantationRestitution = null,
  onFrameOrientation = null,
  draft = false,
}) {
  const rows = report?.rows || []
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
    const storedNorm = report?.realizationNorm || report?.criteria?.standard || ''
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
      criteriaStandard: report?.criteria?.standard || storedNorm,
      norm: storedNorm,
      laboratoryName,
      laboratoryAddress: String(laboratory?.address || '').trim(),
      surfaceLabel: summaries.length === 1 ? (summaries[0].libelle || '') : '',
      summary: singleSummary || (summaries.length === 0 ? globalSummary : null),
      surfaceStats: summaries.length > 1 ? summaries.map((item) => ({ ...item, title: item.libelle ? `Surface ${item.libelle}` : 'Surface' })) : [],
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
      draft,
    }
  }, [report, revisionLabel, validatedAt, unvalidated, signature.name, laboratoryName, laboratory?.address, draft])
  const [chunks, setChunks] = useState(() => [{ rows, mode: 'final' }])
  const orientation = planOrientation === 'landscape' ? 'landscape' : 'portrait'
  const [planReference, setPlanReference] = useState('')
  const suppliedPlans = report?.implantationPages
  const planPages = reportImplantationPages(suppliedPlans).map((page) => ({ ...page, orientation }))

  useLayoutEffect(() => {
    const host = measureRef.current
    if (!host) return
    const measured = splitRowsByFit(rows, (chunk, index, mode) => {
      const page = document.createElement('article')
      page.className = 'sheet'
      page.innerHTML = concep04ReportPageHtml(model, chunk, index, mode, 999, [{ point: 'P999' }])
      host.appendChild(page)
      const ok = concep04PageFits(page)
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
      model: 'concept04',
      orientation,
    })
  }, [documentTotal, orientation])

  return (
    <div className="concep04">
      <div className="concep04-measure" ref={measureRef} />
      {pages.map((chunk, index) => {
        const chunkRows = chunk.rows || []
        const nextRows = pages[index + 1]?.rows || []
        return (
          <article
            className="sheet"
            data-report-sheet=""
            key={`concep04-${index}`}
            dangerouslySetInnerHTML={{
              __html: concep04ReportPageHtml(model, chunkRows, index, chunk.mode || 'open', documentTotal, nextRows, signaturePage),
            }}
          />
        )
      })}
      {planPages.map((plan, index) => (
        <Concep04AnnexPage
          key={`plan-${index}`}
          orientation={plan.orientation || orientation}
          reference={model.reference}
          revisionLabel={model.revisionLabel}
          affaire={model.affaire}
          chantier={model.chantier}
          surface={plan.surface || model.surfaceLabel || report?.controlledSurface || ''}
          planReference={plan.planReference || planReference}
          testDate={model.testDate}
          affaireRst={model.affaireRst}
          demande={model.demande}
          pageNumber={String(pages.length + index + 1)}
          pageCount={String(documentTotal)}
          laboratoryName={model.laboratoryName}
          laboratoryAddress={model.laboratoryAddress}
          validatorName={(model.documentSignatures?.applicable?.validation || [])[0]?.signature_display_name || model.validatorName || ''}
          validatorRole={(model.documentSignatures?.applicable?.validation || [])[0]?.signature_role_title || ''}
          unvalidated={unvalidated}
          draft={draft}
        >
          <PmtImplantationFigure feuilleId={feuilleId} restitution={implantationRestitution} onFrameOrientation={onFrameOrientation} onPlanReference={setPlanReference} />
        </Concep04AnnexPage>
      ))}
    </div>
  )
}
