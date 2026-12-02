/** Préparation d'une composition. Le viewport n'est pas une preuve serveur. */

import { spatialActionAllowed } from './graphicSnapshot.js'

export const SERVER_FREEZE_EVIDENCE = Object.freeze([
  'publication_lue',
  'empreinte_ou_verification_explicite',
  'dimensions_natives',
  'copies_points',
  'proprietes_graphiques',
  'coherence_affaire',
  'profil_valide',
  'write_version',
  'validation_cle',
])

export function compositionPreparationAllowed(snapshotStatus) {
  return spatialActionAllowed(snapshotStatus)
}

export function physicalFrameOnly(frame) {
  const forbidden = ['zoomPercent', 'scale', 'viewportWidth', 'viewportHeight', 'devicePixelRatio']
  return forbidden.every((key) => frame?.[key] == null)
}
