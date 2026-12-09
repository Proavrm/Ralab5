import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { portanceConcept03PageHtml, splitPortanceConcept03 } from '@/lib/portance/concept03Portance'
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
  const documentModel = useMemo(() => ({
    ...model,
    revisionLabel,
    validatedAt,
    unvalidated,
    validatorName: signature?.name || model?.validatorName || '',
  }), [model, revisionLabel, validatedAt, unvalidated, signature?.name])
  const [chunks, setChunks] = useState(() => [{ rows, mode: 'final' }])

  useLayoutEffect(() => {
    const host = measureRef.current
    if (!host) return undefined
    const measured = splitPortanceConcept03(rows, (chunk, index, mode) => {
      const page = document.createElement('section')
      page.className = 'page report'
      page.innerHTML = portanceConcept03PageHtml(documentModel, chunk, index, mode, 999)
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
          key={`portance-concept03-${index}`}
          dangerouslySetInnerHTML={{
            __html: portanceConcept03PageHtml(documentModel, chunk.rows || [], index, chunk.mode || 'open', pages.length),
          }}
        />
      ))}
    </div>
  )
}
