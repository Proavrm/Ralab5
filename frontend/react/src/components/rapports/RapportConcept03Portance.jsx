import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { adminApi } from '@/services/api'
import { concept03ReportPageHtml, splitRowsByFit } from '@/lib/concept03Document'
import { implantationPreviewPage, officialImplantationPages } from '@/lib/concept03Annex'
import Concept03AnnexPage from '@/components/rapports/Concept03AnnexPage'
import PmtImplantationFigure from '@/components/rapports/PmtImplantationFigure'
import { portanceConcept03Model } from '@/lib/portance/concept03Model'
import { publishReportPresentation } from '@/lib/reportViewBridge'
import '@/styles/rapport-concept03.css'

export default function RapportConcept03Portance({
  model,
  rows = [],
  signature = {},
  revisionLabel = '',
  validatedAt = '',
  unvalidated = false,
  planOrientation = 'portrait',
}) {
  const measureRef = useRef(null)
  const laboCode = String(model?.laboCode || '').trim().toUpperCase()
  const labQuery = useQuery({
    queryKey: ['report-labos'],
    queryFn: () => adminApi.labs.list(),
    retry: false,
  })
  const laboratories = labQuery.data?.laboratoires || []
  const laboratory = laboratories.find((item) => String(item?.code || '').trim().toUpperCase() === laboCode) || null
  const laboratoryName = laboratory
    ? `LABORATOIRE ${String(laboratory.name || laboratory.nom || '').trim()}`.replace(/\s+/g, ' ').trim()
    : (model?.laboratoryName || 'LABORATOIRE')
  const documentModel = useMemo(() => portanceConcept03Model({
    ...model,
    revisionLabel,
    validatedAt,
    unvalidated,
    validatorName: signature?.name || model?.validatorName || '',
    laboratoryName,
    laboratoryAddress: String(laboratory?.address || model?.laboratoryAddress || '').trim(),
  }), [model, revisionLabel, validatedAt, unvalidated, signature?.name, laboratoryName, laboratory?.address])
  const [chunks, setChunks] = useState(() => [{ rows, mode: 'final' }])

  useLayoutEffect(() => {
    const host = measureRef.current
    if (!host) return undefined
    const measured = splitRowsByFit(rows, (chunk, index, mode) => {
      const page = document.createElement('section')
      page.className = 'page report'
      page.innerHTML = concept03ReportPageHtml(documentModel, chunk, index, mode, 999, [{ point: 'P999' }])
      host.appendChild(page)
      const foot = page.querySelector('.footer')
      const bottom = page.getBoundingClientRect().bottom - parseFloat(getComputedStyle(page).paddingBottom)
      const ok = Boolean(foot) && foot.getBoundingClientRect().bottom <= bottom + 0.5
      page.remove()
      return ok
    })
    setChunks(measured.length ? measured : [{ rows: [], mode: 'final' }])
    return undefined
  }, [rows, documentModel])

  const pages = chunks.length ? chunks : [{ rows: [], mode: 'final' }]
  const signatureIndex = pages.findIndex((chunk) => ['final', 'rest', 'signatures', 'afterStats'].includes(chunk.mode))
  const signaturePage = (signatureIndex >= 0 ? signatureIndex : pages.length - 1) + 1
  const orientation = planOrientation === 'landscape' ? 'landscape' : 'portrait'
  const suppliedPlans = model?.implantationPages
  const officialPlans = officialImplantationPages(suppliedPlans).map((page) => ({ ...page, orientation }))
  const previewPlan = implantationPreviewPage(suppliedPlans, orientation)
  const documentTotal = pages.length + officialPlans.length
  const publishedOrientation = officialPlans.some((page) => page.orientation === 'landscape') ? 'landscape' : 'portrait'
  const validator = (documentModel.documentSignatures?.applicable?.validation || [])[0] || {}

  useEffect(() => {
    publishReportPresentation({ pages: documentTotal, model: 'concept03', orientation: publishedOrientation })
  }, [documentTotal, publishedOrientation])

  return (
    <div className="concept03">
      <div className="concept03-measure" ref={measureRef} />
      {pages.map((chunk, index) => (
        <section
          className="page report"
          data-report-sheet=""
          key={`concept03-${index}`}
          dangerouslySetInnerHTML={{
            __html: concept03ReportPageHtml(
              documentModel,
              chunk.rows || [],
              index,
              chunk.mode || 'open',
              documentTotal,
              pages[index + 1]?.rows || [],
              signaturePage,
            ),
          }}
        />
      ))}
      {officialPlans.map((plan, index) => (
        <Concept03AnnexPage
          key={`plan-${index}`}
          orientation={plan.orientation}
          essaiCode={model?.method || ''}
          reference={documentModel.reference}
          revisionLabel={documentModel.revisionLabel}
          affaire={documentModel.affaire}
          chantier={documentModel.chantier}
          surface={plan.surface || model?.section || model?.layer || ''}
          planReference={plan.planReference || ''}
          testDate={model?.testDate || ''}
          affaireRst={documentModel.affaireRst}
          demande={documentModel.demande}
          signaturesPage={String(signaturePage)}
          pageNumber={String(pages.length + index + 1)}
          pageCount={String(documentTotal)}
          planSrc={plan.planSrc || ''}
          validatorName={validator.signature_display_name || documentModel.validatorName || signature?.name || ''}
          validatorRole={validator.signature_role_title || signature?.functionName || ''}
        >
          {plan.planSrc ? null : <PmtImplantationFigure reserveFrame />}
        </Concept03AnnexPage>
      ))}
      {previewPlan ? (
        <Concept03AnnexPage
          orientation={previewPlan.orientation}
          official={false}
          essaiCode={model?.method || ''}
          reference={documentModel.reference}
          revisionLabel={documentModel.revisionLabel}
          affaire={documentModel.affaire}
          chantier={documentModel.chantier}
          surface={model?.section || model?.layer || ''}
          testDate={model?.testDate || ''}
          affaireRst={documentModel.affaireRst}
          demande={documentModel.demande}
          signaturesPage={String(signaturePage)}
          pageNumber={String(documentTotal + 1)}
          pageCount={String(documentTotal + 1)}
          validatorName={validator.signature_display_name || documentModel.validatorName || signature?.name || ''}
          validatorRole={validator.signature_role_title || signature?.functionName || ''}
        >
          <PmtImplantationFigure reserveFrame />
        </Concept03AnnexPage>
      ) : null}
    </div>
  )
}
