import { useEffect, useState } from 'react'

function text(value) {
  if (value === true) return 'modifications locales'
  if (value === false) return 'aucune'
  if (value === null || value === undefined || value === '') return 'non enregistré'
  return String(value)
}

function Row({ label, value }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-border/70 py-1.5 last:border-b-0">
      <span className="text-[11px] text-text-muted">{label}</span>
      <span className="max-w-[220px] truncate text-right text-[12px] font-semibold text-text">{text(value)}</span>
    </div>
  )
}

export default function RuntimeIdentity({ placement = 'chrome' }) {
  const [open, setOpen] = useState(false)
  const [info, setInfo] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!open) return undefined
    let cancelled = false
    setError('')
    fetch('/api/status')
      .then((response) => {
        if (!response.ok) throw new Error('statut indisponible')
        return response.json()
      })
      .then((payload) => {
        if (!cancelled) setInfo(payload)
      })
      .catch(() => {
        if (!cancelled) setError('Identité indisponible')
      })
    return () => {
      cancelled = true
    }
  }, [open])

  const buttonClass = placement === 'corner'
    ? 'fixed bottom-3 left-3 z-30 rounded-lg border border-white/20 bg-[#003170]/90 px-2.5 py-1 text-[11px] font-semibold text-white/90 hover:text-[#ffcc00]'
    : 'inline-flex items-center rounded-lg border border-transparent px-2.5 py-1 text-xs font-semibold leading-none text-text-muted transition-colors hover:border-[#ffcc00]/35 hover:bg-[#ffcc00]/10 hover:text-[#003170]'

  return (
    <>
      <button type="button" className={buttonClass} onClick={() => setOpen(true)}>
        Version
      </button>
      {open ? (
        <div className="fixed inset-0 z-50 flex items-end justify-end bg-black/20 p-4" onClick={() => setOpen(false)}>
          <div
            className="w-full max-w-sm rounded-xl border border-border bg-white p-4 shadow-xl"
            onClick={(event) => event.stopPropagation()}
            role="dialog"
            aria-label="Version exécutée"
          >
            <div className="mb-2 flex items-center justify-between">
              <h2 className="text-sm font-black text-[#003170]">Version exécutée</h2>
              <button type="button" className="text-xs font-semibold text-text-muted" onClick={() => setOpen(false)}>
                Fermer
              </button>
            </div>
            {error ? <p className="text-sm text-red-700">{error}</p> : null}
            {info ? (
              <div>
                <Row label="Version" value={info.version} />
                <Row label="Environnement" value={info.environment} />
                <Row label="Commit frontend" value={info.frontend_commit} />
                <Row label="Empreinte frontend" value={info.frontend_fingerprint} />
                <Row label="Build frontend" value={info.frontend_built_at} />
                <Row label="Modifications au build" value={info.frontend_dirty} />
                <Row label="Commit backend" value={info.backend_commit} />
                <Row label="Empreinte backend" value={info.backend_fingerprint} />
                <Row label="Démarrage backend" value={info.backend_started_at} />
                <Row label="Modifications au démarrage" value={info.backend_dirty} />
              </div>
            ) : null}
          </div>
        </div>
      ) : null}
    </>
  )
}
