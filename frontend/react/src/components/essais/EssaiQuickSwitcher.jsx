import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate, useSearchParams } from 'react-router-dom'
import Button from '@/components/ui/Button'
import { useAuth } from '@/hooks/useAuth'
import { buildConsultationOpenPath } from '@/lib/essaiFeuilleRoutes'
import { ESSAI_QUICK_RESULT_LIMIT, filterEssaiFiches } from '@/lib/essaiQuickSearch'
import { hasRole } from '@/lib/permissions'
import { findResponsibleLaboProfileByUser } from '@/lib/responsibleLaboProfiles'
import { findTechnicianProfileByUser } from '@/lib/technicianProfiles'
import { consultationApi } from '@/services/api'

const SCOPES = [
  { id: 'method', label: 'Même méthode' },
  { id: 'chantier', label: 'Même chantier' },
  { id: 'all', label: 'Tous les essais' },
]

function accessibleLaboCode(user) {
  if (!user || hasRole(user, ['admin'])) return ''
  const responsible = findResponsibleLaboProfileByUser(user)
  if (responsible?.laboCode) return String(responsible.laboCode).trim()
  const technician = findTechnicianProfileByUser(user)
  const technicianLabo = technician?.kind === 'person' ? technician.defaultLaboCodes?.[0] : ''
  return technicianLabo ? String(technicianLabo).trim() : ''
}

