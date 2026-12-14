import { useQuery } from '@tanstack/react-query'
import PersonMultiSelect from '@/components/ui/PersonMultiSelect'
import { authApi } from '@/services/api'
import { combineOperatorEntries, identitiesFromEntries } from '@/lib/equipmentSelection'

function directoryOptions(people) {
  return (Array.isArray(people) ? people : []).map((person) => ({
    key: `officiel:${String(person?.email || '').trim().toLowerCase()}`,
    label: person?.display_name || person?.email || '',
    email: String(person?.email || '').trim().toLowerCase(),
    source: 'officiel',
    hint: person?.service_code || '',
  })).filter((item) => item.email && item.label)
}

export default function OperatorRoster({
  names = [],
  identities = [],
  disabled = false,
  onChange,
  signedNames = '',
}) {
  const { data } = useQuery({
    queryKey: ['annuaire-operateurs'],
    queryFn: () => authApi.operatorDirectory(),
    retry: false,
  })
  const entries = combineOperatorEntries(names, identities)
  const signed = String(signedNames || '').trim()

  return (
    <div className="flex flex-col gap-1">
      <PersonMultiSelect
        allowExternal
        options={directoryOptions(data?.operateurs)}
        value={entries}
        disabled={disabled}
        onChange={(next) => onChange?.(identitiesFromEntries(next), next)}
      />
      {signed ? <p className="text-[11px] text-text-muted">Opérateurs ayant signé : {signed}</p> : null}
    </div>
  )
}
