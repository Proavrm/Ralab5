import { useEffect, useState } from 'react'
import Button from '@/components/ui/Button'
import Input, { Select, Textarea } from '@/components/ui/Input'
import Modal from '@/components/ui/Modal'
import { operationPlanSignature } from './equipmentBulk'
import { CONTROL_RESULTS, DOCUMENT_KINDS } from './metrologyUi'

function Field({ label, children }) {
  return (
    <div className="flex flex-col gap-1">
      <label className="text-[11px] font-medium text-text-muted">{label}</label>
      {children}
    </div>
  )
}

function operationDay(value) {
  return String(value || '').slice(0, 10)
}

const EQUIPMENT_STATUS_CHOICES = ['En maintenance', 'Hors service', 'Réformé']

function initialEquipmentStatus(result, equipmentStatus) {
  if (result !== 'Non conforme') return ''
  return EQUIPMENT_STATUS_CHOICES.includes(equipmentStatus) ? equipmentStatus : ''
}

function EquipmentStatusLine({ value, onChange }) {
  return (
    <div className="col-span-2">
      <Field label="État du matériel">
        <Select value={value} onChange={(event) => onChange(event.target.value)} className="w-full">
          <option value="">Choisir…</option>
          {EQUIPMENT_STATUS_CHOICES.map((item) => <option key={item}>{item}</option>)}
        </Select>
      </Field>
    </div>
  )
}

