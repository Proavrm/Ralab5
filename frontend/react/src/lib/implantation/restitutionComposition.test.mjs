import assert from 'node:assert/strict'
import test from 'node:test'
import { spatialActionAllowed } from './graphicSnapshot.js'
import {
  compositionPreparationAllowed,
  physicalFrameOnly,
  SERVER_FREEZE_EVIDENCE,
} from './compositionReadiness.js'
import { HISTORICAL_PRINT, printedMarkSize, resolvePrintProperties } from './restitutionGraphic.js'
import { composeLegend, groupLegend, RENDERING_ENGINE } from './restitutionLegend.js'
import {
  centerOnBounds,
  clippedMark,
  factorAtStep,
  factorStep,
  fitBounds,
  fitPoints,
  frameToReferential,
  frameWithFactor,
  moveCenter,
  outsideFrame,
  projectToFrame,
} from './restitutionProjection.js'
import {
  fictitiousOrientation,
  fictitiousProfileDocument,
  officialProfileUsable,
  validateComposition,
  validateGraphicProfile,
} from './restitutionContract.js'

const frame = {
  centre_referentiel: { x: 100, y: 40 },
  facteur_projection: 2,
  rotation_presentation_deg: 0,
  largeur_mm: 200,
  hauteur_mm: 100,
}

test('le centre du référentiel se projette au centre du cadre', () => {
  const rotated = { ...frame, rotation_presentation_deg: 35, facteur_projection: 4 }
  const projected = projectToFrame({ x: 100, y: 40 }, rotated)
  assert.equal(projected.x, 100)
  assert.equal(projected.y, 50)
})

test('la projection et son inverse se correspondent', () => {
  const angled = { ...frame, rotation_presentation_deg: 30 }
  const source = { x: 130, y: 55 }
  const projected = projectToFrame(source, angled)
  const restored = frameToReferential(projected, angled)
  assert.ok(Math.abs(restored.x - source.x) < 1e-9)
  assert.ok(Math.abs(restored.y - source.y) < 1e-9)
})

test('une rotation positive est horaire et une rotation négative remonte', () => {
  const right = { x: 110, y: 40 }
  const clockwise = projectToFrame(right, { ...frame, rotation_presentation_deg: 90, facteur_projection: 1 })
  const counterclockwise = projectToFrame(right, { ...frame, rotation_presentation_deg: -90, facteur_projection: 1 })
  assert.ok(Math.abs(clockwise.x - 100) < 1e-9)
  assert.ok(Math.abs(clockwise.y - 60) < 1e-9)
  assert.ok(Math.abs(counterclockwise.y - 40) < 1e-9)
})

test('les profils portrait et paysage fictifs restent indépendants', () => {
  const document = fictitiousProfileDocument()
  assert.equal(validateGraphicProfile(document).ok, true)
  assert.equal(document.profils[0].zone_composition_mm.largeur, 160)
  assert.equal(document.profils[1].zone_composition_mm.hauteur, 110)
  assert.notEqual(document.profils[1].zone_composition_mm.largeur, document.profils[0].zone_composition_mm.hauteur)
  assert.equal(officialProfileUsable(document.profils[0]), true)
})

test('un profil nul, absent, infini ou négatif est refusé', () => {
  const base = fictitiousOrientation('portrait')
  for (const largeur of [null, undefined, Number.NaN, Number.POSITIVE_INFINITY, -1, 0]) {
    const entry = { ...base, zone_composition_mm: { largeur, hauteur: 10 } }
    assert.equal(officialProfileUsable(entry), false)
  }
})

test('ajuster, centrer et déplacer ne modifient pas la source', () => {
  const bounds = { minX: 0, minY: 0, maxX: 100, maxY: 50 }
  const source = { ...frame, centre_referentiel: { ...frame.centre_referentiel } }
  const fitted = fitBounds(source, bounds)
  const centered = centerOnBounds(source, bounds)
  const moved = moveCenter(source, { x: 5, y: -2 })
  assert.equal(fitted.facteur_projection, 2)
  assert.deepEqual(fitted.centre_referentiel, { x: 50, y: 25 })
  assert.deepEqual(centered.centre_referentiel, { x: 50, y: 25 })
  assert.equal(centered.facteur_projection, source.facteur_projection)
  assert.deepEqual(moved.centre_referentiel, { x: 105, y: 38 })
  assert.deepEqual(source.centre_referentiel, { x: 100, y: 40 })
  assert.equal(source.facteur_projection, 2)
})

