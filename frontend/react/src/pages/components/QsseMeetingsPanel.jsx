/**
 * Mini-agenda QSSE / FNC — création et suivi des réunions exploitation / CODIR.
 * Les réunions se reflètent dans le planning général (kind reunion_fnc).
 */
import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { CalendarDays, Plus, RefreshCw } from 'lucide-react'
import { qualiteApi } from '@/services/api'

const MEETING_TYPES = [
  { value: 'exploitation', label: 'Exploitation' },
  { value: 'codir', label: 'CODIR' },
  { value: 'autre', label: 'Autre' },
]

const MEETING_STATUTS = ['A planifier', 'Planifie', 'En cours', 'Termine', 'Annule']

const EMPTY_FORM = {
  title: 'Réunion exploitation FNC',
  meeting_type: 'exploitation',
  statut: 'Planifie',
  date_debut: '',
  date_fin: '',
  lieu: '',
  organisateur: 'QSSE',
  ordre_du_jour: '',
  notes: '',
}

function formatDateFr(iso) {
  const text = String(iso || '').trim()
  if (!/^\d{4}-\d{2}-\d{2}$/.test(text)) return text || '—'
  const [y, m, d] = text.split('-')
  return `${d}/${m}/${y}`
}

function typeLabel(value) {
  return MEETING_TYPES.find((item) => item.value === value)?.label || value || '—'
}

function statutTone(statut) {
  const key = String(statut || '').toLowerCase()
  if (key.includes('annul')) return 'rose'
  if (key.includes('termin')) return 'green'
  if (key.includes('cours')) return 'amber'
  if (key.includes('planif')) return 'sky'
  return 'slate'
}

