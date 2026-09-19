import { createElement } from 'react'

export const SOURCE_TYPES = [
  { id: 'measured', label: 'Mesuré' },
  { id: 'ftp', label: 'FTP' },
  { id: 'catalog', label: 'Catalogue' },
  { id: 'normative', label: 'Normatif' },
  { id: 'user_input', label: 'Saisie' },
  { id: 'document', label: 'Document' },
  { id: 'document_reference', label: 'Référence documentaire' },
  { id: 'project_reference', label: 'Référence projet' },
  { id: 'structure_snapshot', label: 'Snapshot structure' },
  { id: 'calculated', label: 'Calculé' },
  { id: 'assumed', label: 'Hypothèse' },
  { id: 'legacy', label: 'Legacy' },
  { id: 'provisional', label: 'Provisoire' },
  { id: 'to_confirm', label: 'À confirmer' },
  { id: 'external_calculation', label: 'Calcul externe' },
]

export const SOURCE_TONES = {
  measured: 'bg-emerald-100 text-emerald-900 border-emerald-300',
  ftp: 'bg-teal-100 text-teal-900 border-teal-300',
  catalog: 'bg-violet-100 text-violet-900 border-violet-300',
  normative: 'bg-indigo-100 text-indigo-900 border-indigo-300',
  user_input: 'bg-cyan-100 text-cyan-900 border-cyan-300',
  document: 'bg-sky-100 text-sky-900 border-sky-300',
  document_reference: 'bg-sky-100 text-sky-900 border-sky-300',
  project_reference: 'bg-sky-100 text-sky-900 border-sky-300',
  structure_snapshot: 'bg-indigo-100 text-indigo-900 border-indigo-300',
  calculated: 'bg-slate-200 text-slate-800 border-slate-400',
  assumed: 'bg-amber-100 text-amber-950 border-amber-400',
  legacy: 'bg-stone-200 text-stone-800 border-stone-400',
  provisional: 'bg-orange-100 text-orange-950 border-orange-300',
  to_confirm: 'bg-yellow-100 text-yellow-950 border-yellow-400',
  external_calculation: 'bg-sky-100 text-sky-900 border-sky-300',
}

export function sourceLabel(type) {
  return SOURCE_TYPES.find((s) => s.id === type)?.label || type || '—'
}

export function tracedValueOf(payload) {
  if (payload == null) return null
  if (typeof payload === 'object' && 'value' in payload) return payload.value
  return payload
}

export function SourceChip({ type, status, title }) {
  const key = status || type || 'assumed'
  const tone = SOURCE_TONES[key] || SOURCE_TONES.assumed
  return createElement(
    'span',
    {
      title: title || '',
      className: `inline-flex rounded border px-1 py-0.5 text-[9px] font-bold uppercase tracking-wide ${tone}`,
    },
    sourceLabel(key),
  )
}
