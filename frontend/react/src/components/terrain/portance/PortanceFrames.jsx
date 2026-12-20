import FtpSheetSelect from '@/components/ftp/FtpSheetSelect'
import { displayedLayerThickness } from '@/lib/ftp/sheetCascade'
import Input from '@/components/ui/Input'
import { IMPLANTATION_PORTANCE_NOTE } from '@/lib/portance/commonSheet'
import { PMT_CRITERION_SOURCES } from '@/lib/terrainPreparation'

export function PortanceStructureCard({ title, description, right, children }) {
  return (
    <div className="rounded-xl border border-border bg-surface shadow-sm overflow-hidden">
      <div className="flex items-start justify-between gap-3 border-b border-border bg-bg px-4 py-3">
        <div className="min-w-0">
          <div className="text-[11px] font-bold uppercase tracking-wide text-text-muted">{title}</div>
          {description ? <p className="mt-1 text-[11px] text-text-muted">{description}</p> : null}
        </div>
        {right ? <div className="shrink-0">{right}</div> : null}
      </div>
      <div className="p-4">{children}</div>
    </div>
  )
}

export function PortanceField({ label, hint = '', children, span = '' }) {
  return (
    <div className={`${span} flex flex-col gap-1`}>
      <label className="text-[12px] text-text-muted">{label}</label>
      {children}
      {hint ? <span className="text-[11px] text-text-muted">{hint}</span> : null}
    </div>
  )
}

export function PortanceIdentification({
  norme,
  dateEssai,
  dateHint,
  onDate,
  heureDebut = '',
  dateFin = '',
  heureFin = '',
  onHeureDebut,
  onDateFin,
  onHeureFin,
  operators,
  equipment,
  meteo,
  onMeteo,
  section,
  onSection,
  visual,
  onVisual,
  readOnly,
}) {
  return (
    <PortanceStructureCard title="Identification" description="Données de réalisation de l’essai ou de l’intervention.">
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="flex flex-col gap-1">
          <span className="text-[12px] text-text-muted">Norme</span>
          <span className="text-sm text-text">{norme || '—'}</span>
        </div>
        <PortanceField label="Date essai" hint={dateHint}>
          <Input type="date" value={dateEssai || ''} disabled={readOnly} onChange={(event) => onDate?.(event.target.value)} />
        </PortanceField>
        <PortanceField label="Heure début">
          <Input type="time" value={heureDebut || ''} disabled={readOnly} onChange={(event) => onHeureDebut?.(event.target.value)} />
        </PortanceField>
        <PortanceField label="Date fin">
          <Input type="date" value={dateFin || ''} disabled={readOnly} onChange={(event) => onDateFin?.(event.target.value)} />
        </PortanceField>
        <PortanceField label="Heure fin">
          <Input type="time" value={heureFin || ''} disabled={readOnly} onChange={(event) => onHeureFin?.(event.target.value)} />
        </PortanceField>
        <PortanceField label="Opérateurs">{operators}</PortanceField>
        <PortanceField label="Matériel utilisé">{equipment}</PortanceField>
        <PortanceField label="Conditions météo">
          <Input value={meteo || ''} disabled={readOnly} onChange={(event) => onMeteo?.(event.target.value)} />
        </PortanceField>
        <PortanceField label="Section contrôlée" span="md:col-span-2">
          <Input value={section || ''} disabled={readOnly} onChange={(event) => onSection?.(event.target.value)} />
        </PortanceField>
        <PortanceField label="Description visuelle, état apparent et anomalies visibles" span="md:col-span-2">
          <textarea
            className="min-h-[4.5rem] w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm outline-none focus:border-nge disabled:opacity-70"
            value={visual || ''}
            disabled={readOnly}
            onChange={(event) => onVisual?.(event.target.value)}
          />
        </PortanceField>
      </div>
    </PortanceStructureCard>
  )
}

