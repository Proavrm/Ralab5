import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import Input, { Select, Textarea } from '@/components/ui/Input'
import Modal from '@/components/ui/Modal'
import { qualiteApi } from '@/services/api'

const CONTROL_TYPES = [
  'Étalonnage',
  'Vérification',
  'Vérification interne',
  'Vérification intermédiaire',
  'Contrôle interne',
  'Maintenance préventive',
]
const MODES = ['Interne', 'Externe', 'Mixte']
const FREQUENCY_LABELS = {
  calendar: 'échéance calendaire',
  count_per_period: 'nombre de contrôles par période',
  before_use: 'avant utilisation',
  event: 'sur événement',
  combined: 'fréquence combinée',
  manual: 'à interpréter',
  staged_calendar: 'fréquence évolutive',
}

const EMPTY = {
  equipment_type: '',
  control_type: 'Étalonnage',
  mode: '',
  frequency_text: '',
  test_reference: '',
  metrology_reference: '',
  procedure_reference: '',
  acceptance_criteria: '',
  emt: '',
  control_method: '',
  control_equipment_type: '',
  usage_instructions: '',
}

function Field({ label, children }) {
  return (
    <div className="flex flex-col gap-1">
      <label className="text-[11px] font-medium text-text-muted">{label}</label>
      {children}
    </div>
  )
}

function referencesOf(rule) {
  return [rule.test_reference, rule.metrology_reference, rule.procedure_reference].filter(Boolean).join(' · ') || '—'
}