test('l’ajustement autour des points et le zoom fin sont réversibles', () => {
  const points = [{ x: 0, y: 0 }, { x: 40, y: 20 }]
  const fitted = fitPoints(frame, points, 0)
  assert.equal(fitted.facteur_projection, 5)
  assert.deepEqual(fitted.centre_referentiel, { x: 20, y: 10 })
  const forward = factorStep(2, 0, 1)
  const back = factorStep(2, forward.steps, -1)
  assert.equal(back.steps, 0)
  assert.equal(back.facteur, factorAtStep(2, 0))
  assert.equal(factorStep(2, 0, 1, true).steps, 10)
  const typed = frameWithFactor(frame, 3.5)
  assert.equal(typed.facteur_projection, 3.5)
  assert.equal(frame.facteur_projection, 2)
})

test('la projection ignore l’écran et conserve la taille imprimée des glyphes', () => {
  assert.equal(physicalFrameOnly(frame), true)
  assert.equal(physicalFrameOnly({ ...frame, viewportWidth: 1440 }), false)
  const point = { x: 10, y: 10 }
  const before = { ...point }
  const resolved = resolvePrintProperties(point)
  assert.equal(resolved.taille_mm, HISTORICAL_PRINT.symboleMm)
  assert.equal(resolved.epaisseur_mm, HISTORICAL_PRINT.contourMm)
  assert.equal(resolved.texte_pt, HISTORICAL_PRINT.textePt)
  assert.equal(resolved.decalage_mm, HISTORICAL_PRINT.decalageMm)
  assert.equal(resolved.taille_mm, 16 * 25.4 / 96)
  const printed = printedMarkSize({ ...point, taille_rapport: 5 }, 8)
  assert.equal(printed.taille_mm, 5)
  assert.equal(printed.facteur_ignore, 8)
  assert.deepEqual(point, before)
})

test('les éléments hors cadre et les libellés coupés sont détectés', () => {
  assert.equal(outsideFrame({ x: 100, y: 40 }, frame), false)
  assert.equal(outsideFrame({ x: 1000, y: 40 }, frame), true)
  const inside = { x: 100, y: 40 }
  const physical = { taille_mm: 4, decalage_mm: 1, texte_pt: 12, position: 'est' }
  assert.equal(clippedMark(inside, physical, { ...frame, largeur_mm: 30, hauteur_mm: 30, facteur_projection: 1 }, ''), false)
  assert.equal(clippedMark(inside, physical, { ...frame, largeur_mm: 30, hauteur_mm: 30, facteur_projection: 1 }, 'Libellé beaucoup trop long'), true)
})

test('la légende regroupe de façon déterministe et ne déduit sa hauteur qu’une fois', () => {
  const points = [
    mark('carre', '#003170', 'previsionnel'),
    mark('cercle', '#003170', 'previsionnel'),
    mark('cercle', '#003170', 'previsionnel'),
    mark('cercle', '#9b1c1c', 'realise', 'Témoin'),
  ]
  const groups = groupLegend(points)
  assert.deepEqual(groups.map((item) => item.symbole), ['cercle', 'carre', 'cercle'])
  assert.equal(groups[2].signification, 'Témoin')
  const zone = { largeur: 80, hauteur: 100 }
  const empty = composeLegend({ points: [], zone, legende: { espacement_mm: 4, hauteur_reservee_mm: 12, hauteur_ligne_mm: 6, interligne_mm: 1, gouttiere_mm: 2 } })
  assert.equal(empty.hauteur_mm, 0)
  assert.equal(empty.cadre_mm.hauteur, 100)
  const reserved = composeLegend({
    points: [mark('cercle', '#003170', 'previsionnel')],
    zone,
    legende: { espacement_mm: 2, hauteur_reservee_mm: 12, hauteur_ligne_mm: 6, interligne_mm: 1, gouttiere_mm: 2 },
  })
  assert.equal(reserved.mode, 'reservee')
  assert.equal(reserved.hauteur_mm, 12)
  assert.equal(reserved.cadre_mm.hauteur, 86)
  assert.equal(reserved.depassement, false)
  const overflow = composeLegend({
    points,
    zone: { largeur: 20, hauteur: 100 },
    legende: { espacement_mm: 2, hauteur_reservee_mm: 6, hauteur_ligne_mm: 6, interligne_mm: 1, gouttiere_mm: 2 },
  })
  assert.equal(overflow.depassement, true)
  assert.equal(overflow.hauteur_mm, 6)
  const calculated = composeLegend({
    points: [mark('cercle', '#003170', 'previsionnel')],
    zone,
    legende: { espacement_mm: 2, hauteur_reservee_mm: null, hauteur_ligne_mm: 6, interligne_mm: 1, gouttiere_mm: 2 },
  })
  assert.equal(calculated.mode, 'calculee')
  assert.equal(calculated.hauteur_mm, 6)
  assert.equal(calculated.cadre_mm.hauteur, 92)
})

