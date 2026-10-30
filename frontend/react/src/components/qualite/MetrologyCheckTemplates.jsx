import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import Modal from '@/components/ui/Modal'
import { qualiteApi } from '@/services/api'

const CALC = {
  average: 'moyenne',
  sum: 'somme',
  subtraction: 'soustraction',
  reading_or_difference: 'lecture ou différence',
  absolute_deviation: 'écart au nominal',
  ratio: 'rapport',
  dose_series: 'écart de dose',
}

const REVIEW = {
  brouillon: 'Brouillon',
  a_valider: 'À valider',
  valide: 'Validé',
  archive: 'Archivé',
}

const REVIEW_CLASS = {
  brouillon: 'text-text-muted',
  a_valider: 'text-danger font-semibold',
  valide: 'text-nge font-semibold',
  archive: 'text-text-muted',
}

function validatedOn(value) {
  if (!value) return ''
  const [year, month, day] = String(value).slice(0, 10).split('-')
  if (!year || !month || !day) return String(value)
  return `${day}/${month}/${year}`
}

function hasOpenPoint(template) {
  return (template.pending_points || []).length > 0
    || (template.items || []).some((item) => item.required && item.tolerance_status === 'a_valider')
}

const KINDS = [
  ['numeric', 'Mesure'],
  ['yes_no', 'Oui / Non'],
  ['conform', 'Conforme / Non conforme'],
  ['text', 'Texte'],
  ['observation', 'Observation'],
  ['choice', 'Sélection'],
  ['calculated', 'Calculé'],
]

function numberOrNull(value) {
  if (value === '' || value == null) return null
  const parsed = Number(String(value).replace(',', '.'))
  return Number.isFinite(parsed) ? parsed : null
}

