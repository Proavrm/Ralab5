import { useEffect, useMemo, useRef } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { affairesApi } from '@/services/api'

const STORAGE_KEY = 'ralab.implantation.affaire'

function readSavedAffaire() {
  try {
    return sessionStorage.getItem(STORAGE_KEY) || ''
  } catch {
    return ''
  }
}

function writeSavedAffaire(value) {
  try {
    if (value) sessionStorage.setItem(STORAGE_KEY, value)
    else sessionStorage.removeItem(STORAGE_KEY)
  } catch {
    /* La sélection reste dans l’adresse de la page. */
  }
}

export function useImplantationAffaire() {
  const [params, setParams] = useSearchParams()
  const raw = String(params.get('affaire') || '').trim()
  const { data, isLoading, isError } = useQuery({
    queryKey: ['affaires'],
    queryFn: () => affairesApi.list(),
  })
  const affaires = Array.isArray(data) ? data : []
  const selected = useMemo(() => {
    if (!raw) return null
    return affaires.find((item) => String(item.uid) === raw || String(item.reference) === raw) || null
  }, [affaires, raw])

  function select(uid) {
    const value = uid ? String(uid) : ''
    writeSavedAffaire(value)
    const next = new URLSearchParams(params)
    if (value) next.set('affaire', value)
    else next.delete('affaire')
    setParams(next, { replace: true })
  }

  const restored = useRef(false)
  useEffect(() => {
    if (restored.current || raw || isLoading || affaires.length === 0) return
    restored.current = true
    const saved = readSavedAffaire()
    if (!saved) return
    const match = affaires.find((item) => String(item.uid) === saved || String(item.reference) === saved)
    if (match) select(match.uid)
  }, [raw, isLoading, affaires])

  return { affaires, selected, raw, select, isLoading, isError }
}

export function AffaireSelectControl({
  affaires,
  selected,
  select,
  isLoading,
  isError,
  id = 'implantation-affaire',
  tone = 'light',
}) {
  const light = tone === 'light'
  return (
    <div className="min-w-0">
      <label className={`mb-1 block text-[10px] font-semibold uppercase tracking-[0.12em] ${light ? 'text-white/70' : 'text-text-muted'}`} htmlFor={id}>
        Affaire
      </label>
      <select
        id={id}
        className={`w-full min-w-[240px] max-w-xl truncate rounded-md border px-2 py-1.5 text-sm ${
          light ? 'border-white/20 bg-white text-text' : 'border-border bg-bg text-text'
        }`}
        value={selected ? String(selected.uid) : ''}
        onChange={(event) => select(event.target.value)}
      >
        <option value="">{isLoading ? 'Chargement des affaires…' : 'Choisir une affaire'}</option>
        {affaires.map((affaire) => (
          <option key={affaire.uid} value={affaire.uid}>
            {affaire.reference}{affaire.chantier ? ` · ${String(affaire.chantier).trim()}` : ''}
          </option>
        ))}
      </select>
      {isError ? <p className={`mt-1 text-xs ${light ? 'text-red-200' : 'text-red-700'}`}>La liste des affaires n’a pas pu être lue.</p> : null}
    </div>
  )
}
