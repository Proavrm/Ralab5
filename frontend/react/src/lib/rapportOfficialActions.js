export const APPROVED_REPORT_STATUSES = Object.freeze(['Validé technique', 'Émis'])

export function isTechnicallyApprovedStatus(status) {
  return APPROVED_REPORT_STATUSES.includes(String(status || '').trim())
}

export function consultedReportIsApproved({ historical = false, revision = null, status = '' } = {}) {
  if (historical) return isTechnicallyApprovedStatus(revision?.lifecycle_status)
  return isTechnicallyApprovedStatus(status)
}

function frozenValidationSigner(signatures) {
  const list = signatures?.applicable?.validation
  if (!Array.isArray(list) || !list.length) return null
  const first = list.find((item) => item && typeof item === 'object')
  if (!first) return null
  const image = String(first.signature_image_data || '').trim()
  return {
    name: String(first.signature_display_name || '').trim(),
    functionName: String(first.signature_role_title || '').trim(),
    visa: image.startsWith('data:image/') ? image : '',
  }
}

export function officialReportSignature({
  historical = false,
  revision = null,
  status = '',
  validatedBy = '',
  signatures = null,
} = {}) {
  if (!consultedReportIsApproved({ historical, revision, status })) {
    return { name: '', functionName: '', visa: '' }
  }
  const frozen = frozenValidationSigner(signatures)
  if (frozen) return frozen
  const name = historical
    ? String(revision?.validated_by_label || revision?.validated_by_email || '').trim()
    : String(validatedBy || '').trim()
  return { name, functionName: '', visa: '' }
}
