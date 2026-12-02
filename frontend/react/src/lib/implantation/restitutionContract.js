/** Contrats versionnés de composition. Les dimensions PMT ne sont pas codées ici. */

export const PROFILE_CONTRACT = 'ralab5.profil_graphique'
export const COMPOSITION_CONTRACT = 'ralab5.composition_restitution'
export const CONTRACT_VERSION = 1
export const FACTOR_UNIT = 'mm_par_unite_referentiel'
export const SUBJECT_TYPES = Object.freeze(['feuille', 'intervention', 'campagne', 'expertise', 'note_technique'])
export const SUPPORTED_SUBJECT = 'feuille'
export const ORIENTATIONS = Object.freeze(['portrait', 'paysage'])

const HEX = /^#[0-9A-Fa-f]{6}$/

export function fictitiousProfileDocument() {
  return {
    contrat: PROFILE_CONTRACT,
    version: CONTRACT_VERSION,
    modele_id: 'fictif-essai',
    modele_version: '0',
    profils: [
      fictitiousOrientation('portrait'),
      fictitiousOrientation('paysage'),
    ],
  }
}

export function fictitiousOrientation(orientation) {
  if (orientation === 'paysage') {
    return orientationProfile({
      profil_id: 'fictif-paysage',
      orientation: 'paysage',
      page: { format: 'fictif', largeur_mm: 280, hauteur_mm: 160 },
      zone_composition_mm: { largeur: 240, hauteur: 110 },
    })
  }
  return orientationProfile({
    profil_id: 'fictif-portrait',
    orientation: 'portrait',
    page: { format: 'fictif', largeur_mm: 200, hauteur_mm: 280 },
    zone_composition_mm: { largeur: 160, hauteur: 190 },
  })
}

function orientationProfile(partial) {
  return {
    profil_id: partial.profil_id,
    profil_version: '0',
    page: partial.page,
    orientation: partial.orientation,
    zone_composition_mm: partial.zone_composition_mm,
    reservations_mm: {
      marge_haut: 0,
      marge_bas: 0,
      marge_gauche: 0,
      marge_droite: 0,
      en_tete: 0,
      cartouche: 0,
      visas: 0,
      pied: 0,
    },
    legende: {
      position: 'dessous',
      espacement_mm: 2,
      hauteur_reservee_mm: null,
      hauteur_ligne_mm: 6,
      interligne_mm: 1,
      gouttiere_mm: 3,
    },
    rendu: { fond: 'blanc', legende_laterale: false },
  }
}

export function validateGraphicProfile(document) {
  const errors = []
  if (!document || typeof document !== 'object') return failure(errors, 'profil.absent')
  if (document.contrat !== PROFILE_CONTRACT) errors.push('profil.contrat')
  if (document.version !== CONTRACT_VERSION) errors.push('profil.version')
  if (!text(document.modele_id)) errors.push('profil.modele_id')
  if (!text(document.modele_version)) errors.push('profil.modele_version')
  if (!Array.isArray(document.profils) || document.profils.length === 0) errors.push('profil.profils')
  else document.profils.forEach((entry, index) => validateOrientation(entry, `profils[${index}]`, errors))
  return result(errors)
}

export function validateOrientation(entry, path = 'profil', errors = []) {
  if (!entry || typeof entry !== 'object') return failure(errors, `${path}.absent`)
  if (!text(entry.profil_id)) errors.push(`${path}.profil_id`)
  if (!text(entry.profil_version)) errors.push(`${path}.profil_version`)
  if (!ORIENTATIONS.includes(entry.orientation)) errors.push(`${path}.orientation`)
  positive(entry.page?.largeur_mm, `${path}.page.largeur_mm`, errors)
  positive(entry.page?.hauteur_mm, `${path}.page.hauteur_mm`, errors)
  if (!text(entry.page?.format)) errors.push(`${path}.page.format`)
  positive(entry.zone_composition_mm?.largeur, `${path}.zone.largeur`, errors)
  positive(entry.zone_composition_mm?.hauteur, `${path}.zone.hauteur`, errors)
  for (const key of ['marge_haut', 'marge_bas', 'marge_gauche', 'marge_droite', 'en_tete', 'cartouche', 'visas', 'pied']) {
    nonnegative(entry.reservations_mm?.[key], `${path}.reservations.${key}`, errors)
  }
  if (entry.legende?.position !== 'dessous') errors.push(`${path}.legende.position`)
  nonnegative(entry.legende?.espacement_mm, `${path}.legende.espacement_mm`, errors)
  if (entry.legende?.hauteur_reservee_mm != null) positive(entry.legende.hauteur_reservee_mm, `${path}.legende.hauteur_reservee_mm`, errors)
  positive(entry.legende?.hauteur_ligne_mm, `${path}.legende.hauteur_ligne_mm`, errors)
  nonnegative(entry.legende?.interligne_mm, `${path}.legende.interligne_mm`, errors)
  nonnegative(entry.legende?.gouttiere_mm, `${path}.legende.gouttiere_mm`, errors)
  if (entry.rendu?.fond !== 'blanc' || entry.rendu?.legende_laterale !== false) errors.push(`${path}.rendu`)
  return result(errors)
}

