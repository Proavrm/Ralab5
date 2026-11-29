import { useEffect, useMemo, useState } from 'react'
import { createPortal } from 'react-dom'
import Button from '@/components/ui/Button'
import PrintableTableDocument from './PrintableTableDocument'

const PRINT_STYLE = `
.table-print-host {
  position: fixed;
  inset: 0;
  z-index: 80;
  display: flex;
  flex-direction: column;
  background: #e7ebef;
  color: #172033;
}
.table-print-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 16px;
  padding: 12px 16px;
  background: #fff;
  border-bottom: 1px solid #c9d0d6;
}
.table-print-choice {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}
.table-print-choice span,
.table-print-columns-title {
  font-size: 11px;
  font-weight: 650;
  color: #526070;
}
.table-print-options,
.table-print-columns {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 12px;
}
.table-print-options label,
.table-print-columns label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #172033;
}
.table-print-actions {
  display: flex;
  gap: 8px;
  margin-left: auto;
}
.table-print-scroll {
  flex: 1;
  overflow: auto;
  padding: 16px;
}
.table-print-empty {
  max-width: 720px;
  margin: 24px auto;
  padding: 24px;
  background: #fff;
  border: 1px solid #c9d0d6;
  font-size: 14px;
}
.table-print-sheet {
  width: min(100%, 297mm);
  margin: 0 auto;
  background: #fff;
  color: #172033;
  padding: 10mm 8mm 12mm;
  box-shadow: 0 1px 4px rgba(23, 32, 51, 0.12);
}
.table-print-sheet--portrait { width: min(100%, 210mm); }
.table-print-header {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  margin-bottom: 8px;
}
.table-print-logo { width: 34mm; height: auto; }
.table-print-heading { flex: 1; min-width: 0; }
.table-print-heading h1 {
  margin: 0;
  font-size: 18px;
  line-height: 1.2;
  font-weight: 700;
}
.table-print-context,
.table-print-meta,
.table-print-filters,
.table-print-partial {
  margin: 4px 0 0;
  font-size: 12px;
  line-height: 1.35;
}
.table-print-meta { display: flex; gap: 16px; }
.table-print-table {
  width: 100%;
  border-collapse: collapse;
  table-layout: auto;
  font-size: 10px;
  line-height: 1.3;
}
.table-print-table th,
.table-print-table td {
  border: 1px solid #172033;
  padding: 3px 4px;
  text-align: left;
  vertical-align: top;
  white-space: normal;
  overflow-wrap: break-word;
  word-break: normal;
  hyphens: auto;
  color: #172033;
  background: #fff;
}
.table-print-table th { font-weight: 700; }
.table-print-table thead { display: table-header-group; }
.table-print-table tr { break-inside: avoid; page-break-inside: avoid; }
@page table-print-portrait {
  size: A4 portrait;
  margin: 12mm 10mm 16mm;
  @bottom-right {
    content: counter(page);
    font-size: 9pt;
    color: #172033;
  }
}
@page table-print-landscape {
  size: A4 landscape;
  margin: 10mm 8mm 14mm;
  @bottom-right {
    content: counter(page);
    font-size: 9pt;
    color: #172033;
  }
}
@media print {
  html.table-print-active { background: #fff !important; }
  html.table-print-active body {
    margin: 0 !important;
    background: #fff !important;
  }
  html.table-print-active body > *:not(.table-print-host) { display: none !important; }
  html.table-print-active .table-print-host {
    display: block !important;
    position: static !important;
    inset: auto !important;
    background: #fff !important;
    overflow: visible !important;
    height: auto !important;
  }
  html.table-print-active .table-print-toolbar { display: none !important; }
  html.table-print-active .table-print-scroll {
    display: block !important;
    overflow: visible !important;
    padding: 0 !important;
  }
  html.table-print-active .table-print-sheet {
    width: auto !important;
    max-width: none !important;
    margin: 0 !important;
    padding: 0 !important;
    box-shadow: none !important;
  }
  html.table-print-active .table-print-sheet--portrait { page: table-print-portrait; }
  html.table-print-active .table-print-sheet--landscape { page: table-print-landscape; }
  html.table-print-active .table-print-table thead { display: table-header-group; }
  html.table-print-active .table-print-table tr {
    break-inside: avoid;
    page-break-inside: avoid;
  }
}
`