export function PortanceImplantationPlaceholder() {
  return (
    <PortanceField label="Implantation" span="md:col-span-3">
      <div className="flex flex-wrap items-center gap-2">
        <select className="min-w-[16rem] flex-1 rounded-lg border border-border bg-white px-2 py-1.5 text-sm" disabled value="">
          <option value="">Sélectionner une représentation publiée</option>
        </select>
        <button type="button" className="rounded-lg border border-border px-3 py-1.5 text-sm opacity-60" disabled>Ouvrir l’implantation</button>
        <button type="button" className="rounded-lg border border-border px-3 py-1.5 text-sm opacity-60" disabled>Préparer la restitution</button>
      </div>
      <p className="text-[11px] text-text-muted">{IMPLANTATION_PORTANCE_NOTE}</p>
    </PortanceField>
  )
}

export function PortanceProduitChantier({ values, onChange, readOnly, profile = 'pl', onApply }) {
  const thickness = displayedLayerThickness(values)
  const field = (key, label, extra = {}) => (
    <PortanceField label={label}>
      <Input
        type={extra.type || 'text'}
        value={extra.value ?? values?.[key] ?? ''}
        disabled={readOnly || extra.locked}
        onChange={(event) => onChange?.(key, event.target.value)}
      />
    </PortanceField>
  )
  const apply = (patch) => {
    if (onApply) onApply(patch)
    else Object.entries(patch).forEach(([key, value]) => onChange?.(key, value))
  }
  return (
    <PortanceStructureCard title="Support contrôlé">
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <FtpSheetSelect profile={profile} values={values} readOnly={readOnly} onApply={apply} />
        {field('partie_ouvrage', 'Partie d’ouvrage')}
        {field('couche', 'Couche')}
        {field('epaisseur_couche', 'Épaisseur de la couche (cm)', { value: thickness.value })}
        {field('date_mise_en_oeuvre', 'Date de mise en œuvre', { type: 'date' })}
        <PortanceImplantationPlaceholder />
      </div>
    </PortanceStructureCard>
  )
}

export function PortanceTechnicalValidity({ computedLabel = '' }) {
  return (
    <PortanceField label="Validité technique">
      <p className="rounded-lg border border-border bg-bg px-3 py-2 text-sm text-text">
        {computedLabel || 'Validité non vérifiée'}
      </p>
    </PortanceField>
  )
}

export function PortanceAcquisitionMode({ value, readOnly = false, rawOffered = false, onChange }) {
  const current = value === 'mesures_brutes' ? 'mesures_brutes' : 'resultats_mesures'
  const showRaw = rawOffered || current === 'mesures_brutes'
  return (
    <PortanceField label="Mode d'acquisition">
      <select
        className="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm outline-none focus:border-nge disabled:opacity-70"
        value={current}
        disabled={readOnly}
        onChange={(event) => onChange?.(event.target.value)}
      >
        <option value="resultats_mesures">Résultats saisis</option>
        {showRaw ? <option value="mesures_brutes">Mesures brutes</option> : null}
      </select>
    </PortanceField>
  )
}

function criterionSourceOptions(current) {
  const known = PMT_CRITERION_SOURCES.some((item) => item.value === current)
  return (
    <>
      <option value="">À préciser</option>
      {current && !known ? <option value={current}>{current}</option> : null}
      {PMT_CRITERION_SOURCES.map((item) => (
        <option key={item.value} value={item.value}>{item.label}</option>
      ))}
    </>
  )
}

export function PortanceStatsLine({ items }) {
  return (
    <div className="mt-4 flex flex-wrap items-baseline gap-x-6 gap-y-1 text-sm">
      {(items || []).map((item) => (
        <span key={item.label} className="whitespace-nowrap">
          <span className="text-text-muted">{item.label}</span> {item.value || '—'}
        </span>
      ))}
    </div>
  )
}

export function PortancePointsFrame({
  title = 'Points de mesure',
  description,
  right,
  points,
  children,
  stats,
  note,
  alerts,
  toolbar,
}) {
  const count = Array.isArray(points) ? points.length : 0
  return (
    <PortanceStructureCard title={title} description={description} right={right}>
      {note ? <p className="mb-3 text-[12px] text-text-muted">{note}</p> : null}
      {alerts?.length ? (
        <div className="mb-3 text-xs text-amber-800">
          {alerts.map((alert) => <p key={alert}>{alert}</p>)}
        </div>
      ) : null}
      {toolbar ? <div className="mb-4">{toolbar}</div> : null}
      <div className="overflow-x-auto">
        {count ? children : (
          <p className="px-3 py-6 text-center text-sm text-text-muted">Aucun point.</p>
        )}
      </div>
      <PortanceStatsLine items={stats} />
    </PortanceStructureCard>
  )
}

