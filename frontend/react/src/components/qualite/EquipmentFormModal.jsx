import { useEffect, useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import Input, { Select, Textarea } from '@/components/ui/Input'
import Modal from '@/components/ui/Modal'
import { useLaboratoireCatalog } from '@/hooks/useLaboratoireCatalog'
import { qualiteApi } from '@/services/api'
import {
  EQUIPMENT_STATUSES,
  USAGE_SCOPES,
  buildEquipmentPayload,
  normalizeEquipmentStatus,
  resolveEquipmentProfile,
  technicalFieldsFor,
} from './metrologyUi'

const EMPTY = {
  code: '',
  label: '',
  equipment_type: '',
  usage_scope: 'Labo',
  labo_code: '',
  lieu: '',
  serial_number: '',
  supplier: '',
  manufacturer: '',
  model_name: '',
  warranty_end_date: '',
  purchase_date: '',
  status: 'En service',
  metrology_required: false,
  notes: '',
  domain: '',
  m_tare: '',
  volume_cm3: '',
  division: '',
  precision: '',
  capacite: '',
  sensibilite: '',
  facteur_k: '',
}

function Field({ label, children, full }) {
  return (
    <div className={full ? 'col-span-2 flex flex-col gap-1' : 'flex flex-col gap-1'}>
      <label className="text-[11px] font-medium text-text-muted">{label}</label>
      {children}
    </div>
  )
}

function Section({ title }) {
  return <div className="col-span-2 text-[10px] font-bold uppercase tracking-wide text-text-muted pt-2 border-t border-border">{title}</div>
}

export default function EquipmentFormModal({ open, equipment, defaultLabo = '', onClose, onSubmit, pending, error = '' }) {
  const [form, setForm] = useState(EMPTY)
  const { activeLabs, labLine } = useLaboratoireCatalog()
  const { data: catalog } = useQuery({
    queryKey: ['qualite-equipment-type-catalog'],
    queryFn: () => qualiteApi.equipment.typeCatalog(),
    enabled: open,
    staleTime: 60_000,
  })

  useEffect(() => {
    if (!open) return
    if (!equipment) {
      setForm({ ...EMPTY, labo_code: defaultLabo || '' })
      return
    }
    setForm({
      ...EMPTY,
      ...equipment,
      status: normalizeEquipmentStatus(equipment.status),
      equipment_type: equipment.equipment_type || '',
      usage_scope: equipment.usage_scope || '',
      labo_code: equipment.labo_code || '',
      metrology_required: Boolean(equipment.metrology_required),
      purchase_date: equipment.purchase_date || '',
      notes: equipment.notes || '',
    })
  }, [open, equipment, defaultLabo])

  const typeOptions = useMemo(() => {
    const values = new Set([...(catalog?.recognized || []), ...(catalog?.used || [])])
    const current = String(form.equipment_type || '').trim()
    if (current) values.add(current)
    return [...values].sort((a, b) => a.localeCompare(b, 'fr'))
  }, [catalog, form.equipment_type])

  const labOptions = useMemo(() => {
    const options = activeLabs.map((lab) => ({
      code: String(lab.code || '').trim().toUpperCase(),
      label: labLine(lab.code),
    })).filter((lab) => lab.code)
    const current = String(form.labo_code || '').trim().toUpperCase()
    if (current && !options.some((lab) => lab.code === current)) {
      options.unshift({ code: current, label: current })
    }
    return options
  }, [activeLabs, form.labo_code, labLine])

  function set(key, value) {
    setForm((current) => ({ ...current, [key]: value }))
  }

  const technical = technicalFieldsFor({ ...form, equipment_type: form.equipment_type })
  const profile = resolveEquipmentProfile(form)
  const showTechnical = profile !== 'generic' || technical.length > 0

  return (
    <Modal open={open} onClose={onClose} title={equipment ? 'Modifier le matériel' : 'Nouveau matériel'} size="xl">
      <div className="grid grid-cols-2 gap-3">
        <Section title="Identification" />
        <Field label="Code *"><Input value={form.code} onChange={(event) => set('code', event.target.value)} /></Field>
        <Field label="Désignation *"><Input value={form.label} onChange={(event) => set('label', event.target.value)} /></Field>
        <Field label="Type matériel">
          <Input
            value={form.equipment_type}
            list="equipment-type-options"
            onChange={(event) => set('equipment_type', event.target.value)}
            placeholder="Balance, étuve, tamis…"
          />
          <datalist id="equipment-type-options">
            {typeOptions.map((type) => <option key={type} value={type} />)}
          </datalist>
        </Field>
        <Field label="Usage">
          <Select value={form.usage_scope} onChange={(event) => set('usage_scope', event.target.value)} className="w-full">
            <option value="">—</option>
            {USAGE_SCOPES.map((scope) => <option key={scope}>{scope}</option>)}
          </Select>
        </Field>
        <Field label="Laboratoire">
          <Select value={form.labo_code} onChange={(event) => set('labo_code', event.target.value)} className="w-full" disabled={!!equipment}>
            <option value="">—</option>
            {labOptions.map((lab) => <option key={lab.code} value={lab.code}>{lab.label}</option>)}
          </Select>
          {equipment ? <span className="text-[10px] text-text-muted">Se modifie par un transfert.</span> : null}
        </Field>
        <Field label="Lieu"><Input value={form.lieu || ''} onChange={(event) => set('lieu', event.target.value)} /></Field>

        <Section title="Identification fabricant" />
        <Field label="N° série"><Input value={form.serial_number || ''} onChange={(event) => set('serial_number', event.target.value)} /></Field>
        <Field label="Constructeur"><Input value={form.manufacturer || ''} onChange={(event) => set('manufacturer', event.target.value)} /></Field>
        <Field label="Modèle"><Input value={form.model_name || ''} onChange={(event) => set('model_name', event.target.value)} /></Field>
        <Field label="Fournisseur"><Input value={form.supplier || ''} onChange={(event) => set('supplier', event.target.value)} /></Field>
        <Field label="Fin de garantie"><Input type="date" value={String(form.warranty_end_date || '').slice(0, 10)} onChange={(event) => set('warranty_end_date', event.target.value)} /></Field>
        <Field label="Date d'achat"><Input type="date" value={form.purchase_date || ''} onChange={(event) => set('purchase_date', event.target.value)} /></Field>

        <Section title="État" />
        <Field label="État matériel">
          <Select value={form.status} onChange={(event) => set('status', event.target.value)} className="w-full" disabled={!!equipment}>
            {EQUIPMENT_STATUSES.map((status) => <option key={status}>{status}</option>)}
          </Select>
          {equipment ? <span className="text-[10px] text-text-muted">Se modifie par la Vie du matériel.</span> : null}
        </Field>
        <Field label="Suivi métrologique">
          <Select
            value={form.metrology_required ? 'oui' : 'non'}
            onChange={(event) => set('metrology_required', event.target.value === 'oui')}
            className="w-full"
          >
            <option value="oui">Oui</option>
            <option value="non">Non</option>
          </Select>
        </Field>

        {showTechnical && (
          <>
            <Section title="Caractéristiques" />
            {technical.map(([key, label]) => (
              <Field key={key} label={label}>
                <Input
                  value={form[key] ?? ''}
                  onChange={(event) => set(key, event.target.value)}
                />
              </Field>
            ))}
          </>
        )}

        <Section title="Notes" />
        <Field label="Notes" full>
          <Textarea value={form.notes || ''} onChange={(event) => set('notes', event.target.value)} rows={3} />
        </Field>
      </div>
      {error ? <p className="text-xs text-danger pt-3">{error}</p> : null}
      <div className="flex justify-end gap-2 pt-4">
        <Button onClick={onClose}>Annuler</Button>
        <Button
          variant="primary"
          disabled={!String(form.code || '').trim() || !String(form.label || '').trim() || pending}
          onClick={() => onSubmit(buildEquipmentPayload(form, { creating: !equipment }))}
        >
          {pending ? '…' : 'Enregistrer'}
        </Button>
      </div>
    </Modal>
  )
}
