import { useEffect } from 'react'
import { createPortal } from 'react-dom'
import { formatDue } from './metrologyUi'

const DEMO_DU = '02/11/2023'
const DEMO_PRET = '—'
const DEMO_SAV = '—'

const LIFE_ROWS = [
  { date: '29/01/2025', intervention: 'Vérification périodique', etat: 'En service', statut: 'Conforme', intervenant: 'CERIB', document: 'M_YB250078' },
  { date: '07/08/2025', intervention: 'Étalonnage', etat: 'En service', statut: 'Conforme', intervenant: 'CERIB', document: 'M_EXEMPLE' },
  { date: '11/02/2026', intervention: 'SAV', etat: 'En SAV', statut: 'En cours', intervenant: 'CERIB', document: 'SAV-2026-014' },
  { date: '18/02/2026', intervention: 'Retour SAV', etat: 'En service', statut: 'Clôturé', intervenant: 'CERIB', document: 'SAV-2026-014' },
  { date: '03/03/2026', intervention: "Changement d'état", etat: 'Hors service', statut: 'Appliqué', intervenant: 'Responsable matériel', document: '' },
  { date: '06/04/2026', intervention: 'Maintenance', etat: 'En maintenance', statut: 'Réalisée', intervenant: 'Atelier interne', document: 'MAINT-2026-008' },
  { date: '22/04/2026', intervention: 'Réparation', etat: 'En service', statut: 'Clôturée', intervenant: 'Constructeur', document: 'REP-2026-002' },
  { date: '15/06/2026', intervention: 'Transfert', etat: 'Déplacé', statut: 'Clôturé', intervenant: 'SP — Saint-Priest', document: '' },
  { date: '11/12/2026', intervention: 'Prêt', etat: 'Sorti', statut: 'En cours', intervenant: 'LC — La Chavane', document: '' },
  { date: '19/12/2026', intervention: 'Retour de prêt', etat: 'En service', statut: 'Clôturé', intervenant: 'PDC — Pont-du-Château', document: '' },
]

const PRINT_STYLE = `
.life-sheet {
  color: #172033;
  font-family: "Segoe UI", Arial, Helvetica, sans-serif;
  font-size: 11px;
}
.life-banner {
  background: #1a4a73;
  color: #fff;
  text-align: center;
  font-size: 26px;
  font-weight: 650;
  letter-spacing: 0.01em;
  padding: 7px 10px 8px;
}
.life-ident {
  display: grid;
  grid-template-columns: 46mm 1fr;
  align-items: center;
  border: 1px solid #1a4a73;
  border-top: 0;
}
.life-logo-cell {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 6px 8px;
  border-right: 1px solid #1a4a73;
  background: #fff;
}
.life-logo { width: 38mm; height: auto; display: block; }
.life-meta {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 6px 8px;
}
.life-app, .life-span {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}
.life-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 36mm;
  min-height: 18px;
  background: #1a4a73;
  color: #fff;
  font-weight: 700;
  padding: 1px 8px;
}
.life-grid, .life-history {
  width: 100%;
  border-collapse: collapse;
  table-layout: fixed;
}
.life-grid th, .life-grid td, .life-history th, .life-history td {
  border: 1px solid #1a4a73;
  padding: 2px 5px;
  vertical-align: middle;
  line-height: 1.25;
}
.life-grid { border-top: 0; }
.life-k {
  background: #1a4a73;
  color: #fff;
  font-weight: 650;
  text-align: left;
  white-space: nowrap;
}
.life-v { background: #eef2f5; }
.life-history { margin-top: 8px; }
.life-history th {
  background: #1a4a73;
  color: #fff;
  font-weight: 650;
  text-align: center;
  font-size: 11px;
}
.life-history td { background: #fff; font-size: 11px; }
.life-history caption {
  caption-side: top;
  background: #1a4a73;
  color: #fff;
  font-weight: 650;
  text-align: left;
  padding: 3px 6px;
  border: 1px solid #1a4a73;
  border-bottom: 0;
}
@media print {
  @page { size: A4 landscape; margin: 7mm; }
  html, body {
    width: auto !important;
    height: auto !important;
    overflow: visible !important;
    margin: 0 !important;
    padding: 0 !important;
    background: #fff !important;
  }
  #root, .tsqd-parent-container { display: none !important; }
  .life-sheet-host {
    position: static !important;
    inset: auto !important;
    display: block !important;
    width: 100% !important;
    max-width: 100% !important;
    height: auto !important;
    min-height: 0 !important;
    overflow: visible !important;
    background: #fff !important;
  }
  .life-sheet-toolbar { display: none !important; }
  .life-sheet {
    width: 100% !important;
    max-width: 100% !important;
    margin: 0 !important;
    padding: 0 !important;
    box-shadow: none !important;
    font-size: 9px !important;
  }
  .life-banner {
    font-size: 16px;
    padding: 3px 8px 4px;
  }
  .life-ident { grid-template-columns: 34mm 1fr; }
  .life-logo { width: 30mm; }
  .life-logo-cell, .life-meta { padding: 3px 6px; }
  .life-meta { gap: 3px; }
  .life-app, .life-span { font-size: 11px; gap: 6px; }
  .life-pill { min-width: 28mm; min-height: 14px; }
  .life-grid, .life-history {
    width: 100% !important;
    max-width: 100% !important;
  }
  .life-grid col.c1 { width: 14%; }
  .life-grid col.c2 { width: 12%; }
  .life-grid col.c3 { width: 13%; }
  .life-grid col.c4 { width: 8%; }
  .life-grid col.c5 { width: 7%; }
  .life-grid col.c6 { width: 12%; }
  .life-grid col.c7 { width: 12%; }
  .life-grid col.c8 { width: 7%; }
  .life-grid col.c9 { width: 8%; }
  .life-grid col.c10 { width: 7%; }
  .life-history col.d1 { width: 12%; }
  .life-history col.d2 { width: 18%; }
  .life-history col.d3 { width: 12%; }
  .life-history col.d4 { width: 14%; }
  .life-history col.d5 { width: 24%; }
  .life-history col.d6 { width: 20%; }
  .life-k, .life-v, .life-history th, .life-history td {
    white-space: normal !important;
    overflow-wrap: anywhere;
    word-break: break-word;
    padding: 1px 3px;
    font-size: 8.5px;
    line-height: 1.15;
  }
  .life-history { margin-top: 3px; }
  .life-history caption { padding: 2px 4px; }
  .life-sheet, .life-sheet * {
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }
  .life-history tr, .life-grid tr { break-inside: avoid; page-break-inside: avoid; }
}
`

