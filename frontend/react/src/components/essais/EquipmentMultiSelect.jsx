import { useEffect, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import { qualiteApi } from '@/services/api'
import { equipmentNoLongerUsable } from '@/components/essais/TrialEquipmentSelect'
import {
  addEquipmentSnapshot,
  equipmentSituationLines,
  recordedEquipment,
  equipmentContextChanged,
  refreshEquipmentSnapshots,
  removeEquipmentSnapshot,
} from '@/lib/equipmentSelection'

const ORDER = ['Utilisable', 'Utilisable avec avertissement', 'Non utilisable']

function positiveId(value) {
  const number = Number(value)
  return Number.isInteger(number) && number > 0 ? number : null
}

export function OperatorCompetenceNote({ lines = [] }) {
  if (!lines.length) return null
  return (
    <div className="flex flex-col gap-0.5">
      {lines.map((line) => (
        <p key={line} className="text-[11px] text-text-muted">{line}</p>
      ))}
    </div>
  )
}

export default function EquipmentMultiSelect({
  role,
  value = null,
  onChange,
  disabled = false,
  placeholder = 'Ajouter un matériel du parc',
  essaiUid = '',
  echantillonId = null,
  interventionId = null,
  demandeId = null,
  onDate = '',
  evaluationScope = '',
}) {
  const resolvedEssaiUid = positiveId(essaiUid) || ''
  const resolvedEchantillonId = positiveId(echantillonId)
  const resolvedInterventionId = positiveId(interventionId)
  const resolvedDemandeId = positiveId(demandeId)
  const contextReady = Boolean(resolvedEssaiUid || resolvedEchantillonId || resolvedInterventionId || resolvedDemandeId)
  const selected = recordedEquipment(value)
  const { data: candidates = [], isLoading, error } = useQuery({
    queryKey: ['equipment-candidates', role, resolvedEssaiUid, resolvedEchantillonId, resolvedInterventionId, resolvedDemandeId, onDate || '', evaluationScope || ''],
    queryFn: () => qualiteApi.equipmentCandidates.list(role, {
      essaiUid: resolvedEssaiUid,
      echantillonId: resolvedEchantillonId,
      interventionId: resolvedInterventionId,
      demandeId: resolvedDemandeId,
      onDate,
      evaluationScope,
    }),
    staleTime: 60 * 1000,
    enabled: contextReady,
  })
  const openedContext = useRef({ onDate, evaluationScope })
  const chosenIds = new Set(selected.map((item) => item.equipment_id).filter(Boolean))
  const groups = ORDER.map((verdict) => ({
    verdict,
    items: candidates.filter((item) => item.verdict === verdict && !chosenIds.has(item.equipment_id)),
  })).filter((group) => group.items.length)

  useEffect(() => {
    if (disabled) return
    const nextContext = { onDate, evaluationScope }
    if (!equipmentContextChanged(openedContext.current, nextContext)) return
    const next = refreshEquipmentSnapshots(value, candidates, { onDate, evaluationScope, locked: disabled })
    if (next !== value || (Array.isArray(candidates) && candidates.length > 0)) {
      openedContext.current = nextContext
    }
    if (next && next !== value) onChange?.(next)
  }, [disabled, candidates, onDate, evaluationScope, value, onChange])

  function add(code) {
    const candidate = candidates.find((item) => item.code === code)
    if (!candidate?.selectable || !candidate.snapshot) return
    onChange?.(addEquipmentSnapshot(value, candidate.snapshot))
  }

  return (
    <div className="flex flex-col gap-1">
      {selected.map((item) => {
        const live = candidates.find((candidate) => candidate.equipment_id === item.equipment_id)
        const lines = equipmentSituationLines(!disabled && live?.snapshot ? live.snapshot : item)
        return (
          <div key={item.equipment_id || item.code} className="text-[11px] text-text-muted">
            <span className="text-[12px] text-text">{[item.code, item.label].filter(Boolean).join(' — ')}</span>
            {disabled ? null : (
              <button type="button" className="ml-2 text-[11px] text-text-muted hover:text-danger" onClick={() => onChange?.(removeEquipmentSnapshot(value, item.equipment_id))}>Retirer</button>
            )}
            {lines.map((line) => <p key={line}>{line}</p>)}
            {equipmentNoLongerUsable(item, live) ? (
              <p className="font-medium text-danger">Le matériel sélectionné n'est plus utilisable actuellement. La situation enregistrée lors de l'essai est conservée.</p>
            ) : null}
          </div>
        )
      })}
      <select
        value=""
        onChange={(event) => add(event.target.value)}
        disabled={disabled || isLoading || !contextReady}
        className="w-full px-2 py-1 border border-border rounded text-[12px] bg-bg outline-none focus:border-nge disabled:opacity-40"
      >
        <option value="">{!contextReady ? 'Contexte essai manquant' : isLoading ? 'Chargement du parc…' : placeholder}</option>
        {groups.map((group) => (
          <optgroup key={group.verdict} label={group.verdict}>
            {group.items.map((item) => (
              <option key={item.equipment_id} value={item.code} disabled={!item.selectable}>{item.summary}</option>
            ))}
          </optgroup>
        ))}
      </select>
      {error ? <p className="text-[11px] text-danger">{error.message || 'Parc indisponible'}</p> : null}
    </div>
  )
}
