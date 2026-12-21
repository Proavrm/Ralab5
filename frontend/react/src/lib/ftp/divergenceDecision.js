export const DIVERGENCE_STATE = {
  a_traiter: 'À traiter',
  resolue: 'Résolue',
  acceptee: 'Acceptée',
  ignoree: 'Ignorée',
}

export function divergenceStateLabel(record) {
  const decision = record?.decision?.decision || ''
  if (record?.etat === 'acceptee' || decision === 'accepter') return 'Acceptée'
  if (record?.etat === 'ignoree' || decision === 'ignorer') return 'Ignorée'
  if (decision === 'corriger') return 'Corrigée'
  if (decision === 'conserver') return 'Valeurs conservées'
  if (decision === 'retenir') return 'Valeur retenue'
  return DIVERGENCE_STATE[record?.etat] || 'À traiter'
}

function decimals(value) {
  const text = String(value ?? '').trim().replace(',', '.')
  const index = text.indexOf('.')
  return index === -1 ? 0 : text.length - index - 1
}

export function divergenceNature(item) {
  const stated = item?.nature
  if (stated === 'contradiction' || stated === 'observation' || stated === 'precision') return stated
  const values = item?.valeurs || []
  if (values.length >= 2) {
    const numbers = values.map((value) => Number(String(value).replace(',', '.')))
    if (numbers.every((value) => Number.isFinite(value))) {
      const digits = Math.min(...values.map(decimals))
      const factor = 10 ** digits
      if (numbers.every((value) => Math.round(value * factor) === Math.round(numbers[0] * factor))) return 'precision'
    }
  }
  const text = `${item?.sujet || ''} ${item?.detail || ''}`.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
  if (/observation|remarque|precision/.test(text)) return 'observation'
  return 'contradiction'
}

export function divergenceKey(item) {
  if (item?.cle) return String(item.cle)
  return [item?.sujet || '', item?.detail || '', ...(item?.valeurs || [])].join(' | ')
}

export function divergenceRecords(contenu) {
  const decisions = contenu?.decisions_divergences || []
  return (contenu?.contradictions || []).map((item) => {
    const cle = divergenceKey(item)
    const decision = decisions.find((entry) => entry.cle === cle) || null
    const nature = divergenceNature(item)
    return {
      ...item,
      cle,
      nature,
      etat: decision?.etat || 'a_traiter',
      decision,
    }
  })
}

export function untreatedContradictions(contenu) {
  return divergenceRecords(contenu).filter((item) => item.nature === 'contradiction' && item.etat === 'a_traiter')
}

export function recordDivergenceDecision(contenu, { cle, etat, decision, commentaire = '', auteur = '', valeur = '', quand = '' }) {
  const current = (contenu?.decisions_divergences || []).filter((item) => item.cle !== cle)
  current.push({
    cle,
    etat,
    decision,
    commentaire,
    valeur_retenue: valeur,
    auteur,
    date: quand,
  })
  return { ...contenu, decisions_divergences: current, contradictions: contenu?.contradictions || [] }
}
