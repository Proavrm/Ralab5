import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import { qualiteApi } from '@/services/api'

function SummaryCard({ label, value }) {
  return (
    <div className="rounded border border-border px-2 py-1">
      <div className="text-[10px] uppercase text-text-muted">{label}</div>
      <div className="text-sm font-semibold">{value}</div>
    </div>
  )
}

export default function EquipmentParkClosure() {
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  const [openId, setOpenId] = useState('tamis_informations')

  const load = useMutation({
    mutationFn: () => qualiteApi.equipment.parkClosure('SP'),
    onSuccess: (data) => {
      setReport(data)
      setError('')
    },
    onError: (err) => setError(err.message || 'Clôture impossible'),
  })

  const summary = report?.summary
  const open = (report?.review?.groups || []).find((group) => group.id === openId) || null

  return (
    <div className="flex flex-1 flex-col overflow-hidden min-h-0">
      <div className="flex flex-wrap items-center gap-2 px-6 py-3 border-b border-border shrink-0">
        <p className="text-xs text-text-muted flex-1">Périmètre SP. AUV réutilisera le même moteur, avec son propre classeur.</p>
        <Button size="sm" variant="primary" onClick={() => load.mutate()} disabled={load.isPending}>
          {load.isPending ? 'Lecture…' : 'Afficher la clôture SP'}
        </Button>
      </div>
      {error ? <p className="px-6 py-2 text-xs text-danger">{error}</p> : null}
      {!report ? (
        <p className="px-6 py-4 text-sm text-text-muted">La lecture ne modifie aucun matériel.</p>
      ) : (
        <div className="flex-1 overflow-auto px-6 py-3 flex flex-col gap-3">
          <p className="text-sm">Le parc SP est exploitable. Les matériels sans type restent en attente : Type à qualifier.</p>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
            <SummaryCard label="Parc total" value={summary.total} />
            <SummaryCard label="Avec type" value={summary.with_type} />
            <SummaryCard label="Sans type" value={summary.without_type} />
            <SummaryCard label="Qualifié" value={summary.qualified_label} />
            <SummaryCard label="Soumis à métrologie" value={summary.metrology_required} />
            <SummaryCard label="Non soumis" value={summary.metrology_not_required} />
            <SummaryCard label="Plans" value={summary.plans} />
            <SummaryCard label="Opérations" value={summary.operations} />
          </div>
          <div className="rounded border border-border px-3 py-2">
            <p className="text-sm font-semibold">Modèles de vérification</p>
            {(summary.templates || []).map((item) => (
              <p key={item.review_status} className="text-[11px]">{item.review_status} · {item.count}</p>
            ))}
            <p className="text-[11px] text-text-muted">Sessions {summary.sessions}</p>
          </div>
          <div className="rounded border border-border px-3 py-2">
            <p className="text-sm font-semibold">Lots SP</p>
            {(report.batches || []).map((batch) => (
              <p key={batch.batch_code} className="text-[11px]">
                {batch.site_scope || 'SP'} · phase {batch.phase || '—'} · {batch.batch_code} · {batch.equipment_changed} matériels · {batch.values_written} valeurs
                {batch.rollback_available ? ' · rollback disponible' : ''}
              </p>
            ))}
          </div>
          <div className="rounded border border-border px-3 py-2">
            <p className="text-sm font-semibold">Matériels à qualifier · {report.review.count}</p>
            <p className="text-[11px] text-text-muted">Ce n'est pas une anomalie bloquante.</p>
            <div className="flex flex-col gap-2 mt-2">
              {report.review.groups.map((group) => (
                <article key={group.id} className="rounded border border-border px-3 py-2">
                  <button type="button" className="text-left w-full" onClick={() => setOpenId(group.id)}>
                    <div className="text-sm font-semibold">{group.title} — {group.count}</div>
                    <div className="text-[11px] text-text-muted">Type à qualifier{group.reason ? ` · ${group.reason}` : ''}</div>
                  </button>
                  {openId === group.id ? (
                    <div className="mt-2 flex flex-col gap-1">
                      {group.members.map((member) => (
                        <p key={member.code} className="text-[11px]">
                          {member.code} · {member.label || '—'} · {member.review_status} · {member.reason}
                        </p>
                      ))}
                    </div>
                  ) : null}
                </article>
              ))}
            </div>
          </div>
          <div className="grid md:grid-cols-2 gap-3">
            <div className="rounded border border-border px-3 py-2 max-h-64 overflow-auto">
              <p className="text-sm font-semibold">Par type matériel</p>
              {report.by_type.map((item) => (
                <p key={item.equipment_type} className="text-[11px]">{item.count} × {item.equipment_type}</p>
              ))}
            </div>
            <div className="rounded border border-border px-3 py-2">
              <p className="text-sm font-semibold">Par état</p>
              {report.by_status.map((item) => (
                <p key={item.status} className="text-[11px]">{item.count} × {item.status}</p>
              ))}
            </div>
          </div>
          <p className="text-[11px] text-text-muted">{report.auv.note}</p>
        </div>
      )}
    </div>
  )
}
