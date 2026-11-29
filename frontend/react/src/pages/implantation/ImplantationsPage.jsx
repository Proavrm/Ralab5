import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import GraphicViewport from '@/components/implantation/GraphicViewport'
import { AffaireSelectControl, useImplantationAffaire } from '@/components/implantation/ImplantationFrame'
import {
  displayStoredPointType,
  formatReadingNumber,
  historicalEntryTitle,
  readHistoricalCanvases,
} from '@/lib/implantation/historicalCanvas'
import { buildStorageImageUrl, isStorageImagePath, normalizePlanImagePath } from '@/lib/planImagePaths'
import { plansImplantationApi } from '@/services/api'

const VIEWS = [
  ['registre', 'Registre'],
  ['graphique', 'Graphique'],
  ['combinee', 'Combinée'],
]

function pointId(plan, entry, index) {
  return `${plan.uid}:${entry.slot}:${index}`
}

function imageUrl(path) {
  const normalized = normalizePlanImagePath(path)
  if (!normalized || !isStorageImagePath(normalized)) return ''
  if (!/\.(jpg|jpeg|png|webp|gif|bmp|tif|tiff)$/i.test(normalized)) return ''
  return buildStorageImageUrl(normalized)
}

export default function ImplantationsPage() {
  const affaireState = useImplantationAffaire()
  const { selected } = affaireState
  const [params, setParams] = useSearchParams()
  const view = VIEWS.some(([id]) => id === params.get('vue')) ? params.get('vue') : 'combinee'
  const [planUid, setPlanUid] = useState('')
  const [entrySlot, setEntrySlot] = useState('')
  const [pointKey, setPointKey] = useState('')
  const [campagne, setCampagne] = useState('')
  const [statut, setStatut] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  const affaireUid = selected?.uid

  const plansQuery = useQuery({
    queryKey: ['implantation-plans', affaireUid],
    queryFn: () => plansImplantationApi.list({ affaire_id: Number(affaireUid) }),
    enabled: Boolean(affaireUid),
  })
  const plans = Array.isArray(plansQuery.data) ? plansQuery.data : []
  const campagnes = [...new Set(plans.map((plan) => plan.campagne_reference).filter(Boolean))]
  const statuts = [...new Set(plans.map((plan) => plan.statut).filter(Boolean))]
  const visiblePlans = plans.filter((plan) => (
    (!campagne || plan.campagne_reference === campagne)
    && (!statut || plan.statut === statut)
  ))
  const activePlan = visiblePlans.find((plan) => String(plan.uid) === planUid) || visiblePlans[0] || null
  const history = activePlan ? readHistoricalCanvases(activePlan) : null
  const entries = (history?.entries || []).filter((entry) => entry.pointCount > 0 || entry.imagePath)
  const activeEntry = entries.find((entry) => entry.slot === entrySlot) || entries[0] || null
  const background = imageUrl(activeEntry?.imagePath || activePlan?.fond_plan || '')
  const rows = useMemo(() => {
    if (!activePlan || !activeEntry) return []
    return activeEntry.points.map((point, index) => ({
      id: pointId(activePlan, activeEntry, index),
      code: point.code || 'Sans code',
      type: displayStoredPointType(point.type),
      x: point.x,
      y: point.y,
    })).filter((point) => !typeFilter || point.type === typeFilter)
  }, [activePlan, activeEntry, typeFilter])
  const types = [...new Set((activeEntry?.points || []).map((point) => displayStoredPointType(point.type)).filter(Boolean))]
  const pointTotal = plans.reduce((sum, plan) => (
    sum + readHistoricalCanvases(plan).entries.reduce((inner, entry) => inner + entry.pointCount, 0)
  ), 0)
  const markers = background ? rows.map((point) => ({ id: point.id, x: point.x, y: point.y, label: point.code })) : []

  function setView(next) {
    const updated = new URLSearchParams(params)
    updated.set('vue', next)
    setParams(updated, { replace: true })
  }

  const showRegister = view !== 'graphique'
  const showGraphic = view !== 'registre'

  return (
    <div className="-mx-[var(--app-main-px)] -mt-[var(--app-main-pt)] min-h-full bg-[#f3f6fb]">
      <header className="flex flex-wrap items-center gap-3 bg-nge px-3 py-2 text-white">
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-nge-yellow">Implantation</p>
          <h1 className="text-base font-semibold">Implantations</h1>
        </div>
        <div className="min-w-0 flex-1">
          <AffaireSelectControl {...affaireState} id="implantation-registre-affaire" tone="light" />
        </div>
      </header>

      <div className="flex flex-col gap-3 px-3 py-3">
        {!selected ? <p className="rounded-lg border border-dashed border-border bg-white px-4 py-6 text-sm text-text-muted">Choisissez une affaire pour consulter ses implantations.</p> : null}
        {plansQuery.isError ? <p className="text-sm text-red-700">La lecture des implantations a échoué.</p> : null}
        {selected ? (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <article className="rounded-xl border border-border bg-white px-4 py-3">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-text-muted">Plans associés</p>
                <p className="mt-1 text-[28px] font-black tabular-nums text-nge">{plans.length}</p>
              </article>
              <article className="rounded-xl border border-border bg-white px-4 py-3">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-text-muted">Points implantés</p>
                <p className="mt-1 text-[28px] font-black tabular-nums text-nge">{pointTotal}</p>
              </article>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {VIEWS.map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => setView(id)}
                  className={`rounded-full px-3 py-1 text-[13px] ${view === id ? 'bg-nge text-white' : 'border border-border bg-white text-text'}`}
                >
                  {label}
                </button>
              ))}
              {campagnes.length > 0 ? (
                <select value={campagne} onChange={(event) => setCampagne(event.target.value)} className="rounded-md border border-border bg-white px-2 py-1 text-[13px]" aria-label="Campagne">
                  <option value="">Toutes les campagnes</option>
                  {campagnes.map((item) => <option key={item} value={item}>{item}</option>)}
                </select>
              ) : null}
              {statuts.length > 0 ? (
                <select value={statut} onChange={(event) => setStatut(event.target.value)} className="rounded-md border border-border bg-white px-2 py-1 text-[13px]" aria-label="Statut">
                  <option value="">Tous les statuts</option>
                  {statuts.map((item) => <option key={item} value={item}>{item}</option>)}
                </select>
              ) : null}
              {types.length > 0 ? (
                <select value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)} className="rounded-md border border-border bg-white px-2 py-1 text-[13px]" aria-label="Type de point">
                  <option value="">Tous les types</option>
                  {types.map((item) => <option key={item} value={item}>{item}</option>)}
                </select>
              ) : null}
            </div>

            {visiblePlans.length === 0 ? <p className="rounded-lg border border-dashed border-border bg-white px-4 py-6 text-sm text-text-muted">Aucune implantation enregistrée pour cette affaire.</p> : null}

            {visiblePlans.length > 1 ? (
              <select
                value={activePlan ? String(activePlan.uid) : ''}
                onChange={(event) => {
                  setPlanUid(event.target.value)
                  setEntrySlot('')
                  setPointKey('')
                }}
                className="max-w-xl rounded-md border border-border bg-white px-2 py-1.5 text-sm"
                aria-label="Plan"
              >
                {visiblePlans.map((plan) => (
                  <option key={plan.uid} value={plan.uid}>{plan.reference || `Plan ${plan.uid}`}</option>
                ))}
              </select>
            ) : null}

            {activePlan ? (
              <article className="rounded-xl border border-border bg-white">
                <header className="flex flex-wrap items-start justify-between gap-2 border-b border-border px-4 py-3">
                  <div className="min-w-0">
                    <h2 className="truncate text-sm font-semibold text-text">{activePlan.reference || 'Plan sans référence'}</h2>
                    <p className="mt-0.5 text-[12px] text-text-muted">
                      {[activePlan.titre, activePlan.demande_reference ? `Demande ${activePlan.demande_reference}` : '', activePlan.intervention_reference ? `Intervention ${activePlan.intervention_reference}` : '', activePlan.campagne_reference ? `Campagne ${activePlan.campagne_reference}` : ''].filter(Boolean).join(' · ')}
                    </p>
                  </div>
                  <span className="rounded-full border border-amber-300 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-900">{history.provenanceLabel}</span>
                </header>

                {entries.length > 1 ? (
                  <div className="flex flex-wrap gap-1 border-b border-border px-4 py-2">
                    {entries.map((entry) => (
                      <button
                        key={entry.slot}
                        type="button"
                        onClick={() => {
                          setEntrySlot(entry.slot)
                          setPointKey('')
                        }}
                        className={`rounded-full px-2.5 py-1 text-[12px] ${activeEntry?.slot === entry.slot ? 'bg-[#e7eef8] font-semibold text-nge' : 'text-text-muted'}`}
                      >
                        {historicalEntryTitle(entry)}
                      </button>
                    ))}
                  </div>
                ) : null}

                <div className={showGraphic && showRegister ? 'grid gap-0 lg:grid-cols-[minmax(0,1fr)_minmax(320px,0.9fr)]' : ''}>
                  {showGraphic ? (
                    <div className="h-[480px] min-h-[320px] border-b border-border lg:border-b-0 lg:border-r">
                      {background ? (
                        <GraphicViewport
                          kind="image"
                          src={background}
                          markers={markers}
                          selectedMarkerId={pointKey}
                          onSelectMarker={setPointKey}
                          tool="pan"
                        />
                      ) : (
                        <p className="grid h-full place-items-center px-6 text-center text-sm text-text-muted">
                          Le fond d’origine n’est pas identifiable. Les positions restent dans le registre.
                        </p>
                      )}
                    </div>
                  ) : null}
                  {showRegister ? (
                    <div className="overflow-x-hidden">
                      {rows.length === 0 ? <p className="px-4 py-6 text-sm text-text-muted">Aucun point enregistré.</p> : (
                        <table className="w-full text-left text-[13px]">
                          <thead className="text-[11px] uppercase tracking-wide text-text-muted">
                            <tr>
                              <th className="px-4 py-2 font-semibold">Point</th>
                              <th className="px-3 py-2 font-semibold">Type</th>
                              <th className="px-3 py-2 font-semibold">X (%)</th>
                              <th className="px-3 py-2 font-semibold">Y (%)</th>
                              <th className="px-3 py-2 font-semibold">Fiabilité</th>
                            </tr>
                          </thead>
                          <tbody>
                            {rows.map((point) => (
                              <tr
                                key={point.id}
                                className={`cursor-pointer border-t border-[#eef1f6] ${pointKey === point.id ? 'bg-[#e7eef8]' : 'hover:bg-[#f8fafc]'}`}
                                onClick={() => setPointKey(point.id)}
                              >
                                <td className="px-4 py-2 font-semibold text-nge">{point.code}</td>
                                <td className="px-3 py-2">{point.type || 'Type non renseigné'}</td>
                                <td className="px-3 py-2 tabular-nums">{formatReadingNumber(point.x)}</td>
                                <td className="px-3 py-2 tabular-nums">{formatReadingNumber(point.y)}</td>
                                <td className="px-3 py-2 text-text-muted">Non renseignée</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      )}
                    </div>
                  ) : null}
                </div>

                <details className="border-t border-border px-4 py-2 text-[12px] text-text-muted">
                  <summary className="cursor-pointer font-medium text-text">Détails techniques</summary>
                  <ul className="mt-2 flex flex-col gap-2">
                    {(history?.entries || []).map((entry) => (
                      <li key={entry.slot}>
                        <p>{entry.technicalSlot}</p>
                        {entry.imagePath ? <p className="break-all">{entry.imagePath}</p> : <p>Fond non enregistré</p>}
                        {entry.points.map((point, index) => (
                          <p key={`${entry.slot}-${index}`}>{point.code || 'Sans code'} · x {String(point.x)} · y {String(point.y)}</p>
                        ))}
                        {entry.hasCalibration ? <p>Une ligne d’échelle est enregistrée.</p> : null}
                      </li>
                    ))}
                  </ul>
                </details>
              </article>
            ) : null}
          </>
        ) : null}
      </div>
    </div>
  )
}
