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

function asEntry(item) {
  if (!item || typeof item !== 'object') {
    const label = String(item || '').trim()
    if (!label) return null
    return { key: `historique:${fold(label)}`, label, email: '', source: 'historique', hint: '' }
  }
  const label = String(item.label || item.display_name || '').trim()
  const email = String(item.email || '').trim().toLowerCase()
  const source = ['officiel', 'externe', 'historique'].includes(item.source)
    ? item.source
    : (email ? 'officiel' : 'historique')
  const key = String(item.key || (source === 'officiel' && email ? `officiel:${email}` : `${source}:${fold(label)}`))
  if (!label && !email) return null
  return {
    key,
    label: label || email,
    email: source === 'externe' ? '' : email,
    source,
    hint: String(item.hint || '').trim(),
  }
}

function cleanEntries(values) {
  const seen = new Set()
  const result = []
  ;(Array.isArray(values) ? values : []).forEach((item) => {
    const entry = asEntry(item)
    if (!entry || seen.has(entry.key)) return
    seen.add(entry.key)
    result.push(entry)
  })
  return result
}

export default function PersonMultiSelect({
  options = [],
  value = [],
  onChange,
  disabled = false,
  addLabel = '+ Ajouter',
  allowExternal = false,
}) {
  const entryMode = allowExternal || options.some((item) => item && typeof item === 'object') || value.some((item) => item && typeof item === 'object')
  const rootRef = useRef(null)
  const searchRef = useRef(null)
  const listId = useId()
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const selected = useMemo(
    () => (entryMode ? cleanEntries(value) : cleanList(value)),
    [entryMode, value],
  )
  const available = useMemo(() => {
    const needle = fold(query)
    if (!entryMode) {
      const chosen = new Set(selected.map(fold))
      return cleanList(options).filter((label) => !chosen.has(fold(label)) && (!needle || fold(label).includes(needle)))
    }
    const chosen = new Set(selected.map((item) => item.key))
    return cleanEntries(options).filter((item) => !chosen.has(item.key) && (!needle || fold(`${item.label} ${item.hint} ${item.email}`).includes(needle)))
  }, [entryMode, options, query, selected])
  const externalLabel = String(query || '').trim()
  const showExternal = entryMode && allowExternal && externalLabel && !selected.some((item) => fold(item.label) === fold(externalLabel) && item.source === 'externe')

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
    onChange?.(entryMode ? cleanEntries(next) : cleanList(next))
  }

  function add(entry) {
    commit([...selected, entry])
    setQuery('')
    setOpen(false)
  }

  function remove(entry) {
    if (entryMode) commit(selected.filter((item) => item.key !== entry.key))
    else commit(selected.filter((item) => fold(item) !== fold(entry)))
  }

  function chipLabel(entry) {
    if (!entryMode) return entry
    if (entry.source === 'externe') return `${entry.label} · externe`
    if (entry.source === 'historique') return `${entry.label} · texte historique`
    return entry.label
  }

  return (
    <div ref={rootRef} className="relative">
      <div className={`flex min-h-10 flex-wrap items-center gap-1 rounded border border-border bg-bg px-2 py-1 ${disabled ? 'opacity-70' : ''}`}>
        {selected.map((entry) => (
          <span key={entryMode ? entry.key : entry} className="inline-flex max-w-full items-center gap-1 rounded bg-[#eef3f8] px-2 py-1 text-[13px] text-[#1d4e89]">
            <span className="truncate">{chipLabel(entry)}</span>
            {disabled ? null : (
              <button
                type="button"
                className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded text-[15px] leading-none text-[#1d4e89]"
                aria-label={`Retirer ${entryMode ? entry.label : entry}`}
                onClick={() => remove(entry)}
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
              if (event.key === 'Enter' && available.length === 1 && !showExternal) {
                event.preventDefault()
                add(available[0])
              }
            }}
            placeholder="Rechercher"
            className="w-full border-b border-border px-3 py-3 text-sm outline-none"
          />
          <ul className="max-h-60 overflow-auto">
            {available.map((entry) => (
              <li key={entryMode ? entry.key : entry}>
                <button
                  type="button"
                  className="w-full px-3 py-3 text-left text-sm text-text hover:bg-slate-50"
                  onClick={() => add(entry)}
                >
                  <span className="block">{entryMode ? entry.label : entry}</span>
                  {entryMode && (entry.hint || entry.email) ? (
                    <span className="block text-[11px] text-text-muted">{[entry.hint, entry.email].filter(Boolean).join(' · ')}</span>
                  ) : null}
                </button>
              </li>
            ))}
            {showExternal ? (
              <li>
                <button
                  type="button"
                  className="w-full px-3 py-3 text-left text-sm text-text hover:bg-slate-50"
                  onClick={() => add({ key: `externe:${fold(externalLabel)}`, label: externalLabel, email: '', source: 'externe' })}
                >
                  Ajouter « {externalLabel} » comme intervenant externe
                </button>
              </li>
            ) : null}
            {available.length || showExternal ? null : (
              <li className="px-3 py-3 text-sm text-text-muted">Aucun résultat</li>
            )}
          </ul>
        </div>
      ) : null}
    </div>
  )
}
