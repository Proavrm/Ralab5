const CONCLUSION = {
  conforme: 'Conforme',
  non_conforme: 'Non conforme',
  a_completer: 'À compléter',
}
const STATUS = {
  draft: 'Brouillon',
  in_progress: 'En cours',
  completed: 'Terminé',
  validated: 'Validé',
}

function line(label, value) {
  return (
    <div>
      <div className="text-[10px] uppercase tracking-wide text-text-muted">{label}</div>
      <div className="text-sm">{value || '—'}</div>
    </div>
  )
}

function measuresOf(result) {
  const values = (result.measures || [])
    .map((measure) => measure.numeric_value)
    .filter((value) => value != null && value !== '')
  return values.length ? values.join(' · ') : '—'
}

export default function MetrologyConstat({ session, equipment }) {
  if (!session) return null
  const printStyle = '@media print { body * { visibility: hidden !important; } .constat-sheet, .constat-sheet * { visibility: visible !important; } .constat-sheet { position: absolute; left: 0; top: 0; width: 100%; } }'
  const snapshot = session.constat_snapshot?.template || session.template_snapshot || {}
  const frozenEquipment = session.constat_snapshot?.equipment
  const shownEquipment = frozenEquipment ? { ...equipment, ...frozenEquipment } : equipment
  const issuingLab = session.issuing_lab_code || session.constat_snapshot?.issuing_lab_code
  const conclusion = session.final_conclusion || session.conclusion
  const byKey = Object.fromEntries((session.results || []).map((row) => [row.item_key, row]))
  const sourceItems = snapshot.items?.length ? snapshot.items : (session.results || [])
  const criteria = sourceItems.map((item) => ({ ...item, ...(byKey[item.item_key] || {}) }))
  return (
    <article className="constat-sheet bg-white text-text text-sm">
      <style>{printStyle}</style>
      <header className="border-b border-border pb-3 mb-3">
        <div className="text-[11px] uppercase tracking-wide text-text-muted">RaLab · Laboratoire géotechnique</div>
        <h2 className="text-lg font-semibold mt-1">Constat de vérification</h2>
        <p className="text-xs text-text-muted mt-1">
          {session.report_number || 'Numéro attribué à la clôture'}
          {' · '}
          {STATUS[session.status] || session.status}
        </p>
      </header>

      <section className="grid grid-cols-2 gap-3 mb-4">
        {line('Équipement', [shownEquipment?.code, shownEquipment?.label].filter(Boolean).join(' — '))}
        {line('Type', shownEquipment?.equipment_type)}
        {line("Laboratoire d'émission", issuingLab)}
        {line('Lieu', shownEquipment?.lieu || session.place)}
        {line('Fournisseur', shownEquipment?.supplier)}
        {line('N° de série', shownEquipment?.serial_number)}
        {line('Date', session.performed_on)}
        {line('Opérateur', session.operator_name)}
        {line('Température début', session.temperature_start != null ? String(session.temperature_start) : '')}
        {line('Température fin', session.temperature_end != null ? String(session.temperature_end) : '')}
      </section>

      <section className="mb-4">
        <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted mb-1">Références</h3>
        <p>{snapshot.name || 'Modèle non indiqué'}</p>
        <p className="text-xs text-text-muted">{snapshot.normative_reference || 'Référence non indiquée'}</p>
        <p className="text-xs text-text-muted">{snapshot.control_type || ''}</p>
      </section>

      <section className="mb-4">
        <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted mb-1">Moyens de contrôle</h3>
        {(session.means || []).length === 0 ? <p className="text-xs text-text-muted">Aucun moyen enregistré.</p> : (
          <ul className="flex flex-col gap-1">
            {(session.means || []).map((mean) => (
              <li key={mean.uid || mean.equipment_id} className="text-xs">
                <span className="font-medium">{mean.code}</span>
                {' — '}{mean.label}
                {mean.equipment_type ? ` · ${mean.equipment_type}` : ''}
                {mean.equipment_status ? ` · ${mean.equipment_status}` : ''}
                {mean.situation ? ` · ${mean.situation}` : ''}
                {mean.last_calibration_on ? ` · dernier contrôle ${mean.last_calibration_on}` : ''}
                {mean.valid_until ? ` · échéance ${mean.valid_until}` : ''}
                {mean.warning ? <span className="text-danger"> · {mean.warning}</span> : null}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mb-4 overflow-auto">
        <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted mb-1">Critères et mesures</h3>
        <table className="w-full text-xs border-collapse">
          <thead>
            <tr className="text-left text-text-muted">
              <th className="py-1 pr-2">Critère</th>
              <th className="pr-2">Nominal</th>
              <th className="pr-2">Tolérance</th>
              <th className="pr-2">Mesures</th>
              <th className="pr-2">Résultat</th>
              <th>Conformité</th>
            </tr>
          </thead>
          <tbody>
            {criteria.map((result) => (
              <tr key={result.item_key} className="border-t border-border align-top">
                <td className="py-1 pr-2">{result.label || result.item_key}{result.unit ? ` (${result.unit})` : ''}</td>
                <td className="pr-2">{result.nominal_value || '—'}</td>
                <td className="pr-2">{result.source_tolerance || [result.tolerance_min, result.tolerance_max].filter((value) => value != null).join(' – ') || '—'}</td>
                <td className="pr-2">{measuresOf(result)}</td>
                <td className="pr-2">{result.numeric_value != null ? result.numeric_value : (result.text_value || result.choice_value || '—')}</td>
                <td>{CONCLUSION[result.final_conformity] || CONCLUSION[result.computed_conformity] || '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="mb-4">
        <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted mb-1">Observations</h3>
        <p className="whitespace-pre-wrap">{session.observations || '—'}</p>
      </section>

      <section className="border-t border-border pt-3 grid grid-cols-2 gap-3">
        {line('Conclusion', CONCLUSION[conclusion] || '—')}
        {line('Visa', session.validated_by
          ? `Validé par ${session.validated_by}${session.validated_on ? ` le ${session.validated_on}` : ''}`
          : (session.status === 'validated' ? 'Validé' : (session.status === 'completed' ? 'Terminé, en attente de validation' : 'Non clos')))}
      </section>
      {session.conclusion_conflict ? (
        <p className="mt-2 text-xs text-danger">
          Écart entre la conclusion calculée et la conclusion saisie.
          {session.conclusion_override_reason ? ` ${session.conclusion_override_reason}` : ''}
        </p>
      ) : null}
    </article>
  )
}
