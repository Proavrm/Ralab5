import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import {
  abandonLandmarkState,
  canConfirmLandmark,
  fitViewKeepingRotation,
  landmarkScreenFactor,
  landmarkWorldScale,
  layerWorldCorners,
  libreSessionIds,
  contexteAtelier,
  sessionKeyFor,
  zoomToHundred,
  organisationPanneauReperes,
  activationActionVue,
  texteRestaurationPublication,
  libelleEtatPlan,
  planEnLectureSeule,
  outilRepereAutorise,
  estReferenceGenerale,
  identifiantCalqueReferenceHerite,
  referenceCalagePersistable,
} from './atelierB21.js'

const ici = dirname(fileURLToPath(import.meta.url))
const landmarksSource = readFileSync(join(ici, 'AtelierLandmarks.jsx'), 'utf8').replace(/\r\n/g, '\n')
const plansSource = readFileSync(join(ici, 'AtelierPlansPage.jsx'), 'utf8').replace(/\r\n/g, '\n')

test('le bouton de confirmation exige identification et position', () => {
  assert.equal(canConfirmLandmark({ nom: '', draft: { x: 1, y: 1 } }), false)
  assert.equal(canConfirmLandmark({ nom: 'R1', draft: null }), false)
  assert.equal(canConfirmLandmark({ nom: 'R1', draft: { x: 1, y: 1 } }), true)
  assert.equal(canConfirmLandmark({ nom: 'R1', editing: { id: 1 }, selected: { id: 1 } }), true)
  assert.equal(canConfirmLandmark({ nom: 'R1', moving: true, selected: { id: 1 }, draft: null }), false)
})

test('l abandon d un provisoire restaure le dernier etat enregistre', () => {
  const selected = { id: 3, nom: 'R3', x: 4, y: 5 }
  assert.deepEqual(abandonLandmarkState(selected), {
    draft: null,
    editing: null,
    moving: false,
    nom: 'R3',
    selected,
  })
  assert.equal(abandonLandmarkState(null).nom, '')
})

test('la taille ecran des reperes reste constante au zoom usuel et diminue progressivement ensuite', () => {
  assert.equal(landmarkScreenFactor(1), 1)
  assert.equal(landmarkScreenFactor(0.25), 1)
  const mid = landmarkScreenFactor(0.12)
  const low = landmarkScreenFactor(0.025)
  assert.ok(mid < 1 && mid > low)
  assert.ok(low >= 0.4)
  assert.ok(landmarkWorldScale(1) === 1)
  assert.ok(landmarkWorldScale(0.025) < 1 / 0.025)
})

test('le cadrage conserve la rotation et tient compte de l emprise tournee', () => {
  const corners = [
    { x: 0, y: 0 },
    { x: 100, y: 0 },
    { x: 100, y: 40 },
    { x: 0, y: 40 },
  ]
  const fitted = fitViewKeepingRotation(corners, { w: 800, h: 600 }, 90)
  assert.equal(fitted.rotation, 90)
  assert.equal(fitted.cx, 50)
  assert.equal(fitted.cy, 20)
  const flat = fitViewKeepingRotation(corners, { w: 800, h: 600 }, 0)
  assert.notEqual(fitted.zoom, flat.zoom)
})

test('la vue a 100 pour cent conserve centre et rotation', () => {
  assert.deepEqual(zoomToHundred({ zoom: 0.2, cx: 12, cy: -4, rotation: 33 }), {
    zoom: 1,
    cx: 12,
    cy: -4,
    rotation: 33,
  })
})

test('la session restaure tous les plans libres ouverts', () => {
  assert.deepEqual(libreSessionIds({ openLibreIds: [11, 13], espaceId: 13 }), [11, 13])
  assert.deepEqual(libreSessionIds({ espaceId: 7 }), [7])
})

test('les contextes affaire et libre ont des sessions distinctes', () => {
  assert.equal(contexteAtelier('/atelier/libre'), 'libre')
  assert.equal(contexteAtelier('/atelier/plans'), 'affaire')
  assert.notEqual(sessionKeyFor('libre'), sessionKeyFor('affaire'))
})

