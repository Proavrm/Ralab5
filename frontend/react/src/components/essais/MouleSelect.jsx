import { TrialEquipmentSelect } from '@/components/essais/TrialEquipmentSelect'

export function MouleSelect({ value, snapshot = null, onSelect, disabled, placeholder = 'Choisir…' }) {
  return (
    <TrialEquipmentSelect
      role="moule"
      value={value}
      snapshot={snapshot}
      disabled={disabled}
      placeholder={placeholder}
      technicalKeys={['m_tare', 'volume_cm3']}
      onSelect={(choice) => {
        if (!choice) {
          onSelect?.({ code: '', m_tare: null, volume_cm3: null, label: '', equipment_id: null, snapshot: null, notice: '' })
          return
        }
        onSelect?.({
          code: choice.code,
          label: choice.label,
          m_tare: choice.technical?.m_tare ?? null,
          volume_cm3: choice.technical?.volume_cm3 ?? null,
          equipment_id: choice.equipment_id,
          snapshot: choice.snapshot,
          notice: choice.notice || '',
        })
      }}
    />
  )
}

export function AnnauSelect({ value, snapshot = null, onSelect, disabled, placeholder = 'Anneau…' }) {
  return (
    <TrialEquipmentSelect
      role="anneau"
      value={value}
      snapshot={snapshot}
      disabled={disabled}
      placeholder={placeholder}
      technicalKeys={['facteur_k']}
      onSelect={(choice) => {
        if (!choice) {
          onSelect?.({ code: '', facteur_k: null, capacite: null, label: '', equipment_id: null, snapshot: null, notice: '' })
          return
        }
        onSelect?.({
          code: choice.code,
          label: choice.label,
          facteur_k: choice.technical?.facteur_k ?? null,
          capacite: choice.technical?.capacite ?? null,
          equipment_id: choice.equipment_id,
          snapshot: choice.snapshot,
          notice: choice.notice || '',
        })
      }}
    />
  )
}
