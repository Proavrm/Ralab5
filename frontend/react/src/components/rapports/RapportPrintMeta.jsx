import { todayPrintDateFr } from '@/lib/rapportRevision'

export default function RapportPrintMeta({
  revisionNo = null,
  validatedAt = '',
  printDate = todayPrintDateFr(),
}) {
  return (
    <div className="rapport-print-meta">
      {revisionNo ? <span>Version v{revisionNo}</span> : null}
      {validatedAt ? <span> · Validation {validatedAt}</span> : null}
      <span>{revisionNo || validatedAt ? ' · ' : ''}Imprimé le {printDate}</span>
    </div>
  )
}