export default function TablePrintPreview({ model, onClose }) {
  const columns = model.columns || []
  const [orientation, setOrientation] = useState(model.defaultOrientation === 'portrait' ? 'portrait' : 'landscape')
  const [scope, setScope] = useState('filtered')
  const [columnIds, setColumnIds] = useState(() => columns.map((column) => column.id))
  const hasSelection = Array.isArray(model.selectedRows) && model.selectedRows.length > 0
  const sourceRows = scope === 'selection' && hasSelection ? model.selectedRows : (model.rows || [])
  const activeColumns = useMemo(
    () => columns.filter((column) => columnIds.includes(column.id)),
    [columns, columnIds],
  )
  const canPrint = sourceRows.length > 0 && activeColumns.length > 0

  useEffect(() => {
    document.documentElement.classList.add('table-print-active')
    function onKey(event) {
      if (event.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKey)
    return () => {
      document.documentElement.classList.remove('table-print-active')
      document.removeEventListener('keydown', onKey)
    }
  }, [onClose])

  function toggleColumn(id) {
    setColumnIds((current) => (
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id]
    ))
  }

  function printDocument() {
    if (!canPrint) return
    window.print()
  }

  return createPortal(
    <div className="table-print-host" role="dialog" aria-modal="true" aria-label={model.title || 'Impression'}>
      <style>{PRINT_STYLE}</style>
      <div className="table-print-toolbar">
        <div className="table-print-choice">
          <span>Orientation</span>
          <div className="table-print-options">
            <label>
              <input
                type="radio"
                name="table-print-orientation"
                checked={orientation === 'portrait'}
                onChange={() => setOrientation('portrait')}
              />
              Portrait
            </label>
            <label>
              <input
                type="radio"
                name="table-print-orientation"
                checked={orientation === 'landscape'}
                onChange={() => setOrientation('landscape')}
              />
              Paysage
            </label>
          </div>
        </div>
        {hasSelection ? (
          <div className="table-print-choice">
            <span>Lignes</span>
            <div className="table-print-options">
              <label>
                <input
                  type="radio"
                  name="table-print-scope"
                  checked={scope === 'filtered'}
                  onChange={() => setScope('filtered')}
                />
                Résultats filtrés
              </label>
              <label>
                <input
                  type="radio"
                  name="table-print-scope"
                  checked={scope === 'selection'}
                  onChange={() => setScope('selection')}
                />
                Sélection uniquement
              </label>
            </div>
          </div>
        ) : null}
        <div className="table-print-choice">
          <span className="table-print-columns-title">Colonnes</span>
          <div className="table-print-columns">
            {columns.map((column) => (
              <label key={column.id}>
                <input
                  type="checkbox"
                  checked={columnIds.includes(column.id)}
                  onChange={() => toggleColumn(column.id)}
                />
                {column.label}
              </label>
            ))}
          </div>
        </div>
        <div className="table-print-actions">
          <Button size="sm" variant="primary" onClick={printDocument} disabled={!canPrint}>Imprimer</Button>
          <Button size="sm" onClick={onClose}>Fermer</Button>
        </div>
      </div>
      <div className="table-print-scroll">
        {sourceRows.length === 0 ? (
          <p className="table-print-empty">Aucune donnée correspondant aux filtres sélectionnés.</p>
        ) : activeColumns.length === 0 ? (
          <p className="table-print-empty">Aucune colonne sélectionnée.</p>
        ) : (
          <PrintableTableDocument
            title={model.title}
            rows={sourceRows}
            columns={activeColumns}
            activeFilters={scope === 'selection' ? [...(model.activeFilters || []), { label: 'Lignes', value: 'Sélection uniquement' }] : (model.activeFilters || [])}
            context={model.context || ''}
            orientation={orientation}
            formatCount={model.formatCount}
            totalCount={scope === 'filtered' ? model.totalCount : null}
            notice={model.notice || ''}
          />
        )}
      </div>
    </div>,
    document.body,
  )
}