export default function MetrologyCheckTemplates() {
  const qc = useQueryClient()
  const [preview, setPreview] = useState(null)
  const [editing, setEditing] = useState(false)
  const [form, setForm] = useState({
    name: '',
    equipment_type: '',
    control_type: 'Vérification interne',
    normative_reference: '',
    label: '',
    unit: '',
    tolerance_min: '',
    tolerance_max: '',
    measurement_count: '1',
    formula: '',
  })
  const [error, setError] = useState('')

  const { data: templates = [], isLoading } = useQuery({
    queryKey: ['metrology-check-templates'],
    queryFn: () => qualiteApi.metrologyChecks.templates({ include_inactive: true }),
  })

  function refresh() {
    qc.invalidateQueries({ queryKey: ['metrology-check-templates'] })
  }

  const createMut = useMutation({
    mutationFn: (payload) => qualiteApi.metrologyChecks.createTemplate(payload),
    onSuccess: () => {
      setEditing(false)
      setError('')
      refresh()
    },
    onError: (err) => setError(err.message || 'Création impossible'),
  })

  const validateMut = useMutation({
    mutationFn: ({ id, acknowledgements }) => qualiteApi.metrologyChecks.validateTemplate(id, acknowledgements),
    onSuccess: () => {
      setError('')
      refresh()
    },
    onError: (err) => setError(err.message || 'Validation impossible'),
  })

  function validateTemplate(template) {
    if (hasOpenPoint(template) || template.review_status === 'a_valider') {
      setError('Ce modèle a encore un point obligatoire À valider. Il ne peut pas être validé.')
      return
    }
    validateMut.mutate({ id: template.uid, acknowledgements: [] })
  }

  const versionMut = useMutation({
    mutationFn: (id) => qualiteApi.metrologyChecks.newVersion(id),
    onSuccess: refresh,
    onError: (err) => setError(err.message || 'Nouvelle version impossible'),
  })

  const previewMut = useMutation({
    mutationFn: (file) => qualiteApi.metrologyChecks.previewTemplate(file),
    onSuccess: (data) => {
      setPreview(data)
      setError('')
    },
    onError: (err) => setError(err.message || 'Analyse impossible'),
  })

  function createFromProposal(proposal) {
    createMut.mutate({
      name: proposal.equipment_type || proposal.sheet,
      equipment_type: proposal.equipment_type || proposal.sheet,
      control_type: 'Vérification interne',
      normative_reference: (proposal.normative_references || []).join(' ; ') || null,
      items: (proposal.items || []).map((item, index) => ({
        position: index + 1,
        label: item.label,
        unit: item.unit || null,
        nominal_value: item.nominal_value || null,
        tolerance_min: numberOrNull(item.tolerance_min),
        tolerance_max: numberOrNull(item.tolerance_max),
        emt: numberOrNull(item.tolerance_min) == null && item.tolerance_min ? item.tolerance_min : null,
        measurement_count: item.measurement_count || 1,
        result_kind: item.calculation_method === 'average' ? 'calculated' : 'numeric',
        formula: item.calculation_method === 'average' ? 'moyenne' : null,
        auto_conform: numberOrNull(item.tolerance_min) != null || numberOrNull(item.tolerance_max) != null,
        required: true,
      })),
    }, {
      onSuccess: () => setPreview(null),
    })
  }

  return (
    <div className="flex flex-1 flex-col overflow-hidden min-h-0">
      <div className="flex flex-wrap items-center gap-2 px-6 py-3 border-b border-border shrink-0">
        <p className="text-xs text-text-muted flex-1">Modèles de ce qu'il faut mesurer. L'analyse d'un classeur ne crée rien tant que le modèle n'est pas confirmé.</p>
        <label className="text-xs text-nge cursor-pointer">
          Analyser un constat
          <input
            type="file"
            accept=".xlsx,.xlsm"
            className="hidden"
            onChange={(event) => {
              const file = event.target.files?.[0]
              event.target.value = ''
              if (file) previewMut.mutate(file)
            }}
          />
        </label>
        <Button size="sm" variant="primary" onClick={() => setEditing(true)}>Ajouter un modèle</Button>
      </div>
      {error ? <p className="px-6 py-2 text-xs text-danger">{error}</p> : null}
      <div className="flex-1 overflow-auto px-6 py-3 flex flex-col gap-3">
        {isLoading ? <p className="text-xs text-text-muted">Chargement…</p> : null}
        {!isLoading && templates.length === 0 ? (
          <p className="text-sm text-text-muted">Aucun modèle. Les constats Excel du dossier de sources ne sont pas importés automatiquement.</p>
        ) : templates.map((template) => (
          <article key={template.uid} className={`rounded border px-3 py-2 ${template.active ? 'border-border' : 'border-dashed opacity-70'}`}>
            <div className="flex justify-between gap-2">
              <div>
                <div className="text-sm font-semibold">{template.name}</div>
                <div className="text-xs text-text-muted">{template.equipment_type} · {template.control_type}</div>
                {template.review_status === 'valide' ? (
                  <div className="text-xs text-nge">Version {template.version} - Validé le {validatedOn(template.validated_on)}</div>
                ) : (
                  <div className="text-xs text-text-muted">Version {template.version}</div>
                )}
              </div>
              <span className={`text-[10px] uppercase ${REVIEW_CLASS[template.review_status] || REVIEW_CLASS.brouillon}`}>
                {REVIEW[template.review_status] || 'Brouillon'}
              </span>
            </div>
            <p className="text-xs mt-1">{template.normative_reference || 'Référence non indiquée'}</p>
            <p className="text-xs text-text-muted">
              {(template.groups || []).length} groupe(s) · {template.items.length} critère(s)
              {template.used ? ' · déjà utilisé' : ''}
            </p>
            {(template.groups || []).length ? (
              <p className="text-xs">Groupes : {template.groups.join(', ')}</p>
            ) : null}
            {(template.parameter_definitions || []).length ? (
              <p className="text-xs">Paramètres : {template.parameter_definitions.map((item) => item.label || item.key).join(', ')}</p>
            ) : null}
            {(template.required_means || []).length ? (
              <p className="text-xs">Moyens : {template.required_means.map((item) => item.type).join(', ')}</p>
            ) : null}
            {template.source_file ? (
              <p className="text-xs text-text-muted">Source : {template.source_file}{template.analyzed_on ? ` · analyse ${template.analyzed_on}` : ''}</p>
            ) : null}
            <ul className="mt-2 flex flex-col gap-1">
              {template.items.map((item) => (
                <li key={item.item_key} className="text-[11px] leading-4">
                  <span className="font-medium">{item.group_key ? `${item.group_key} · ` : ''}{item.label}</span>
                  {' · '}nominal {item.nominal_value || '—'}
                  {' · '}tolérance {item.source_tolerance || [item.tolerance_min, item.tolerance_max].filter((value) => value != null).join(' – ') || '—'}
                  {' · '}{item.unit || 'unité non écrite'}
                  {' · '}{item.measurement_count_mode === 'parameter' ? `mesures : paramètre ${item.measurement_count_parameter}` : item.measurement_count_mode === 'session' ? 'mesures : session' : `${item.measurement_count} mesure(s)`}
                  {' · '}calcul {CALC[item.calculation_method] || item.calculation_method || 'valeur saisie'}
                  {' · '}conformité auto {item.auto_conform ? 'oui' : 'non'}
                  {item.tolerance_status === 'a_valider' ? ' · À valider' : ''}
                </li>
              ))}
            </ul>
            {(template.pending_points || []).length ? (
              <div className="mt-1">
                {(template.pending_points || []).map((point) => (
                  <p key={point.key || point.label} className="text-xs text-danger">À valider : {point.label}</p>
                ))}
              </div>
            ) : null}
            {template.simulation_snapshot ? (
              <p className="text-[11px] text-text-muted">
                Simulation {template.simulation_snapshot.status}
                {(template.simulation_snapshot.divergences || []).length
                  ? ` · ${(template.simulation_snapshot.divergences || []).length} écart(s) historique(s)`
                  : ''}
              </p>
            ) : null}
            {(template.source_warnings || []).slice(0, 3).map((warning) => (
              <p key={warning} className="text-[11px] text-text-muted">{warning}</p>
            ))}
            <div className="flex justify-end gap-3 mt-2">
              {template.review_status === 'brouillon' && !hasOpenPoint(template) ? (
                <button type="button" className="text-[11px] text-nge hover:underline" onClick={() => validateTemplate(template)}>
                  Valider le modèle
                </button>
              ) : null}
              <button type="button" className="text-[11px] text-nge hover:underline" onClick={() => versionMut.mutate(template.uid)}>
                Nouvelle version
              </button>
            </div>
          </article>
        ))}
      </div>

      <Modal open={editing} onClose={() => setEditing(false)} title="Nouveau modèle" size="lg">
        <div className="grid grid-cols-2 gap-3">
          <Input placeholder="Nom" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
          <Input placeholder="Type matériel" value={form.equipment_type} onChange={(event) => setForm({ ...form, equipment_type: event.target.value })} />
          <Select value={form.control_type} onChange={(event) => setForm({ ...form, control_type: event.target.value })} className="w-full">
            <option>Vérification interne</option>
            <option>Vérification intermédiaire</option>
            <option>Contrôle interne</option>
          </Select>
          <Input placeholder="Référence normative, telle que dans le document" value={form.normative_reference} onChange={(event) => setForm({ ...form, normative_reference: event.target.value })} />
          <Input placeholder="Critère" value={form.label} onChange={(event) => setForm({ ...form, label: event.target.value })} />
          <Input placeholder="Unité" value={form.unit} onChange={(event) => setForm({ ...form, unit: event.target.value })} />
          <Input placeholder="Tolérance min" value={form.tolerance_min} onChange={(event) => setForm({ ...form, tolerance_min: event.target.value })} />
          <Input placeholder="Tolérance max" value={form.tolerance_max} onChange={(event) => setForm({ ...form, tolerance_max: event.target.value })} />
          <Input placeholder="Nombre de mesures" value={form.measurement_count} onChange={(event) => setForm({ ...form, measurement_count: event.target.value })} />
          <Input placeholder="Formule : moyenne, rapport(a, b)" value={form.formula} onChange={(event) => setForm({ ...form, formula: event.target.value })} />
        </div>
        <div className="flex justify-end gap-2 pt-4">
          <Button onClick={() => setEditing(false)}>Annuler</Button>
          <Button
            variant="primary"
            disabled={!form.name.trim() || !form.equipment_type.trim() || !form.label.trim() || createMut.isPending}
            onClick={() => createMut.mutate({
              name: form.name.trim(),
              equipment_type: form.equipment_type.trim(),
              control_type: form.control_type,
              normative_reference: form.normative_reference.trim() || null,
              items: [{
                label: form.label.trim(),
                unit: form.unit.trim() || null,
                tolerance_min: numberOrNull(form.tolerance_min),
                tolerance_max: numberOrNull(form.tolerance_max),
                measurement_count: Number(form.measurement_count) || 1,
                formula: form.formula.trim() || null,
                result_kind: form.formula.trim() ? 'calculated' : 'numeric',
                auto_conform: numberOrNull(form.tolerance_min) != null || numberOrNull(form.tolerance_max) != null,
                required: true,
              }],
            })}
          >
            Enregistrer
          </Button>
        </div>
      </Modal>

      <Modal open={!!preview} onClose={() => setPreview(null)} title="Prévisualisation du constat — aucune écriture" size="lg">
        {preview ? (
          <div className="flex flex-col gap-3 text-sm max-h-[70vh] overflow-auto">
            <p className="text-xs text-text-muted">{preview.filename} — rien n'est enregistré tant que le modèle n'est pas créé.</p>
            {(preview.warnings || []).map((warning) => <p key={warning} className="text-xs text-danger">{warning}</p>)}
            {(preview.proposals || []).map((proposal) => (
              <article key={proposal.sheet} className="rounded border border-border p-3">
                <div className="font-semibold">{proposal.equipment_type}</div>
                <p className="text-xs">{proposal.items.length} critère(s) · calculs : {(proposal.calculations || []).join(', ') || 'aucun'}</p>
                <p className="text-xs">Références : {(proposal.normative_references || []).join(' ; ') || '—'}</p>
                <p className="text-xs">Moyens : {(proposal.means || []).join(', ') || '—'}</p>
                <p className="text-xs">Conditions : {(proposal.conditions || []).join(', ') || '—'}</p>
                <p className="text-xs">Non reconnus : {(proposal.unknown_fields || []).join(', ') || '—'}</p>
                <ul className="text-xs mt-2">
                  {proposal.items.slice(0, 8).map((item) => (
                    <li key={item.label}>{item.label} · {item.measurement_count} mesure(s) · {item.unit || 'sans unité'}</li>
                  ))}
                </ul>
                <div className="flex justify-end pt-2">
                  <Button size="sm" variant="primary" onClick={() => createFromProposal(proposal)}>Créer le modèle</Button>
                </div>
              </article>
            ))}
          </div>
        ) : null}
      </Modal>
    </div>
  )
}

export { KINDS }
