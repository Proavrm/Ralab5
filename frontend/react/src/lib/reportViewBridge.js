export const REPORT_VIEW_MESSAGE = 'ralab5-report-view'

export function publishReportPresentation(detail) {
  if (typeof window === 'undefined' || window.parent === window) return
  const orientation = detail?.orientation === 'landscape' ? 'landscape' : 'portrait'
  window.parent.postMessage({
    type: REPORT_VIEW_MESSAGE,
    pages: Number(detail?.pages) > 0 ? Number(detail.pages) : 0,
    model: String(detail?.model || ''),
    orientation,
  }, window.location.origin)
}
