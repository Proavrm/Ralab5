import { useEffect, useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import Input, { Select, Textarea } from '@/components/ui/Input'
import Modal from '@/components/ui/Modal'
import { useLaboratoireCatalog } from '@/hooks/useLaboratoireCatalog'
import { qualiteApi } from '@/services/api'
import { MIXED, changesFromDirty, fieldState, preservedStatus } from './equipmentBulk'
import {
  EQUIPMENT_STATUSES,
  USAGE_SCOPES,
  buildEquipmentPayload,
  normalizeEquipmentStatus,
  resolveEquipmentProfile,
  sharedTechnicalFields,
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
  commissioning_date: '',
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

const FIELD_KIND = {
  metrology_required: 'bool',
  purchase_date: 'date',
  commissioning_date: 'date',
  warranty_end_date: 'date',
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

function shownValue(form, mixed, dirty, key) {
  if (mixed.has(key) && !dirty.has(key)) return 'Valeurs différentes'
  return form[key] ?? ''
}

export default function EquipmentFormModal({
  open,
  equipment,
  items = null,
  hiddenCount = 0,
  defaultLabo = '',
  onClose,
  onSubmit,
  pending,
  error = '',
}) {
  const [form, setForm] = useState(EMPTY)
  const [ownerReason, setOwnerReason] = useState('')
  const [dirty, setDirty] = useState(() => new Set())
  const [mixed, setMixed] = useState(() => new Set())
  const [activeField, setActiveField] = useState('')
  const multiple = Array.isArray(items) && items.length > 0
  const { activeLabs, labLine } = useLaboratoireCatalog()
  const { data: catalog } = useQuery({
    queryKey: ['qualite-equipment-type-catalog'],
    queryFn: () => qualiteApi.equipment.typeCatalog(),
    enabled: open,
    staleTime: 60_000,
  })
  const lifeSheet = useQuery({
    queryKey: ['equipment-life-sheet', equipment?.uid],
    queryFn: () => qualiteApi.equipment.lifeSheet(equipment.uid),
    enabled: open && !multiple && !!equipment?.uid,
  })

  useEffect(() => {
    if (!open) return
    setDirty(new Set())
    setOwnerReason('')
    setActiveField('')
    if (multiple) {
      const next = { ...EMPTY }
      const mixedKeys = new Set()
      for (const key of Object.keys(EMPTY)) {
        const state = fieldState(items, key, FIELD_KIND[key] || 'text')
        if (state.mixed) mixedKeys.add(key)
        next[key] = state.value
      }
      if (!mixedKeys.has('status')) next.status = preservedStatus(next.status)
      setForm(next)
      setMixed(mixedKeys)
      return
    }
    setMixed(new Set())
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
      commissioning_date: '',
      notes: equipment.notes || '',
    })
  }, [open, equipment, items, multiple, defaultLabo])

  useEffect(() => {
    if (!open || multiple || !equipment || !lifeSheet.data) return
    const date = lifeSheet.data.commissioning_date || ''
    setForm((current) => {
      if (dirty.has('commissioning_date')) return current
      if ((current.commissioning_date || '') === date) return current
      return { ...current, commissioning_date: date }
    })
  }, [open, multiple, equipment, lifeSheet.data, dirty])

  const typeOptions = useMemo(() => {
    const values = new Set([...(catalog?.recognized || []), ...(catalog?.used || [])])
    const current = String(form.equipment_type || '').trim()
    if (current && current !== 'Valeurs différentes') values.add(current)
    return [...values].sort((a, b) => a.localeCompare(b, 'fr'))
  }, [catalog, form.equipment_type])

  const labOptions = useMemo(() => {
    const options = activeLabs.map((lab) => ({
      code: String(lab.code || '').trim().toUpperCase(),
      label: labLine(lab.code),
    })).filter((lab) => lab.code)
    const current = String(form.labo_code || '').trim().toUpperCase()
    if (current && current !== 'VALEURS DIFFÉRENTES' && !options.some((lab) => lab.code === current)) {
      options.unshift({ code: current, label: current })
    }
    return options
  }, [activeLabs, form.labo_code, labLine])

  function change(key, value) {
    setDirty((current) => new Set(current).add(key))
    setForm((current) => {
      const next = { ...current, [key]: value }
      if (!equipment && !multiple && key === 'purchase_date' && !dirty.has('commissioning_date')) {
        next.commissioning_date = value
      }
      return next
    })
  }

  function textProps(key, placeholder) {
    const showingMixed = mixed.has(key) && !dirty.has(key) && activeField !== key
    return {
      value: showingMixed ? 'Valeurs différentes' : (form[key] ?? ''),
      placeholder,
      className: showingMixed ? 'italic text-text-muted' : undefined,
      onFocus: () => {
        if (mixed.has(key) && !dirty.has(key)) setActiveField(key)
      },
      onBlur: () => setActiveField(''),
      onChange: (event) => change(key, event.target.value),
    }
  }

  const technical = multiple
    ? sharedTechnicalFields(items)
    : technicalFieldsFor({ ...form, equipment_type: form.equipment_type })
  const profile = resolveEquipmentProfile(form)
  const showTechnical = multiple ? technical.length > 0 : (profile !== 'generic' || technical.length > 0)
  const prepared = multiple ? changesFromDirty(form, dirty) : null
  const labelBlocked = multiple && dirty.has('label') && !String(form.label || '').trim()

  function submit() {
    if (multiple) {
      if (!prepared?.fields || prepared.error || !Object.keys(prepared.fields).length) return
      onSubmit(prepared.fields)
      return
    }
    onSubmit(buildEquipmentPayload(form, { creating: !equipment, ownerReason: ownerChanged ? ownerReason : '' }))
  }

  const statusChoices = [...EQUIPMENT_STATUSES]
  if (form.status && !statusChoices.includes(form.status)) statusChoices.unshift(form.status)
  const storedLab = String(equipment?.labo_code || '').trim().toUpperCase()
  const chosenLab = String(form.labo_code || '').trim().toUpperCase()
  const ownerChanged = !multiple && !!equipment && chosenLab !== storedLab
  const waitingCommission = !multiple && !!equipment && (lifeSheet.isLoading || lifeSheet.isError)

  return (
    <Modal open={open} onClose={onClose} title={multiple || equipment ? 'Modifier le matériel' : 'Nouveau matériel'} size="xl">
      <div className="grid grid-cols-2 gap-3">
        {multiple ? (
          <div className="col-span-2 text-xs">
            <div className="font-medium">{items.length} matériel{items.length > 1 ? 's' : ''} concerné{items.length > 1 ? 's' : ''}</div>
            <div className="mt-1 max-h-16 overflow-auto font-mono text-[11px]">{items.map((item) => item.code).join(', ')}</div>
            {hiddenCount > 0 ? (
              <p className="mt-1 text-text-muted">{hiddenCount} matériel{hiddenCount > 1 ? 's' : ''} masqué{hiddenCount > 1 ? 's' : ''} par les filtres, exclu{hiddenCount > 1 ? 's' : ''} de cette fiche.</p>
            ) : null}
          </div>
        ) : null}
        <Section title="Identification" />
        <Field label="Code *">
          <Input value={shownValue(form, mixed, dirty, 'code')} onChange={(event) => change('code', event.target.value)} disabled={multiple || !!equipment} />
        </Field>
        <Field label="Désignation *"><Input {...textProps('label')} disabled={false} /></Field>
        <Field label="Type matériel">
          <Input {...textProps('equipment_type', 'Balance, étuve, tamis…')} list="equipment-type-options" />
          <datalist id="equipment-type-options">
            {typeOptions.map((type) => <option key={type} value={type} />)}
          </datalist>
        </Field>
        <Field label="Usage">
          <Select
            value={mixed.has('usage_scope') && !dirty.has('usage_scope') ? MIXED : form.usage_scope}
            onChange={(event) => { if (event.target.value !== MIXED) change('usage_scope', event.target.value) }}
            className="w-full"
          >
            {mixed.has('usage_scope') && !dirty.has('usage_scope') ? <option value={MIXED}>Valeurs différentes</option> : null}
            <option value="">—</option>
            {USAGE_SCOPES.map((scope) => <option key={scope}>{scope}</option>)}
          </Select>
        </Field>
        <Field label="Domaine"><Input {...textProps('domain')} /></Field>
        <Field label="Laboratoire">
          <Select
            value={mixed.has('labo_code') ? MIXED : form.labo_code}
            onChange={(event) => change('labo_code', event.target.value)}
            className="w-full"
            disabled={multiple}
          >
            {mixed.has('labo_code') ? <option value={MIXED}>Valeurs différentes</option> : null}
            <option value="">—</option>
            {labOptions.map((lab) => <option key={lab.code} value={lab.code}>{lab.label}</option>)}
          </Select>
          {multiple ? <span className="text-[10px] text-text-muted">Se modifie par un transfert.</span> : null}
          {ownerChanged ? (
            <span className="text-[10px] text-text-muted">Correction administrative du laboratoire propriétaire. Pour un déplacement réel du matériel, utiliser la fonction Transférer.</span>
          ) : null}
        </Field>
        <Field label="Lieu">
          <Input value={shownValue(form, mixed, dirty, 'lieu')} onChange={(event) => change('lieu', event.target.value)} disabled={multiple} />
          {multiple ? <span className="text-[10px] text-text-muted">Hors modification collective.</span> : null}
        </Field>

        <Section title="Identification fabricant" />
        <Field label="N° série">
          <Input value={shownValue(form, mixed, dirty, 'serial_number')} disabled={multiple} onChange={(event) => change('serial_number', event.target.value)} />
        </Field>
        <Field label="Constructeur"><Input {...textProps('manufacturer')} /></Field>
        <Field label="Modèle"><Input {...textProps('model_name')} /></Field>
        <Field label="Fournisseur"><Input {...textProps('supplier')} /></Field>
        <Field label="Fin de garantie">
          <Input
            type={mixed.has('warranty_end_date') && !dirty.has('warranty_end_date') && activeField !== 'warranty_end_date' ? 'text' : 'date'}
            {...textProps('warranty_end_date')}
          />
        </Field>
        <Field label="Date d'achat">
          <Input
            type={mixed.has('purchase_date') && !dirty.has('purchase_date') && activeField !== 'purchase_date' ? 'text' : 'date'}
            {...textProps('purchase_date')}
          />
        </Field>
        <Field label="Date de mise en service">
          <Input
            type={mixed.has('commissioning_date') && !dirty.has('commissioning_date') && activeField !== 'commissioning_date' ? 'text' : 'date'}
            {...textProps('commissioning_date')}
            disabled={multiple}
          />
        </Field>
        {ownerChanged ? (
          <Field label="Justification *" full>
            <Textarea
              rows={2}
              value={ownerReason}
              onChange={(event) => setOwnerReason(event.target.value)}
              placeholder="Motif de la correction administrative"
            />
          </Field>
        ) : null}

        <Section title="État" />
        <Field label="État matériel">
          <Select
            value={mixed.has('status') ? MIXED : form.status}
            onChange={(event) => change('status', event.target.value)}
            className="w-full"
            disabled={multiple}
          >
            {mixed.has('status') ? <option value={MIXED}>Valeurs différentes</option> : null}
            {statusChoices.map((status) => <option key={status}>{status}</option>)}
          </Select>
          {multiple ? <span className="text-[10px] text-text-muted">Se modifie par la Vie du matériel.</span> : null}
        </Field>
        <Field label="Suivi métrologique">
          <Select
            value={mixed.has('metrology_required') && !dirty.has('metrology_required') ? MIXED : (form.metrology_required ? 'oui' : 'non')}
            onChange={(event) => {
              if (event.target.value === MIXED) return
              change('metrology_required', event.target.value === 'oui')
            }}
            className="w-full"
          >
            {mixed.has('metrology_required') && !dirty.has('metrology_required') ? <option value={MIXED}>Valeurs différentes</option> : null}
            <option value="oui">Oui</option>
            <option value="non">Non</option>
          </Select>
        </Field>

        {showTechnical && (
          <>
            <Section title="Caractéristiques" />
            {technical.map(([key, label]) => (
              <Field key={key} label={label}>
                <Input {...textProps(key)} />
              </Field>
            ))}
          </>
        )}

        <Section title="Notes" />
        <Field label="Notes" full>
          <Textarea {...textProps('notes')} rows={3} />
        </Field>
      </div>
      {error ? <p className="text-xs text-danger pt-3">{error}</p> : null}
      {prepared?.error ? <p className="text-xs text-danger pt-3">{prepared.error}</p> : null}
      <div className="flex justify-end gap-2 pt-4">
        <Button onClick={onClose}>Annuler</Button>
        <Button
          variant="primary"
          disabled={
            pending
            || waitingCommission
            || (ownerChanged && !ownerReason.trim())
            || (multiple
              ? (!dirty.size || labelBlocked || !prepared?.fields || !Object.keys(prepared.fields).length)
              : (!String(form.code || '').trim() || !String(form.label || '').trim()))
          }
          onClick={submit}
        >
          {pending ? '…' : 'Enregistrer'}
        </Button>
      </div>
    </Modal>
  )
}
