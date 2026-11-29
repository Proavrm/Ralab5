export const APPROVED_REPORT_STATUSES = Object.freeze(['Validé technique', 'Émis'])

export function isTechnicallyApprovedStatus(status) {
  return APPROVED_REPORT_STATUSES.includes(String(status || '').trim())
}

export function consultedReportIsApproved({ historical = false, revision = null, status = '' } = {}) {
  if (historical) return isTechnicallyApprovedStatus(revision?.lifecycle_status)
  return isTechnicallyApprovedStatus(status)
}

export function officialReportSignature({
  historical = false,
  revision = null,
  status = '',
  validatedBy = '',
} = {}) {
  if (!consultedReportIsApproved({ historical, revision, status })) {
    return { name: '', functionName: '', visa: '' }
  }
  const name = historical
    ? String(revision?.validated_by_label || revision?.validated_by_email || '').trim()
    : String(validatedBy || '').trim()
  return { name, functionName: '', visa: '' }
}
