import { TrialEquipmentSelect } from '@/components/essais/TrialEquipmentSelect'
import { FG } from '@/components/essais/essaiFormUi'
import Input from '@/components/ui/Input'

export default function PortanceEquipmentField({
  role,
  computed,
  readOnly = false,
  interventionId = '',
  onChange,
}) {
  const intervention = Number.parseInt(interventionId || computed?.intervention_id || '', 10)
  const ready = Number.isInteger(intervention) && intervention > 0
  if (!ready) {
    return (
      <FG label="Matériel">
        <Input
          value={computed.materiel || ''}
          disabled={readOnly}
          onChange={(event) => onChange?.({
            materiel: event.target.value,
            equipment_id: null,
            equipment_code: '',
            equipment_snapshot: null,
          })}
        />
      </FG>
    )
  }
  return (
    <FG label="Équipement du parc">
      <TrialEquipmentSelect
        role={role}
        value={computed.equipment_code || ''}
        snapshot={computed.equipment_snapshot || null}
        interventionId={Number.isInteger(intervention) && intervention > 0 ? intervention : null}
        disabled={readOnly}
        placeholder="Choisir dans le parc…"
        onSelect={(candidate) => {
          if (!candidate) {
            onChange?.({
              equipment_id: null,
              equipment_code: '',
              equipment_snapshot: null,
              materiel: '',
            })
            return
          }
          onChange?.({
            equipment_id: candidate.equipment_id,
            equipment_code: candidate.code,
            materiel: [candidate.code, candidate.label].filter(Boolean).join(' — '),
            equipment_snapshot: {
              equipment_id: candidate.equipment_id,
              code: candidate.code,
              label: candidate.label,
              verdict: candidate.verdict,
              metrology_situation: candidate.metrology_situation,
              assessed_on: candidate.assessed_on,
              valid_until: candidate.valid_until,
            },
          })
        }}
      />
    </FG>
  )
}