export function officialProfileUsable(entry) {
  return validateOrientation(entry).ok
}

export function validateComposition(document) {
  const errors = []
  if (!document || typeof document !== 'object') return failure(errors, 'composition.absente')
  if (document.contrat !== COMPOSITION_CONTRACT) errors.push('composition.contrat')
  if (document.version !== CONTRACT_VERSION) errors.push('composition.version')
  if (!Number.isInteger(document.composition_id) || document.composition_id < 0) errors.push('composition.id')
  if (!Number.isInteger(document.write_version) || document.write_version < 1) errors.push('composition.write_version')
  if (!SUBJECT_TYPES.includes(document.sujet?.type)) errors.push('composition.sujet.type')
  if (document.sujet?.type !== SUPPORTED_SUBJECT) errors.push('composition.sujet.non_ouvert')
  if (!Number.isInteger(document.sujet?.id) || document.sujet.id <= 0) errors.push('composition.sujet.id')
  if (!['brouillon', 'enregistree', 'a_verifier', 'figee'].includes(document.etat)) errors.push('composition.etat')
  if (document.etat === 'figee' && !text(document.validation_cle)) errors.push('composition.validation_cle')
  if (!text(document.modele_id) || !text(document.modele_version)) errors.push('composition.modele')
  if (document.zoom != null || document.zoomPercent != null || document.viewport != null) errors.push('composition.zoom_interdit')
  if (!Array.isArray(document.vues) || document.vues.length === 0) errors.push('composition.vues')
  else document.vues.forEach((view, index) => validateView(view, `vues[${index}]`, errors))
  return result(errors)
}

export function validateView(view, path = 'vue', errors = []) {
  if (!view || typeof view !== 'object') return failure(errors, `${path}.absente`)
  if (!Number.isInteger(view.vue_id) || view.vue_id < 0) errors.push(`${path}.vue_id`)
  if (!Number.isInteger(view.ordre) || view.ordre < 1) errors.push(`${path}.ordre`)
  if (!text(view.nom)) errors.push(`${path}.nom`)
  for (const key of ['referentiel_id', 'representation_id', 'revision_id']) {
    if (!Number.isInteger(view[key]) || view[key] <= 0) errors.push(`${path}.${key}`)
  }
  if (!text(view.profil_id) || !text(view.profil_version)) errors.push(`${path}.profil`)
  if (!ORIENTATIONS.includes(view.orientation)) errors.push(`${path}.orientation`)
  positive(view.page_mm?.largeur, `${path}.page.largeur`, errors)
  positive(view.page_mm?.hauteur, `${path}.page.hauteur`, errors)
  positive(view.zone_composition_mm?.largeur, `${path}.zone.largeur`, errors)
  positive(view.zone_composition_mm?.hauteur, `${path}.zone.hauteur`, errors)
  positive(view.cadre_mm?.largeur, `${path}.cadre.largeur`, errors)
  positive(view.cadre_mm?.hauteur, `${path}.cadre.hauteur`, errors)
  finite(view.centre_referentiel?.x, `${path}.centre.x`, errors)
  finite(view.centre_referentiel?.y, `${path}.centre.y`, errors)
  positive(view.facteur_projection, `${path}.facteur`, errors)
  if (view.unite_facteur !== FACTOR_UNIT) errors.push(`${path}.unite_facteur`)
  if (!Number.isFinite(view.rotation_presentation_deg) || view.rotation_presentation_deg < -180 || view.rotation_presentation_deg > 180) {
    errors.push(`${path}.rotation`)
  }
  if (view.zoom != null || view.zoomPercent != null) errors.push(`${path}.zoom_interdit`)
  validateLegend(view.legende, `${path}.legende`, errors)
  validateCalibration(view.calibration, `${path}.calibration`, errors)
  if (!Array.isArray(view.points)) errors.push(`${path}.points`)
  else view.points.forEach((point, index) => validatePoint(point, `${path}.points[${index}]`, errors))
  if (!Array.isArray(view.annotations)) errors.push(`${path}.annotations`)
  else view.annotations.forEach((item, index) => validateAnnotation(item, `${path}.annotations[${index}]`, errors))
  if (!Array.isArray(view.ressources)) errors.push(`${path}.ressources`)
  else view.ressources.forEach((item, index) => validateResource(item, `${path}.ressources[${index}]`, errors))
  return result(errors)
}

