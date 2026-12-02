import assert from 'node:assert/strict'
import test from 'node:test'
import { composeLegend } from './restitutionLegend.js'
import {
  COMPOSITION_IDENTITY,
  assessEffectiveZone,
  freezeViewDimensions,
  validateComposition,
  validateGraphicProfile,
} from './restitutionContract.js'
import { PMT_ANNEXE_FAMILY, PMT_ANNEXE_LEGENDE, pmtAnnexeDocument, pmtAnnexeProfile } from './pmtAnnexeProfiles.js'

test('les profils pmt.annexe portent les dimensions mesurées', () => {
  const document = pmtAnnexeDocument()
  assert.equal(validateGraphicProfile(document).ok, true)
  assert.equal(document.profil_id, PMT_ANNEXE_FAMILY)
  const portrait = pmtAnnexeProfile('portrait')
  const paysage = pmtAnnexeProfile('paysage')
  assert.equal(portrait.profil_id, 'pmt.annexe.portrait')
  assert.equal(paysage.profil_id, 'pmt.annexe.paysage')
  assert.equal(portrait.profil_version, '1')
  assert.deepEqual(portrait.zone_composition_mm, { largeur: 182.67, hauteur: 203.42 })
  assert.deepEqual(paysage.zone_composition_mm, { largeur: 269.67, hauteur: 116.42 })
  assert.equal(portrait.page.largeur_mm, 210)
  assert.equal(paysage.page.largeur_mm, 297)
})

test('le portrait déduit une fois la légende de la zone utile', () => {
  const portrait = pmtAnnexeProfile('portrait')
  const composed = composeLegend({
    points: [legendPoint('cercle', 'Pieu')],
    zone: portrait.zone_composition_mm,
    legende: PMT_ANNEXE_LEGENDE,
  })
  assert.equal(composed.lignes.length, 1)
  assert.equal(composed.hauteur_mm, 4)
  assert.equal(composed.espacement_mm, 3)
  assert.ok(Math.abs(composed.cadre_mm.largeur - 182.67) < 1e-9)
  assert.ok(Math.abs(composed.cadre_mm.hauteur - 196.42) < 1e-9)
  assert.equal(composed.mesure.police, 'Century Gothic')
  assert.equal(composed.mesure.statut, 'provisoire')
})

test('le paysage déduit une fois la légende de la zone utile', () => {
  const paysage = pmtAnnexeProfile('paysage')
  const composed = composeLegend({
    points: [legendPoint('cercle', 'Pieu')],
    zone: paysage.zone_composition_mm,
    legende: PMT_ANNEXE_LEGENDE,
  })
  assert.equal(composed.hauteur_mm, 4)
  assert.ok(Math.abs(composed.cadre_mm.largeur - 269.67) < 1e-9)
  assert.ok(Math.abs(composed.cadre_mm.hauteur - 109.42) < 1e-9)
})

test('une légende vide ne consomme ni hauteur ni espacement', () => {
  const zone = pmtAnnexeProfile('portrait').zone_composition_mm
  const composed = composeLegend({ points: [], zone, legende: PMT_ANNEXE_LEGENDE })
  assert.equal(composed.hauteur_mm, 0)
  assert.equal(composed.espacement_mm, 0)
  assert.deepEqual(composed.cadre_mm, zone)
})

test('une légende longue passe sur plusieurs lignes', () => {
  const composed = composeLegend({
    points: [
      legendPoint('cercle', 'Implantation prévisionnelle'),
      legendPoint('carre', 'Implantation réalisée', 'realise'),
    ],
    zone: { largeur: 40, hauteur: 116.42 },
    legende: PMT_ANNEXE_LEGENDE,
  })
  assert.equal(composed.lignes.length, 2)
  assert.ok(Math.abs(composed.hauteur_mm - 9.5) < 1e-9)
  assert.ok(Math.abs(composed.cadre_mm.hauteur - 103.92) < 1e-9)
})

test('un symbole plus haut que le texte augmente la ligne', () => {
  const composed = composeLegend({
    points: [legendPoint('cercle', 'Pieu', 'previsionnel', 6)],
    zone: pmtAnnexeProfile('portrait').zone_composition_mm,
    legende: PMT_ANNEXE_LEGENDE,
  })
  assert.equal(composed.hauteur_mm, 6)
  assert.ok(Math.abs(composed.cadre_mm.hauteur - 194.42) < 1e-9)
})

test('la zone effective peut différer de la zone nominale sans retrancher les réservations', () => {
  const portrait = pmtAnnexeProfile('portrait')
  const effective = { largeur: 182.67, hauteur: 180 }
  const composed = composeLegend({
    points: [legendPoint('cercle', 'Pieu')],
    zone: effective,
    legende: PMT_ANNEXE_LEGENDE,
  })
  const deducted = portrait.page.hauteur_mm - 7 - 8 - 17 - 5 - 3 - 26.65 - 14.99 - 8.42
  assert.ok(Math.abs(deducted - 203.42) > 1)
  assert.ok(Math.abs(composed.cadre_mm.hauteur - (180 - 3 - 4)) < 1e-9)
  assert.ok(Math.abs(composed.cadre_mm.largeur - (210 - 13.4 - 13.4)) > 0.1)
  assert.equal(composed.cadre_mm.largeur, effective.largeur)
})

