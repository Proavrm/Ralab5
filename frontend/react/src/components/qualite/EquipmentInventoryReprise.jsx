import { useMemo, useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import { qualiteApi } from '@/services/api'
import EquipmentParkClosure from '@/components/qualite/EquipmentParkClosure'
import EquipmentTypeQualification from '@/components/qualite/EquipmentTypeQualification'

const FILTERS = [
  ['type_manquant', 'Type à qualifier'],
  ['laboratoire_manquant', 'Laboratoire manquant'],
  ['serie_differente', 'Numéro de série différent'],
  ['designation_differente', 'Désignation différente'],
  ['statut_a_valider', 'Statut à valider'],
  ['suivi_different', 'Suivi métrologique différent'],
  ['code_duplique', 'Code dupliqué source'],
  ['ligne_inconnue', 'Ligne inconnue'],
  ['valeur_sure', 'Valeur sûre'],
]

const FIELD_LABELS = {
  code: 'Code',
  label: 'Désignation',
  equipment_type: 'Type matériel',
  serial_number: 'Numéro de série',
  usage_scope: 'Usage',
  labo_code: 'Laboratoire',
  status: 'État',
  metrology_required: 'Suivi métrologique',
  supplier: 'Fournisseur',
}

const APPLY_FIELDS = [
  ['equipment_type', 'Type matériel'],
  ['serial_number', 'Numéro de série'],
  ['label', 'Désignation'],
  ['labo_code', 'Laboratoire'],
  ['status', 'État'],
  ['metrology_required', 'Suivi métrologique'],
  ['supplier', 'Fournisseur'],
]

function SummaryCard({ label, value }) {
  return (
    <div className="rounded border border-border px-2 py-1">
      <div className="text-[10px] uppercase text-text-muted">{label}</div>
      <div className="text-sm font-semibold">{value}</div>
    </div>
  )
}

export default function EquipmentInventoryReprise({ onBack }) {
  const [preview, setPreview] = useState(null)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState('')
  const [selected, setSelected] = useState(() => new Set())
  const [fields, setFields] = useState(() => new Set())
  const [openId, setOpenId] = useState(null)
  const [plan, setPlan] = useState(null)
  const [request, setRequest] = useState(null)
  const [mode, setMode] = useState('inventaire')

  const analyse = useMutation({
    mutationFn: () => qualiteApi.equipment.inventoryPreview(),
    onSuccess: (data) => {
      setPreview(data)
      setError('')
      setPlan(null)
      setSelected(new Set())
    },
    onError: (err) => setError(err.message || 'Analyse impossible'),
  })

  const prepare = useMutation({
    mutationFn: (payload) => qualiteApi.equipment.inventoryApply(payload),
    onSuccess: (data) => {
      setPlan(data)
      setError('')
    },
    onError: (err) => setError(err.message || 'Préparation impossible'),
  })

  const confirm = useMutation({
    mutationFn: (payload) => qualiteApi.equipment.inventoryApply({ ...payload, confirmed: true }),
    onSuccess: () => {
      setPlan(null)
      setPreview(null)
      setError('')
      analyse.mutate()
    },
    onError: (err) => setError(err.message || 'Reprise impossible'),
  })

  const summary = preview?.summary
  const visible = useMemo(() => {
    const rows = preview?.equipment || []
    if (!filter || filter === 'ligne_inconnue') return filter === 'ligne_inconnue' ? [] : rows
    return rows.filter((row) => (row.filters || []).includes(filter))
  }, [preview, filter])

  function toggle(id) {
    setSelected((current) => {
      const next = new Set(current)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  function toggleField(name) {
    setFields((current) => {
      const next = new Set(current)
      if (next.has(name)) next.delete(name)
      else next.add(name)
      return next
    })
  }

  function ask(payload) {
    setRequest(payload)
    prepare.mutate(payload)
  }

  return (
    <div className="flex flex-1 flex-col overflow-hidden min-h-0">
      <div className="flex flex-wrap items-center gap-2 px-6 py-3 border-b border-border shrink-0">
        <Button size="sm" onClick={onBack}>Parc</Button>
        <Button size="sm" variant={mode === 'inventaire' ? 'primary' : 'secondary'} onClick={() => setMode('inventaire')}>Reprise inventaire</Button>
        <Button size="sm" variant={mode === 'types' ? 'primary' : 'secondary'} onClick={() => setMode('types')}>Qualification des types</Button>
        <Button size="sm" variant={mode === 'cloture' ? 'primary' : 'secondary'} onClick={() => setMode('cloture')}>Clôture SP</Button>
        <p className="text-xs text-text-muted flex-1">
          {mode === 'cloture'
            ? 'Clôture SP. Les matériels à qualifier restent en attente, sans écriture.'
            : 'Analyse de l\'inventaire. Aucune écriture tant que la reprise n\'est pas confirmée.'}
        </p>
        {mode === 'inventaire' ? (
          <Button size="sm" variant="primary" onClick={() => analyse.mutate()} disabled={analyse.isPending}>
            {analyse.isPending ? 'Analyse…' : 'Analyser / Prévisualiser'}
          </Button>
        ) : null}
      </div>
      {mode === 'types' ? <EquipmentTypeQualification /> : null}
      {mode === 'cloture' ? <EquipmentParkClosure /> : null}
      {error ? <p className="px-6 py-2 text-xs text-danger">{error}</p> : null}
      {mode === 'inventaire' && !preview ? (
        <p className="px-6 py-4 text-sm text-text-muted">Lancez l'analyse pour comparer les 593 matériels à l'onglet Inventaire.</p>
      ) : mode === 'inventaire' ? (
        <div className="flex-1 overflow-auto px-6 py-3 flex flex-col gap-3">
          {(preview.batches || []).length ? (
            <div className="rounded border border-border px-3 py-2">
              <p className="text-sm font-semibold">Lots déjà écrits</p>
              {preview.batches.map((batch) => (
                <p key={batch.batch_code} className="text-[11px]">
                  {batch.site_scope ? `${batch.site_scope} · ` : ''}{batch.batch_code} · {batch.equipment_changed} matériels modifiés · {batch.values_written} valeurs{batch.rollback_available ? ' · rollback disponible' : ''}
                </p>
              ))}
            </div>
          ) : null}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
            <SummaryCard label="Matériels RaLab" value={summary.ralab_equipment} />
            <SummaryCard label="Lignes Excel" value={summary.excel_rows} />
            <SummaryCard label="Codes uniques" value={summary.unique_source_codes} />
            <SummaryCard label="Correspondances exactes" value={summary.exact_matches} />
            <SummaryCard label="Sans correspondance" value={summary.ralab_without_source} />
            <SummaryCard label="Lignes inconnues" value={summary.unknown_rows} />
            <SummaryCard label="Doublons source" value={summary.duplicate_codes} />
            <SummaryCard label="Valeurs sûres" value={summary.safe_values} />
            <SummaryCard label="Conflits" value={summary.conflicts} />
            <SummaryCard label="Types forte" value={summary.type_forte} />
            <SummaryCard label="Types moyenne" value={summary.type_moyenne} />
            <SummaryCard label="Types à valider" value={summary.type_a_valider} />
          </div>
          <div className="flex flex-wrap gap-1">
            <button type="button" className={`text-[11px] px-2 py-1 rounded border ${filter === '' ? 'border-nge text-nge' : 'border-border'}`} onClick={() => setFilter('')}>Tous</button>
            {FILTERS.map(([id, label]) => (
              <button key={id} type="button" className={`text-[11px] px-2 py-1 rounded border ${filter === id ? 'border-nge text-nge' : 'border-border'}`} onClick={() => setFilter(id)}>{label}</button>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {APPLY_FIELDS.map(([id, label]) => (
              <label key={id} className="text-[11px] flex items-center gap-1">
                <input type="checkbox" checked={fields.has(id)} onChange={() => toggleField(id)} />
                {label}
              </label>
            ))}
            <Button size="sm" onClick={() => ask({ confirmed: false, safe_only: true, equipment_ids: [...selected], decisions: [] })} disabled={prepare.isPending}>Appliquer les valeurs sûres</Button>
            <Button size="sm" variant="primary" onClick={() => ask({ confirmed: false, safe_only: false, equipment_ids: [...selected], decisions: [...selected].flatMap((equipmentId) => [...fields].map((field) => ({ equipment_id: equipmentId, field, decision: 'take_source' }))) })} disabled={!selected.size || !fields.size || prepare.isPending}>Appliquer la reprise</Button>
          </div>
          {plan ? (
            <div className="rounded border border-border p-3 text-xs flex flex-col gap-1">
              <p className="font-semibold">Résumé avant écriture</p>
              <p>{plan.equipment_changed} matériels modifiés</p>
              <p>{plan.types_added} types ajoutés</p>
              <p>{plan.serials_added} séries ajoutées</p>
              <p>{plan.labs_added} laboratoires ajoutés</p>
              <p>{plan.statuses_changed} statuts modifiés</p>
              <p>{plan.metrology_changed} suivis métrologiques modifiés</p>
              <p>{plan.conflicts_excluded} conflits exclus</p>
              <div className="flex gap-2 mt-1">
                <Button size="sm" onClick={() => setPlan(null)}>Annuler</Button>
                <Button size="sm" variant="primary" onClick={() => confirm.mutate({ ...request, confirmed: true })} disabled={confirm.isPending || !request}>
                  Confirmer l'application
                </Button>
              </div>
            </div>
          ) : null}
          {filter === 'ligne_inconnue' ? (
            <div className="flex flex-col gap-1">
              <p className="text-sm font-semibold">Matériels source non retrouvés dans RaLab</p>
              {(preview.unknown_lines || []).map((line) => (
                <p key={`${line.code}-${line.excel_row}`} className="text-[11px]">
                  {line.code} · {line.label || '—'} · série {line.serial || '—'} · {line.status || '—'} · {line.location || '—'}
                </p>
              ))}
            </div>
          ) : (
            <div className="flex flex-col gap-2">
              {visible.map((row) => (
                <article key={row.equipment_id} className="rounded border border-border px-3 py-2">
                  <div className="flex items-start gap-2">
                    <input type="checkbox" checked={selected.has(row.equipment_id)} onChange={() => toggle(row.equipment_id)} aria-label={row.code} />
                    <button type="button" className="text-left flex-1" onClick={() => setOpenId(openId === row.equipment_id ? null : row.equipment_id)}>
                      <div className="text-sm font-semibold">{row.code}</div>
                      <div className="text-[11px] text-text-muted">
                        {row.ralab.label} · {row.match} · plans {row.plans.active_count}
                        {row.type_confidence ? ` · type ${row.type_confidence}` : ''}
                        {row.model.label ? ` · ${row.model.label}` : ''}
                      </div>
                    </button>
                  </div>
                  {openId === row.equipment_id ? (
                    <div className="mt-2 flex flex-col gap-1">
                      {Object.entries(row.fields).map(([name, field]) => (
                        <p key={name} className="text-[11px]">
                          <span className="font-medium">{FIELD_LABELS[name] || name}</span>
                          {' · '}RaLab {field.ralab || '—'}
                          {' · '}source {field.source || '—'}
                          {' · '}{field.comparison}
                          {field.note ? ` · ${field.note}` : ''}
                          {field.safe ? ' · valeur sûre' : ''}
                        </p>
                      ))}
                      <p className="text-[11px] text-text-muted">
                        Plans actifs {row.plans.active_count}
                        {row.plans.control_types.length ? ` · ${row.plans.control_types.join(', ')}` : ''}
                        {row.plans.references.length ? ` · référentiel ${row.plans.references.join(', ')}` : ''}
                      </p>
                    </div>
                  ) : null}
                </article>
              ))}
            </div>
          )}
          {filter === 'code_duplique' ? (
            <div className="flex flex-col gap-2">
              <p className="text-sm font-semibold">Codes dupliqués dans le classeur</p>
              {(preview.duplicates || []).map((group) => (
                <div key={group.code} className="rounded border border-border px-3 py-2">
                  <p className="text-xs font-semibold">{group.code} · {group.row_count} lignes · {group.exact_duplicate ? 'doublon exact' : 'lignes contradictoires'}</p>
                  {group.lines.map((line) => (
                    <p key={line.excel_row} className="text-[11px]">
                      Ligne {line.excel_row} · {line.label || '—'} · série {line.serial || '—'} · {line.status || '—'} · {line.location || '—'}
                    </p>
                  ))}
                </div>
              ))}
            </div>
          ) : null}
          <div>
            <p className="text-sm font-semibold">Statut source → statut RaLab proposé</p>
            {(preview.status_map || []).map((item) => (
              <p key={item.source} className="text-[11px]">
                {item.source} → {item.proposed || 'À valider'} · {item.level}{item.note ? ` · ${item.note}` : ''}
              </p>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  )
}