test('une composition officielle refuse un profil inutilisable et un zoom d’écran', () => {
  const profile = fictitiousProfileDocument()
  const view = validView()
  const document = {
    contrat: 'ralab5.composition_restitution',
    version: 1,
    composition_id: 1,
    write_version: 1,
    sujet: { type: 'feuille', id: 4 },
    affaire_rst_id: 7,
    etat: 'figee',
    validation_cle: 'fictif-validation-1',
    profil_id: profile.profil_id,
    profil_version: profile.profil_version,
    vues: [view],
  }
  assert.equal(validateComposition(document).ok, true)
  assert.equal(validateComposition({ ...document, modele_id: 'concept-03' }).ok, false)
  assert.equal(validateComposition({ ...document, zoomPercent: 120 }).ok, false)
  assert.equal(validateComposition({ ...document, sujet: { type: 'campagne', id: 4 } }).ok, false)
  const incomplete = { ...view.points[0] }
  delete incomplete.rotation
  assert.equal(validateComposition({ ...document, vues: [{ ...view, points: [incomplete] }] }).ok, false)
  const verified = {
    ...view.ressources[0],
    recuperation: 'verification_explicite',
    empreinte_portee: 'fichier_disponible',
  }
  assert.equal(validateComposition({ ...document, vues: [{ ...view, ressources: [verified] }] }).ok, true)
  const status = { availability: 'ready', requestedRevisionId: 6, loadedRevisionId: 6 }
  assert.equal(compositionPreparationAllowed(status), spatialActionAllowed(status))
  assert.equal(compositionPreparationAllowed({ ...status, availability: 'loading', loadedRevisionId: null }), false)
  assert.equal(SERVER_FREEZE_EVIDENCE.includes('viewport'), false)
  assert.equal(RENDERING_ENGINE.version, 1)
})

function mark(symbole, couleur, etat, signification) {
  return { symbole, couleur, etat, signification, identification: 'F1', x: 0, y: 0 }
}

function validView() {
  return {
    vue_id: 1,
    ordre: 1,
    nom: 'Vue fictive',
    affaire_rst_id: 7,
    referentiel_id: 1,
    representation_id: 2,
    revision_id: 3,
    profil_id: 'fictif-commun',
    profil_version: '0',
    orientation: 'portrait',
    page_mm: { largeur: 200, hauteur: 280 },
    zone_composition_mm: { largeur: 160, hauteur: 190 },
    cadre_mm: { largeur: 160, hauteur: 180 },
    centre_referentiel: { x: 10, y: 20 },
    facteur_projection: 1.5,
    unite_facteur: 'mm_par_unite_referentiel',
    rotation_presentation_deg: 0,
    calibration: null,
    legende: { mode: 'calculee', espacement_mm: 2, hauteur_mm: 6, lignes: [] },
    points: [{
      point_id: 9,
      identification: 'F1',
      x: 10,
      y: 20,
      symbole: 'cercle',
      couleur: '#003170',
      couleur_contour: '#111111',
      couleur_remplissage: null,
      couleur_texte: null,
      remplissage: false,
      etat: 'previsionnel',
      taille: 16,
      epaisseur: 2,
      rotation: 15,
      libelle_visible: true,
      taille_texte: 11,
      position_libelle: 'est',
      decalage_libelle: 4,
      rotation_texte: 0,
      taille_rapport: null,
      epaisseur_rapport: null,
      taille_texte_rapport: null,
      decalage_libelle_rapport: null,
    }],
    annotations: [],
    ressources: [{
      calque_client_key: 'calque-1',
      empreinte_sha256: 'a'.repeat(64),
      largeur_native: 100,
      hauteur_native: 80,
      recuperation: 'empreinte',
      empreinte_portee: 'publication',
    }],
  }
}