test('un changement de zone disponible demande une vérification et conserve le cadrage', () => {
  const portrait = pmtAnnexeProfile('portrait')
  const composed = composeLegend({
    points: [legendPoint('cercle', 'Pieu')],
    zone: portrait.zone_composition_mm,
    legende: PMT_ANNEXE_LEGENDE,
  })
  const view = {
    etat: 'enregistree',
    centre_referentiel: { x: 12, y: 8 },
    facteur_projection: 2.5,
    cadre_mm: composed.cadre_mm,
    zone_nominale_mm: portrait.zone_composition_mm,
    zone_effective_mm: portrait.zone_composition_mm,
    rotation_presentation_deg: 0,
  }
  const before = JSON.stringify(view)
  const control = assessEffectiveZone(view, { largeur: 182.67, hauteur: 180 })
  assert.equal(control.compatible, false)
  assert.equal(control.controle, 'a_verifier')
  assert.deepEqual(control.centre_referentiel, view.centre_referentiel)
  assert.equal(control.facteur_projection, 2.5)
  assert.deepEqual(control.cadre_mm, view.cadre_mm)
  assert.deepEqual(control.zone_effective_mm, portrait.zone_composition_mm)
  assert.equal(view.etat, 'enregistree')
  assert.equal(JSON.stringify(view), before)
  const frozen = freezeViewDimensions(view)
  assert.deepEqual(frozen.zone_effective_mm, portrait.zone_composition_mm)
  assert.equal(frozen.facteur_projection, 2.5)
})

test('Historique et Concept 03 lisent la même composition', () => {
  const portrait = pmtAnnexeProfile('portrait')
  const paysage = pmtAnnexeProfile('paysage')
  const composition = {
    contrat: 'ralab5.composition_restitution',
    version: 1,
    composition_id: 4,
    write_version: 1,
    sujet: { type: 'feuille', id: 9 },
    affaire_rst_id: 3,
    etat: 'enregistree',
    profil_id: PMT_ANNEXE_FAMILY,
    profil_version: '1',
    vues: [annexeView(portrait, 1), annexeView(paysage, 2)],
  }
  assert.equal(validateComposition(composition).ok, true)
  assert.deepEqual(COMPOSITION_IDENTITY.unique, ['feuille_id'])
  assert.equal(COMPOSITION_IDENTITY.modele, false)
  assert.equal(validateComposition({ ...composition, modele_id: 'actuel' }).ok, false)
  assert.equal(validateComposition({ ...composition, modele_id: 'concept03' }).ok, false)
  assert.equal(composition.vues[0].profil_famille, composition.vues[1].profil_famille)
})

function legendPoint(symbole, signification, etat = 'previsionnel', taille = 4) {
  return {
    symbole,
    couleur: '#003170',
    etat,
    signification,
    taille_rapport: taille,
    taille_texte_rapport: 8,
    identification: 'F1',
    x: 0,
    y: 0,
  }
}

function annexeView(profile, ordre) {
  return {
    vue_id: ordre,
    ordre,
    nom: profile.orientation,
    affaire_rst_id: 3,
    referentiel_id: 1,
    representation_id: 2,
    revision_id: 3,
    profil_id: profile.profil_id,
    profil_version: profile.profil_version,
    profil_famille: profile.profil_famille,
    orientation: profile.orientation,
    page_mm: { largeur: profile.page.largeur_mm, hauteur: profile.page.hauteur_mm },
    zone_nominale_mm: profile.zone_composition_mm,
    zone_effective_mm: profile.zone_composition_mm,
    zone_composition_mm: profile.zone_composition_mm,
    cadre_mm: { largeur: profile.zone_composition_mm.largeur, hauteur: profile.zone_composition_mm.hauteur },
    centre_referentiel: { x: 0, y: 0 },
    facteur_projection: 1,
    unite_facteur: 'mm_par_unite_referentiel',
    rotation_presentation_deg: 0,
    calibration: null,
    legende: { mode: 'calculee', espacement_mm: 0, hauteur_mm: 0, lignes: [] },
    points: [{
      point_id: ordre,
      identification: 'F1',
      identification_metier: 'P1',
      x: 0,
      y: 0,
      symbole: 'cercle',
      couleur: '#003170',
      couleur_contour: null,
      couleur_remplissage: null,
      couleur_texte: null,
      remplissage: null,
      etat: 'previsionnel',
      taille: 16,
      epaisseur: 2,
      rotation: 0,
      libelle_visible: true,
      taille_texte: 11,
      position_libelle: 'est',
      decalage_libelle: 4,
      rotation_texte: 0,
      taille_rapport: 4,
      epaisseur_rapport: null,
      taille_texte_rapport: 8,
      decalage_libelle_rapport: null,
    }],
    annotations: [],
    ressources: [{
      calque_client_key: 'calque-1',
      empreinte_sha256: 'b'.repeat(64),
      largeur_native: 100,
      hauteur_native: 80,
      recuperation: 'empreinte',
      empreinte_portee: 'publication',
    }],
  }
}
