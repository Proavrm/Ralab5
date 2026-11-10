import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import Input, { Select, Textarea } from '@/components/ui/Input'
import Modal from '@/components/ui/Modal'
import { qualiteApi } from '@/services/api'
import MetrologyCheckDialog from './MetrologyCheckDialog'
import { stagedFrequencyLines } from './stagedFrequency'

const CONTROL_TYPES = ['Étalonnage', 'Vérification', 'Vérification interne', 'Vérification intermédiaire', 'Contrôle interne', 'Maintenance préventive']
const MODES = ['Interne', 'Externe', 'Mixte']

const EMPTY = {
  control_type: 'Étalonnage',
  periodicity_months: '',
  mode: '',
  reference: '',
  default_provider: '',
  intermediate_check: false,
  intermediate_description: '',
}

function Field({ label, children }) {
  return (
    <div className="flex flex-col gap-1">
      <label className="text-[11px] font-medium text-text-muted">{label}</label>
      {children}
    </div>
  )
}

function foldType(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
}

function sameApparatusFamily(ruleType, equipmentType) {
  const ruleName = foldType(ruleType)
  const typeName = foldType(equipmentType)
  if (!ruleName || !typeName) return false
  if (ruleName === typeName) return true
  const ruleHead = ruleName.split(' ')[0]
  const typeHead = typeName.split(' ')[0]
  if (!ruleHead || !typeHead || ruleHead.length < 4 || typeHead.length < 4) return false
  return ruleHead === typeHead || ruleHead.startsWith(typeHead) || typeHead.startsWith(ruleHead)
}

