/** Profils physiques communs des annexes PMT. Données documentaires, pas le moteur géométrique. */

import { PROFILE_CONTRACT, CONTRACT_VERSION } from './restitutionContract.js'

export const PMT_ANNEXE_FAMILY = 'pmt.annexe'
export const PMT_ANNEXE_VERSION = '1'

export const PMT_ANNEXE_RESERVATIONS = Object.freeze({
  marge_gauche: 13.4,
  marge_droite: 13.4,
  marge_haut: 7,
  marge_bas: 8,
  en_tete: 17,
  ecart_sous_en_tete: 5,
  ecart_avant_cartouche: 3,
  cartouche: 26.65,
  visas: 14.99,
  tampon_visa_largeur_mm: 29,
  tampon_visa_hauteur_mm: 14,
  pied: 8.42,
})

export const PMT_ANNEXE_LEGENDE = Object.freeze({
  position: 'dessous',
  police: 'Century Gothic',
  corps_pt: 8,
  hauteur_ligne_mm: 3.67,
  taille_symbole_mm: 4,
  hauteur_entree_min_mm: 4,
  interligne_mm: 1.5,
  espacement_symbole_mm: 1.5,
  gouttiere_mm: 5,
  espacement_mm: 3,
  hauteur_reservee_mm: null,
})

const ORIENTATIONS = Object.freeze({
  portrait: Object.freeze({
    profil_id: 'pmt.annexe.portrait',
    page: Object.freeze({ format: 'A4', largeur_mm: 210, hauteur_mm: 297 }),
    zone_composition_mm: Object.freeze({ largeur: 182.67, hauteur: 203.42 }),
  }),
  paysage: Object.freeze({
    profil_id: 'pmt.annexe.paysage',
    page: Object.freeze({ format: 'A4', largeur_mm: 297, hauteur_mm: 210 }),
    zone_composition_mm: Object.freeze({ largeur: 269.67, hauteur: 116.42 }),
  }),
})

export function pmtAnnexeProfile(orientation) {
  const source = ORIENTATIONS[orientation]
  if (!source) return null
  return {
    profil_id: source.profil_id,
    profil_version: PMT_ANNEXE_VERSION,
    profil_famille: PMT_ANNEXE_FAMILY,
    page: source.page,
    orientation,
    zone_composition_mm: source.zone_composition_mm,
    reservations_mm: PMT_ANNEXE_RESERVATIONS,
    legende: PMT_ANNEXE_LEGENDE,
    rendu: { fond: 'blanc', legende_laterale: false },
  }
}

export function pmtAnnexeDocument() {
  return {
    contrat: PROFILE_CONTRACT,
    version: CONTRACT_VERSION,
    profil_id: PMT_ANNEXE_FAMILY,
    profil_version: PMT_ANNEXE_VERSION,
    profils: [pmtAnnexeProfile('portrait'), pmtAnnexeProfile('paysage')],
  }
}