export default function EssaiQuickSwitcher({
  identity = '',
  code = '',
  chantier = '',
  dirty = false,
  onSave,
}) {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const { user } = useAuth()
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [scope, setScope] = useState('method')
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [pending, setPending] = useState(null)
  const [saving, setSaving] = useState(false)
  const [panelBox, setPanelBox] = useState(null)
  const anchorRef = useRef(null)
  const panelRef = useRef(null)
  const laboCode = accessibleLaboCode(user)
  const returnTo = searchParams.get('return_to') || ''

  useEffect(() => {
    if (!open) return undefined
    let cancelled = false
    setLoading(true)
    setError('')
    consultationApi.listFiches()
      .then((data) => {
        if (!cancelled) setRows(Array.isArray(data) ? data : [])
      })
      .catch((err) => {
        if (!cancelled) {
          setRows([])
          setError(err?.message || 'Recherche impossible.')
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => { cancelled = true }
  }, [open, laboCode])

  useLayoutEffect(() => {
    if (!open) return undefined
    function place() {
      const node = anchorRef.current
      if (!node) return
      const rect = node.getBoundingClientRect()
      const width = Math.max(rect.width, 560)
      const left = Math.min(rect.left, Math.max(8, window.innerWidth - width - 8))
      setPanelBox({ top: rect.bottom + 4, left, width })
    }
    place()
    window.addEventListener('resize', place)
    window.addEventListener('scroll', place, true)
    return () => {
      window.removeEventListener('resize', place)
      window.removeEventListener('scroll', place, true)
    }
  }, [open])

  useEffect(() => {
    if (!open) return undefined
    function onPointerDown(event) {
      const target = event.target
      if (anchorRef.current?.contains(target) || panelRef.current?.contains(target)) return
      setOpen(false)
      setPending(null)
    }
    document.addEventListener('pointerdown', onPointerDown)
    return () => document.removeEventListener('pointerdown', onPointerDown)
  }, [open])

  const matches = useMemo(() => filterEssaiFiches(rows, {
    query,
    scope,
    code,
    chantier,
    laboCode,
  }), [rows, query, scope, code, chantier, laboCode])
  const visible = matches.slice(0, ESSAI_QUICK_RESULT_LIMIT)

  function closePanel() {
    setOpen(false)
    setPending(null)
  }

  async function openFiche(fiche, mode) {
    const current = String(identity || '').trim()
    if (current && current === String(fiche?.identity || '').trim()) {
      closePanel()
      return
    }
    if (dirty && !mode) {
      setPending(fiche)
      return
    }
    if (mode === 'save') {
      if (typeof onSave !== 'function') return
      setSaving(true)
      try {
        const saved = await onSave()
        if (saved === false) return
      } catch {
        return
      } finally {
        setSaving(false)
      }
    }
    const target = buildConsultationOpenPath(fiche, returnTo)
    if (!target) {
      setError('Cette fiche n’a pas d’identité ouvrable.')
      return
    }
    closePanel()
    navigate(target)
  }

  const panel = open && panelBox ? createPortal(
    <div
      ref={panelRef}
      style={{ position: 'fixed', top: panelBox.top, left: panelBox.left, width: panelBox.width, zIndex: 80 }}
      className="max-h-72 overflow-auto rounded-lg border border-border bg-white shadow-lg"
    >
      {pending ? (
        <div className="flex flex-col gap-2 bg-white p-2">
          <p className="text-xs text-text">Des mesures ne sont pas enregistrées.</p>
          <div className="flex flex-wrap gap-1.5">
            <Button size="sm" variant="primary" disabled={saving || typeof onSave !== 'function'} onClick={() => openFiche(pending, 'save')}>
              {saving ? 'Enregistrement…' : 'Enregistrer et ouvrir'}
            </Button>
            <Button size="sm" variant="secondary" disabled={saving} onClick={() => openFiche(pending, 'discard')}>
              Quitter sans enregistrer
            </Button>
            <Button size="sm" variant="secondary" disabled={saving} onClick={() => setPending(null)}>
              Annuler
            </Button>
          </div>
        </div>
      ) : (
        <>
          {loading ? <p className="bg-white px-2.5 py-2 text-xs text-text-muted">Recherche…</p> : null}
          {error ? <p className="bg-white px-2.5 py-2 text-xs text-[#a32d2d]">{error}</p> : null}
          {!loading && !error && visible.length === 0 ? (
            <p className="bg-white px-2.5 py-2 text-xs text-text-muted">
              {scope === 'chantier' && !String(chantier || '').trim() ? 'Chantier non renseigné sur cette feuille.' : 'Aucun essai.'}
            </p>
          ) : null}
          {visible.map((row) => {
            const rowIdentity = String(row.identity || `${row.subject_kind || 'essai'}:${row.uid}`)
            const current = rowIdentity === String(identity || '')
            return (
              <button
                key={rowIdentity}
                type="button"
                onClick={() => openFiche(row)}
                className={`flex h-8 w-full shrink-0 items-center gap-3 border-t border-border px-2.5 text-left first:border-t-0 ${current ? 'bg-[#f4f7fb]' : 'bg-white hover:bg-bg'}`}
              >
                <span className="w-36 shrink-0 truncate text-[11px] font-semibold text-nge">{row.chrono || row.reference || rowIdentity}</span>
                <span className="w-28 shrink-0 truncate text-[11px] font-semibold">{row.code || row.essai_code || '—'}</span>
                <span className="min-w-0 flex-1 truncate text-[11px]">{row.designation || row.type_essai || '—'}</span>
                <span className="w-40 shrink-0 truncate text-[11px] text-text-muted">{row.chantier || row.affaire_chantier || '—'}</span>
                <span className="w-20 shrink-0 truncate text-right text-[10px] text-text-muted">{row.statut || '—'}</span>
              </button>
            )
          })}
          {matches.length > visible.length ? (
            <p className="border-t border-border bg-white px-2.5 py-1.5 text-[10px] text-text-muted">
              {visible.length} affichés sur {matches.length}. Affinez la recherche.
            </p>
          ) : null}
        </>
      )}
    </div>,
    document.body,
  ) : null

  return (
    <div ref={anchorRef} className="relative min-w-[240px] max-w-xl flex-1 rounded-xl border border-[#dbe1ea] bg-white px-2 py-1">
      <div className="flex min-w-0 items-center gap-1.5">
        <input
          value={query}
          onFocus={() => setOpen(true)}
          onChange={(event) => {
            setQuery(event.target.value)
            setOpen(true)
            setPending(null)
          }}
          placeholder="Chrono, méthode, chantier, affaire, demande…"
          aria-label="Rechercher un essai"
          className="h-8 min-w-0 flex-1 rounded-lg border border-border bg-bg px-2.5 text-xs outline-none focus:border-nge"
        />
        <div className="flex shrink-0 gap-1">
          {SCOPES.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setScope(item.id)
                setOpen(true)
              }}
              className={`h-8 rounded-md px-2 text-[10px] font-semibold ${scope === item.id ? 'bg-nge text-white' : 'bg-bg text-text-muted'}`}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>
      {panel}
    </div>
  )
}
