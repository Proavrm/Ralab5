import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import { Select } from '@/components/ui/Input'
import { useLaboratoireCatalog } from '@/hooks/useLaboratoireCatalog'
import { qualiteApi } from '@/services/api'
import { formatDate } from '@/lib/utils'
import EquipmentLifeSections, { EquipmentLifeFolded } from './EquipmentLifeMock'
import EquipmentLifeSheet from './EquipmentLifeSheet'
import MetrologyHistory from './MetrologyHistory'
import MetrologyOperationModal from './MetrologyOperationModal'
import MetrologyPlan from './MetrologyPlan'
import { stagedFrequencyLines } from './stagedFrequency'
import {
  EQUIPMENT_STATUSES,
  EquipmentStatusBadge,
  SituationBadge,
  formatDays,
  formatDue,
  technicalFieldsFor,
  worstStatusRow,
} from './metrologyUi'

function Line({ label, value }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-[10px] text-text-muted">{label}</span>
      <span className={`text-[13px] ${value ? 'font-medium' : 'text-text-muted italic font-normal'}`}>{value || '—'}</span>
    </div>
  )
}

export default function EquipmentDrawer({ equipmentId, focus = 'identite', sessionId = null, onClose, onEdit }) {
  const qc = useQueryClient()
  const { activeLabs, labLine } = useLaboratoireCatalog()
  const [operationOpen, setOperationOpen] = useState(false)
  const [operationError, setOperationError] = useState('')
  const [actionError, setActionError] = useState('')
  const [labChoice, setLabChoice] = useState('')
  const [lifeOpen, setLifeOpen] = useState(false)

  const { data: equipment } = useQuery({
    queryKey: ['qualite-equipment', 'fiche', equipmentId],
    queryFn: () => qualiteApi.equipment.get(equipmentId),
    enabled: !!equipmentId,
  })
  const historyQuery = useQuery({
    queryKey: ['qualite-metro-eq', equipmentId],
    queryFn: () => qualiteApi.metrology.forEquipment(equipmentId),
    enabled: !!equipmentId,
  })
  const history = historyQuery.data || []
  const { data: plans = [] } = useQuery({
    queryKey: ['qualite-metro-plans', equipmentId],
    queryFn: () => qualiteApi.metrologyPlans.list(equipmentId),
    enabled: !!equipmentId,
  })
  const { data: suggestions = [] } = useQuery({
    queryKey: ['qualite-equipment-type-suggestions'],
    queryFn: () => qualiteApi.equipment.typeSuggestions(),
    enabled: !!equipmentId,
    staleTime: 60_000,
  })
  const suggestion = suggestions.find((item) => Number(item.equipment_id) === Number(equipmentId))?.suggested_type || ''

  const statusQuery = useQuery({
    queryKey: ['qualite-metrology-status', 'fiche', equipmentId],
    queryFn: () => qualiteApi.metrology.status({
      equipment_id: equipmentId,
      include_inactive: true,
      include_not_applicable: true,
    }),
    enabled: !!equipmentId,
    select: (rows) => (rows || []).filter((row) => Number(row.equipment_id) === Number(equipmentId)),
  })
  const statusRows = statusQuery.data || []

  useEffect(() => {
    setLifeOpen(false)
  }, [equipmentId])

  useEffect(() => {
    if (!equipmentId || focus !== 'metrologie') return
    const node = document.getElementById('fiche-metrologie')
    const scroller = node?.closest('[data-fiche-scroll]')
    if (!node || !scroller) return
    const top = node.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop
    scroller.scrollTop = Math.max(0, top - 8)
  }, [equipmentId, focus, equipment, statusRows.length, plans.length])

  const createOp = useMutation({
    mutationFn: async (payload) => {
      const nextStatus = payload.equipment_status
      const operation = { ...payload }
      delete operation.equipment_status
      if (nextStatus) await qualiteApi.equipment.update(equipmentId, { status: nextStatus })
      return qualiteApi.metrology.create(equipmentId, operation)
    },
    onSuccess: () => {
      setOperationOpen(false)
      setOperationError('')
      qc.invalidateQueries({ queryKey: ['qualite-metro-eq', equipmentId] })
      qc.invalidateQueries({ queryKey: ['qualite-metrology-status'] })
      qc.invalidateQueries({ queryKey: ['qualite-equipment'] })
      qc.invalidateQueries({ queryKey: ['qualite-stats'] })
    },
    onError: (error) => setOperationError(error.message || 'Enregistrement impossible'),
  })

  const deleteEquipment = useMutation({
    mutationFn: () => qualiteApi.equipment.delete(equipmentId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['qualite-equipment'] })
      qc.invalidateQueries({ queryKey: ['qualite-metrology-status'] })
      qc.invalidateQueries({ queryKey: ['qualite-stats'] })
      onClose()
    },
    onError: (error) => setActionError(error.message || 'Suppression impossible'),
  })

  function refreshEquipment() {
    qc.invalidateQueries({ queryKey: ['qualite-equipment'] })
    qc.invalidateQueries({ queryKey: ['qualite-equipment-type-suggestions'] })
    qc.invalidateQueries({ queryKey: ['qualite-equipment-type-catalog'] })
    qc.invalidateQueries({ queryKey: ['qualite-metrology-status'] })
    qc.invalidateQueries({ queryKey: ['qualite-stats'] })
  }

  const patchEquipment = useMutation({
    mutationFn: (payload) => qualiteApi.equipment.update(equipmentId, payload),
    onSuccess: () => {
      setActionError('')
      refreshEquipment()
    },
    onError: (error) => setActionError(error.message || 'Mise à jour impossible'),
  })
  const applySuggestion = useMutation({
    mutationFn: () => qualiteApi.equipment.applyTypeSuggestions([equipmentId]),
    onSuccess: () => {
      setActionError('')
      refreshEquipment()
    },
    onError: (error) => setActionError(error.message || 'Application impossible'),
  })

  if (!equipmentId) return null

  const activeRules = statusRows.filter((row) => row.plan_id)
  const headline = worstStatusRow(statusRows)
  const { data: usability } = useQuery({
    queryKey: ['equipment-usability', equipmentId],
    queryFn: () => qualiteApi.equipment.usability(equipmentId),
    enabled: !!equipmentId,
  })
  const needsPlan = statusRows.some((row) => row.metrology_situation === 'Plan à configurer')
  const technical = equipment ? technicalFieldsFor(equipment) : []
  const planById = new Map(plans.map((plan) => [plan.uid, plan]))

  function removeEquipment() {
    const ok = window.confirm(
      `Supprimer ${equipment?.code || 'cet équipement'} ? Cette action n'est possible que s'il n'a aucune donnée liée.`,
    )
    if (ok) deleteEquipment.mutate()
  }

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <button type="button" className="absolute inset-0 bg-black/30" aria-label="Fermer la fiche" onClick={onClose} />
      <aside className="relative h-full w-[min(640px,100vw)] bg-surface border-l border-border shadow-xl flex flex-col">
        <div className="flex items-start justify-between gap-3 px-5 py-4 border-b border-border shrink-0">
          <div>
            <div className="font-mono font-bold text-nge">{equipment?.code || '…'}</div>
            <div className="text-base font-semibold">{equipment?.label}</div>
            <div className="flex flex-wrap gap-1.5 mt-2">
              <EquipmentStatusBadge status={equipment?.status} />
              <SituationBadge situation={headline?.metrology_situation} />
              {usability?.verdict ? (
                <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium ${usability.verdict === 'Non utilisable' ? 'bg-[#fdecec] text-danger' : usability.verdict === 'Utilisable avec avertissement' ? 'bg-[#fff6e8] text-[#854f0b]' : 'bg-[#e7f6ee] text-[#0f6b3c]'}`}>
                  {usability.verdict}
                </span>
              ) : null}
            </div>
            <button type="button" className="mt-2 text-[11px] text-nge hover:underline" onClick={() => setLifeOpen(true)}>
              Voir la fiche de vie
            </button>
            {(usability?.blocking_reasons || []).length ? (
              <div className="mt-1 flex flex-col gap-0.5">
                {usability.blocking_reasons.map((reason) => (
                  <div key={reason} className="text-[11px] text-text-muted">{reason}</div>
                ))}
              </div>
            ) : usability?.warnings?.[0] ? (
              <div className="text-[11px] mt-1 text-text-muted">{usability.warnings[0]}</div>
            ) : null}
          </div>
          <button type="button" onClick={onClose} className="text-text-muted hover:text-text text-xl leading-none">×</button>
        </div>

        <div data-fiche-scroll className="flex-1 overflow-y-auto px-5 py-4 flex flex-col gap-4">
          <section>
            <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted mb-2">Identité</h3>
            <div className="grid grid-cols-2 gap-3">
              <Line label="Code" value={equipment?.code} />
              <Line label="Désignation" value={equipment?.label} />
              <div className="flex flex-col gap-0.5">
                <span className="text-[10px] text-text-muted">Type matériel</span>
                {equipment?.equipment_type ? (
                  <span className="text-[13px] font-medium">{equipment.equipment_type}</span>
                ) : (
                  <div>
                    <span className="text-[13px] font-medium text-text-muted">Type à qualifier</span>
                    {suggestion ? (
                      <button
                        type="button"
                        className="block text-[11px] text-nge hover:underline text-left"
                        onClick={() => applySuggestion.mutate()}
                      >
                        Suggestion : {suggestion} — Appliquer
                      </button>
                    ) : null}
                  </div>
                )}
              </div>
              <Line label="Usage" value={equipment?.usage_scope} />
              <div className="flex flex-col gap-0.5">
                <span className="text-[10px] text-text-muted">Laboratoire</span>
                {equipment?.labo_code ? (
                  <span className="text-[13px] font-medium">{labLine(equipment.labo_code)}</span>
                ) : (
                  <div className="flex flex-col gap-1">
                    <span className="text-[13px] font-medium text-[#854f0b]">Laboratoire à renseigner</span>
                    <div className="flex items-center gap-1">
                      <Select value={labChoice} onChange={(event) => setLabChoice(event.target.value)} className="text-xs py-1">
                        <option value="">—</option>
                        {activeLabs.map((lab) => (
                          <option key={lab.code} value={String(lab.code || '').toUpperCase()}>{labLine(lab.code)}</option>
                        ))}
                      </Select>
                      <button
                        type="button"
                        className="text-[11px] text-nge hover:underline"
                        disabled={!labChoice}
                        onClick={() => patchEquipment.mutate({ labo_code: labChoice })}
                      >
                        Appliquer
                      </button>
                    </div>
                  </div>
                )}
              </div>
              <Line label="Lieu" value={equipment?.lieu} />
              <Line label="N° série" value={equipment?.serial_number} />
              <Line label="Fournisseur" value={equipment?.supplier} />
              <Line label="Date d'achat" value={formatDate(equipment?.purchase_date)} />
              <Line label="État matériel" value={equipment?.status} />
            </div>
          </section>

          {technical.length > 0 && (
            <section className="border-t border-border pt-4">
              <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted mb-2">Caractéristiques techniques</h3>
              <div className="grid grid-cols-2 gap-3">
                {technical.map(([key, label]) => (
                  <Line key={key} label={label} value={equipment?.[key] != null && equipment[key] !== '' ? String(equipment[key]) : ''} />
                ))}
              </div>
            </section>
          )}

          <section id="fiche-metrologie" className="border-t border-border pt-4">
            <div className="flex items-center justify-between gap-2 mb-2">
              <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted">Situation métrologique</h3>
              {equipment?.metrology_required ? (
                <Button size="sm" variant="primary" onClick={() => { setOperationError(''); setOperationOpen(true) }}>
                  + Nouvelle opération
                </Button>
              ) : null}
            </div>
            {!statusQuery.isLoading && !equipment?.metrology_required && activeRules.length === 0 && !needsPlan ? (
              <p className="text-sm text-text-muted">Suivi métrologique non demandé.</p>
            ) : null}
            {needsPlan && (
              <div className="rounded border border-[#f0d9a6] bg-[#faeeda] px-3 py-3">
                <div className="text-sm font-semibold text-[#854f0b]">Plan métrologique à configurer</div>
                <p className="text-xs text-[#854f0b] mt-1">Cet équipement est soumis au suivi, sans règle active. Il n'est pas conforme.</p>
                <Button size="sm" className="mt-2" onClick={() => document.getElementById('fiche-plan')?.scrollIntoView({ block: 'start' })}>
                  Configurer le plan
                </Button>
              </div>
            )}
            {activeRules.length > 0 && (
              <div className="flex flex-col gap-2">
                {activeRules.map((row) => {
                  const plan = planById.get(row.plan_id)
                  return (
                  <div key={row.plan_id} className="rounded border border-border px-3 py-2">
                    <div className="flex items-center justify-between gap-2">
                      <div className="text-sm font-semibold">{row.control_type}</div>
                      <SituationBadge situation={row.metrology_situation} />
                    </div>
                    <div className="text-xs mt-1">Dernier : {formatDue(row.last_performed_on)}</div>
                    <div className="text-xs">Prochain : {formatDue(row.last_valid_until)}{row.due_origin === 'source' ? ' · échéance source' : ''}</div>
                    <div className="text-xs text-text-muted">
                      {stagedFrequencyLines(plan) ? (
                        <span>
                          {stagedFrequencyLines(plan).cadence}
                          {' · '}
                          {stagedFrequencyLines(plan).source}
                          {' · '}
                          {stagedFrequencyLines(plan).phase}
                          {stagedFrequencyLines(plan).hint ? ` · ${stagedFrequencyLines(plan).hint}` : ''}
                        </span>
                      ) : (
                        <span>
                          {row.periodicity_months ? `Périodicité : ${row.periodicity_months} mois` : 'Périodicité non définie'}
                        </span>
                      )}
                      {row.mode ? ` · ${row.mode}` : ''}
                      {` · ${formatDays(row.days_until_due)}`}
                    </div>
                    <div className="text-xs text-text-muted">
                      {plan?.default_provider || 'Prestataire habituel non indiqué'}
                      {row.plan_reference ? ` · ${row.plan_reference}` : ''}
                    </div>
                  </div>
                  )
                })}
              </div>
            )}
          </section>

          <MetrologyPlan equipmentId={equipmentId} equipmentType={equipment?.equipment_type || ''} suggestedType={suggestion} history={history} initialSessionId={sessionId} />
          <MetrologyHistory equipmentId={equipmentId} equipment={equipment} operations={history} />
          <EquipmentLifeSections
            ownerLabel={equipment?.labo_code ? labLine(equipment.labo_code) : ''}
            equipmentStatus={equipment?.status || ''}
          />
          {equipment?.notes ? (
            <section className="border-t border-border pt-4">
              <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted mb-1">Notes</h3>
              <p className="text-sm whitespace-pre-wrap">{equipment.notes}</p>
            </section>
          ) : null}
          <EquipmentLifeFolded />
        </div>

        <div className="px-5 py-3 border-t border-border shrink-0 flex flex-col gap-2">
          {actionError ? <p className="text-xs text-danger">{actionError}</p> : null}
          <div className="flex gap-2 flex-wrap">
            <Button size="sm" onClick={() => onEdit(equipment)}>Modifier</Button>
            {historyQuery.isSuccess && history.length > 0 ? (
              EQUIPMENT_STATUSES.filter((status) => ['Hors service', 'Réformé', 'Non utilisé', 'Archivé'].includes(status)).map((status) => (
                <Button
                  key={status}
                  size="sm"
                  disabled={patchEquipment.isPending}
                  onClick={() => patchEquipment.mutate({ status: status === 'Archivé' ? 'Archivé' : status })}
                >
                  {status === 'Archivé' ? 'Archiver le matériel' : status}
                </Button>
              ))
            ) : historyQuery.isSuccess ? (
              <Button size="sm" variant="danger" onClick={removeEquipment}>Supprimer</Button>
            ) : null}
          </div>
          {history.length > 0 ? (
            <p className="text-[11px] text-text-muted">
              Historique conservé. La suppression physique est refusée tant que des opérations, certificats ou règles utilisées existent.
            </p>
          ) : null}
        </div>
      </aside>
      {lifeOpen ? (
        <EquipmentLifeSheet
          equipment={equipment}
          ownerLabel={equipment?.labo_code ? labLine(equipment.labo_code) : ''}
          technical={technical}
          statusRows={statusRows}
          history={history}
          onClose={() => setLifeOpen(false)}
        />
      ) : null}
      <MetrologyOperationModal
        open={operationOpen}
        plans={plans}
        equipmentStatus={equipment?.status || ''}
        pending={createOp.isPending}
        error={operationError}
        onClose={() => setOperationOpen(false)}
        onSubmit={(payload) => createOp.mutate(payload)}
      />
    </div>
  )
}
