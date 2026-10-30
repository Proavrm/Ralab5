import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import { qualiteApi } from '@/services/api'

const CONFIDENCE = {
  forte: 'Forte',
  moyenne: 'Moyenne',
  faible: 'Faible',
}

function SummaryCard({ label, value }) {
  return (
    <div className="rounded border border-border px-2 py-1">
      <div className="text-[10px] uppercase text-text-muted">{label}</div>
      <div className="text-sm font-semibold">{value}</div>
    </div>
  )
}

export default function EquipmentTypeQualification() {
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  const [openId, setOpenId] = useState('')
  const [checked, setChecked] = useState(() => new Set())
  const [plan, setPlan] = useState(null)
  const [request, setRequest] = useState(null)

  const analyse = useMutation({
    mutationFn: () => qualiteApi.equipment.typeQualification(),
    onSuccess: (data) => {
      setReport(data)
      setError('')
      setPlan(null)
      setOpenId('')
    },
    onError: (err) => setError(err.message || 'Analyse impossible'),
  })

  const prepare = useMutation({
    mutationFn: (payload) => qualiteApi.equipment.applyTypeGroup(payload),
    onSuccess: (data) => {
      setPlan(data)
      setError('')
    },
    onError: (err) => setError(err.message || 'Préparation impossible'),
  })

  const confirm = useMutation({
    mutationFn: (payload) => qualiteApi.equipment.applyTypeGroup({ ...payload, confirmed: true }),
    onSuccess: () => {
      setPlan(null)
      setRequest(null)
      analyse.mutate()
    },
    onError: (err) => setError(err.message || 'Qualification impossible'),
  })

  function openGroup(group) {
    setOpenId(group.id)
    setPlan(null)
    setRequest(null)
    setChecked(new Set(group.members.filter((member) => member.default_checked !== false).map((member) => member.equipment_id)))
  }

  function toggle(id) {
    setChecked((current) => {
      const next = new Set(current)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
    setPlan(null)
  }

  const summary = report?.summary
  const open = (report?.groups || []).find((group) => group.id === openId) || null
  const selectedCount = open ? open.members.filter((member) => checked.has(member.equipment_id)).length : 0

  return (
    <div className="flex flex-1 flex-col overflow-hidden min-h-0">
      <div className="flex flex-wrap items-center gap-2 px-6 py-3 border-b border-border shrink-0">
        <p className="text-xs text-text-muted flex-1">Qualification des types. Aucun type n'est écrit tant que le groupe n'est pas confirmé.</p>
        <Button size="sm" variant="primary" onClick={() => analyse.mutate()} disabled={analyse.isPending}>
          {analyse.isPending ? 'Analyse…' : 'Analyser les familles'}
        </Button>
      </div>
      {error ? <p className="px-6 py-2 text-xs text-danger">{error}</p> : null}
      {!report ? (
        <p className="px-6 py-4 text-sm text-text-muted">Lancez l'analyse pour regrouper les matériels encore sans type.</p>
      ) : (
        <div className="flex-1 overflow-auto px-6 py-3 flex flex-col gap-3">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
            <SummaryCard label="Sans type" value={summary.analyzed} />
            <SummaryCard label="Groupes" value={summary.groups} />
            <SummaryCard label="Qualifiables en groupe" value={summary.qualifiable} />
            <SummaryCard label="À valider un par un" value={summary.individual} />
            <SummaryCard label="Type à qualifier" value={summary.pending_review || 0} />
          </div>
          {(report.batches || []).length ? (
            <div className="rounded border border-border px-3 py-2">
              <p className="text-sm font-semibold">Lots déjà écrits</p>
              {report.batches.map((batch) => (
                <p key={batch.batch_code} className="text-[11px]">
                  {batch.site_scope ? `${batch.site_scope} · ` : ''}{batch.batch_code} · {batch.equipment_changed} matériels modifiés · {batch.values_written} valeurs{batch.rollback_available ? ' · rollback disponible' : ''}
                </p>
              ))}
            </div>
          ) : null}
          {report.code_alias ? (
            <p className="text-[11px]">
              {report.code_alias.ralab_code} / {report.code_alias.source_code} · {report.code_alias.verdict}
              {report.code_alias.status ? ` · statut ${report.code_alias.status}` : ''}
              {report.code_alias.written ? '' : ' · aucune écriture'}
            </p>
          ) : null}
          <div className="flex flex-col gap-2">
            {(report.groups || []).map((group) => (
              <article key={group.id} className="rounded border border-border px-3 py-2">
                <button type="button" className="text-left w-full" onClick={() => openGroup(group)}>
                  <div className="text-sm font-semibold">{group.proposed_type} — {group.count} {group.count > 1 ? 'matériels' : 'matériel'}</div>
                  <div className="text-[11px] text-text-muted">
                    {CONFIDENCE[group.confidence] || group.confidence}
                    {' · '}{group.rule}
                    {group.new_type ? ' · type nouveau' : ''}
                    {group.model?.label ? ` · ${group.model.label}` : ''}
                  </div>
                </button>
                {openId === group.id ? (
                  <div className="mt-2 flex flex-col gap-1">
                    {group.fusion_risk ? <p className="text-[11px]">{group.fusion_risk}</p> : null}
                    {(group.designations || []).map((item) => (
                      <p key={item.label} className="text-[11px] text-text-muted">{item.count} × {item.label}</p>
                    ))}
                    {(group.exceptions || []).length ? (
                      <div>
                        <p className="text-[11px] font-medium">Exceptions détectées</p>
                        {group.exceptions.map((item) => (
                          <p key={`${item.code}-${item.reason}`} className="text-[11px]">{item.code} · {item.designation} · {item.reason}</p>
                        ))}
                      </div>
                    ) : null}
                    {group.members.map((member) => (
                      <label key={member.equipment_id} className="text-[11px] flex items-center gap-2">
                        <input type="checkbox" checked={checked.has(member.equipment_id)} onChange={() => toggle(member.equipment_id)} />
                        <span>{member.code} · {member.designation}{member.warning ? ` · ${member.warning}` : ''}</span>
                      </label>
                    ))}
                    <Button
                      size="sm"
                      onClick={() => {
                        const payload = {
                          group_id: group.id,
                          equipment_ids: group.members.filter((member) => checked.has(member.equipment_id)).map((member) => member.equipment_id),
                          confirmed: false,
                        }
                        setRequest(payload)
                        prepare.mutate(payload)
                      }}
                      disabled={!selectedCount || prepare.isPending}
                    >
                      Appliquer le type {group.proposed_type} aux {selectedCount}
                    </Button>
                  </div>
                ) : null}
              </article>
            ))}
          </div>
          {plan && request ? (
            <div className="rounded border border-border p-3 text-xs flex flex-col gap-1">
              <p className="font-semibold">Résumé avant écriture</p>
              <p>{plan.equipment_count} matériels recevront le type {plan.proposed_type}</p>
              <p>Confiance {CONFIDENCE[plan.confidence] || plan.confidence}</p>
              <p>{plan.rule}</p>
              <Button size="sm" variant="primary" onClick={() => confirm.mutate(request)} disabled={confirm.isPending}>Confirmer l'écriture du type</Button>
            </div>
          ) : null}
          {summary.pending_review ? (
            <p className="text-[11px] text-text-muted">
              {summary.pending_review} matériels restent en « Type à qualifier » dans la clôture SP. Aucune proposition automatique.
            </p>
          ) : null}
          {(report.individual || []).length ? (
            <div>
              <p className="text-sm font-semibold">À valider individuellement</p>
              {report.individual.map((item) => (
                <p key={item.equipment_id} className="text-[11px]">
                  {item.code} · {item.ralab_label || '—'}
                  {item.source_label ? ` · source ${item.source_label}` : ''}
                  {' · '}{item.reason}
                  {item.detail ? ` · ${item.detail}` : ''}
                  {item.possible_types?.length ? ` · types possibles ${item.possible_types.join(', ')}` : ''}
                </p>
              ))}
            </div>
          ) : null}
        </div>
      )}
    </div>
  )
}