export function validatePoint(point, path = 'point', errors = []) {
  if (!point || typeof point !== 'object') return failure(errors, `${path}.absent`)
  if (point.point_id != null && (!Number.isInteger(point.point_id) || point.point_id <= 0)) errors.push(`${path}.point_id`)
  if (!text(point.identification)) errors.push(`${path}.identification`)
  finite(point.x, `${path}.x`, errors)
  finite(point.y, `${path}.y`, errors)
  if (!text(point.symbole)) errors.push(`${path}.symbole`)
  if (!HEX.test(String(point.couleur || ''))) errors.push(`${path}.couleur`)
  if (!['previsionnel', 'realise'].includes(point.etat)) errors.push(`${path}.etat`)
  positive(point.taille_rapport_mm, `${path}.taille_rapport_mm`, errors)
  positive(point.epaisseur_rapport_mm, `${path}.epaisseur_rapport_mm`, errors)
  positive(point.taille_texte_rapport_pt, `${path}.taille_texte_rapport_pt`, errors)
  nonnegative(point.decalage_libelle_rapport_mm, `${path}.decalage_libelle_rapport_mm`, errors)
  return result(errors)
}

export function validateAnnotation(item, path = 'annotation', errors = []) {
  if (!item || typeof item !== 'object') return failure(errors, `${path}.absente`)
  if (!Number.isInteger(item.ordre) || item.ordre < 1) errors.push(`${path}.ordre`)
  if (!text(item.kind)) errors.push(`${path}.kind`)
  if (item.contenu == null || typeof item.contenu !== 'object') errors.push(`${path}.contenu`)
  return result(errors)
}

export function validateResource(item, path = 'ressource', errors = []) {
  if (!item || typeof item !== 'object') return failure(errors, `${path}.absente`)
  if (!text(item.calque_client_key)) errors.push(`${path}.calque`)
  if (!/^[0-9a-f]{64}$/.test(String(item.empreinte_sha256 || ''))) errors.push(`${path}.empreinte`)
  positive(item.largeur_native, `${path}.largeur_native`, errors)
  positive(item.hauteur_native, `${path}.hauteur_native`, errors)
  if (item.recuperation !== 'empreinte') errors.push(`${path}.recuperation`)
  return result(errors)
}

export function validateCalibration(calibration, path = 'calibration', errors = []) {
  if (calibration == null) return result(errors)
  positive(calibration.factor, `${path}.factor`, errors)
  if (calibration.unite !== 'unite_reelle_par_unite_referentiel') errors.push(`${path}.unite`)
  return result(errors)
}

export function validateLegend(legend, path = 'legende', errors = []) {
  if (!legend || typeof legend !== 'object') return failure(errors, `${path}.absente`)
  if (!['reservee', 'calculee'].includes(legend.mode)) errors.push(`${path}.mode`)
  nonnegative(legend.espacement_mm, `${path}.espacement_mm`, errors)
  nonnegative(legend.hauteur_mm, `${path}.hauteur_mm`, errors)
  if (!Array.isArray(legend.lignes)) errors.push(`${path}.lignes`)
  return result(errors)
}

function text(value) {
  return typeof value === 'string' && value.trim() !== ''
}

function finite(value, path, errors) {
  if (!Number.isFinite(value)) errors.push(path)
}

function positive(value, path, errors) {
  if (!Number.isFinite(value) || value <= 0) errors.push(path)
}

function nonnegative(value, path, errors) {
  if (!Number.isFinite(value) || value < 0) errors.push(path)
}

function result(errors) {
  return { ok: errors.length === 0, errors }
}

function failure(errors, code) {
  errors.push(code)
  return result(errors)
}