function Badge({ children, tone = 'slate' }) {
  const cls = {
    green: 'bg-[#eaf3de] text-[#3b6d11]',
    amber: 'bg-[#faeeda] text-[#854f0b]',
    sky: 'bg-[#e6f1fb] text-[#185fa5]',
    rose: 'bg-[#fcebeb] text-[#a32d2d]',
    slate: 'bg-[#f1efe8] text-[#5f5e5a]',
    violet: 'bg-[#eeedfe] text-[#534ab7]',
  }[tone] || 'bg-[#f1efe8] text-[#5f5e5a]'
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold ${cls}`}>
      {children}
    </span>
  )
}

export default function QsseMeetingsPanel() {
  const queryClient = useQueryClient()
  const [searchParams, setSearchParams] = useSearchParams()
  const selectedFromUrl = String(searchParams.get('meeting') || '').trim()

  const [formOpen, setFormOpen] = useState(false)
  const [form, setForm] = useState(EMPTY_FORM)
  const [formError, setFormError] = useState('')
  const [selectedId, setSelectedId] = useState(selectedFromUrl)
  const [typeFilter, setTypeFilter] = useState('')
  const [includeCancelled, setIncludeCancelled] = useState(false)

  const meetingsQuery = useQuery({
    queryKey: ['qsse-meetings'],
    queryFn: () => qualiteApi.qsse.meetings(),
  })

  const createMutation = useMutation({
    mutationFn: (payload) => qualiteApi.qsse.createMeeting(payload),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ['qsse-meetings'] })
      queryClient.invalidateQueries({ queryKey: ['planning-items'] })
      const id = data?.item?.id
      if (id) {
        setSelectedId(String(id))
        setSearchParams({ meeting: String(id) })
      }
      setFormOpen(false)
      setForm(EMPTY_FORM)
      setFormError('')
    },
    onError: (err) => {
      setFormError(err?.message || 'Création impossible.')
    },
  })

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }) => qualiteApi.qsse.updateMeeting(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['qsse-meetings'] })
      queryClient.invalidateQueries({ queryKey: ['planning-items'] })
    },
  })

  const cancelMutation = useMutation({
    mutationFn: (id) => qualiteApi.qsse.deleteMeeting(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['qsse-meetings'] })
      queryClient.invalidateQueries({ queryKey: ['planning-items'] })
    },
  })

  useEffect(() => {
    if (selectedFromUrl) setSelectedId(selectedFromUrl)
  }, [selectedFromUrl])

  const items = useMemo(() => {
    const rows = meetingsQuery.data?.items || []
    return rows.filter((row) => {
      if (!includeCancelled && row.statut === 'Annule') return false
      if (typeFilter && row.meeting_type !== typeFilter) return false
      return true
    })
  }, [meetingsQuery.data, includeCancelled, typeFilter])

  const selected = items.find((row) => String(row.id) === String(selectedId))
    || (meetingsQuery.data?.items || []).find((row) => String(row.id) === String(selectedId))
    || null

  function openCreate() {
    setForm({
      ...EMPTY_FORM,
      date_debut: '2026-12-10',
      date_fin: '2026-12-10',
    })
    setFormError('')
    setFormOpen(true)
  }

  function submitCreate() {
    if (!form.date_debut) {
      setFormError('La date de début est obligatoire.')
      return
    }
    createMutation.mutate({
      title: form.title,
      meeting_type: form.meeting_type,
      statut: form.statut,
      date_debut: form.date_debut,
      date_fin: form.date_fin || form.date_debut,
      lieu: form.lieu,
      organisateur: form.organisateur,
      ordre_du_jour: form.ordre_du_jour,
      notes: form.notes,
    })
  }

  function selectMeeting(id) {
    setSelectedId(String(id))
    setSearchParams({ meeting: String(id) })
  }

  return (
    <div className="flex h-full min-h-0 flex-1 flex-col gap-3 overflow-auto p-4">
      <div className="rounded-xl border border-[#efd36b] bg-[#fffdf2] px-4 py-2 text-[12px] text-[#7a5b12]">
        Planning QSSE / FNC — les réunions apparaissent aussi dans le planning général (filtre « Réunions FNC »).
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-2 text-[13px] font-black text-[#003170]">
          <CalendarDays className="h-4 w-4" />
          Réunions QSSE
        </div>
        <select
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className="rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px]"
        >
          <option value="">Tous types</option>
          {MEETING_TYPES.map((item) => (
            <option key={item.value} value={item.value}>{item.label}</option>
          ))}
        </select>
        <label className="inline-flex items-center gap-1.5 text-[11px] text-text-muted">
          <input
            type="checkbox"
            checked={includeCancelled}
            onChange={(e) => setIncludeCancelled(e.target.checked)}
          />
          Afficher annulées
        </label>
        <button
          type="button"
          onClick={() => meetingsQuery.refetch()}
          className="inline-flex items-center gap-1 rounded-lg border border-border bg-white px-2.5 py-1.5 text-[11px] font-semibold"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Actualiser
        </button>
        <button
          type="button"
          onClick={openCreate}
          className="ml-auto inline-flex items-center gap-1.5 rounded-xl border border-[#003170] bg-[#003170] px-3 py-1.5 text-[11px] font-bold text-white"
        >
          <Plus className="h-3.5 w-3.5" />
          Nouvelle réunion
        </button>
        <Link
          to="/planning"
          className="rounded-xl border border-border bg-white px-3 py-1.5 text-[11px] font-semibold text-[#003170]"
        >
          Voir planning général
        </Link>
      </div>

      {formOpen ? (
        <div className="rounded-xl border border-[#003170]/25 bg-[#f8fafc] p-4">
          <div className="mb-3 text-[13px] font-black text-[#003170]">Ajouter une réunion</div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <label className="block sm:col-span-2">
              <span className="mb-1 block text-[10px] font-semibold uppercase text-text-muted">Titre</span>
              <input
                value={form.title}
                onChange={(e) => setForm((cur) => ({ ...cur, title: e.target.value }))}
                className="w-full rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px]"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[10px] font-semibold uppercase text-text-muted">Type</span>
              <select
                value={form.meeting_type}
                onChange={(e) => setForm((cur) => ({ ...cur, meeting_type: e.target.value }))}
                className="w-full rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px]"
              >
                {MEETING_TYPES.map((item) => (
                  <option key={item.value} value={item.value}>{item.label}</option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="mb-1 block text-[10px] font-semibold uppercase text-text-muted">Date début *</span>
              <input
                type="date"
                value={form.date_debut}
                onChange={(e) => setForm((cur) => ({
                  ...cur,
                  date_debut: e.target.value,
                  date_fin: cur.date_fin || e.target.value,
                }))}
                className="w-full rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px]"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[10px] font-semibold uppercase text-text-muted">Date fin</span>
              <input
                type="date"
                value={form.date_fin}
                onChange={(e) => setForm((cur) => ({ ...cur, date_fin: e.target.value }))}
                className="w-full rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px]"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[10px] font-semibold uppercase text-text-muted">Statut</span>
              <select
                value={form.statut}
                onChange={(e) => setForm((cur) => ({ ...cur, statut: e.target.value }))}
                className="w-full rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px]"
              >
                {MEETING_STATUTS.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </label>
            <label className="block">
              <span className="mb-1 block text-[10px] font-semibold uppercase text-text-muted">Organisateur</span>
              <input
                value={form.organisateur}
                onChange={(e) => setForm((cur) => ({ ...cur, organisateur: e.target.value }))}
                className="w-full rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px]"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[10px] font-semibold uppercase text-text-muted">Lieu</span>
              <input
                value={form.lieu}
                onChange={(e) => setForm((cur) => ({ ...cur, lieu: e.target.value }))}
                className="w-full rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px]"
              />
            </label>
            <label className="block sm:col-span-2 lg:col-span-3">
              <span className="mb-1 block text-[10px] font-semibold uppercase text-text-muted">Ordre du jour</span>
              <textarea
                value={form.ordre_du_jour}
                onChange={(e) => setForm((cur) => ({ ...cur, ordre_du_jour: e.target.value }))}
                rows={2}
                className="w-full rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px]"
              />
            </label>
          </div>
          {formError ? (
            <div className="mt-3 rounded-lg border border-[#f5c2c2] bg-[#fcebeb] px-3 py-2 text-[12px] text-[#a32d2d]">
              {formError}
            </div>
          ) : null}
          <div className="mt-3 flex gap-2">
            <button
              type="button"
              onClick={submitCreate}
              disabled={createMutation.isPending}
              className="rounded-xl border border-[#003170] bg-[#003170] px-3 py-1.5 text-[11px] font-bold text-white"
            >
              {createMutation.isPending ? 'Création…' : 'Créer et publier au planning'}
            </button>
            <button
              type="button"
              onClick={() => setFormOpen(false)}
              className="rounded-xl border border-border bg-white px-3 py-1.5 text-[11px] font-semibold"
            >
              Annuler
            </button>
          </div>
        </div>
      ) : null}

      <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="overflow-hidden rounded-xl border border-border bg-white">
          {meetingsQuery.isLoading ? (
            <div className="p-6 text-center text-[12px] text-text-muted">Chargement des réunions…</div>
          ) : meetingsQuery.isError ? (
            <div className="p-6 text-center text-[12px] text-[#a32d2d]">
              {meetingsQuery.error?.message || 'Erreur de chargement.'}
            </div>
          ) : (
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="bg-bg text-left text-[11px] text-text-muted">
                  <th className="border-b border-border px-3 py-2">Réf.</th>
                  <th className="border-b border-border px-3 py-2">Titre</th>
                  <th className="border-b border-border px-3 py-2">Type</th>
                  <th className="border-b border-border px-3 py-2">Date</th>
                  <th className="border-b border-border px-3 py-2">Statut</th>
                </tr>
              </thead>
              <tbody>
                {items.map((row) => (
                  <tr
                    key={row.id}
                    onClick={() => selectMeeting(row.id)}
                    className={`cursor-pointer border-b border-border hover:bg-bg ${
                      String(selectedId) === String(row.id) ? 'bg-[#eeeffe]' : ''
                    }`}
                  >
                    <td className="px-3 py-2 font-mono text-[11px] font-bold text-[#003170]">{row.reference}</td>
                    <td className="px-3 py-2 text-[12px]">{row.title}</td>
                    <td className="px-3 py-2"><Badge tone="violet">{typeLabel(row.meeting_type)}</Badge></td>
                    <td className="px-3 py-2 text-[12px]">{formatDateFr(row.date_debut)}</td>
                    <td className="px-3 py-2"><Badge tone={statutTone(row.statut)}>{row.statut}</Badge></td>
                  </tr>
                ))}
                {!items.length ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-[12px] text-text-muted">
                      Aucune réunion — crée « Réunion exploitation FNC ».
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          )}
        </div>

        <aside className="rounded-xl border border-border bg-white p-4 self-start">
          {!selected ? (
            <div className="text-[12px] text-text-muted">Sélectionne une réunion pour voir le détail.</div>
          ) : (
            <div className="space-y-3">
              <div>
                <div className="text-[15px] font-black text-[#003170]">{selected.reference}</div>
                <div className="text-[12px] text-text-muted">{selected.title}</div>
              </div>
              <div className="flex flex-wrap gap-1.5">
                <Badge tone="violet">{typeLabel(selected.meeting_type)}</Badge>
                <Badge tone={statutTone(selected.statut)}>{selected.statut}</Badge>
              </div>
              <div className="space-y-1 text-[12px]">
                <div><span className="text-text-muted">Date :</span> <strong>{formatDateFr(selected.date_debut)}</strong></div>
                <div><span className="text-text-muted">Organisateur :</span> <strong>{selected.organisateur || '—'}</strong></div>
                <div><span className="text-text-muted">Lieu :</span> <strong>{selected.lieu || '—'}</strong></div>
              </div>
              {selected.ordre_du_jour ? (
                <div className="rounded-lg border border-border bg-bg px-3 py-2 text-[12px]">
                  <div className="text-[10px] font-black uppercase text-text-muted">Ordre du jour</div>
                  <p className="mt-1 whitespace-pre-wrap">{selected.ordre_du_jour}</p>
                </div>
              ) : null}
              <label className="block">
                <span className="mb-1 block text-[10px] font-semibold uppercase text-text-muted">Changer statut</span>
                <select
                  value={selected.statut}
                  onChange={(e) => updateMutation.mutate({ id: selected.id, payload: { statut: e.target.value } })}
                  className="w-full rounded-lg border border-border bg-white px-2.5 py-1.5 text-[12px]"
                >
                  {MEETING_STATUTS.map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
              </label>
              {selected.statut !== 'Annule' ? (
                <button
                  type="button"
                  onClick={() => {
                    if (confirm(`Annuler la réunion ${selected.reference} ?`)) {
                      cancelMutation.mutate(selected.id)
                    }
                  }}
                  className="w-full rounded-lg border border-[#f5c2c2] bg-[#fcebeb] px-3 py-1.5 text-[11px] font-semibold text-[#a32d2d]"
                >
                  Annuler la réunion
                </button>
              ) : null}
            </div>
          )}
        </aside>
      </div>
    </div>
  )
}
