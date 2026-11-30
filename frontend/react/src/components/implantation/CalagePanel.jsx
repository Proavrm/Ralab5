import { useEffect, useState } from 'react'
import { metricDirectionalCaution, metricLength } from '@/lib/implantation/assemblyCalage'
import { lockMessage, mobileLock } from '@/lib/implantation/atelierDisplay'

const METHODS = [
  ['similitude', 'Similitude'],
  ['translation', 'Translation'],
  ['rigide', 'Rigide'],
  ['affine', 'Affine'],
]

const REASONS = {
  mobile: 'Choisissez un calque ou un groupe mobile.',
  verrouille: 'L’élément mobile est verrouillé. Le verrouillage n’est pas une validation.',
  insuffisant: 'Le nombre de repères actifs est insuffisant pour cette méthode.',
  degenere: 'Les repères sont confondus ou colinéaires.',
  instable: 'La transformation calculée est numériquement instable.',
  orientation: 'Cette solution inverse l’orientation. Elle n’est pas appliquée.',
  controle_absent: 'Aucun repère de contrôle indépendant : la validation est refusée.',
  non_calcule: 'Calculez et appliquez un calage avant de le valider.',
  distance: 'La distance graphique ou réelle n’est pas utilisable.',
  non_calibree: 'Aucune calibration métrique.',
}

function reading(value) {
  if (value == null || Number.isNaN(value)) return '—'
  return Math.round(value * 1000) / 1000
}