export default function MetrologyOperationModal({ open, plans = [], operation = null, equipmentStatus = '', allowEquipmentStatus = true, certificateShared = false, onClose, onSubmit, pending, error }) {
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
  const [nextEquipmentStatus, setNextEquipmentStatus] = useState('')
  const [certificateFile, setCertificateFile] = useState(null)
  const [certificateInputKey, setCertificateInputKey] = useState(0)
  const [documentKind, setDocumentKind] = useState('certificat')

  useEffect(() => {
    if (!open) return
    if (operation) {
      setPlanId(operation.metrology_plan_id ? String(operation.metrology_plan_id) : '')
      setPerformedOn(operationDay(operation.performed_on))
      setStatus(operation.status || 'Valide')
      setReference(operation.reference || '')
      setProvider(operation.provider || '')
      setNotes(operation.notes || '')
      setValidUntil(operationDay(operation.valid_until))
      setOverrideReason(operation.override_reason || '')
      setDueTouched(false)
      setNextEquipmentStatus(initialEquipmentStatus(operation.status || 'Valide', equipmentStatus))
      setCertificateFile(null)
      setCertificateInputKey((key) => key + 1)
      setDocumentKind('certificat')
      return
    }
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
    setNextEquipmentStatus('')
    setCertificateFile(null)
    setCertificateInputKey((key) => key + 1)
    setDocumentKind('certificat')
    // Réinitialise seulement à l'ouverture, pas à chaque rafraîchissement des règles.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, operation?.uid])

  useEffect(() => {
    if (!open || operation || planId) return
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

  const controlType = operation?.control_type || plan?.control_type || ''
  const showEquipmentStatus = allowEquipmentStatus && controlType === 'Étalonnage' && status === 'Non conforme'

  function attachEquipmentStatus(payload) {
    if (!showEquipmentStatus || !nextEquipmentStatus || nextEquipmentStatus === equipmentStatus) return payload
    return { ...payload, equipment_status: nextEquipmentStatus }
  }

  function chooseResult(next) {
    setStatus(next)
    setNextEquipmentStatus(initialEquipmentStatus(next, equipmentStatus))
  }

  function submit() {
    if (!performedOn) return
    if (showEquipmentStatus && !nextEquipmentStatus) return
    if (operation) {
      const payload = {
        status,
        performed_on: performedOn,
        reference: reference.trim() || null,
        provider: provider.trim() || null,
        notes: notes.trim() || null,
      }
      const originalDue = operationDay(operation.valid_until)
      if (!validUntil) {
        payload.valid_until = null
        payload.override_reason = null
      } else if (dueTouched && validUntil !== originalDue) {
        payload.valid_until = validUntil
        payload.override_reason = overrideReason.trim() || null
      }
      onSubmit(attachEquipmentStatus(payload))
      return
    }
    if (!plan || !certificateFile) return
    const payload = {
      metrology_plan_id: plan.uid,
      control_type: plan.control_type,
      plan_signature: plan.plan_signature || operationPlanSignature(plan),
      document_kind: documentKind,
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
    if (certificateFile) payload.certificateFile = certificateFile
    onSubmit(attachEquipmentStatus(payload))
  }

  const resultOptions = CONTROL_RESULTS.includes(status) ? CONTROL_RESULTS : [status, ...CONTROL_RESULTS]

  return (
    <Modal open={open} onClose={onClose} title={operation ? "Modifier l'étalonnage" : 'Nouvelle opération'} size="lg">
      {operation ? (
        <div className="grid grid-cols-2 gap-3">
          <div className="col-span-2 rounded bg-bg border border-border px-3 py-2 text-xs text-text-muted">
            {operation.control_type || 'Étalonnage'}
          </div>
          <Field label="Date réalisée *">
            <Input type="date" value={performedOn} onChange={(event) => setPerformedOn(event.target.value)} />
          </Field>
          <Field label="Résultat">
            <Select
              value={status}
              onChange={(event) => chooseResult(event.target.value)}
              className="w-full"
            >
              {resultOptions.map((item) => <option key={item}>{item}</option>)}
            </Select>
          </Field>
          {showEquipmentStatus ? (
            <EquipmentStatusLine value={nextEquipmentStatus} onChange={setNextEquipmentStatus} />
          ) : null}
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
              onChange={(event) => {
                setDueTouched(true)
                setValidUntil(event.target.value)
              }}
            />
          </Field>
          <p className="text-[11px] text-text-muted self-end">
            Laisser vide : l'échéance est calculée à partir de la périodicité. Une date saisie la remplace.
          </p>
          {dueTouched && validUntil !== operationDay(operation.valid_until) ? (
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
      ) : activePlans.length === 0 ? (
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
                    {item.periodicity_months ? ` · ${item.periodicity_months} mois` : (item.frequency_text ? ` · ${item.frequency_text}` : '')}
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
            <Select
              value={status}
              onChange={(event) => chooseResult(event.target.value)}
              className="w-full"
            >
              {CONTROL_RESULTS.map((item) => <option key={item}>{item}</option>)}
            </Select>
          </Field>
          {showEquipmentStatus ? (
            <EquipmentStatusLine value={nextEquipmentStatus} onChange={setNextEquipmentStatus} />
          ) : null}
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
          <div className="col-span-2">
            <Field label="Document justificatif">
              <Select value={documentKind} onChange={(event) => setDocumentKind(event.target.value)} className="w-full">
                {DOCUMENT_KINDS.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
              </Select>
              <input
                key={certificateInputKey}
                type="file"
                accept=".pdf,.png,.jpg,.jpeg,.webp,application/pdf,image/*"
                className="mt-1 text-xs"
                onChange={(event) => setCertificateFile(event.target.files?.[0] || null)}
              />
              {certificateFile ? (
                <button
                  type="button"
                  className="mt-1 self-start text-[11px] text-text-muted hover:underline"
                  onClick={() => {
                    setCertificateFile(null)
                    setCertificateInputKey((key) => key + 1)
                  }}
                >
                  Retirer le fichier
                </button>
              ) : null}
            </Field>
            <p className="text-[11px] text-text-muted mt-1">{certificateShared ? 'Obligatoire. Le même fichier est associé à l’opération de chaque matériel.' : 'Obligatoire.'}</p>
          </div>
        </div>
      )}
      {error ? <p className="text-xs text-danger mt-3">{error}</p> : null}
      <div className="flex justify-end gap-2 pt-4">
        <Button onClick={onClose}>Annuler</Button>
        <Button variant="primary" disabled={!performedOn || (!operation && (!plan || !certificateFile)) || (showEquipmentStatus && !nextEquipmentStatus) || pending} onClick={submit}>
          {pending ? '…' : 'Enregistrer'}
        </Button>
      </div>
    </Modal>
  )
}
