import { useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import PersonMultiSelect from '@/components/ui/PersonMultiSelect'
import { authApi } from '@/services/api'
import { combineOperatorEntries } from '@/lib/equipmentSelection'

function fold(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
}

function splitPeople(value) {
  return String(value || '')
    .split(/\s*[;]\s*|\s*,\s*/)
    .map((item) => item.trim())
    .filter(Boolean)
}

function directoryOptions(people) {
  return (Array.isArray(people) ? people : []).map((person) => ({
    key: `officiel:${String(person?.email || '').trim().toLowerCase()}`,
    label: person?.display_name || person?.email || '',
    email: String(person?.email || '').trim().toLowerCase(),
    source: 'officiel',
    hint: person?.service_code || '',
  })).filter((item) => item.email && item.label)
}

export default function PlannedPersonField({
  value = '',
  onChange,
  disabled = false,
  addLabel = 'Ajouter une personne prévue',
}) {
  const { data } = useQuery({
    queryKey: ['annuaire-operateurs'],
    queryFn: () => authApi.operatorDirectory(),
    retry: false,
    staleTime: 60_000,
  })
  const options = useMemo(() => directoryOptions(data?.operateurs), [data])
  const entries = useMemo(() => {
    const stored = combineOperatorEntries(splitPeople(value))
    return stored.map((entry) => {
      const match = options.find((option) => fold(option.label) === fold(entry.label))
      return match || entry
    })
  }, [options, value])

  return (
    <PersonMultiSelect
      allowExternal
      options={options}
      value={entries}
      disabled={disabled}
      addLabel={addLabel}
      emptyLabel="Aucune personne prévue"
      onChange={(next) => onChange?.((next || []).map((entry) => entry.label).filter(Boolean).join(', '))}
    />
  )
}
