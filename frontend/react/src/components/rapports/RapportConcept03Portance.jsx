import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { adminApi } from '@/services/api'
import { concept03ReportPageHtml, splitRowsByFit } from '@/lib/concept03Document'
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

  useEffect(() => {
    publishReportPresentation({ pages: pages.length, model: 'concept03', orientation: 'portrait' })
  }, [pages.length])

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
              pages.length,
              pages[index + 1]?.rows || [],
              signaturePage,
            ),
          }}
        />
      ))}
    </div>
  )
}