test('la liste des reperes selectionne, les actions restent dans le detail', () => {
  const organisation = organisationPanneauReperes()
  assert.deepEqual(organisation.liste.actions, [])
  assert.equal(organisation.liste.role, 'selection')
  assert.deepEqual(organisation.detailSelection.actions, ['Modifier', 'Déplacer', 'Supprimer'])
  assert.equal(organisation.detailSelection.consultation, true)
  assert.deepEqual(organisation.graphiquesEditables, ['creation', 'modification'])
  const debutListe = landmarksSource.indexOf("{titreListe || 'Repères de l’affaire'}")
  const debutDetail = landmarksSource.indexOf("{editing ? 'Modifier le repère' : selected ? 'Repère sélectionné' : 'Nouveau repère'}")
  const liste = landmarksSource.slice(debutListe, debutDetail)
  assert.match(liste, /onSelect\(item\)/)
  assert.equal(liste.includes('Modifier'), false)
  assert.equal(liste.includes('Supprimer'), false)
  assert.equal(liste.includes('Déplacer'), false)
  const detail = landmarksSource.slice(debutDetail, landmarksSource.indexOf('{(creating || editing || draft) && !selectedOnly ?'))
  assert.equal((detail.match(/>Modifier</g) || []).length, 1)
  assert.equal((detail.match(/>Déplacer</g) || []).length, 1)
  assert.equal((detail.match(/>Supprimer</g) || []).length, 1)
  assert.match(landmarksSource, /\{\(creating \|\| editing \|\| draft\) && !selectedOnly \? \(/)
  assert.match(landmarksSource, /open\n        \/>/)
  assert.equal(landmarksSource.includes('Symbole'), false)
  assert.equal((landmarksSource.match(/Propriétés graphiques/g) || []).length, 1)
  assert.match(plansSource, /titreListe=\{doc\?\.espace\?\.kind === 'libre' \? 'Repères du plan libre' : 'Repères de l’affaire'\}/)
})

test('le dialogue de restauration ne repete pas le remplacement du brouillon', () => {
  const texte = texteRestaurationPublication({
    snapshot_spatial: true,
    consequences: [
      'Le brouillon actuel sera remplacé par l\'état enregistré dans cette publication.',
      'Les modifications effectuées depuis cette publication seront remplacées.',
      'Les repères et la calibration étant partagés, cette restauration affectera également les brouillons des autres plans.',
      'Les publications existantes resteront inchangées.',
      'Aucune donnée métier ne sera supprimée.',
    ],
  }, 4)
  assert.equal((texte.match(/brouillon actuel sera remplacé/g) || []).length, 1)
  assert.match(texte, /publications existantes resteront inchangées/)
  assert.match(texte, /Aucune donnée métier ne sera supprimée/)
  assert.match(plansSource, /texteRestaurationPublication\(preview, entry.numero\)/)
})

test('les libelles distinguent derniere publication et brouillon restaure', () => {
  assert.equal(
    libelleEtatPlan({ lastPublication: 5, restoreOrigin: 4 }),
    'Dernière publication : Révision 5 · Brouillon restauré depuis : Révision 4',
  )
  assert.equal(libelleEtatPlan({ archive: true }), 'Archivé — Lecture seule')
  assert.equal(planEnLectureSeule({ readingPublication: true, archive: false }), true)
  assert.match(plansSource, /Dernière publication/)
  assert.match(plansSource, /Brouillon restauré depuis/)
  assert.match(plansSource, /Archivé — Lecture seule/)
  assert.match(plansSource, /Préparer l’association/)
  assert.match(plansSource, /Valider l’association/)
})

test('les panneaux et plans archives restent utilisables en largeur reduite', () => {
  const css = readFileSync(join(ici, 'atelier.css'), 'utf8')
  assert.match(css, /\.atelier-root \.row\{flex-wrap:wrap/)
  assert.match(css, /\.atelier-root \.btn\{white-space:normal/)
  assert.match(css, /\.atelier-root \.archived-plan\{/)
  assert.match(css, /archived-plan \.plan-name\{[^}]*white-space:normal/)
  assert.match(plansSource, /className="archived-plan"/)
  assert.match(plansSource, /item.archive \|\| readingPublication \? null/)
  assert.match(plansSource, /disabled: lectureSeule \|\| preparingAssociation/)
})

test('une action du menu Vue active Deplacer la vue et le panneau Vue', () => {
  const activation = activationActionVue()
  assert.equal(activation.mode, 'pan')
  assert.equal(activation.outil, 'Déplacer la vue')
  assert.equal(activation.panneau, 'Vue')
  assert.equal(activation.deplierPanneauDroit, true)
  assert.equal(activation.clicSupplementaire, false)
  assert.match(plansSource, /function activerOutilVue\(\) \{\n    setRightCollapsed\(false\)\n    if \(mode === 'pan'\) \{\n      setMessage\(''\)\n      return\n    \}\n    enterMode\('pan'\)/)
  const debutMenu = plansSource.indexOf('onViewMenu={(event) => openMenu(event, [')
  const finMenu = plansSource.indexOf('onUndo={undo}', debutMenu)
  const menuVue = plansSource.slice(debutMenu, finMenu)
  assert.equal(menuVue.includes("label: 'Déplacer la vue'"), false)
  for (const libelle of ['Ajuster les calques visibles', 'Vue à 100 %', 'Rotation −90°', 'Rotation +90°', 'Angle de rotation…', 'Rotation libre', 'Orientation initiale']) {
    const motif = libelle.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    assert.match(menuVue, new RegExp(`label: '${motif}'[\\s\\S]*activerOutilVue\\(\\)`))
  }
  assert.match(plansSource, /pan: \['Vue', 'hand'\]/)
})

test('les panneaux replies ne laissent que l icone de reouverture', () => {
  const css = readFileSync(join(ici, 'atelier.css'), 'utf8')
  const chrome = readFileSync(join(ici, 'AtelierChrome.jsx'), 'utf8')
  assert.match(css, /\.pane\.collapsed \.pane-head > \*:not\(\.pane-toggle\)\{display:none!important\}/)
  assert.match(css, /\.pane\.collapsed \.pane-toggle\{display:inline-flex;margin:0 auto\}/)
  assert.match(chrome, /className="iconbtn pane-toggle"/)
  assert.equal((chrome.match(/pane-toggle/g) || []).length, 2)
})

test('l outil Reperes terrain est desactive en lecture seule', () => {
  assert.equal(outilRepereAutorise({ lectureSeule: true, preparingAssociation: false }), false)
  assert.equal(outilRepereAutorise({ lectureSeule: false, preparingAssociation: false }), true)
  const chrome = readFileSync(join(ici, 'AtelierChrome.jsx'), 'utf8')
  assert.match(chrome, /disabled=\{!canLandmark\}/)
  assert.match(plansSource, /next !== 'select' && next !== 'pan'/)
  assert.equal(plansSource.includes("next !== 'landmark'"), false)
  assert.match(plansSource, /outilRepereAutorise\(\{ lectureSeule, preparingAssociation \}\)/)
})

test('la preparation reutilise le moteur de calage et les calques fixes cibles', () => {
  assert.equal(estReferenceGenerale('ref:12'), true)
  assert.equal(identifiantCalqueReferenceHerite('ref:12'), '12')
  assert.deepEqual(referenceCalagePersistable('ref:12', [12]), { reference_id: null, reference_plan_general: true })
  assert.match(plansSource, /preparingAssociation && mode !== 'calage' && mode !== 'pan'/)
  assert.match(plansSource, /value=\{`ref:\$\{entry\.id\}`\}/)
  assert.match(plansSource, /associationPrep\.reference/)
  assert.match(plansSource, /Calage provisoire enregistré dans la préparation/)
  assert.match(plansSource, /Valider l’association/)
  assert.match(plansSource, /Annuler/)
})

test('la consultation historique est exclusive et persistée en session', () => {
  assert.match(plansSource, /Consultation historique exclusive/)
  assert.match(plansSource, /consult: consultRevision \? \{ planId: consultRevision.plan_id, revisionId: consultRevision.id \} : null/)
  assert.match(plansSource, /session\.consult\?\.planId && session\.consult\?\.revisionId/)
  assert.match(plansSource, /Retour au brouillon/)
  assert.match(plansSource, /consultLocked=\{readingPublication\}/)
  assert.match(plansSource, /draftPlan\?\.archive/)
})

test('l emprise d un calque tourne utilise les coins monde', () => {
  const corners = layerWorldCorners(
    { x: 10, y: 20, rotation: 90, scale: 1, crop: { x: 0, y: 0, w: 4, h: 2 } },
    { largeur: 4, hauteur: 2 },
  )
  assert.equal(corners.length, 4)
  assert.ok(Math.abs(corners[1].x - 10) < 1e-9)
  assert.ok(Math.abs(corners[1].y - 24) < 1e-9)
})