export default function CalagePanel({
  assembly,
  layers,
  groups,
  pick,
  measure,
  error,
  onConfigure,
  onRole,
  onActive,
  onMove,
  onRemove,
  onKnown,
  onCalculate,
  onApply,
  onCancel,
  onTolerance,
  onValidate,
  onCalibrate,
  onCheck,
  onClearMeasure,
  onAddCalage,
  onSelectCalage,
}) {
  const calage = assembly.calage
  const report = calage.preview?.report || calage.quality?.report
  const calibration = calage.calibration
  const [known, setKnown] = useState({ x: '', y: '', label: '' })
  const [tolerance, setTolerance] = useState(calage.quality?.tolerance ?? '')
  const [realDistance, setRealDistance] = useState('')
  const [origin, setOrigin] = useState('')
  const [expected, setExpected] = useState('')
  const segment = measure.length >= 2 ? measure.slice(-2) : []
  const graphic = segment.length === 2 ? Math.hypot(segment[1].x - segment[0].x, segment[1].y - segment[0].y) : null
  const meters = graphic == null ? null : metricLength(assembly, graphic)
  const caution = metricDirectionalCaution(assembly)
  const lockText = lockMessage(mobileLock(assembly))
  const angle = measure.length >= 3 ? angleDegrees(measure[measure.length - 3], measure[measure.length - 2], measure[measure.length - 1]) : null

  return (
    <div className="flex flex-col gap-3 px-3 py-3 text-[13px]">
      <section className="flex flex-col gap-1.5">
        <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-text-muted">Repères homologues</h3>
        <label className="flex flex-col gap-0.5 text-[12px]">
          Opération de calage
          <span className="flex gap-1">
            <select className="min-w-0 flex-1 rounded border border-border px-1 py-1" value={calage.id || ''} onChange={(event) => onSelectCalage?.(event.target.value)}>
              {(assembly.calages || [calage]).map((item, index) => (
                <option key={item.id} value={item.id}>Calage {index + 1} · {item.method || 'similitude'}</option>
              ))}
            </select>
            <button type="button" className="rounded border border-border px-2 font-semibold text-nge" onClick={onAddCalage}>Ajouter</button>
          </span>
        </label>
        <label className="flex flex-col gap-0.5 text-[12px]">
          Calque de référence
          <select className="rounded border border-border px-1 py-1" value={calage.referenceLayerId || ''} onChange={(event) => onConfigure({ referenceLayerId: event.target.value || null })}>
            <option value="">Aucun</option>
            {layers.map((layer) => <option key={layer.id} value={layer.id}>{layer.name}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-0.5 text-[12px]">
          Élément mobile
          <select
            className="rounded border border-border px-1 py-1"
            value={calage.mobileId ? `${calage.mobileKind}:${calage.mobileId}` : ''}
            onChange={(event) => {
              const [mobileKind, mobileId] = event.target.value.split(':')
              onConfigure({ mobileKind: mobileKind || 'layer', mobileId: mobileId || null })
            }}
          >
            <option value="">Aucun</option>
            {layers.map((layer) => <option key={layer.id} value={`layer:${layer.id}`}>Calque · {layer.name}</option>)}
            {groups.map((group) => <option key={group.id} value={`group:${group.id}`}>Groupe · {group.name}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-0.5 text-[12px]">
          Transformation
          <select className="rounded border border-border px-1 py-1" value={calage.method} onChange={(event) => onConfigure({ method: event.target.value })}>
            {METHODS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <p className="text-[11px] text-text-muted">La similitude est le mode privilégié. Choisissez d’abord un point sur l’élément mobile, puis sa cible sur le calque de référence.</p>
        {lockText ? <p className="rounded border border-red-300 bg-red-50 px-2 py-1 text-[12px] font-semibold text-red-800">{lockText}</p> : null}
        {calage.method === 'affine' ? <p className="text-[12px] text-text">La transformation affine peut déformer les proportions et les angles. Elle n’est appliquée que si vous la sélectionnez.</p> : null}
        {pick ? <p className="text-[12px] text-text">Source retenue : {reading(pick.sourceX)} ; {reading(pick.sourceY)} px natifs. Indiquez la cible.</p> : <p className="text-[12px] text-text-muted">Aucun point source en cours.</p>}
      </section>

      <section className="flex flex-col gap-1">
        <p className="text-[12px]">Calcul : {calage.marks.filter((mark) => mark.role !== 'controle').length} · Contrôle indépendant : {calage.marks.filter((mark) => mark.role === 'controle').length}</p>
        <p className="text-[11px] text-text-muted">Un repère de contrôle ne participe pas au calcul. Changer son rôle invalide le résultat précédent.</p>
        {calage.marks.length === 0 ? <p className="text-[12px] text-text-muted">Aucune paire.</p> : null}
        {calage.marks.map((mark, index) => (
          <div key={mark.id} className={`rounded border px-2 py-1 ${mark.role === 'controle' ? 'border-dashed border-[#003170]' : 'border-border'} ${mark.obsolete ? 'border-red-300 bg-red-50' : ''}`}>
            <div className="flex items-center justify-between gap-2">
              <strong>Repère {index + 1}</strong>
              <button type="button" className="text-[11px] text-red-700" title="Supprimer cette paire de repères" onClick={() => onRemove(mark.id)}>Supprimer</button>
            </div>
            <label className="mt-1 flex flex-col gap-0.5 text-[11px]">Rôle
              <select
                className="rounded border border-border px-1 py-0.5 text-[12px]"
                aria-label={`Rôle du repère ${index + 1}`}
                value={mark.role === 'controle' ? 'controle' : 'calcul'}
                onChange={(event) => onRole(mark.id, event.target.value)}
              >
                <option value="calcul">Calcul</option>
                <option value="controle">Contrôle indépendant</option>
              </select>
            </label>
            <p className="text-[11px] text-text-muted">Source {reading(mark.sourceX)} ; {reading(mark.sourceY)} · cible {reading(mark.targetX)} ; {reading(mark.targetY)} · {mark.targetOrigin}</p>
            {mark.obsolete ? <p className="text-[12px] font-semibold text-red-800">Obsolète. {mark.obsoleteReason}</p> : null}
            {mark.residual ? <p className="text-[12px]">Repère {index + 1} · {mark.role === 'controle' ? 'écart de contrôle' : 'résidu de calcul'} · X {reading(mark.residual.dx)} px · Y {reading(mark.residual.dy)} px · distance {reading(mark.residual.distance)} px</p> : null}
            <div className="mt-1 flex gap-2 text-[11px]">
              <button type="button" className="font-semibold text-nge" onClick={() => onActive(mark.id, !mark.active)}>{mark.active ? 'Actif' : 'Exclu'}</button>
            </div>
            <div className="mt-1 grid grid-cols-2 gap-1">
              <NumberField label="Source X" value={mark.sourceX} onChange={(value) => onMove(mark.id, { sourceX: value })} />
              <NumberField label="Source Y" value={mark.sourceY} onChange={(value) => onMove(mark.id, { sourceY: value })} />
              <NumberField label="Cible X" value={mark.targetX} onChange={(value) => onMove(mark.id, { targetX: value, targetOrigin: 'saisie' })} />
              <NumberField label="Cible Y" value={mark.targetY} onChange={(value) => onMove(mark.id, { targetY: value, targetOrigin: 'saisie' })} />
            </div>
          </div>
        ))}
      </section>

      <section className="flex flex-col gap-1">
        <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-text-muted">Cible par coordonnées connues</h3>
        <p className="text-[11px] text-text-muted">Saisissez X et Y dans le référentiel identifié. Aucune conversion EPSG n’est faite.</p>
        <NumberField label="X" value={known.x} onChange={(value) => setKnown((current) => ({ ...current, x: value }))} />
        <NumberField label="Y" value={known.y} onChange={(value) => setKnown((current) => ({ ...current, y: value }))} />
        <label className="text-[12px]">Référentiel
          <input className="mt-0.5 w-full rounded border border-border px-1 py-1" value={known.label} onChange={(event) => setKnown((current) => ({ ...current, label: event.target.value }))} />
        </label>
        <button type="button" className="self-start text-[12px] font-semibold text-nge disabled:text-text-muted/50" disabled={!pick || known.x === '' || known.y === ''} onClick={() => onKnown({ ...known, role: 'calcul' })}>Ajouter la paire saisie</button>
      </section>

      <section className="flex flex-col gap-1">
        <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-text-muted">Calcul</h3>
        {error ? <p className="text-[12px] text-red-700">{REASONS[error] || 'Le calcul est refusé.'}</p> : null}
        {calage.preview ? <p className="text-[12px] text-text">Aperçu affiché. La transformation officielle n’est pas encore modifiée.</p> : null}
        <div className="flex flex-wrap gap-2">
          <button type="button" className="text-[12px] font-semibold text-nge" onClick={onCalculate}>Calculer</button>
          <button type="button" className="text-[12px] font-semibold text-nge disabled:text-text-muted/50" disabled={!calage.preview} onClick={onApply}>Appliquer</button>
          <button type="button" className="text-[12px] font-semibold text-text-muted disabled:text-text-muted/50" disabled={!calage.preview} onClick={onCancel}>Annuler l’aperçu</button>
        </div>
        {report ? <Quality report={report} marks={calage.marks} /> : null}
        <label className="text-[12px]">Tolérance facultative, px
          <input className="mt-0.5 w-full rounded border border-border px-1 py-1" value={tolerance} onChange={(event) => setTolerance(event.target.value)} onBlur={() => onTolerance(tolerance)} />
        </label>
        <button type="button" className="self-start text-[12px] font-semibold text-nge" onClick={onValidate}>Valider le contrôle</button>
        <p className="text-[11px] text-text-muted">État : {qualityLabel(calage.quality?.state)}. La validation et le verrouillage restent distincts.</p>
      </section>

      <section className="flex flex-col gap-1">
        <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-text-muted">Mesure</h3>
        {measure.slice(-3).map((point, index) => <p key={`${point.x}-${point.y}-${index}`}>P{index + 1} : {reading(point.x)} ; {reading(point.y)} px du référentiel</p>)}
        {graphic != null ? <p>Distance : {meters == null ? `${reading(graphic)} px du référentiel` : `${reading(meters)} m`}</p> : null}
        {graphic != null && meters == null ? <p className="text-[11px] text-text-muted">Sans calibration métrique, la distance est en pixels du référentiel de travail, ni en pixels natifs ni en pixels d’écran.</p> : null}
        {meters != null && caution ? <p className="text-[11px] text-text-muted">La calibration du référentiel est conservée. Un calque déformé ne la rend pas équivalente dans toutes les directions.</p> : null}
        {angle != null ? <p>Angle : {reading(angle)} °</p> : null}
        <button type="button" className="self-start text-[12px] font-semibold text-text-muted" onClick={onClearMeasure}>Effacer la mesure</button>
      </section>

      <section className="flex flex-col gap-1">
        <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-text-muted">Calibration métrique locale</h3>
        <p className="text-[11px] text-text-muted">Deux points de mesure et une distance réelle connue. Les points A et B restent visibles sur le plan. Une autre paire, celle de la mesure en cours, sert à vérifier la distance. Cette calibration convertit les pixels du référentiel de travail en mètres. Elle ne géoréférence pas le plan et ne change pas les coordonnées natives.</p>
        {graphic != null ? <p>Distance graphique : {reading(graphic)} px</p> : <p className="text-[12px] text-text-muted">Mesurez d’abord deux points.</p>}
        <NumberField label="Distance réelle, m" value={realDistance} onChange={setRealDistance} />
        <label className="text-[12px]">Origine de la distance
          <input className="mt-0.5 w-full rounded border border-border px-1 py-1" value={origin} onChange={(event) => setOrigin(event.target.value)} />
        </label>
        <button type="button" className="self-start text-[12px] font-semibold text-nge disabled:text-text-muted/50" disabled={segment.length < 2 || !(Number(realDistance) > 0)} onClick={() => onCalibrate({ ax: segment[0].x, ay: segment[0].y, bx: segment[1].x, by: segment[1].y, realDistance, origin })}>Enregistrer</button>
        {calibration ? <p>Facteur local : {reading(calibration.factor)} m/px. Ce facteur n’est pas un géoréférencement.</p> : null}
        {calibration && caution ? <p className="text-[11px] text-text-muted">Une déformation non uniforme est présente. Elle n’annule pas la calibration du référentiel.</p> : null}
        <NumberField label="Distance de contrôle, m" value={expected} onChange={setExpected} />
        <button type="button" className="self-start text-[12px] font-semibold text-nge disabled:text-text-muted/50" disabled={!calibration || segment.length < 2} onClick={() => onCheck({ cx: segment[0].x, cy: segment[0].y, dx: segment[1].x, dy: segment[1].y, expectedMeters: Number(expected) })}>Vérifier une distance</button>
        {calibration?.check ? <p>Écart de contrôle : {reading(calibration.check.deltaMeters)} m</p> : null}
      </section>
    </div>
  )
}

function Quality({ report, marks = [] }) {
  const rows = report.marks || []
  const calcul = rows.filter((row) => row.role !== 'controle')
  const checks = rows.filter((row) => row.role === 'controle')
  return (
    <div className="rounded border border-border px-2 py-1 text-[12px]">
      <p>{report.adjustment === 'surabondant' ? 'Ajustement surabondant' : 'Ajustement minimal'} · {report.used} repère(s) de calcul</p>
      <p>{report.control ? `Contrôle indépendant · ${report.control} repère(s) hors calcul` : 'Aucun contrôle indépendant'}</p>
      <p>RMS des résidus de calcul {reading(report.rmsCalcul)} · max {reading(report.maxCalcul)} {report.unit}</p>
      <p>RMS des écarts de contrôle {reading(report.rmsControl)} · max {reading(report.maxControl)} {report.unit}</p>
      <p>Les résidus de calcul ne mesurent pas la précision du calage. Seuls les écarts de contrôle sont indépendants de la transformation.</p>
      {report.tolerance == null ? <p>Aucune tolérance imposée.</p> : <p>Tolérance {reading(report.tolerance)} px · {report.withinTolerance ? 'respectée' : 'dépassée'}</p>}
      {report.note ? <p>{report.note}</p> : null}
      {report.warning ? <p className="font-semibold">{report.warning}</p> : null}
      <p className="mt-1 font-semibold">Résidus des repères de calcul</p>
      {calcul.length === 0 ? <p>Aucun.</p> : calcul.map((row) => <Residual key={row.id} row={row} marks={marks} kind="résidu" />)}
      <p className="mt-1 font-semibold">Écarts des repères de contrôle indépendant</p>
      {checks.length === 0 ? <p>Aucun.</p> : checks.map((row) => <Residual key={row.id} row={row} marks={marks} kind="écart" />)}
    </div>
  )
}

function Residual({ row, marks, kind }) {
  const number = marks.findIndex((mark) => mark.id === row.id) + 1
  const label = number > 0 ? `Repère ${number}` : 'Repère'
  return <p>{label} · {kind} · X {reading(row.dx)} px · Y {reading(row.dy)} px · distance {reading(row.distance)} px</p>
}

function NumberField({ label, value, onChange }) {
  const [draft, setDraft] = useState(value)
  useEffect(() => setDraft(value), [value])
  return (
    <label className="text-[11px]">{label}
      <input
        className="mt-0.5 w-full rounded border border-border px-1 py-0.5"
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
        onBlur={() => {
          if (String(draft) !== String(value)) onChange(draft)
        }}
      />
    </label>
  )
}

function qualityLabel(state) {
  if (state === 'calculee') return 'calculée, non validée'
  if (state === 'validee_manuellement') return 'validée manuellement'
  if (state === 'obsolete') return 'obsolète'
  return 'non évaluée'
}

function angleDegrees(a, b, c) {
  const ux = a.x - b.x
  const uy = a.y - b.y
  const vx = c.x - b.x
  const vy = c.y - b.y
  return (Math.atan2(ux * vy - uy * vx, ux * vx + uy * vy) * 180) / Math.PI
}
