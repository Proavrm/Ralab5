import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useAuth } from '@/hooks/useAuth'
import { authApi } from '@/services/api'
import {
  openPreparedSession,
  readProgrammingReturn,
  returnToProgrammingSession,
} from '@/lib/sessionPreview'

export function SessionPreviewBanner() {
  const { user } = useAuth()
  const stored = readProgrammingReturn()
  if (!stored?.user?.email || stored.user.email === user?.email) return null

  const post = user?.employment_level_label || ''

  return (
    <div className="flex items-center justify-between gap-3 bg-[#003170] px-3 py-1.5 text-white">
      <p className="min-w-0 truncate text-xs">
        Préparation : session de{' '}
        <span className="font-semibold">{user?.display_name || user?.email}</span>
        {post ? ` — ${post}` : ''}
      </p>
      <button
        type="button"
        onClick={returnToProgrammingSession}
        className="shrink-0 rounded-md bg-[#ffcc00] px-2.5 py-1 text-xs font-semibold text-[#003170]"
      >
        Revenir à {stored.user.display_name || 'ma session'}
      </button>
    </div>
  )
}

export function SessionPreviewButton({ enabled }) {
  const { user } = useAuth()
  const [open, setOpen] = useState(false)
  const [people, setPeople] = useState(null)
  const [error, setError] = useState('')
  const [pending, setPending] = useState('')
  const [menuBox, setMenuBox] = useState(null)
  const boxRef = useRef(null)
  const menuRef = useRef(null)
  const inPreview = Boolean(readProgrammingReturn()?.user?.email)

  useEffect(() => {
    if (!open) return undefined
    let cancelled = false
    authApi.previewUsers()
      .then((rows) => {
        if (!cancelled) setPeople(Array.isArray(rows) ? rows : [])
      })
      .catch((err) => {
        if (!cancelled) setError(err?.message || 'Liste indisponible')
      })

    function onPointerDown(event) {
      if (boxRef.current?.contains(event.target)) return
      if (menuRef.current?.contains(event.target)) return
      setOpen(false)
    }
    document.addEventListener('mousedown', onPointerDown)
    return () => {
      cancelled = true
      document.removeEventListener('mousedown', onPointerDown)
    }
  }, [open])

  function toggle() {
    if (open) {
      setOpen(false)
      return
    }
    const rect = boxRef.current?.getBoundingClientRect()
    setMenuBox(rect ? { top: rect.bottom + 4, left: rect.left } : null)
    setOpen(true)
  }

  if (!enabled || inPreview) return null

  const others = (people || []).filter((person) => person.email !== user?.email)

  async function choose(person) {
    setPending(person.email)
    setError('')
    try {
      const data = await authApi.previewSession(person.email)
      openPreparedSession(data)
    } catch (err) {
      setError(err?.message || 'Ouverture impossible')
      setPending('')
    }
  }

  return (
    <div className="relative" ref={boxRef}>
      <button
        type="button"
        onClick={toggle}
        className="inline-flex items-center gap-1.5 rounded-lg border border-transparent px-2.5 py-1 text-xs font-semibold leading-none text-text-muted transition-colors hover:border-[#ffcc00]/35 hover:bg-[#ffcc00]/10 hover:text-[#003170]"
        aria-expanded={open}
      >
        Voir une session
      </button>
      {open && menuBox ? createPortal(
        <div
          ref={menuRef}
          className="max-h-96 w-80 overflow-y-auto rounded-lg border border-border bg-surface shadow-lg"
          style={{ position: 'fixed', top: menuBox.top, left: menuBox.left, zIndex: 80 }}
        >
          <p className="px-3 py-2 text-[11px] leading-snug text-text-muted">
            Ouvre l&apos;application comme cette personne, pour préparer son écran.
          </p>
          {error ? <p className="px-3 pb-2 text-xs text-red-700">{error}</p> : null}
          {people === null && !error ? <p className="px-3 py-2 text-xs text-text-muted">Chargement…</p> : null}
          {people && others.length === 0 && !error ? (
            <p className="px-3 py-2 text-xs text-text-muted">Aucun autre utilisateur actif.</p>
          ) : null}
          {others.map((person) => (
            <button
              key={person.email}
              type="button"
              disabled={Boolean(pending)}
              onClick={() => choose(person)}
              className="flex w-full flex-col items-start border-t border-border px-3 py-2 text-left hover:bg-[#ffcc00]/15 disabled:opacity-50"
            >
              <span className="text-sm font-semibold text-[#003170]">{person.display_name}</span>
              <span className="text-[11px] text-text-muted">
                {person.employment_level_label || person.employment_level_code || 'Poste non renseigné'}
                {person.service_code ? ` · ${person.service_code}` : ''}
              </span>
            </button>
          ))}
        </div>,
        document.body,
      ) : null}
    </div>
  )
}
