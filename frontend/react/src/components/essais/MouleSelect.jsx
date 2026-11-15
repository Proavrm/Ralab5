import { TrialEquipmentSelect } from '@/components/essais/TrialEquipmentSelect'

export function MouleSelect({
  value, snapshot = null, onSelect, disabled, placeholder = 'Choisir…',
  essaiUid = '', echantillonId = null, interventionId = null,
}) {
  return (
    <TrialEquipmentSelect
      role="moule"
      value={value}
      snapshot={snapshot}
      disabled={disabled}
      placeholder={placeholder}
      essaiUid={essaiUid}
      echantillonId={echantillonId}
      interventionId={interventionId}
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

export function AnnauSelect({
  value, snapshot = null, onSelect, disabled, placeholder = 'Anneau…',
  essaiUid = '', echantillonId = null, interventionId = null,
}) {
  return (
    <TrialEquipmentSelect
      role="anneau"
      value={value}
      snapshot={snapshot}
      disabled={disabled}
      placeholder={placeholder}
      essaiUid={essaiUid}
      echantillonId={echantillonId}
      interventionId={interventionId}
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
