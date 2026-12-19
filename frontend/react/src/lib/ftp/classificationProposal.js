function fold(value) {
  return String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
}

export function classificationProposal({ designation = '', codification = '', norme = '', fileName = '', manual = null } = {}) {
  if (manual?.statut === 'valide' && manual?.famille_code) {
    return {
      retenue: true,
      certaine: true,
      famille: manual.famille_code,
      categorie: manual.categorie_code || '',
      motif: 'Classification retenue manuellement',
    }
  }
  const document = fold(`${designation} ${codification} ${norme}`)
  const file = fold(fileName)
  if (/\bbb\b/.test(document) && /0\s*\/\s*10/.test(document) && /clair/.test(document)) {
    return {
      retenue: false,
      certaine: true,
      famille: 'bitumineux',
      categorie: 'enrobes',
      type: 'BB',
      motif: 'Désignation BB 0/10 clair. La mention BBSG du nom de fichier n’est pas la désignation du produit.',
      bbsg: false,
    }
  }
  if (/\bbbsg\b/.test(file) && !/\bbbsg\b/.test(document)) {
    return {
      retenue: false,
      certaine: false,
      famille: '',
      categorie: '',
      motif: 'BBSG figure dans le nom du fichier et pas dans la désignation du produit.',
      bbsg: false,
    }
  }
  return { retenue: false, certaine: false, famille: '', categorie: '', motif: '', bbsg: false }
}

const IDENTITY_LABELS = [
  ['designation_europeenne', /^codification europeenne$|^designation europeenne$/],
  ['norme_produit', /^norme produit$|^norme$/],
  ['niveau_formulation', /niveau de formulation|formulation de niveau/],
  ['numero_etude', /^n(umero|o)? etude$/],
  ['numero_dossier', /^n(umero|o)? dossier$/],
  ['numero_automate', /^n(umero|o)? automate$/],
]

export function documentaryIdentifiers(resultats = []) {
  const found = {}
  for (const item of resultats) {
    const label = fold(item?.original?.libelle || item?.libelle)
    const text = String(item?.original?.valeur_texte || item?.original?.valeur || '').trim()
    if (!label || !text) continue
    for (const [key, pattern] of IDENTITY_LABELS) {
      if (!found[key] && pattern.test(label)) found[key] = text
    }
  }
  return found
}
