import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { qualiteApi } from '@/services/api'
import { useAuth } from '@/hooks/useAuth'
import { applyBeforeUseCheck } from '@/lib/sieveBeforeUse'
import { equipmentNoLongerUsable } from '@/components/essais/TrialEquipmentSelect'

function sameOpening(left, right) {
  const a = Number(left)
  const b = Number(right)
  if (!Number.isFinite(a) || !Number.isFinite(b)) return false
  return Math.abs(a - b) < 0.0001
}

function searchText(item) {
  return [item.code, item.family, item.equipment_type, item.opening_display, item.frame_diameter_display, item.label]
    .filter(Boolean)
    .join(' ')
    .toLowerCase()
}

function dueLabel(item) {
  if (item.valid_until) return item.valid_until
  if (item.days_until_due == null || item.days_until_due === '') return ''
  return `${item.days_until_due} j`
}

export function sieveProposals(candidates, openings) {
  const usable = (candidates || []).filter((item) => item.selectable && item.opening_mm != null)
  return (openings || []).map((opening) => ({
    opening: Number(opening),
    matches: usable.filter((item) => sameOpening(item.opening_mm, opening)),
  }))
}

export default function SieveEquipmentSelect({
  snapshots = [],
  onChange,
  gridOpenings = [],
  readOnly = false,
  trialId = null,
  essaiUid = '',
  echantillonId = null,
  interventionId = null,
}) {
  const { user } = useAuth()
  const selected = Array.isArray(snapshots) ? snapshots : []
  const resolvedEssaiUid = Number(essaiUid || trialId) > 0 ? Number(essaiUid || trialId) : ''
  const resolvedEchantillonId = Number(echantillonId) > 0 ? Number(echantillonId) : null
  const resolvedInterventionId = Number(interventionId) > 0 ? Number(interventionId) : null
  const contextReady = Boolean(resolvedEssaiUid || resolvedEchantillonId || resolvedInterventionId)
  const needsPark = (!readOnly || selected.length > 0) && contextReady
  const { data: candidates = [], isLoading, error } = useQuery({
    queryKey: ['equipment-candidates', 'tamis_granulometrie', resolvedEssaiUid, resolvedEchantillonId, resolvedInterventionId],
    queryFn: () => qualiteApi.equipmentCandidates.list('tamis_granulometrie', {
      essaiUid: resolvedEssaiUid,
      echantillonId: resolvedEchantillonId,
      interventionId: resolvedInterventionId,
    }),
    staleTime: 60 * 1000,
    enabled: needsPark,
  })
  const [query, setQuery] = useState('')
  const [family, setFamily] = useState('toutes')
  const [openGroups, setOpenGroups] = useState({})
  const [proposing, setProposing] = useState(false)
  const [choices, setChoices] = useState({})

  const byId = useMemo(() => {
    const map = new Map()
    candidates.forEach((item) => map.set(item.equipment_id, item))
    return map
  }, [candidates])

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase()
    return candidates.filter((item) => {
      if (family === 'toile' && item.family !== 'Toile métallique') return false
      if (family === 'tole' && item.family !== 'Tôle perforée') return false
      if (!needle) return true
      return searchText(item).includes(needle)
    })
  }, [candidates, family, query])

  const groups = useMemo(() => {
    const buckets = new Map()
    visible.forEach((item) => {
      const key = item.opening_display || 'Ouverture non renseignée'
      if (!buckets.has(key)) buckets.set(key, [])
      buckets.get(key).push(item)
    })
    return [...buckets.entries()].sort((left, right) => {
      const a = left[1][0]?.opening_mm
      const b = right[1][0]?.opening_mm
      if (a == null && b == null) return left[0].localeCompare(right[0])
      if (a == null) return 1
      if (b == null) return -1
      return a - b
    })
  }, [visible])

  const clothCount = candidates.filter((item) => item.family === 'Toile métallique').length
  const plateCount = candidates.filter((item) => item.family === 'Tôle perforée').length
  const searching = query.trim().length > 0

  function toggle(candidate) {
    if (!candidate?.selectable || readOnly) return
    const exists = selected.some((item) => item.equipment_id === candidate.equipment_id)
    const next = exists
      ? selected.filter((item) => item.equipment_id !== candidate.equipment_id)
      : [...selected, candidate.snapshot]
    onChange?.(next)
  }

  function remove(equipmentId) {
    onChange?.(selected.filter((item) => item.equipment_id !== equipmentId))
  }

  function recordCheck(item, result, observation) {
    onChange?.(applyBeforeUseCheck(selected, item.equipment_id, {
      result,
      observation,
      actor: user,
      trialId,
      checkedAt: new Date().toISOString(),
    }))
  }

  function openProposal() {
    const next = {}
    sieveProposals(candidates, gridOpenings).forEach((row) => {
      next[String(row.opening)] = row.matches.length === 1 ? String(row.matches[0].equipment_id) : ''
    })
    setChoices(next)
    setProposing(true)
  }

  function applyProposal() {
    const additions = []
    sieveProposals(candidates, gridOpenings).forEach((row) => {
      const chosen = row.matches.find((item) => String(item.equipment_id) === String(choices[String(row.opening)]))
      if (!chosen) return
      if (selected.some((item) => item.equipment_id === chosen.equipment_id)) return
      if (additions.some((item) => item.equipment_id === chosen.equipment_id)) return
      additions.push(chosen.snapshot)
    })
    onChange?.([...selected, ...additions])
    setProposing(false)
  }

  return (
    <div className="bg-surface border border-border rounded-[10px] overflow-hidden">
      <div className="px-4 py-2.5 border-b border-border bg-bg">
        <span className="text-[11px] font-bold uppercase tracking-wide text-text-muted">Tamis du parc — facultatif</span>
      </div>
      <div className="p-4 flex flex-col gap-3">
        <p className="text-[11px] text-text-muted">
          La grille granulométrique reste la source des ouvertures et des calculs. Cette liste trace seulement les tamis utilisés.
        </p>
        {selected.length === 0 ? (
          <p className="text-[12px] italic text-text-muted">Aucun tamis du parc renseigné</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {selected.map((item) => {
              const current = byId.get(item.equipment_id)
              const match = gridOpenings.find((opening) => sameOpening(opening, item.opening_mm))
              const stale = equipmentNoLongerUsable(item, current)
              return (
                <li key={item.equipment_id || item.code} className="rounded border border-border px-3 py-2 text-[12px]">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <span className="font-medium">{item.code}</span>
                      <span className="text-text-muted"> · {item.family || item.equipment_type}</span>
                      <span> · {item.opening_display || 'Ouverture non renseignée'}</span>
                      {item.frame_diameter_mm != null ? <span className="text-text-muted"> · cadre {item.frame_diameter_display}</span> : null}
                    </div>
                    {readOnly ? null : (
                      <button type="button" className="text-[11px] text-text-muted hover:text-danger" onClick={() => remove(item.equipment_id)}>Retirer</button>
                    )}
                  </div>
                  <p className="mt-1 text-[11px] text-text-muted">
                    Situation lors de l'essai : {item.verdict || '—'}
                    {item.metrology_situation ? ` · ${item.metrology_situation}` : ''}
                    {item.assessed_on ? ` · ${item.assessed_on}` : ''}
                  </p>
                  {(item.required_before_use_checks || []).length ? (
                    <div className="mt-2 rounded border border-border px-2 py-2">
                      <p className="text-[12px] font-medium">Contrôle visuel avant utilisation</p>
                      {readOnly ? (
                        <p className="mt-1 text-[11px] text-text-muted">
                          {item.before_use_check?.result || 'Non renseigné'}
                          {item.before_use_check?.observation ? ` — ${item.before_use_check.observation}` : ''}
                        </p>
                      ) : (
                        <>
                          <div className="mt-1 flex gap-2">
                            {['Conforme', 'Non conforme'].map((result) => (
                              <button
                                key={result}
                                type="button"
                                onClick={() => recordCheck(item, result, item.before_use_check?.observation || '')}
                                className={`px-2 py-1 rounded border text-[11px] ${item.before_use_check?.result === result ? 'border-nge text-nge' : 'border-border text-text-muted'}`}
                              >
                                {result}
                              </button>
                            ))}
                          </div>
                          {item.before_use_check?.result === 'Non conforme' ? (
                            <textarea
                              value={item.before_use_check.observation || ''}
                              onChange={(event) => recordCheck(item, 'Non conforme', event.target.value)}
                              required
                              placeholder="Observation"
                              className="mt-2 w-full px-2 py-1 border border-border rounded text-[12px] bg-bg"
                              rows={2}
                            />
                          ) : null}
                          {item.before_use_check?.result === 'Non conforme' ? (
                            <p className="mt-1 text-[11px] text-danger">Non utilisable pour cet essai</p>
                          ) : null}
                        </>
                      )}
                    </div>
                  ) : null}
                  {match != null ? <p className="text-[11px] text-[#185fa5]">Correspondance : {match} mm</p> : null}
                  {current && item.metrology_situation && current.metrology_situation !== item.metrology_situation ? (
                    <p className="text-[11px] text-text-muted">Situation actuelle : {current.verdict} · {current.metrology_situation}</p>
                  ) : null}
                  {stale ? (
                    <p className="text-[11px] font-medium text-danger">Le matériel sélectionné n'est plus utilisable actuellement. La situation enregistrée lors de l'essai est conservée.</p>
                  ) : null}
                </li>
              )
            })}
          </ul>
        )}

        {readOnly ? null : (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Code, ouverture ou type"
                className="min-w-[220px] flex-1 px-2 py-1 border border-border rounded text-[12px] bg-bg outline-none focus:border-nge"
              />
              {[['toutes', 'Toutes'], ['toile', 'Toile métallique'], ['tole', 'Tôle perforée']].map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setFamily(key)}
                  className={`px-2 py-1 rounded border text-[11px] ${family === key ? 'border-nge text-nge' : 'border-border text-text-muted'}`}
                >
                  {label}
                </button>
              ))}
              <button type="button" className="px-2 py-1 rounded border border-border text-[11px] text-text" onClick={openProposal}>
                Proposer les tamis correspondant à la grille
              </button>
            </div>
            <p className="text-[11px] text-text-muted">
              {isLoading ? 'Chargement du parc…' : `${candidates.length} tamis · ${clothCount} toile métallique · ${plateCount} tôle perforée`}
            </p>
            {error ? <p className="text-[11px] text-danger">{error.message || 'Parc indisponible'}</p> : null}

            {proposing ? (
              <div className="rounded border border-border p-3 flex flex-col gap-2">
                <p className="text-[12px]">La proposition n'ajoute que des tamis utilisables, du bon type, avec une ouverture connue et exactement égale à la grille.</p>
                {sieveProposals(candidates, gridOpenings).map((row) => (
                  <div key={row.opening} className="text-[12px]">
                    <span className="font-medium">{row.opening} mm</span>
                    {row.matches.length === 0 ? <span className="text-text-muted"> — aucun tamis utilisable</span> : null}
                    {row.matches.length === 1 ? <span> — {row.matches[0].code}</span> : null}
                    {row.matches.length > 1 ? (
                      <select
                        value={choices[String(row.opening)] || ''}
                        onChange={(event) => setChoices((current) => ({ ...current, [String(row.opening)]: event.target.value }))}
                        className="ml-2 px-2 py-1 border border-border rounded bg-bg"
                      >
                        <option value="">Choisir l'appareil utilisé</option>
                        {row.matches.map((item) => (
                          <option key={item.equipment_id} value={item.equipment_id}>{item.code} — {item.family}</option>
                        ))}
                      </select>
                    ) : null}
                  </div>
                ))}
                <div className="flex gap-2">
                  <button type="button" className="text-[12px] font-semibold text-nge" onClick={applyProposal}>Valider la proposition</button>
                  <button type="button" className="text-[12px] text-text-muted" onClick={() => setProposing(false)}>Fermer</button>
                </div>
              </div>
            ) : null}

            {!searching && family === 'toutes' ? (
              <p className="text-[11px] text-text-muted">Précisez un code, une ouverture ou une famille pour afficher les tamis. La liste complète n'est pas déroulée d'un bloc.</p>
            ) : (
              <div className="max-h-72 overflow-y-auto flex flex-col gap-2">
                {groups.map(([label, items]) => {
                  const open = searching || openGroups[label]
                  return (
                    <div key={label} className="border border-border rounded">
                      <button
                        type="button"
                        className="w-full px-3 py-1.5 text-left text-[12px] font-medium bg-bg"
                        onClick={() => setOpenGroups((current) => ({ ...current, [label]: !current[label] }))}
                      >
                        {label} · {items.length}
                      </button>
                      {open ? items.map((item) => {
                        const checked = selected.some((row) => row.equipment_id === item.equipment_id)
                        return (
                          <label key={item.equipment_id} className={`flex items-start gap-2 px-3 py-1.5 text-[12px] border-t border-border ${item.selectable ? '' : 'opacity-60'}`}>
                            <input
                              type="checkbox"
                              checked={checked}
                              disabled={!item.selectable}
                              onChange={() => toggle(item)}
                            />
                            <span>
                              <span className="font-medium">{item.code}</span>
                              {' · '}{item.family}
                              {' · '}{item.opening_display}
                              {item.frame_diameter_mm != null ? ` · cadre ${item.frame_diameter_display}` : ''}
                              {' · '}{item.equipment_status}
                              {' · '}{item.metrology_situation}
                              {' · '}{item.verdict}
                              {dueLabel(item) ? ` · échéance ${dueLabel(item)}` : ''}
                              {item.verdict === 'Utilisable avec avertissement' && item.warnings?.[0] ? ` · ${item.warnings[0]}` : ''}
                              {!item.selectable && item.blocking_reasons?.[0] ? ` · ${item.blocking_reasons[0]}` : ''}
                            </span>
                          </label>
                        )
                      }) : null}
                    </div>
                  )
                })}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  )
}
