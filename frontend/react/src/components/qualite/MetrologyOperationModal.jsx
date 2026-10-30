import { useEffect, useState } from 'react'
import Button from '@/components/ui/Button'
import Input, { Select, Textarea } from '@/components/ui/Input'
import Modal from '@/components/ui/Modal'
import { CONTROL_RESULTS } from './metrologyUi'

function Field({ label, children }) {
  return (
    <div className="flex flex-col gap-1">
      <label className="text-[11px] font-medium text-text-muted">{label}</label>
      {children}
    </div>
  )
}

export default function MetrologyOperationModal({ open, plans = [], onClose, onSubmit, pending, error }) {
  const activePlans = plans.filter((plan) => plan.active)
  const [planId, setPlanId] = useState('')
  const [performedOn, setPerformedOn] = useState('')
  const [status, setStatus] = useState('Valide')
  const [reference, setReference] = useState('')
  const [provider, setProvider] = useState('')
  const [notes, setNotes] = useState('')
  const [validUntil, setValidUntil] = useState('')
  const [overrideReason, setOverrideReason] = useState('')
  const [dueTouched, setDueTouched] = useState(false)

  useEffect(() => {
    if (!open) return
    const first = plans.find((plan) => plan.active)
    setPlanId(first ? String(first.uid) : '')
    setPerformedOn('')
    setStatus('Valide')
    setReference(first?.reference || '')
    setProvider(first?.default_provider || '')
    setNotes('')
    setValidUntil('')
    setOverrideReason('')
    setDueTouched(false)
    // Réinitialise seulement à l'ouverture, pas à chaque rafraîchissement des règles.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  useEffect(() => {
    if (!open || planId) return
    const first = plans.find((plan) => plan.active)
    if (!first) return
    setPlanId(String(first.uid))
    setReference((current) => current || first.reference || '')
    setProvider((current) => current || first.default_provider || '')
  }, [open, planId, plans])

  const plan = activePlans.find((item) => String(item.uid) === String(planId)) || null

  function choosePlan(nextId) {
    const next = activePlans.find((item) => String(item.uid) === String(nextId))
    setPlanId(nextId)
    if (next) {
      setProvider(next.default_provider || '')
      setReference(next.reference || '')
    }
  }

  function submit() {
    if (!plan || !performedOn) return
    const payload = {
      metrology_plan_id: plan.uid,
      control_type: plan.control_type,
      status,
      performed_on: performedOn,
      reference: reference.trim() || null,
      provider: provider.trim() || null,
      notes: notes.trim() || null,
    }
    if (dueTouched && validUntil) {
      payload.valid_until = validUntil
      payload.override_reason = overrideReason.trim() || null
    }
    onSubmit(payload)
  }

  return (
    <Modal open={open} onClose={onClose} title="Nouvelle opération" size="lg">
      {activePlans.length === 0 ? (
        <p className="text-sm text-text-muted">Aucune règle active. Configurez d'abord le plan métrologique.</p>
      ) : (
        <div className="grid grid-cols-2 gap-3">
          <div className="col-span-2">
            <Field label="Règle métrologique">
              <Select value={planId} onChange={(event) => choosePlan(event.target.value)} className="w-full">
                {activePlans.map((item) => (
                  <option key={item.uid} value={item.uid}>
                    {item.control_type}
                    {item.mode ? ` · ${item.mode}` : ''}
                    {item.periodicity_months ? ` · ${item.periodicity_months} mois` : ''}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
          {plan && (
            <div className="col-span-2 rounded bg-bg border border-border px-3 py-2 text-xs text-text-muted">
              {plan.control_type}
              {plan.mode ? ` · ${plan.mode}` : ''}
              {plan.periodicity_months ? ` · périodicité ${plan.periodicity_months} mois` : ''}
              {plan.default_provider ? ` · ${plan.default_provider}` : ''}
              {plan.reference ? ` · ${plan.reference}` : ''}
            </div>
          )}
          <Field label="Date réalisée *">
            <Input type="date" value={performedOn} onChange={(event) => setPerformedOn(event.target.value)} />
          </Field>
          <Field label="Résultat">
            <Select value={status} onChange={(event) => setStatus(event.target.value)} className="w-full">
              {CONTROL_RESULTS.map((item) => <option key={item}>{item}</option>)}
            </Select>
          </Field>
          <Field label="Référence certificat">
            <Input value={reference} onChange={(event) => setReference(event.target.value)} />
          </Field>
          <Field label="Organisme / prestataire">
            <Input value={provider} onChange={(event) => setProvider(event.target.value)} />
          </Field>
          <Field label="Échéance">
            <Input
              type="date"
              value={validUntil}
              placeholder="Calculée à l'enregistrement"
              onChange={(event) => {
                setDueTouched(true)
                setValidUntil(event.target.value)
              }}
            />
          </Field>
          <p className="text-[11px] text-text-muted self-end">
            Laisser vide : l'échéance est calculée à partir de la périodicité de la règle.
          </p>
          {dueTouched && validUntil ? (
            <div className="col-span-2">
              <Field label="Motif de dérogation">
                <Textarea value={overrideReason} onChange={(event) => setOverrideReason(event.target.value)} rows={2} />
              </Field>
            </div>
          ) : null}
          <div className="col-span-2">
            <Field label="Notes">
              <Textarea value={notes} onChange={(event) => setNotes(event.target.value)} rows={2} />
            </Field>
          </div>
        </div>
      )}
      {error ? <p className="text-xs text-danger mt-3">{error}</p> : null}
      <div className="flex justify-end gap-2 pt-4">
        <Button onClick={onClose}>Annuler</Button>
        <Button variant="primary" disabled={!plan || !performedOn || pending} onClick={submit}>
          {pending ? '…' : 'Enregistrer'}
        </Button>
      </div>
    </Modal>
  )
}