export function PortanceCriteriaConclusion({
  records,
  onPatch,
  readOnly,
  conclusion,
  conclusionText,
  onConclusionText,
  comments,
  onComments,
  details,
  onRecover,
}) {
  return (
    <PortanceStructureCard
      title="Critères / conclusion"
      right={onRecover ? (
        <button type="button" className="text-xs font-semibold text-nge disabled:opacity-40" disabled={readOnly} onClick={onRecover}>
          Reprendre l’exigence disponible
        </button>
      ) : null}
    >
      <div className="overflow-x-auto">
        <table className="w-full min-w-[760px] text-sm">
          <thead>
            <tr className="text-xs text-text-muted">
              <th className="px-2 py-2 text-left font-medium">Activation</th>
              <th className="px-2 py-2 text-left font-medium">Désignation</th>
              <th className="px-2 py-2 text-left font-medium">Seuil</th>
              <th className="px-2 py-2 text-left font-medium">Unité</th>
              <th className="px-2 py-2 text-left font-medium">Source</th>
              <th className="px-2 py-2 text-left font-medium">Référence documentaire</th>
            </tr>
          </thead>
          <tbody>
            {(records || []).map((row) => (
              <tr key={row.id} className="border-t border-border">
                <td className="px-2 py-1.5 align-middle">
                  <input type="checkbox" checked={Boolean(row.actif)} disabled={readOnly} aria-label={`Activer ${row.designation}`} onChange={(event) => onPatch?.(row.id, { actif: event.target.checked })} />
                </td>
                <td className="px-2 py-1.5 align-middle">{row.designation}</td>
                <td className="px-2 py-1.5 align-middle">
                  <Input value={row.seuil || ''} disabled={readOnly} onChange={(event) => onPatch?.(row.id, { seuil: event.target.value, actif: event.target.value !== '' ? true : row.actif })} className="min-w-[5.5rem]" />
                </td>
                <td className="px-2 py-1.5 align-middle text-text-muted">{row.unite || '—'}</td>
                <td className="px-2 py-1.5 align-middle">
                  <select
                    className="w-full rounded-lg border border-border bg-white px-2 py-1.5 text-sm"
                    value={row.source || ''}
                    disabled={readOnly}
                    aria-label={`Source de ${row.designation}`}
                    onChange={(event) => onPatch?.(row.id, { source: event.target.value })}
                  >
                    {criterionSourceOptions(row.source || '')}
                  </select>
                </td>
                <td className="px-2 py-1.5 align-middle">
                  <Input value={row.reference || ''} disabled={readOnly} onChange={(event) => onPatch?.(row.id, { reference: event.target.value })} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {details?.length ? (
        <div className="mt-3 space-y-1 text-xs text-slate-700">
          {details.map((line) => <div key={line}>{line}</div>)}
        </div>
      ) : null}
      <div className="mt-3 flex flex-col gap-3">
        <PortanceField label="Conclusion">
          <div className="grid min-w-0 grid-cols-1 gap-2 md:grid-cols-[220px_minmax(0,1fr)]">
            <select className="rounded-lg border border-border bg-white px-2 py-1.5 text-sm" value={conclusion || 'non_evaluee'} disabled>
              <option value="non_evaluee">Non évaluée</option>
              <option value="provisoire">Synthèse provisoire</option>
              <option value="conforme">Conforme</option>
              <option value="non_conforme">Non conforme</option>
              <option value="non_applicable">Non applicable</option>
            </select>
            <Input value={conclusionText || ''} disabled={readOnly} onChange={(event) => onConclusionText?.(event.target.value)} placeholder="Complément éventuel" />
          </div>
        </PortanceField>
        <PortanceField label="Commentaires">
          <textarea
            rows={3}
            disabled={readOnly}
            value={comments || ''}
            onChange={(event) => onComments?.(event.target.value)}
            className="w-full resize-y rounded-lg border border-border bg-bg px-3 py-2 text-sm outline-none focus:border-nge"
          />
        </PortanceField>
      </div>
    </PortanceStructureCard>
  )
}
