import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import { useLaboratoireCatalog } from '@/hooks/useLaboratoireCatalog'
import { qualiteApi } from '@/services/api'
import { EQUIPMENT_STATUSES, USAGE_SCOPES } from './metrologyUi'

const UNCHANGED = ''

export default function EquipmentQualifyBar({ count, pending, error, onQualify, onApplySuggestions, onClear }) {
  const [equipmentType, setEquipmentType] = useState(UNCHANGED)
  const [usage, setUsage] = useState(UNCHANGED)
  const [labo, setLabo] = useState(UNCHANGED)
  const [followUp, setFollowUp] = useState(UNCHANGED)
  const [status, setStatus] = useState(UNCHANGED)
  const { activeLabs, labLine } = useLaboratoireCatalog()
  const { data: catalog } = useQuery({
    queryKey: ['qualite-equipment-type-catalog'],
    queryFn: () => qualiteApi.equipment.typeCatalog(),
    staleTime: 60_000,
  })

  const typeOptions = [...new Set([...(catalog?.recognized || []), ...(catalog?.used || [])])]
    .sort((a, b) => a.localeCompare(b, 'fr'))
  const chosen = [equipmentType, usage, labo, followUp, status].some((value) => value !== UNCHANGED)

  function submit() {
    const payload = {}
    if (equipmentType) payload.equipment_type = equipmentType
    if (usage) payload.usage_scope = usage
    if (labo) payload.labo_code = labo
    if (followUp === 'oui') payload.metrology_required = true
    if (followUp === 'non') payload.metrology_required = false
    if (status) payload.status = status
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
        <Select value={labo} onChange={(event) => setLabo(event.target.value)} className="text-sm">
          <option value="">Laboratoire : ne pas modifier</option>
          {activeLabs.map((lab) => (
            <option key={lab.code} value={String(lab.code || '').toUpperCase()}>{labLine(lab.code)}</option>
          ))}
        </Select>
        <Select value={followUp} onChange={(event) => setFollowUp(event.target.value)} className="text-sm">
          <option value="">Suivi : ne pas modifier</option>
          <option value="oui">Oui</option>
          <option value="non">Non</option>
        </Select>
        <Select value={status} onChange={(event) => setStatus(event.target.value)} className="text-sm">
          <option value="">État : ne pas modifier</option>
          {EQUIPMENT_STATUSES.map((item) => <option key={item}>{item}</option>)}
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
