/** Liste unique des fiches d'une intervention. L'identité typée distingue les objets. */

import { formatInterventionCreneau } from './interventionCreneau.js'
import { formatDate } from './utils.js'

export function parseFicheIdentity(identity) {
  const [kind, rawId] = String(identity || '').split(':')
  const id = Number(rawId)
  if ((kind !== 'essai' && kind !== 'feuille') || !Number.isInteger(id) || id <= 0) return null
  return { kind, id }
}

function text(value) {
  return String(value || '').trim()
}

function isoDate(value) {
  const match = text(value).match(/^(\d{4}-\d{2}-\d{2})/)
  return match ? match[1] : ''
}

export function formatFichePrevue(item = {}) {
  if (item.programmation_explicite) {
    return formatInterventionCreneau({
      date_intervention: item.date_prevue,
      date_fin: item.date_fin_prevue,
      heure_debut: item.heure_debut_prevue,
      heure_fin: item.heure_fin_prevue,
    })
  }
  return formatFicheRealisation(item.date_realisee, item.date_realisee_fin)
}

export function formatFicheRealisation(start, end) {
  const first = isoDate(start)
  const second = isoDate(end)
  if (first && second && first !== second) {
    const [begin, finish] = first < second ? [first, second] : [second, first]
    const leading = begin.slice(0, 7) === finish.slice(0, 7) ? begin.slice(8, 10) : formatDate(begin)
    return `Du ${leading} au ${formatDate(finish)}`
  }
  if (first) return formatDate(first)
  if (second) return formatDate(second)
  return ''
}

export function recordedStamp(value) {
  const raw = text(value)
  const match = raw.match(/^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/)
  if (!match) return { label: '', title: '' }
  const label = formatDate(match[1])
  return { label, title: `${label} à ${match[2]}` }
}

export function buildInterventionFicheList(feuilles = [], essais = []) {
  const seen = new Set()
  const rows = []

  const push = (row) => {
    const parsed = parseFicheIdentity(row.identity)
    if (!parsed || seen.has(row.identity)) return
    seen.add(row.identity)
    rows.push({ ...row, subject_kind: parsed.kind, uid: parsed.id })
  }

  ;(Array.isArray(feuilles) ? feuilles : []).forEach((item) => {
    const id = Number(item?.uid)
    push({
      identity: item?.identity || `feuille:${id}`,
      code: text(item?.code || item?.code_feuille),
      designation: text(item?.designation || item?.label),
      chrono: text(item?.chrono || item?.reference),
      date: text(item?.date_essai || item?.date_feuille),
      date_prevue: text(item?.date_prevue),
      date_fin_prevue: text(item?.date_fin_prevue),
      heure_debut_prevue: text(item?.heure_debut_prevue),
      heure_fin_prevue: text(item?.heure_fin_prevue),
      programmation_explicite: Boolean(item?.programmation_explicite),
      date_realisee: text(item?.date_realisee),
      date_realisee_fin: text(item?.date_realisee_fin),
      created_at: text(item?.created_at),
      updated_at: text(item?.updated_at),
      statut: text(item?.statut),
      technicien: text(item?.technicien || item?.operateur),
      prevu_count: item?.prevu_count == null || item?.prevu_count === '' ? null : Number(item.prevu_count),
      mesures_count: item?.mesures_count == null ? null : Number(item.mesures_count),
      representation_id: Number(item?.representation_id) || null,
      revision_id: Number(item?.revision_id) || null,
      implantation_count: Number(item?.points_implantes ?? item?.points_count ?? 0),
      synthese: text(item?.synthese),
      source: text(item?.source_label),
      objet: text(item?.objet),
    })
  })

  ;(Array.isArray(essais) ? essais : []).forEach((item) => {
    const id = Number(item?.uid)
    push({
      identity: item?.identity || `essai:${id}`,
      code: text(item?.code || item?.essai_code || item?.code_essai),
      designation: text(item?.designation || item?.type_essai),
      chrono: text(item?.chrono),
      date: text(item?.date_essai || item?.date_debut || item?.date_fin),
      date_prevue: text(item?.date_prevue),
      date_fin_prevue: text(item?.date_fin_prevue),
      heure_debut_prevue: text(item?.heure_debut_prevue),
      heure_fin_prevue: text(item?.heure_fin_prevue),
      programmation_explicite: Boolean(item?.programmation_explicite),
      date_realisee: text(item?.date_realisee),
      date_realisee_fin: text(item?.date_realisee_fin),
      created_at: text(item?.created_at),
      updated_at: text(item?.updated_at),
      statut: text(item?.statut),
      technicien: text(item?.technicien || item?.operateur),
      prevu_count: item?.prevu_count == null || item?.prevu_count === '' ? null : Number(item.prevu_count),
      mesures_count: item?.mesures_count == null ? null : Number(item.mesures_count),
      implantation_count: 0,
      synthese: text(item?.synthese),
      source: text(item?.source_label),
      objet: 'essai',
    })
  })

  return rows
}
