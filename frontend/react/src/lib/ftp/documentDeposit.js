/** Messages du dépôt réel. Le contexte de la page appelante n'entre pas ici. */

export function describeDeposit(result) {
  const name = result?.revision?.nom_original || 'document'
  const hash = result?.revision?.empreinte_sha256 || ''
  const statut = result?.statut || ''
  const identity = `${name} · ${hash} · ${statut}`
  if (result?.issue === 'cree') return `Document enregistré : ${identity}`
  if (result?.issue === 'revision') return `Révision enregistrée : ${identity}`
  if (result?.reprise) return `Document déjà connu, traitement en attente : ${identity}. Le fichier n'est pas dupliqué.`
  return `Document déjà connu : ${identity}. Le fichier n'est pas dupliqué.`
}

export function revisionLabel(item) {
  const index = item?.indice_texte ? `indice ${item.indice_texte}` : `n° ${item?.numero}`
  return `${index} · ${item?.nom_original || ''}`
}
