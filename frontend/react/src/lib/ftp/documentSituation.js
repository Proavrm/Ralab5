/** Actions d'un document selon son état réel. Le PDF original n'est pas la fiche RaLab5. */

export const ACTION_LABELS = {
  original: 'Consulter le PDF original',
  reprendre_catalogue: "Reprendre l'importation",
  ouvrir_catalogue: 'Ouvrir le catalogue',
  ouvrir_ftp: 'Ouvrir la FTP',
  ajouter_revision: 'Ajouter une révision',
  historique: 'Historique',
  reprendre_ftp: 'Reprendre la vérification',
}

export function visibleActions(situation) {
  return (situation?.actions || [])
    .map((id) => ({ id, label: ACTION_LABELS[id] }))
    .filter((item) => item.label)
}

export function formatInformation(info) {
  const title = [info?.groupe, info?.intitule].filter(Boolean).join(' · ') || 'Information'
  if (info?.etat === 'vide') return `${title} : cellule vide`
  const unit = info?.unite ? ` ${info.unite}` : ''
  return `${title} : ${info?.valeur ?? ''}${unit}`
}
