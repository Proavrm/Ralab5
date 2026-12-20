import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { qualiteApi } from '@/services/api'
import { equipmentNoLongerUsable } from '@/components/essais/TrialEquipmentSelect'
import {
  addEquipmentSnapshot,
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

function equipmentLabel(item) {
  return [item?.code, item?.label].filter(Boolean).join(' — ')
}

export function OperatorCompetenceNote({ lines = [] }) {
  const shown = (Array.isArray(lines) ? lines : []).filter((line) => !String(line).includes('Compétence non évaluée'))
  if (!shown.length) return null
  return (
    <div className="flex flex-col gap-0.5">
      {shown.map((line) => (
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
  const [open, setOpen] = useState(false)
  const rootRef = useRef(null)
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
    items: candidates.filter((item) => item.verdict === verdict),
  })).filter((group) => group.items.length)
  const closedLabel = selected.length
    ? selected.map(equipmentLabel).filter(Boolean).join(' ; ')
    : (!contextReady ? 'Contexte essai manquant' : isLoading ? 'Chargement du parc…' : placeholder)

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

  useEffect(() => {
    if (!open) return undefined
    function onPointer(event) {
      if (!rootRef.current?.contains(event.target)) setOpen(false)
    }
    document.addEventListener('mousedown', onPointer)
    return () => document.removeEventListener('mousedown', onPointer)
  }, [open])

  function choose(item) {
    if (disabled) return
    if (chosenIds.has(item.equipment_id)) {
      onChange?.(removeEquipmentSnapshot(value, item.equipment_id))
      return
    }
    if (!item.selectable || !item.snapshot) return
    onChange?.(addEquipmentSnapshot(value, item.snapshot))
  }

  function clearSelection() {
    if (disabled || !selected.length) return
    let next = value
    selected.forEach((item) => {
      next = removeEquipmentSnapshot(next, item.equipment_id)
    })
    onChange?.(next)
  }

  return (
    <div ref={rootRef} className="relative flex flex-col gap-1">
      <button
        type="button"
        disabled={disabled || isLoading || !contextReady}
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => setOpen((current) => !current)}
        className="w-full px-2 py-1 border border-border rounded text-left text-[12px] bg-bg outline-none focus:border-nge disabled:opacity-40"
      >
        {closedLabel}
      </button>
      {open && !disabled ? (
        <div className="absolute z-20 mt-8 max-h-64 w-full overflow-auto rounded border border-border bg-surface shadow-sm" role="listbox">
          {selected.length ? (
            <button type="button" className="block w-full px-2 py-1 text-left text-[12px] text-text-muted hover:bg-bg" onClick={clearSelection}>
              Aucun matériel
            </button>
          ) : null}
          {selected.filter((item) => !candidates.some((candidate) => candidate.equipment_id === item.equipment_id)).map((item) => (
            <button
              key={`stored-${item.equipment_id || item.code}`}
              type="button"
              role="option"
              aria-selected="true"
              className="block w-full px-2 py-1 text-left text-[12px] hover:bg-bg"
              onClick={() => onChange?.(removeEquipmentSnapshot(value, item.equipment_id))}
            >
              ✓ {equipmentLabel(item)}
            </button>
          ))}
          {groups.map((group) => (
            <div key={group.verdict}>
              <p className="px-2 pt-1 text-[11px] font-medium text-text-muted">{group.verdict}</p>
              {group.items.map((item) => {
                const chosen = chosenIds.has(item.equipment_id)
                return (
                  <button
                    key={item.equipment_id}
                    type="button"
                    role="option"
                    aria-selected={chosen}
                    disabled={!chosen && !item.selectable}
                    className="block w-full px-2 py-1 text-left text-[12px] hover:bg-bg disabled:opacity-40"
                    onClick={() => choose(item)}
                  >
                    {chosen ? '✓ ' : ''}{item.summary}
                  </button>
                )
              })}
            </div>
          ))}
          {!groups.length ? <p className="px-2 py-2 text-[12px] text-text-muted">Aucun matériel proposé.</p> : null}
        </div>
      ) : null}
      {selected.map((item) => {
        const live = candidates.find((candidate) => candidate.equipment_id === item.equipment_id)
        if (!equipmentNoLongerUsable(item, live)) return null
        return (
          <p key={item.equipment_id || item.code} className="text-[11px] font-medium text-danger">
            Le matériel sélectionné n'est plus utilisable actuellement. La situation enregistrée lors de l'essai est conservée.
          </p>
        )
      })}
      {error ? <p className="text-[11px] text-danger">{error.message || 'Parc indisponible'}</p> : null}
    </div>
  )
}