export default function MetrologyReferencePanel() {
  const qc = useQueryClient()
  const [search, setSearch] = useState('')
  const [equipmentType, setEquipmentType] = useState('')
  const [controlType, setControlType] = useState('')
  const [mode, setMode] = useState('')
  const [onlyReview, setOnlyReview] = useState(false)
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(EMPTY)
  const [parsed, setParsed] = useState(null)
  const [preview, setPreview] = useState(null)
  const [error, setError] = useState('')

  const { data: rules = [], isLoading } = useQuery({
    queryKey: ['metrology-references'],
    queryFn: () => qualiteApi.metrologyReferences.list({ include_inactive: true }),
  })

  const types = useMemo(
    () => [...new Set(rules.map((rule) => rule.equipment_type).filter(Boolean))].sort(),
    [rules],
  )

  const visible = rules.filter((rule) => {
    if (equipmentType && rule.equipment_type !== equipmentType) return false
    if (controlType && rule.control_type !== controlType) return false
    if (mode && rule.mode !== mode) return false
    if (onlyReview && !rule.needs_validation) return false
    const blob = [
      rule.equipment_type, rule.control_type, rule.mode, rule.frequency_text,
      rule.emt, rule.control_equipment_type, rule.test_reference,
      rule.metrology_reference, rule.procedure_reference,
    ].join(' ').toLowerCase()
    return !search.trim() || blob.includes(search.trim().toLowerCase())
  })

  function refresh() {
    qc.invalidateQueries({ queryKey: ['metrology-references'] })
  }

  const saveMut = useMutation({
    mutationFn: (payload) => (
      editing?.uid
        ? qualiteApi.metrologyReferences.update(editing.uid, payload)
        : qualiteApi.metrologyReferences.create(payload)
    ),
    onSuccess: () => {
      setEditing(null)
      setError('')
      refresh()
    },
    onError: (err) => setError(err.message || 'Enregistrement impossible'),
  })

  const deactivateMut = useMutation({
    mutationFn: (id) => qualiteApi.metrologyReferences.deactivate(id),
    onSuccess: refresh,
    onError: (err) => setError(err.message || 'Désactivation impossible'),
  })

  const importMut = useMutation({
    mutationFn: (file) => qualiteApi.metrologyReferences.previewImport(file),
    onSuccess: (data) => {
      setPreview(data)
      setError('')
    },
    onError: (err) => setError(err.message || 'Analyse impossible'),
  })

  function openCreate() {
    setForm(EMPTY)
    setParsed(null)
    setError('')
    setEditing({})
  }

  function openEdit(rule) {
    setForm({
      equipment_type: rule.equipment_type || '',
      control_type: rule.control_type || 'Étalonnage',
      mode: rule.mode || '',
      frequency_text: rule.frequency_text || '',
      test_reference: rule.test_reference || '',
      metrology_reference: rule.metrology_reference || '',
      procedure_reference: rule.procedure_reference || '',
      acceptance_criteria: rule.acceptance_criteria || '',
      emt: rule.emt || '',
      control_method: rule.control_method || '',
      control_equipment_type: rule.control_equipment_type || '',
      usage_instructions: rule.usage_instructions || '',
    })
    setParsed(rule)
    setError('')
    setEditing(rule)
  }

  async function readFrequency(text) {
    setForm((current) => ({ ...current, frequency_text: text }))
    if (!text.trim()) {
      setParsed(null)
      return
    }
    try {
      setParsed(await qualiteApi.metrologyReferences.parseFrequency(text))
    } catch {
      setParsed(null)
    }
  }

  function payloadFromForm() {
    const payload = {}
    Object.entries(form).forEach(([key, value]) => {
      payload[key] = typeof value === 'string' ? (value.trim() || null) : value
    })
    payload.equipment_type = form.equipment_type.trim()
    payload.control_type = form.control_type
    return payload
  }

  return (
    <div className="flex flex-1 flex-col overflow-hidden min-h-0">
      <p className="px-6 pt-3 text-xs text-text-muted">
        Le référentiel est le catalogue des règles. Le plan est la règle retenue pour un matériel. Le modèle de vérification est la feuille de mesures.
      </p>
      <div className="flex flex-wrap items-end gap-2 px-6 py-3 border-b border-border shrink-0">
        <Input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Recherche" className="w-48" />
        <Select value={equipmentType} onChange={(event) => setEquipmentType(event.target.value)} className="w-44">
          <option value="">Type matériel</option>
          {types.map((type) => <option key={type}>{type}</option>)}
        </Select>
        <Select value={controlType} onChange={(event) => setControlType(event.target.value)} className="w-52">
          <option value="">Type contrôle</option>
          {CONTROL_TYPES.map((type) => <option key={type}>{type}</option>)}
        </Select>
        <Select value={mode} onChange={(event) => setMode(event.target.value)} className="w-36">
          <option value="">Mode</option>
          {MODES.map((item) => <option key={item}>{item}</option>)}
        </Select>
        <label className="flex items-center gap-2 text-xs pb-2">
          <input type="checkbox" checked={onlyReview} onChange={(event) => setOnlyReview(event.target.checked)} />
          À valider
        </label>
        <div className="flex-1" />
        <label className="text-xs text-nge cursor-pointer">
          Analyser un classeur
          <input
            type="file"
            accept=".xlsx,.xlsm"
            className="hidden"
            onChange={(event) => {
              const file = event.target.files?.[0]
              event.target.value = ''
              if (file) importMut.mutate(file)
            }}
          />
        </label>
        <Button size="sm" variant="primary" onClick={openCreate}>Ajouter</Button>
      </div>
      {error ? <p className="px-6 py-2 text-xs text-danger">{error}</p> : null}
      <div className="flex-1 overflow-auto px-6 py-3">
        {isLoading ? <p className="text-xs text-text-muted">Chargement…</p> : null}
        {!isLoading && visible.length === 0 ? (
          <p className="text-sm text-text-muted">Aucune règle de référentiel. L'analyse d'un classeur ne crée rien tant qu'une règle n'est pas ajoutée ici.</p>
        ) : (
          <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
            {visible.map((rule) => (
              <article key={rule.uid} className={`rounded border px-3 py-2 ${rule.active ? 'border-border' : 'border-dashed border-border opacity-70'}`}>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-semibold">{rule.equipment_type}</div>
                    <div className="text-xs text-text-muted">{rule.control_type}{rule.mode ? ` · ${rule.mode}` : ''}</div>
                  </div>
                  <span className={`text-[10px] uppercase tracking-wide ${rule.needs_validation ? 'text-danger' : 'text-text-muted'}`}>
                    {rule.needs_validation ? 'À valider' : 'Exploitable'}
                  </span>
                </div>
                <dl className="mt-2 grid grid-cols-[7rem_1fr] gap-x-2 gap-y-1 text-xs">
                  <dt className="text-text-muted">Fréquence</dt>
                  <dd>{rule.frequency_text || '—'}</dd>
                  <dt className="text-text-muted">Référence</dt>
                  <dd>{referencesOf(rule)}</dd>
                  <dt className="text-text-muted">EMT / critère</dt>
                  <dd>{rule.emt || rule.acceptance_criteria || '—'}</dd>
                  <dt className="text-text-muted">Moyen</dt>
                  <dd>{rule.control_equipment_type || '—'}</dd>
                  {rule.usage_instructions ? (
                    <>
                      <dt className="text-text-muted">Consignes</dt>
                      <dd>{rule.usage_instructions}</dd>
                    </>
                  ) : null}
                </dl>
                {rule.validation_note ? <p className="text-[11px] text-text-muted mt-2">{rule.validation_note}</p> : null}
                <div className="flex justify-end gap-3 mt-2">
                  <button type="button" className="text-[11px] text-nge hover:underline" onClick={() => openEdit(rule)}>Modifier</button>
                  {rule.active ? (
                    <button
                      type="button"
                      className="text-[11px] text-text-muted hover:underline"
                      onClick={() => {
                        if (window.confirm(`Désactiver la règle « ${rule.equipment_type} — ${rule.control_type} » ? Les plans déjà appliqués restent inchangés.`)) {
                          deactivateMut.mutate(rule.uid)
                        }
                      }}
                    >
                      Désactiver
                    </button>
                  ) : <span className="text-[11px] text-text-muted">Inactive</span>}
                </div>
              </article>
            ))}
          </div>
        )}
      </div>

      <Modal open={!!editing} onClose={() => setEditing(null)} title={editing?.uid ? 'Modifier la règle' : 'Nouvelle règle de référentiel'} size="lg">
        <div className="grid grid-cols-2 gap-3">
          <Field label="Type matériel">
            <Input value={form.equipment_type} onChange={(event) => setForm({ ...form, equipment_type: event.target.value })} />
          </Field>
          <Field label="Type de contrôle">
            <Select value={form.control_type} onChange={(event) => setForm({ ...form, control_type: event.target.value })} className="w-full">
              {CONTROL_TYPES.map((type) => <option key={type}>{type}</option>)}
            </Select>
          </Field>
          <Field label="Mode">
            <Select value={form.mode} onChange={(event) => setForm({ ...form, mode: event.target.value })} className="w-full">
              <option value="">—</option>
              {MODES.map((item) => <option key={item}>{item}</option>)}
            </Select>
          </Field>
          <Field label="Fréquence (formulation métier)">
            <Input value={form.frequency_text} onChange={(event) => readFrequency(event.target.value)} />
          </Field>
          {parsed?.frequency_text ? (
            <p className="col-span-2 text-[11px] text-text-muted">
              {parsed.needs_validation ? 'À valider' : 'Lecture structurée'}
              {parsed.frequency_mode ? ` · ${FREQUENCY_LABELS[parsed.frequency_mode] || parsed.frequency_mode}` : ''}
              {parsed.frequency_mode === 'staged_calendar'
                ? ' · 12 mois au départ, 24 mois après validation manuelle'
                : (parsed.periodicity_months ? ` · ${parsed.periodicity_months} mois` : ' · pas d\'échéance calendaire déduite')}
              {parsed.validation_note ? ` — ${parsed.validation_note}` : ''}
            </p>
          ) : null}
          <Field label="Référentiel essais">
            <Input value={form.test_reference} onChange={(event) => setForm({ ...form, test_reference: event.target.value })} />
          </Field>
          <Field label="Référentiel métrologique">
            <Input value={form.metrology_reference} onChange={(event) => setForm({ ...form, metrology_reference: event.target.value })} />
          </Field>
          <Field label="Procédure">
            <Input value={form.procedure_reference} onChange={(event) => setForm({ ...form, procedure_reference: event.target.value })} />
          </Field>
          <Field label="EMT">
            <Input value={form.emt} onChange={(event) => setForm({ ...form, emt: event.target.value })} />
          </Field>
          <Field label="Critère d'acceptation">
            <Input value={form.acceptance_criteria} onChange={(event) => setForm({ ...form, acceptance_criteria: event.target.value })} />
          </Field>
          <Field label="Moyen de contrôle">
            <Input value={form.control_equipment_type} onChange={(event) => setForm({ ...form, control_equipment_type: event.target.value })} placeholder="Masses classe M1" />
          </Field>
          <div className="col-span-2">
            <Field label="Méthode">
              <Input value={form.control_method} onChange={(event) => setForm({ ...form, control_method: event.target.value })} />
            </Field>
          </div>
          <div className="col-span-2">
            <Field label="Consignes d'utilisation">
              <Textarea value={form.usage_instructions} onChange={(event) => setForm({ ...form, usage_instructions: event.target.value })} />
            </Field>
          </div>
        </div>
        <div className="flex justify-end gap-2 pt-4">
          <Button onClick={() => setEditing(null)}>Annuler</Button>
          <Button
            variant="primary"
            disabled={!form.equipment_type.trim() || !form.control_type || saveMut.isPending}
            onClick={() => saveMut.mutate(payloadFromForm())}
          >
            Enregistrer
          </Button>
        </div>
      </Modal>

      <Modal open={!!preview} onClose={() => setPreview(null)} title="Prévisualisation — aucune écriture" size="lg">
        {preview ? <ImportPreview preview={preview} /> : null}
      </Modal>
    </div>
  )
}