export default function MetrologyPlan({ equipmentId, equipmentType = '', suggestedType = '', history = [], initialSessionId = null }) {
  const qc = useQueryClient()
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(EMPTY)
  const [picking, setPicking] = useState(false)
  const [chosenId, setChosenId] = useState('')
  const [checkingPlan, setCheckingPlan] = useState(null)
  const [phasePlan, setPhasePlan] = useState(null)
  const [phaseChoice, setPhaseChoice] = useState('nominal')
  const [phaseReason, setPhaseReason] = useState('')
  const [phaseError, setPhaseError] = useState('')
  const [resumeId, setResumeId] = useState(initialSessionId)

  useEffect(() => {
    if (initialSessionId) setResumeId(initialSessionId)
  }, [initialSessionId])

  const { data: plans = [] } = useQuery({
    queryKey: ['qualite-metro-plans', equipmentId],
    queryFn: () => qualiteApi.metrologyPlans.list(equipmentId),
    enabled: !!equipmentId,
  })

  const { data: sessions = [] } = useQuery({
    queryKey: ['metrology-checks', equipmentId],
    queryFn: () => qualiteApi.metrologyChecks.list(equipmentId),
    enabled: !!equipmentId,
  })
  const openSessions = sessions.filter((item) => item.status === 'draft' || item.status === 'in_progress')

  const activePlans = plans.filter((plan) => plan.active)
  const inactivePlans = plans.filter((plan) => !plan.active)

  function refresh() {
    qc.invalidateQueries({ queryKey: ['qualite-metro-plans', equipmentId] })
    qc.invalidateQueries({ queryKey: ['qualite-metrology-status'] })
    qc.invalidateQueries({ queryKey: ['qualite-equipment'] })
  }

  const saveMut = useMutation({
    mutationFn: (payload) => (
      editing?.uid
        ? qualiteApi.metrologyPlans.update(editing.uid, payload)
        : qualiteApi.metrologyPlans.create(equipmentId, payload)
    ),
    onSuccess: () => {
      setEditing(null)
      refresh()
    },
  })

  const phaseMut = useMutation({
    mutationFn: () => qualiteApi.metrologyPlans.changePhase(phasePlan.uid, {
      phase: phaseChoice,
      reason: phaseReason.trim(),
    }),
    onSuccess: () => {
      setPhasePlan(null)
      setPhaseReason('')
      setPhaseError('')
      refresh()
    },
    onError: (error) => setPhaseError(error.message || 'Changement de phase impossible'),
  })

  const deactivateMut = useMutation({
    mutationFn: (planId) => qualiteApi.metrologyPlans.update(planId, { active: false }),
    onSuccess: refresh,
  })

  const deleteMut = useMutation({
    mutationFn: (planId) => qualiteApi.metrologyPlans.delete(planId),
    onSuccess: refresh,
    onError: (error) => window.alert(error.message || 'Suppression impossible'),
  })

  const { data: references = [] } = useQuery({
    queryKey: ['metrology-references', 'apply'],
    queryFn: () => qualiteApi.metrologyReferences.list({}),
  })

  const applyMut = useMutation({
    mutationFn: (referenceId) => qualiteApi.metrologyPlans.applyReference(equipmentId, referenceId),
    onSuccess: () => {
      setPicking(false)
      setChosenId('')
      refresh()
    },
    onError: (error) => window.alert(error.message || 'Application impossible'),
  })

  const matchType = equipmentType || suggestedType
  const preferred = references.filter((rule) => sameApparatusFamily(rule.equipment_type, matchType))
  const others = references.filter((rule) => !preferred.includes(rule))
  const chosen = references.find((rule) => String(rule.uid) === String(chosenId))

  function openCreate() {
    setForm(EMPTY)
    setEditing({})
  }

  function openEdit(plan) {
    setForm({
      control_type: plan.control_type || 'Étalonnage',
      periodicity_months: plan.periodicity_months ?? '',
      mode: plan.mode || '',
      reference: plan.reference || '',
      default_provider: plan.default_provider || '',
      intermediate_check: Boolean(plan.intermediate_check),
      intermediate_description: plan.intermediate_description || '',
    })
    setEditing(plan)
  }

  function historyCount(planId) {
    return history.filter((row) => Number(row.metrology_plan_id) === Number(planId)).length
  }

  function payloadFromForm() {
    return {
      control_type: form.control_type,
      periodicity_months: form.periodicity_months === '' ? null : Number(form.periodicity_months),
      mode: form.mode || null,
      reference: form.reference || null,
      default_provider: form.default_provider || null,
      intermediate_check: Boolean(form.intermediate_check),
      intermediate_description: form.intermediate_description || null,
      active: true,
    }
  }

  function askRemove(plan) {
    const linked = historyCount(plan.uid)
    if (linked > 0) {
      const ok = window.confirm(
        `Cette règle a ${linked} opération(s) dans l'historique. L'historique est conservé. Désactiver la règle ?`,
      )
      if (ok) deactivateMut.mutate(plan.uid)
      return
    }
    const ok = window.confirm(`Supprimer la règle « ${plan.control_type} » ? L'historique n'est pas concerné.`)
    if (ok) deleteMut.mutate(plan.uid)
  }

  return (
    <section id="fiche-plan" className="border-t border-border pt-4">
      <div className="flex items-center justify-between gap-2 mb-2">
        <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted">Plan métrologique</h3>
        <div className="flex gap-2">
          <Button size="sm" onClick={() => { setChosenId(''); setPicking(true) }}>
            {preferred.length > 0 ? `Référentiel (${preferred.length})` : 'Ajouter depuis le référentiel'}
          </Button>
          <Button size="sm" onClick={openCreate}>Ajouter une règle</Button>
        </div>
      </div>
      {activePlans.length === 0 ? (
        <p className="text-xs text-text-muted">Aucune règle active.</p>
      ) : (
        <div className="flex flex-col gap-2">
          {activePlans.map((plan) => (
            <div key={plan.uid} className="rounded border border-border px-3 py-2">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-sm font-semibold">{plan.control_type}</div>
                  <div className="text-xs text-text-muted mt-0.5">
                    {stagedFrequencyLines(plan) ? (
                      <span>
                        {stagedFrequencyLines(plan).cadence}
                        {plan.mode ? ` · ${plan.mode}` : ''}
                      </span>
                    ) : (
                      <>
                        {plan.frequency_text || (plan.periodicity_months ? `${plan.periodicity_months} mois` : 'Périodicité non définie')}
                        {plan.mode ? ` · ${plan.mode}` : ''}
                        {plan.needs_validation ? ' · À valider' : ''}
                      </>
                    )}
                  </div>
                  {stagedFrequencyLines(plan) ? (
                    <div className="text-xs text-text-muted mt-1">
                      <div>{stagedFrequencyLines(plan).source}</div>
                      <div>{stagedFrequencyLines(plan).phase}</div>
                      {stagedFrequencyLines(plan).hint ? <div>{stagedFrequencyLines(plan).hint}</div> : null}
                    </div>
                  ) : null}
                  <div className="text-xs mt-1">{plan.default_provider || 'Prestataire non indiqué'}</div>
                  <div className="text-xs text-text-muted">{plan.reference || plan.metrology_reference || plan.procedure_reference || 'Référence non indiquée'}</div>
                  {plan.emt ? <div className="text-xs text-text-muted">EMT : {plan.emt}</div> : null}
                  {plan.control_equipment_type ? <div className="text-xs text-text-muted">Moyen : {plan.control_equipment_type}</div> : null}
                  {plan.intermediate_check ? (
                    <div className="text-[11px] text-text-muted mt-1">
                      Vérification intermédiaire{plan.intermediate_description ? ` — ${plan.intermediate_description}` : ''}
                    </div>
                  ) : null}
                </div>
                <div className="flex flex-col items-end gap-1 shrink-0">
                  {/vérification|contrôle interne/i.test(plan.control_type) ? (
                    <button type="button" className="text-[11px] text-nge hover:underline" onClick={() => setCheckingPlan(plan)}>Réaliser la vérification</button>
                  ) : null}
                  {plan.frequency_mode === 'staged_calendar' ? (
                    <button
                      type="button"
                      className="text-[11px] text-nge hover:underline"
                      onClick={() => {
                        setPhasePlan(plan)
                        setPhaseChoice(plan.frequency_phase === 'initial' ? 'nominal' : 'initial')
                        setPhaseReason('')
                        setPhaseError('')
                      }}
                    >
                      Modifier la phase de périodicité
                    </button>
                  ) : null}
                  <button type="button" className="text-[11px] text-nge hover:underline" onClick={() => openEdit(plan)}>Modifier</button>
                  {historyCount(plan.uid) > 0 ? (
                    <button type="button" className="text-[11px] text-text-muted hover:underline" onClick={() => askRemove(plan)}>Désactiver</button>
                  ) : (
                    <button type="button" className="text-[11px] text-danger hover:underline" onClick={() => askRemove(plan)}>Supprimer</button>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
      {inactivePlans.length > 0 && (
        <div className="mt-3">
          <div className="text-[10px] uppercase tracking-wide text-text-muted mb-1">Règles inactives</div>
          {inactivePlans.map((plan) => (
            <div key={plan.uid} className="text-xs text-text-muted py-1 flex justify-between gap-2">
              <span>{plan.control_type} · {plan.periodicity_months ? `${plan.periodicity_months} mois` : 'sans périodicité'}</span>
              <button type="button" className="text-nge hover:underline" onClick={() => qualiteApi.metrologyPlans.update(plan.uid, { active: true }).then(refresh)}>
                Réactiver
              </button>
            </div>
          ))}
        </div>
      )}

      <Modal open={!!editing} onClose={() => setEditing(null)} title={editing?.uid ? 'Modifier la règle' : 'Nouvelle règle'} size="lg">
        <div className="grid grid-cols-2 gap-3">
          <Field label="Type de contrôle">
            <Select value={form.control_type} onChange={(event) => setForm({ ...form, control_type: event.target.value })} className="w-full">
              {CONTROL_TYPES.map((type) => <option key={type}>{type}</option>)}
            </Select>
          </Field>
          <Field label="Périodicité (mois)">
            <Input type="number" min="1" value={form.periodicity_months} onChange={(event) => setForm({ ...form, periodicity_months: event.target.value })} />
          </Field>
          <Field label="Mode">
            <Select value={form.mode} onChange={(event) => setForm({ ...form, mode: event.target.value })} className="w-full">
              <option value="">—</option>
              {MODES.map((mode) => <option key={mode}>{mode}</option>)}
            </Select>
          </Field>
          <Field label="Prestataire habituel">
            <Input value={form.default_provider} onChange={(event) => setForm({ ...form, default_provider: event.target.value })} />
          </Field>
          <div className="col-span-2">
            <Field label="Référence / procédure">
              <Input value={form.reference} onChange={(event) => setForm({ ...form, reference: event.target.value })} />
            </Field>
          </div>
          <label className="col-span-2 flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={Boolean(form.intermediate_check)}
              onChange={(event) => setForm({ ...form, intermediate_check: event.target.checked })}
            />
            Vérification intermédiaire
          </label>
          {form.intermediate_check && (
            <div className="col-span-2">
              <Field label="Description de la vérification intermédiaire">
                <Textarea value={form.intermediate_description} onChange={(event) => setForm({ ...form, intermediate_description: event.target.value })} />
              </Field>
            </div>
          )}
        </div>
        <div className="flex justify-end gap-2 pt-4">
          <Button onClick={() => setEditing(null)}>Annuler</Button>
          <Button variant="primary" disabled={!form.control_type || saveMut.isPending} onClick={() => saveMut.mutate(payloadFromForm())}>
            {saveMut.isPending ? '…' : 'Enregistrer'}
          </Button>
        </div>
      </Modal>

      {openSessions.length > 0 ? (
        <div className="mb-3 rounded border border-border px-3 py-2">
          <div className="text-[10px] uppercase tracking-wide text-text-muted mb-1">Vérifications en cours</div>
          {openSessions.map((item) => (
            <div key={item.uid} className="flex items-center justify-between gap-2 text-xs py-1">
              <span>{item.template_snapshot?.name || 'Vérification'} · {item.status === 'draft' ? 'Brouillon' : 'En cours'}</span>
              <button type="button" className="text-nge hover:underline" onClick={() => setResumeId(item.uid)}>Reprendre</button>
            </div>
          ))}
        </div>
      ) : null}

      <Modal open={!!phasePlan} onClose={() => setPhasePlan(null)} title="Modifier la phase de périodicité">
        <p className="text-xs text-text-muted mb-3">
          Le passage entre 12 et 24 mois est manuel. Il ne modifie pas les opérations historiques.
          La prochaine échéance calculée est revue selon la phase choisie.
        </p>
        <div className="flex flex-col gap-3">
          <Field label="Phase">
            <Select value={phaseChoice} onChange={(event) => setPhaseChoice(event.target.value)} className="w-full">
              <option value="initial">Initiale - 12 mois</option>
              <option value="nominal">Biennale - 24 mois</option>
            </Select>
          </Field>
          <Field label="Motif">
            <Textarea value={phaseReason} onChange={(event) => setPhaseReason(event.target.value)} />
          </Field>
          {phaseError ? <p className="text-xs text-danger">{phaseError}</p> : null}
        </div>
        <div className="flex justify-end gap-2 pt-4">
          <Button onClick={() => setPhasePlan(null)}>Annuler</Button>
          <Button
            variant="primary"
            disabled={!phaseReason.trim() || phaseChoice === phasePlan?.frequency_phase || phaseMut.isPending}
            onClick={() => phaseMut.mutate()}
          >
            {phaseMut.isPending ? '…' : 'Enregistrer'}
          </Button>
        </div>
      </Modal>

      <MetrologyCheckDialog
        open={!!checkingPlan || !!resumeId}
        onClose={() => { setCheckingPlan(null); setResumeId(null) }}
        equipmentId={equipmentId}
        plan={checkingPlan}
        sessionId={resumeId}
      />

      <Modal open={picking} onClose={() => setPicking(false)} title="Ajouter depuis le référentiel" size="lg">
        <p className="text-xs text-text-muted mb-3">
          La règle choisie est copiée dans le plan de cet équipement. Une modification ultérieure du référentiel ne change pas ce plan.
        </p>
        <Field label="Règle">
          <Select value={chosenId} onChange={(event) => setChosenId(event.target.value)} className="w-full">
            <option value="">Choisir…</option>
            {preferred.length > 0 && (
              <optgroup label={equipmentType || `Suggestion : ${suggestedType}`}>
                {preferred.map((rule) => (
                  <option key={rule.uid} value={rule.uid}>{rule.control_type} — {rule.frequency_text || 'fréquence non précisée'}</option>
                ))}
              </optgroup>
            )}
            <optgroup label="Autres types">
              {others.map((rule) => (
                <option key={rule.uid} value={rule.uid}>{rule.equipment_type} — {rule.control_type} — {rule.frequency_text || 'fréquence non précisée'}</option>
              ))}
            </optgroup>
          </Select>
        </Field>
        {chosen ? (
          <dl className="mt-3 grid grid-cols-[8rem_1fr] gap-x-2 gap-y-1 text-xs">
            <dt className="text-text-muted">Type contrôle</dt><dd>{chosen.control_type}</dd>
            <dt className="text-text-muted">Fréquence</dt><dd>{chosen.frequency_text || '—'}</dd>
            <dt className="text-text-muted">Mode</dt><dd>{chosen.mode || '—'}</dd>
            <dt className="text-text-muted">Références</dt>
            <dd>{[chosen.test_reference, chosen.metrology_reference, chosen.procedure_reference].filter(Boolean).join(' · ') || '—'}</dd>
            <dt className="text-text-muted">EMT</dt><dd>{chosen.emt || chosen.acceptance_criteria || '—'}</dd>
            <dt className="text-text-muted">Moyen</dt><dd>{chosen.control_equipment_type || '—'}</dd>
            <dt className="text-text-muted">Consignes</dt><dd>{chosen.usage_instructions || '—'}</dd>
          </dl>
        ) : null}
        <div className="flex justify-end gap-2 pt-4">
          <Button onClick={() => setPicking(false)}>Annuler</Button>
          <Button variant="primary" disabled={!chosen || applyMut.isPending} onClick={() => applyMut.mutate(chosen.uid)}>
            Appliquer
          </Button>
        </div>
      </Modal>
    </section>
  )
}
