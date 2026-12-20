import Input from '@/components/ui/Input'

function DateTimeField({ label, showLabel, children }) {
  return (
    <label className="flex flex-col gap-1 text-[12px] text-slate-500">
      {showLabel ? <span>{label}</span> : null}
      {children}
    </label>
  )
}

export default function InterventionCreneauField({ value = {}, onChange, showLabels = false, disabled = false, endOnly = false }) {
  const several = Boolean(value.plusieurs_jours)
  const startLocked = disabled || endOnly
  const endLocked = disabled

  function patch(partial) {
    onChange({ ...value, ...partial })
  }

  return (
    <div className="flex flex-col gap-2">
      <label className="inline-flex items-center gap-2 text-sm text-text">
        <input
          type="checkbox"
          checked={several}
          disabled={endLocked}
          onChange={(event) => patch({
            plusieurs_jours: event.target.checked,
            date_fin: event.target.checked ? (value.date_fin || '') : '',
          })}
        />
        Plusieurs jours
      </label>
      <div className={`grid gap-2 ${several ? 'md:grid-cols-4' : 'md:grid-cols-3'}`}>
        <DateTimeField label={several ? 'Date de début' : 'Date prévue'} showLabel={showLabels}>
          <Input
            type="date"
            aria-label={several ? 'Date de début' : 'Date prévue'}
            value={value.date_intervention || ''}
            disabled={startLocked}
            onChange={(event) => patch({ date_intervention: event.target.value })}
          />
        </DateTimeField>
        {several ? (
          <DateTimeField label="Date de fin" showLabel={showLabels}>
            <Input
              type="date"
              aria-label="Date de fin"
              value={value.date_fin || ''}
              disabled={endLocked}
              onChange={(event) => patch({ date_fin: event.target.value })}
            />
          </DateTimeField>
        ) : null}
        <DateTimeField label="Heure de début" showLabel={showLabels}>
          <Input
            type="time"
            aria-label="Heure de début"
            value={value.heure_debut || ''}
            disabled={startLocked}
            onChange={(event) => patch({ heure_debut: event.target.value })}
          />
        </DateTimeField>
        <DateTimeField label="Heure de fin" showLabel={showLabels}>
          <Input
            type="time"
            aria-label="Heure de fin"
            value={value.heure_fin || ''}
            disabled={endLocked}
            onChange={(event) => patch({ heure_fin: event.target.value })}
          />
        </DateTimeField>
      </div>
    </div>
  )
}
