import { useQuery } from '@tanstack/react-query'
import { qualiteApi } from '@/services/api'

const ORDER = ['Utilisable', 'Utilisable avec avertissement', 'Non utilisable']

function positiveId(value) {
  const number = Number(value)
  return Number.isInteger(number) && number > 0 ? number : null
}

export function trialContextFromEssai(essai) {
  const uid = positiveId(essai?.uid)
  return {
    essaiUid: uid || '',
    echantillonId: positiveId(essai?.echantillon_id),
    interventionId: positiveId(essai?.intervention_id),
  }
}

export function equipmentNoLongerUsable(snapshot, candidate) {
  if (!snapshot?.equipment_id || !candidate) return false
  return snapshot.verdict !== 'Non utilisable' && candidate.verdict === 'Non utilisable'
}

export function technicalValuesChanged(previous, next, keys) {
  if (!previous || !next) return false
  return keys.some((key) => {
    const left = previous[key]
    const right = next[key]
    if (left == null || left === '' || right == null || right === '') return false
    return String(left) !== String(right)
  })
}

export function TrialEquipmentSelect({
  role,
  value = '',
  snapshot = null,
  onSelect,
  disabled = false,
  placeholder = 'Choisir…',
  technicalKeys = [],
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
  const current = String(value || snapshot?.code || '').trim()
  const selected = candidates.find((item) => item.code === current || String(item.equipment_id) === current)
  const known = candidates.some((item) => item.code === current)
  const groups = ORDER.map((verdict) => ({
    verdict,
    items: candidates.filter((item) => item.verdict === verdict),
  })).filter((group) => group.items.length)

  function choose(code) {
    if (!code) {
      onSelect?.(null)
      return
    }
    const candidate = candidates.find((item) => item.code === code)
    if (!candidate || !candidate.selectable) return
    const previousTechnical = snapshot?.technical || null
    const changed = technicalValuesChanged(previousTechnical, candidate.technical, technicalKeys)
    onSelect?.({
      ...candidate,
      technicalChanged: changed,
      notice: changed ? 'Le changement de matériel modifie une donnée utilisée dans le calcul.' : '',
    })
  }

  const stale = equipmentNoLongerUsable(snapshot, selected)
  const situationDiffers = snapshot && selected && snapshot.metrology_situation && selected.metrology_situation !== snapshot.metrology_situation

  return (
    <div className="flex flex-col gap-1">
      <select
        value={known || !current ? current : current}
        onChange={(event) => choose(event.target.value)}
        disabled={disabled || isLoading || !contextReady}
        className="w-full px-2 py-1 border border-border rounded text-[12px] bg-bg outline-none focus:border-nge disabled:opacity-40"
      >
        <option value="">{!contextReady ? 'Contexte essai manquant' : isLoading ? 'Chargement du parc…' : placeholder}</option>
        {current && !known ? <option value={current}>{current} — valeur enregistrée</option> : null}
        {groups.map((group) => (
          <optgroup key={group.verdict} label={group.verdict}>
            {group.items.map((item) => (
              <option key={item.equipment_id} value={item.code} disabled={!item.selectable}>
                {item.summary}
              </option>
            ))}
          </optgroup>
        ))}
      </select>
      {error ? <p className="text-[11px] text-danger">{error.message || 'Parc indisponible'}</p> : null}
      {selected && selected.verdict === 'Utilisable avec avertissement' ? (
        <p className="text-[11px] text-[#854f0b]">{selected.warnings?.[0] || selected.summary}</p>
      ) : null}
      {snapshot ? (
        <p className="text-[11px] text-text-muted">Situation lors de l'essai : {snapshot.verdict}{snapshot.metrology_situation ? ` · ${snapshot.metrology_situation}` : ''}{snapshot.assessed_on ? ` · ${snapshot.assessed_on}` : ''}</p>
      ) : null}
      {situationDiffers ? (
        <p className="text-[11px] text-text-muted">Situation actuelle : {selected.verdict} · {selected.metrology_situation}</p>
      ) : null}
      {stale ? (
        <p className="text-[11px] font-medium text-danger">Le matériel sélectionné n'est plus utilisable actuellement. La situation enregistrée lors de l'essai est conservée.</p>
      ) : null}
    </div>
  )
}
