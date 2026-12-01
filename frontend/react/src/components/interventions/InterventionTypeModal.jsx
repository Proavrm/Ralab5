import { useEffect, useState } from 'react'
import Modal from '@/components/ui/Modal'
import {
  DIMENSIONING_STUDY_TYPE,
  INTERVENTION_FAMILIES,
  VISIT_QUALIFICATIONS,
  selectableInterventionTypes,
} from '@/lib/interventionFamilies'

export const INTERVENTION_TYPE_GROUPS = [
  {
    title: 'Familles d’intervention',
    items: INTERVENTION_FAMILIES,
  },
]

export const INTERVENTION_TYPE_OPTIONS = selectableInterventionTypes()

export function buildInterventionTypeOptions(currentValue = '') {
  return selectableInterventionTypes(currentValue)
}

export function applyInterventionTypeToPath(path, typeIntervention) {
  const [pathWithoutHash, hash = ''] = String(path || '').split('#')
  const [pathname, query = ''] = pathWithoutHash.split('?')
  const params = new URLSearchParams(query)

  if (typeIntervention) {
    params.set('type_intervention', typeIntervention)
  } else {
    params.delete('type_intervention')
  }

  const nextQuery = params.toString()
  return `${pathname}${nextQuery ? `?${nextQuery}` : ''}${hash ? `#${hash}` : ''}`
}

export default function InterventionTypeModal({
  open,
  onClose,
  onSelect,
  suggestedFamily = '',
  title = 'Choisir le type d’intervention',
  subtitle = '',
}) {
  const [visitsOpen, setVisitsOpen] = useState(false)

  useEffect(() => {
    if (!open) setVisitsOpen(false)
  }, [open])

  function select(value) {
    onSelect?.(value)
  }

  return (
    <Modal open={open} onClose={onClose} title={title} size="xl">
      <div className="flex flex-col gap-4">
        <div className="rounded-[10px] border border-border bg-bg px-4 py-3 text-[13px] leading-6 text-text-muted">
          <div className="font-medium text-text">Choisir la famille de l’intervention.</div>
          <div>Les méthodes d’essai se sélectionnent ensuite dans la fiche. Une intervention peut en contenir plusieurs. La finalité reste distincte de la famille.</div>
          {subtitle ? <div className="mt-2 text-[12px]">{subtitle}</div> : null}
        </div>

        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {INTERVENTION_FAMILIES.map((family) => {
            const suggested = suggestedFamily && suggestedFamily === family.value
            const isVisits = family.value === 'Visites et constats'
            return (
              <div
                key={family.value}
                className={`rounded-[12px] border bg-surface p-3 flex flex-col gap-2 ${suggested ? 'border-[#003170] ring-2 ring-[#003170]/20' : 'border-border'}`}
              >
                <button
                  type="button"
                  onClick={() => (isVisits ? setVisitsOpen((current) => !current) : select(family.value))}
                  className="w-full rounded-lg border border-transparent bg-bg px-3 py-3 text-left transition-colors hover:border-nge"
                >
                  <div className="text-[13px] font-semibold text-text">{family.value}</div>
                  <div className="mt-1 text-[12px] leading-5 text-text-muted">{family.description}</div>
                  {suggested ? <div className="mt-2 text-[11px] font-bold text-[#003170]">Famille proposée</div> : null}
                </button>
                {family.value === 'Autre intervention' ? (
                  <button
                    type="button"
                    onClick={() => select(DIMENSIONING_STUDY_TYPE)}
                    className="rounded-lg px-2 py-1 text-left text-[11px] font-bold text-[#003170] hover:bg-bg"
                  >
                    Circuit étude de dimensionnement
                  </button>
                ) : null}
              </div>
            )
          })}
        </div>

        {visitsOpen ? (
          <div className="rounded-[12px] border border-border bg-bg p-3">
            <div className="mb-2 text-[12px] font-bold text-text">Préciser la visite ou le constat</div>
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {VISIT_QUALIFICATIONS.map((item) => (
                <button
                  key={item}
                  type="button"
                  onClick={() => select(item)}
                  className="rounded-lg border border-border bg-surface px-3 py-2 text-left text-[13px] font-semibold text-text hover:border-nge"
                >
                  {item}
                </button>
              ))}
            </div>
          </div>
        ) : null}
      </div>
    </Modal>
  )
}
