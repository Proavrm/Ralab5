function formatPrintedAt(date) {
  return new Intl.DateTimeFormat('fr-FR', {
    day: '2-digit',
    month: 'long',
    year: 'numeric',
  }).format(date)
}

function defaultCount(count) {
  return `${count} ligne${count > 1 ? 's' : ''}`
}

export default function PrintableTableDocument({
  title,
  rows,
  columns,
  activeFilters = [],
  context = '',
  orientation = 'landscape',
  formatCount = defaultCount,
  totalCount = null,
  notice = '',
  printedAt = new Date(),
}) {
  const countLabel = formatCount(rows.length)
  const partial = Number.isFinite(totalCount) && totalCount !== rows.length

  return (
    <article className={`table-print-sheet table-print-sheet--${orientation}`} lang="fr">
      <header className="table-print-header">
        <img className="table-print-logo" src="/assets/logos/nge-fiche.png" alt="NGE" />
        <div className="table-print-heading">
          <h1>{title}</h1>
          {context ? <p className="table-print-context">{context}</p> : null}
          <p className="table-print-meta">
            <span>{formatPrintedAt(printedAt)}</span>
            <span>{countLabel}</span>
          </p>
          {partial ? (
            <p className="table-print-partial">
              Impression partielle : {rows.length} ligne{rows.length > 1 ? 's' : ''} chargée{rows.length > 1 ? 's' : ''} sur {totalCount}.
            </p>
          ) : null}
          {notice ? <p className="table-print-partial">{notice}</p> : null}
          {activeFilters.length > 0 ? (
            <p className="table-print-filters">
              {activeFilters.map((filter) => `${filter.label} : ${filter.value}`).join(' · ')}
            </p>
          ) : (
            <p className="table-print-filters">Aucun filtre</p>
          )}
        </div>
      </header>
      <table className="table-print-table">
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column.id} scope="col">{column.label}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={row.uid ?? row.id ?? index}>
              {columns.map((column) => (
                <td key={column.id}>{column.value(row)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </article>
  )
}