function shown(value) {
  const text = value == null ? '' : String(value).trim()
  return text && text !== '—' ? text : '—'
}

function sheetDate(value) {
  if (!value) return ''
  const text = String(formatDue(value) || value)
  if (text === '—') return ''
  const iso = text.match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (iso) return `${iso[3]}/${iso[2]}/${iso[1]}`
  const dayFirst = text.match(/^(\d{2})[-/](\d{2})[-/](\d{4})$/)
  if (dayFirst) return `${dayFirst[1]}/${dayFirst[2]}/${dayFirst[3]}`
  return text
}

function latestOperation(history) {
  return [...(history || [])].sort((left, right) => String(right.performed_on || '').localeCompare(String(left.performed_on || '')))[0] || null
}

export default function EquipmentLifeSheet({ equipment, ownerLabel, technical = [], statusRows = [], history = [], onClose }) {
  const latest = latestOperation(history)
  const rules = (statusRows || []).filter((row) => row.plan_id)
  const precisionField = technical.find(([key]) => key === 'precision' || key === 'division')
  const precisionValue = precisionField ? String(equipment?.[precisionField[0]] || '') : ''

  useEffect(() => {
    function start() {
      document.documentElement.classList.add('life-printing')
    }
    function stop() {
      document.documentElement.classList.remove('life-printing')
    }
    window.addEventListener('beforeprint', start)
    window.addEventListener('afterprint', stop)
    return () => {
      window.removeEventListener('beforeprint', start)
      window.removeEventListener('afterprint', stop)
      stop()
    }
  }, [])

  function printSheet() {
    document.documentElement.classList.add('life-printing')
    window.print()
  }

  return createPortal(
    <div className="life-sheet-host fixed inset-0 z-50 overflow-y-auto bg-[#d9dde2]">
      <style>{PRINT_STYLE}</style>
      <div className="life-sheet-toolbar sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-[#1a4a73] bg-white px-4 py-2">
        <div className="text-[12px] text-[#1a4a73]">Consultation et impression</div>
        <div className="flex gap-3">
          <button type="button" className="text-[12px] text-[#1a4a73] hover:underline" onClick={printSheet}>Imprimer</button>
          <button type="button" className="text-[12px] text-[#526070] hover:text-[#172033]" onClick={onClose}>Fermer</button>
        </div>
      </div>

      <article className="life-sheet mx-auto my-4 w-[min(297mm,calc(100vw-1.5rem))] bg-white px-3 py-3 shadow">
        <div className="life-banner">Fiche de vie</div>
        <div className="life-ident">
          <div className="life-logo-cell">
            <img className="life-logo" src="/assets/logos/nge-fiche.png" alt="NGE" />
          </div>
          <div className="life-meta">
            <div className="life-app">
              <span>Appareillage n° :</span>
              <span className="life-pill">{equipment?.code || '—'}</span>
            </div>
            <div className="life-span">
              <span>du :</span>
              <span className="life-pill">{DEMO_DU}</span>
              <span>au :</span>
              <span className="life-pill" />
            </div>
          </div>
        </div>

        <table className="life-grid">
          <colgroup>
            <col className="c1" /><col className="c2" /><col className="c3" /><col className="c4" /><col className="c5" />
            <col className="c6" /><col className="c7" /><col className="c8" /><col className="c9" /><col className="c10" />
          </colgroup>
          <tbody>
            <tr>
              <th className="life-k">Désignation :</th>
              <td className="life-v" colSpan={5}>{shown(equipment?.label)}</td>
              <th className="life-k">Précision :</th>
              <td className="life-v" colSpan={3}>{shown(precisionValue)}</td>
            </tr>
            <tr>
              <th className="life-k">Modèle :</th>
              <td className="life-v" colSpan={3}>NIMBUS 423e</td>
              <th className="life-k">N° de série :</th>
              <td className="life-v" colSpan={2}>{shown(equipment?.serial_number)}</td>
              <th className="life-k">Date d&apos;achat :</th>
              <td className="life-v" colSpan={2}>{shown(sheetDate(equipment?.purchase_date))}</td>
            </tr>
            <tr>
              <th className="life-k">Constructeur :</th>
              <td className="life-v" colSpan={3}>ADAM</td>
              <th className="life-k">Fournisseur :</th>
              <td className="life-v" colSpan={2}>{shown(equipment?.supplier)}</td>
              <th className="life-k">Date de fin de garantie :</th>
              <td className="life-v" colSpan={2}>02/05/2018</td>
            </tr>
            <tr>
              <th className="life-k">Site propr. :</th>
              <td className="life-v" colSpan={3}>{shown(ownerLabel)}</td>
              <th className="life-k">Site util. :</th>
              <td className="life-v" colSpan={2}>PDC — Pont-du-Château</td>
              <th className="life-k">Affectation :</th>
              <td className="life-v" colSpan={2}>Pesées laboratoire</td>
            </tr>
            <tr>
              <th className="life-k">État du matériel :</th>
              <td className="life-v" colSpan={3}>{shown(equipment?.status)}</td>
              <th className="life-k">Domaine utilisation :</th>
              <td className="life-v" colSpan={5}>{shown(equipment?.usage_scope)}</td>
            </tr>
            <tr>
              <th className="life-k">Prêt éventuel :</th>
              <td className="life-v" colSpan={4}>{DEMO_PRET}</td>
              <th className="life-k">SAV éventuel :</th>
              <td className="life-v" colSpan={4}>{DEMO_SAV}</td>
            </tr>
            <tr>
              <th className="life-k">Dernière interv. :</th>
              <td className="life-v" colSpan={3}>{shown(latest?.control_type)}</td>
              <th className="life-k">Réalisée le :</th>
              <td className="life-v" colSpan={2}>{latest ? shown(sheetDate(latest.performed_on)) : '—'}</td>
              <th className="life-k">par :</th>
              <td className="life-v" colSpan={2}>{shown(latest?.provider)}</td>
            </tr>
            {(rules.length ? rules : [null]).map((row, index) => (
              <tr key={row?.plan_id || `future-${index}`}>
                <th className="life-k">Future interv. :</th>
                <td className="life-v">{shown(row?.control_type)}</td>
                <th className="life-k">Prévue avant le :</th>
                <td className="life-v">{row ? shown(sheetDate(row.last_valid_until)) : '—'}</td>
                <th className="life-k">par :</th>
                <td className="life-v">{shown(row?.provider)}</td>
                <th className="life-k">Périodicité :</th>
                <td className="life-v">{row?.periodicity_months ? `${row.periodicity_months} mois` : '—'}</td>
                <th className="life-k">Échéance :</th>
                <td className="life-v">{row ? shown(sheetDate(row.last_valid_until)) : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <table className="life-history">
          <colgroup>
            <col className="d1" /><col className="d2" /><col className="d3" /><col className="d4" /><col className="d5" /><col className="d6" />
          </colgroup>
          <caption>Historique de vie</caption>
          <thead>
            <tr>
              <th>Date</th>
              <th>Intervention</th>
              <th>État</th>
              <th>Statut / Résultat</th>
              <th>Intervenant / Vérificateur</th>
              <th>N° document / Référence</th>
            </tr>
          </thead>
          <tbody>
            {LIFE_ROWS.map((event) => (
              <tr key={`${event.date}-${event.intervention}`}>
                <td>{event.date}</td>
                <td>{event.intervention}</td>
                <td>{event.etat}</td>
                <td>{event.statut}</td>
                <td>{event.intervenant}</td>
                <td>{event.document || '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </article>
    </div>,
    document.body,
  )
}
