import { formatRevisionDateFr } from '@/lib/rapportRevision'

export default function RapportRevisionBanner({
  historical = false,
  unvalidated = false,
  revisionNo = null,
  validatedAt = '',
  validatedBy = '',
  limitations = [],
  error = '',
}) {
  if (error) {
    return (
      <div className="rapport-revision-banner rapport-revision-banner-error" role="alert">
        {error}
      </div>
    )
  }

  if (historical) {
    return (
      <div className="rapport-revision-banner rapport-revision-banner-historical no-print-banner">
        <strong>Version validée v{revisionNo}</strong>
        <span>
          {validatedAt ? ` · validée le ${formatRevisionDateFr(validatedAt)}` : ''}
          {validatedBy ? ` · ${validatedBy}` : ''}
        </span>
        {limitations.length ? (
          <ul>
            {limitations.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        ) : null}
      </div>
    )
  }

  if (unvalidated) {
    return (
      <div className="rapport-revision-banner rapport-revision-banner-draft">
        <strong>Document non validé</strong>
        <span> — prévisualisation. Ce rapport n&apos;est pas un document techniquement approuvé.</span>
      </div>
    )
  }

  return null
}
