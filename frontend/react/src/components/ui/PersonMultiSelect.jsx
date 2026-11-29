import { useEffect, useId, useMemo, useRef, useState } from 'react'

function fold(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
}

function cleanList(values) {
  const seen = new Set()
  const result = []
  ;(Array.isArray(values) ? values : []).forEach((item) => {
    const label = String(item || '').trim()
    const key = fold(label)
    if (!label || seen.has(key)) return
    seen.add(key)
    result.push(label)
  })
  return result
}

export default function PersonMultiSelect({
  options = [],
  value = [],
  onChange,
  disabled = false,
  addLabel = '+ Ajouter',
}) {
  const rootRef = useRef(null)
  const searchRef = useRef(null)
  const listId = useId()
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const selected = useMemo(() => cleanList(value), [value])
  const available = useMemo(() => {
    const chosen = new Set(selected.map(fold))
    const needle = fold(query)
    return cleanList(options).filter((label) => !chosen.has(fold(label)) && (!needle || fold(label).includes(needle)))
  }, [options, query, selected])

  useEffect(() => {
    if (!open) return undefined
    function closeOnOutside(event) {
      if (!rootRef.current?.contains(event.target)) setOpen(false)
    }
    function closeOnEscape(event) {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('pointerdown', closeOnOutside)
    document.addEventListener('keydown', closeOnEscape)
    return () => {
      document.removeEventListener('pointerdown', closeOnOutside)
      document.removeEventListener('keydown', closeOnEscape)
    }
  }, [open])

  useEffect(() => {
    if (open) searchRef.current?.focus()
  }, [open])

  function commit(next) {
    onChange?.(cleanList(next))
  }

  function add(label) {
    commit([...selected, label])
    setQuery('')
    setOpen(false)
  }

  function remove(label) {
    commit(selected.filter((item) => fold(item) !== fold(label)))
  }

  return (
    <div ref={rootRef} className="relative">
      <div className={`flex min-h-10 flex-wrap items-center gap-1 rounded border border-border bg-bg px-2 py-1 ${disabled ? 'opacity-70' : ''}`}>
        {selected.map((label) => (
          <span key={label} className="inline-flex max-w-full items-center gap-1 rounded bg-[#eef3f8] px-2 py-1 text-[13px] text-[#1d4e89]">
            <span className="truncate">{label}</span>
            {disabled ? null : (
              <button
                type="button"
                className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded text-[15px] leading-none text-[#1d4e89]"
                aria-label={`Retirer ${label}`}
                onClick={() => remove(label)}
              >
                ×
              </button>
            )}
          </span>
        ))}
        <button
          type="button"
          className="min-h-9 flex-1 px-1 text-left text-sm text-text-muted disabled:cursor-not-allowed"
          aria-expanded={open}
          aria-controls={listId}
          disabled={disabled}
          onClick={() => setOpen(true)}
        >
          {addLabel}
        </button>
        <button
          type="button"
          className="inline-flex h-9 w-9 shrink-0 items-center justify-center text-text-muted disabled:cursor-not-allowed"
          aria-label="Ouvrir la recherche"
          disabled={disabled}
          onClick={() => setOpen((current) => !current)}
        >
          <span aria-hidden="true">▾</span>
        </button>
      </div>
      {open && !disabled ? (
        <div id={listId} className="absolute z-30 mt-1 w-full overflow-hidden rounded border border-border bg-white shadow-lg">
          <input
            ref={searchRef}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && available.length === 1) {
                event.preventDefault()
                add(available[0])
              }
            }}
            placeholder="Rechercher"
            className="w-full border-b border-border px-3 py-3 text-sm outline-none"
          />
          <ul className="max-h-60 overflow-auto">
            {available.map((label) => (
              <li key={label}>
                <button
                  type="button"
                  className="w-full px-3 py-3 text-left text-sm text-text hover:bg-slate-50"
                  onClick={() => add(label)}
                >
                  {label}
                </button>
              </li>
            ))}
            {available.length ? null : (
              <li className="px-3 py-3 text-sm text-text-muted">Aucun résultat</li>
            )}
          </ul>
        </div>
      ) : null}
    </div>
  )
}
