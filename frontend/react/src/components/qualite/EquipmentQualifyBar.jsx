import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import { qualiteApi } from '@/services/api'
import { USAGE_SCOPES } from './metrologyUi'

const UNCHANGED = ''

export default function EquipmentQualifyBar({ count, pending, error, onQualify, onApplySuggestions, onClear }) {
  const [equipmentType, setEquipmentType] = useState(UNCHANGED)
  const [usage, setUsage] = useState(UNCHANGED)
  const [followUp, setFollowUp] = useState(UNCHANGED)
  const { data: catalog } = useQuery({
    queryKey: ['qualite-equipment-type-catalog'],
    queryFn: () => qualiteApi.equipment.typeCatalog(),
    staleTime: 60_000,
  })

  const typeOptions = [...new Set([...(catalog?.recognized || []), ...(catalog?.used || [])])]
    .sort((a, b) => a.localeCompare(b, 'fr'))
  const chosen = [equipmentType, usage, followUp].some((value) => value !== UNCHANGED)

  function submit() {
    const payload = {}
    if (equipmentType) payload.equipment_type = equipmentType
    if (usage) payload.usage_scope = usage
    if (followUp === 'oui') payload.metrology_required = true
    if (followUp === 'non') payload.metrology_required = false
    onQualify(payload)
  }

  return (
    <div className="px-4 py-2.5 border-b border-border bg-[#f7f6f2] flex flex-col gap-2 shrink-0">
      <div className="flex items-center gap-2 flex-wrap">
        <span className="text-xs font-semibold">{count} sélectionné{count > 1 ? 's' : ''}</span>
        <Input
          value={equipmentType}
          list="qualify-type-options"
          onChange={(event) => setEquipmentType(event.target.value)}
          placeholder="Type : ne pas modifier"
          className="w-[200px]"
        />
        <datalist id="qualify-type-options">
          {typeOptions.map((type) => <option key={type} value={type} />)}
        </datalist>
        <Select value={usage} onChange={(event) => setUsage(event.target.value)} className="text-sm">
          <option value="">Usage : ne pas modifier</option>
          {USAGE_SCOPES.map((item) => <option key={item}>{item}</option>)}
        </Select>
        <Select value={followUp} onChange={(event) => setFollowUp(event.target.value)} className="text-sm">
          <option value="">Suivi : ne pas modifier</option>
          <option value="oui">Oui</option>
          <option value="non">Non</option>
        </Select>
      </div>
      <div className="flex items-center gap-2 flex-wrap">
        <Button size="sm" variant="primary" disabled={!chosen || pending} onClick={submit}>
          {pending ? '…' : 'Qualifier la sélection'}
        </Button>
        <Button size="sm" disabled={pending} onClick={onApplySuggestions}>
          Appliquer les suggestions sélectionnées
        </Button>
        <Button size="sm" variant="ghost" onClick={onClear}>Annuler la sélection</Button>
        {error ? <span className="text-xs text-danger">{error}</span> : null}
      </div>
    </div>
  )
}
