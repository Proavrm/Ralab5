import { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Circle, Map as PlanIcon, Pencil } from 'lucide-react'
import { affaireAvailability, affaireAvailabilityLabel } from '@/lib/implantation/atelierDisplay'
import { affairesApi } from '@/services/api'
import { AFFAIRE_AVAILABILITY_KEY, listAffaireDisponibilite } from '@/services/implantationApi'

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
  const availabilityQuery = useQuery({
    queryKey: AFFAIRE_AVAILABILITY_KEY,
    queryFn: listAffaireDisponibilite,
  })
  const availability = useMemo(() => {
    const map = new Map()
    for (const row of Array.isArray(availabilityQuery.data) ? availabilityQuery.data : []) {
      map.set(String(row.affaire_id), { plan: Boolean(row.plan), brouillon: Boolean(row.brouillon) })
    }
    return map
  }, [availabilityQuery.data])
  const affaires = Array.isArray(data) ? data : []
  const selected = useMemo(() => {
    if (!raw) return null
    return affaires.find((item) => String(item.uid) === raw || String(item.reference) === raw) || null
  }, [affaires, raw])

  function select(uid) {
    const value = uid ? String(uid) : ''
    writeSavedAffaire(value)
    setParams((current) => {
      const next = new URLSearchParams(current)
      if (value) next.set('affaire', value)
      else next.delete('affaire')
      return next
    }, { replace: true })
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

  return {
    affaires,
    selected,
    raw,
    select,
    isLoading,
    isError,
    availability,
    availabilityReady: availabilityQuery.isSuccess,
    availabilityError: availabilityQuery.isError,
    refreshAvailability: () => { void availabilityQuery.refetch() },
  }
}

function affaireLabel(affaire) {
  const name = String(affaire?.chantier || '').trim()
  return name ? `${affaire.reference} · ${name}` : String(affaire?.reference || '')
}

const AFFAIRE_COLORS = {
  plan: { text: '#1f8a4c', icon: '#1f8a4c' },
  brouillon: { text: '#7a5b00', icon: '#7a5b00' },
  aucune: { text: '#3d4654', icon: '#6b7280' },
}

function AffaireMark({ kind }) {
  if (!kind) return <span className="inline-block h-3.5 w-3.5 shrink-0" />
  const tone = AFFAIRE_COLORS[kind] || AFFAIRE_COLORS.aucune
  const Icon = kind === 'plan' ? PlanIcon : kind === 'brouillon' ? Pencil : Circle
  return <Icon size={14} color={tone.icon} stroke={tone.icon} strokeWidth={2.25} aria-hidden="true" className="shrink-0" />
}

export function AffaireSelectControl({
  affaires,
  selected,
  select,
  isLoading,
  isError,
  availability,
  availabilityReady = false,
  availabilityError = false,
  refreshAvailability,
  id = 'implantation-affaire',
  tone = 'light',
}) {
  const light = tone === 'light'
  const [open, setOpen] = useState(false)
  const rootRef = useRef(null)
  const selectedKind = selected && availabilityReady
    ? affaireAvailability(availability?.get(String(selected.uid)))
    : null

  useEffect(() => {
    if (!open) return undefined
    function onPointer(event) {
      if (!rootRef.current?.contains(event.target)) setOpen(false)
    }
    function onKey(event) {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('pointerdown', onPointer)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('pointerdown', onPointer)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  function choose(uid) {
    select(uid)
    setOpen(false)
  }

  function toggle() {
    setOpen((current) => {
      const next = !current
      if (next && refreshAvailability) refreshAvailability()
      return next
    })
  }

  return (
    <div className="relative min-w-0 max-w-xl" ref={rootRef}>
      <label className={`mb-1 block text-[10px] font-semibold uppercase tracking-[0.12em] ${light ? 'text-white/70' : 'text-text-muted'}`} htmlFor={id}>
        Affaire
      </label>
      <button
        id={id}
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        title={selectedKind ? affaireAvailabilityLabel(selectedKind) : undefined}
        className={`flex w-full min-w-[240px] items-center gap-2 truncate rounded-md border bg-white px-2 py-1.5 text-left text-sm ${
          light ? 'border-white/30' : 'border-border'
        }`}
        style={{ color: selectedKind ? AFFAIRE_COLORS[selectedKind].text : '#172033' }}
        onClick={toggle}
      >
        <AffaireMark kind={selectedKind} />
        <span className="min-w-0 flex-1 truncate">
          {selected ? affaireLabel(selected) : (isLoading ? 'Chargement des affaires…' : 'Choisir une affaire')}
        </span>
      </button>
      {open ? (
        <ul role="listbox" aria-labelledby={id} className="absolute z-30 mt-1 max-h-72 w-full overflow-auto rounded-md border border-[#d5dbe3] bg-white py-1 text-[#172033] shadow-lg">
          <li>
            <button type="button" role="option" aria-selected={!selected} className="flex w-full items-center bg-white px-2 py-1.5 text-left text-sm text-[#3d4654] hover:bg-[#e7eef8]" onClick={() => choose('')}>
              Choisir une affaire
            </button>
          </li>
          {affaires.map((affaire) => {
            const kind = availabilityReady ? affaireAvailability(availability?.get(String(affaire.uid))) : null
            const tone = AFFAIRE_COLORS[kind] || AFFAIRE_COLORS.aucune
            const active = selected && String(selected.uid) === String(affaire.uid)
            return (
              <li key={affaire.uid}>
                <button
                  type="button"
                  role="option"
                  aria-selected={active}
                  title={kind ? affaireAvailabilityLabel(kind) : undefined}
                  className={`flex w-full items-center gap-2 px-2 py-1.5 text-left text-sm hover:bg-[#e7eef8] ${active ? 'bg-[#e7eef8]' : 'bg-white'}`}
                  style={{ color: tone.text }}
                  onClick={() => choose(affaire.uid)}
                >
                  <AffaireMark kind={kind} />
                  <span className="min-w-0 flex-1 truncate">{affaireLabel(affaire)}</span>
                </button>
              </li>
            )
          })}
        </ul>
      ) : null}
      {isError ? <p className={`mt-1 text-xs ${light ? 'text-red-200' : 'text-red-700'}`}>La liste des affaires n’a pas pu être lue.</p> : null}
      {availabilityError ? <p className={`mt-1 text-xs ${light ? 'text-red-200' : 'text-red-700'}`}>Le statut des affaires n’a pas pu être lu.</p> : null}
    </div>
  )
}