function ImportPreview({ preview }) {
  const summary = preview.summary || {}
  return (
    <div className="flex flex-col gap-3 text-sm max-h-[70vh] overflow-auto">
      <p className="text-xs text-text-muted">
        {preview.filename} — lecture seule. Aucun matériel, plan ou opération n'a été enregistré.
      </p>
      <div className="grid grid-cols-2 gap-2 text-xs">
        <Count label="Règles reconnues" value={summary.rules} />
        <Count label="À valider" value={summary.ambiguous} />
        <Count label="Lignes inventaire" value={summary.inventory_rows} />
        <Count label="Codes en double dans le fichier" value={summary.duplicate_codes_in_file} />
        <Count label="Équipements reconnus" value={summary.equipment_known} />
        <Count label="Équipements inconnus" value={summary.equipment_unknown} />
        <Count label="Propositions de type" value={summary.type_proposals} />
        <Count label="Plans proposés sans date" value={summary.plan_proposals_without_date} />
        <Count label="Opérations proposées (avec date)" value={summary.operation_proposals_with_date} />
        <Count label="Écarts avec les plans" value={summary.plan_divergences} />
      </div>
      <PreviewList title="Règles" rows={(preview.rules || []).slice(0, 12)} render={(row) => (
        `${row.equipment_type} — ${row.control_type} — ${row.frequency_text || '—'}${row.needs_validation ? ' — À valider' : ''}`
      )} />
      <PreviewList title="Écarts à valider" rows={preview.divergences || []} render={(row) => row.message} />
      <PreviewList title="Doublons de code" rows={preview.duplicate_codes_in_file || []} render={(row) => (
        `${row.code} · ${(row.labels || []).join(' / ')}`
      )} />
      <PreviewList title="Conflits de désignation ou de série" rows={preview.designation_conflicts || []} render={(row) => (
        `${row.code} · ${row.kind} · ${row.file_label || row.file_serial || ''}`
      )} />
    </div>
  )
}

function Count({ label, value }) {
  return (
    <div className="rounded border border-border px-2 py-1">
      <div className="text-text-muted">{label}</div>
      <div className="font-semibold">{value ?? 0}</div>
    </div>
  )
}

function PreviewList({ title, rows, render }) {
  if (!rows.length) return null
  return (
    <div>
      <div className="text-[11px] font-bold uppercase tracking-wide text-text-muted mb-1">{title}</div>
      <ul className="text-xs flex flex-col gap-1">
        {rows.slice(0, 8).map((row, index) => <li key={index}>{render(row)}</li>)}
      </ul>
    </div>
  )
}
