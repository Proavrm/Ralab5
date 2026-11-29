export const ESSAI_QUICK_RESULT_LIMIT = 20

export function foldSearch(value) {
  return String(value || '')
    .trim()
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
}

export function ficheSearchText(fiche) {
  return [
    fiche?.chrono,
    fiche?.reference,
    fiche?.code,
    fiche?.essai_code,
    fiche?.code_feuille,
    fiche?.designation,
    fiche?.type_essai,
    fiche?.label,
    fiche?.chantier,
    fiche?.affaire_chantier,
    fiche?.site,
    fiche?.affaire_reference,
    fiche?.demande_reference,
    fiche?.echantillon_reference,
    fiche?.identity,
    fiche?.statut,
  ].filter(Boolean).join(' ')
}

function sameLabo(row, laboCode) {
  const wanted = foldSearch(laboCode)
  if (!wanted) return true
  const labo = foldSearch(row?.labo_code || row?.labo)
  if (!labo || labo === wanted) return true
  const refs = foldSearch([
    row?.chrono,
    row?.reference,
    row?.demande_reference,
    row?.affaire_reference,
    row?.echantillon_reference,
  ].filter(Boolean).join(' '))
  return refs.includes(`-${wanted}-`) || refs.startsWith(`${wanted}-`)
}

export function filterEssaiFiches(rows, {
  query = '',
  scope = 'all',
  code = '',
  chantier = '',
  laboCode = '',
} = {}) {
  const foldedQuery = foldSearch(query)
  const foldedCode = foldSearch(code)
  const foldedChantier = foldSearch(chantier)
  return (Array.isArray(rows) ? rows : []).filter((row) => {
    if (!sameLabo(row, laboCode)) return false
    if (scope !== 'all') {
      if (!foldedCode) return false
      const rowCode = foldSearch(row?.code || row?.essai_code || row?.code_feuille)
      if (rowCode !== foldedCode) return false
    }
    if (scope === 'chantier') {
      if (!foldedChantier) return false
      const rowChantier = foldSearch(row?.chantier || row?.affaire_chantier || row?.site)
      if (rowChantier !== foldedChantier) return false
    }
    if (!foldedQuery) return true
    return foldSearch(ficheSearchText(row)).includes(foldedQuery)
  })
}
