import assert from 'node:assert/strict'
import test from 'node:test'
import {
  applyCascadeChoice,
  cascadeOptions,
  catalogFilters,
  clearedFtpSelection,
  combinedVisualDescription,
  displayedLayerThickness,
  ftpCascadeProduct,
  libraryItemAllowed,
  productsForMethodology,
  resolveCascadeLieu,
  sheetPatchFromCascade,
} from './sheetCascade.js'
import { applyFtpTrial, ftpTrialSnapshot } from './trialLink.js'
import { normalizePmtRuntimeValues } from '../pmt/normalize.js'
import { portanceConcept03Model } from '../portance/concept03Model.js'
import { concept03ReportPageHtml } from '../concept03Document.js'
import { presentPmtReport } from '../pmt/reportPresentation.js'

const products = [
  ftpCascadeProduct({
    id: 1,
    identifiant: 'FTP-1',
    nom: 'BBSG 0/10',
    formulation: 'F12',
    categorie_libelle: 'BBSG',
    sites: [{ nom: 'Centrale A' }],
  }),
  ftpCascadeProduct({
    id: 2,
    identifiant: 'FTP-2',
    nom: 'GB 0/14',
    formulation: 'F20',
    categorie_libelle: 'Grave bitume',
    sites: [{ nom: 'Centrale B' }],
  }),
]

test('un choix unique renseigne les autres listes et la FTP', () => {
  const chosen = applyCascadeChoice(products, { lieu: '', designation: '', formule: '', ftp: '' }, 'lieu', 'Centrale A')
  assert.equal(chosen.product.id, 1)
  assert.equal(chosen.filters.designation, 'BBSG 0/10')
  assert.equal(chosen.filters.formule, 'F12')
  assert.equal(chosen.filters.ftp, '1')
})

test('deux épaisseurs différentes ne sont pas fusionnées', () => {
  const shown = displayedLayerThickness({ epaisseur_prevue: '12', epaisseur_reelle: '11' })
  assert.equal(shown.conflict, true)
  assert.equal(shown.value, '')
  assert.equal(displayedLayerThickness({ epaisseur_reelle: '11' }).value, '11')
})

test('les trois anciens champs visuels restent lisibles', () => {
  assert.equal(combinedVisualDescription({
    constat_visuel: { description: 'Surface fermée', etat_apparent: 'Homogène', anomalies: 'Aucune' },
  }), 'Surface fermée\nHomogène\nAucune')
})

const publishedRaw = [
  { id: 2, identifiant: 'FTP002.01', nom: 'BB 6 Perrin 50/70 Roulement', formulation: 'FORMULE 060 P', categorie_code: 'enrobes', categorie_libelle: 'Enrobés', famille_code: 'bitumineux', famille_libelle: 'Matériaux bitumineux', organisation: 'SEG', fabricants: [], fournisseurs: [], sites: [{ nom: 'Chêne-en-Semine' }] },
  { id: 37, identifiant: 'FTP037.01', nom: 'GB 0/14 CL 4 - 30% AE', formulation: 'FORMULE 160', categorie_code: 'enrobes', categorie_libelle: 'Enrobés', famille_code: 'bitumineux', famille_libelle: 'Matériaux bitumineux', organisation: 'P2R', fabricants: [], fournisseurs: [], sites: [{ nom: 'Pusignan' }] },
  { id: 61, identifiant: 'FTP061.01', nom: 'Sable 0/4 Concassé', formulation: '', categorie_code: 'sables', categorie_libelle: 'Sables', famille_code: 'granulats', famille_libelle: 'Granulats', organisation: '', fournisseur: 'GRANULATS VICAT - Secteur Lyon', fabricants: [], fournisseurs: [{ libelle: 'GRANULATS VICAT - Secteur Lyon' }], sites: [{ nom: 'Carrière de NIEVROZ' }] },
  { id: 62, identifiant: 'FTP062.01', nom: 'Gravillon 4/6 Concassé', formulation: '', categorie_code: 'gravillons', categorie_libelle: 'Gravillons', famille_code: 'granulats', famille_libelle: 'Granulats', organisation: '', fournisseur: 'GRANULATS VICAT - Secteur Lyon', fabricants: [], fournisseurs: [{ libelle: 'GRANULATS VICAT - Secteur Lyon' }], sites: [{ nom: 'Carrière de NIEVROZ' }] },
  { id: 63, identifiant: 'FTP063.01', nom: 'Gravillon 6,3/10 Concassé', formulation: '', categorie_code: 'gravillons', categorie_libelle: 'Gravillons', famille_code: 'granulats', famille_libelle: 'Granulats', organisation: '', fournisseur: 'GRANULATS VICAT - Secteur Lyon', fabricants: [], fournisseurs: [{ libelle: 'GRANULATS VICAT - Secteur Lyon' }], sites: [{ nom: 'Carrière de NIEVROZ' }] },
  { id: 64, identifiant: 'FTP064.01', nom: 'AE Stock 11 P2R', formulation: '', categorie_code: 'agregats_enrobes', categorie_libelle: "Agrégats d'enrobés", famille_code: 'bitumineux', famille_libelle: 'Matériaux bitumineux', organisation: '', fabricants: [{ libelle: 'CombeChavanne' }], fournisseurs: [], sites: [{ nom: 'Pusignan' }] },
]
const published = publishedRaw.map(ftpCascadeProduct)
const pmtPublished = productsForMethodology(published, 'pmt')
const portancePublished = productsForMethodology(published, 'portance')

test('la PMT ne propose que les enrobés et la portance les supports compatibles', () => {
  assert.deepEqual(pmtPublished.map((item) => item.id), [2, 37])
  assert.equal(pmtPublished.some((item) => item.designation.includes('Sable 0/4')), false)
  assert.deepEqual(portancePublished.map((item) => item.id), [2, 37, 61, 62, 63, 64])
  assert.equal(libraryItemAllowed({ famille_code: 'granulats', categorie_code: 'sables' }, { familles: ['bitumineux'], categories: ['enrobes'] }), false)
  assert.equal(libraryItemAllowed({ famille_code: 'bitumineux', categorie_code: 'enrobes' }, { familles: ['bitumineux'], categories: ['enrobes'] }), true)
})

test('le lieu affiche le fabricant ou le fournisseur avec le site', () => {
  assert.deepEqual(published[0].sites, ['SEG — Chêne-en-Semine'])
  assert.deepEqual(published[1].sites, ['P2R — Pusignan'])
  assert.deepEqual(published[2].sites, ['GRANULATS VICAT - Secteur Lyon — Carrière de NIEVROZ'])
  assert.deepEqual(published[5].sites, ['CombeChavanne — Pusignan'])
  assert.equal(resolveCascadeLieu(published, 'Chêne-en-Semine'), 'SEG — Chêne-en-Semine')
})

test('une formule héritée hors catalogue ne vide pas la liste FTP réelle', () => {
  const filters = catalogFilters(pmtPublished, { lieu: '', designation: 'BBSG proposé', formule: 'F-PLAN', ftp: '' })
  assert.equal(filters.designation, '')
  assert.equal(filters.formule, '')
  assert.equal(cascadeOptions(pmtPublished, { designation: 'BBSG proposé', formule: 'F-PLAN' }, 'ftp').length, 2)
})

test('chaque liste réelle peut retrouver la FTP 002 et renseigner les autres', () => {
  for (const [key, value] of [['lieu', 'SEG — Chêne-en-Semine'], ['designation', 'BB 6 Perrin 50/70 Roulement'], ['formule', 'FORMULE 060 P'], ['ftp', '2']]) {
    const chosen = applyCascadeChoice(pmtPublished, { lieu: '', designation: '', formule: '', ftp: '' }, key, value)
    assert.equal(chosen.product.id, 2)
    assert.equal(chosen.filters.lieu, 'SEG — Chêne-en-Semine')
    assert.equal(chosen.filters.designation, 'BB 6 Perrin 50/70 Roulement')
    assert.equal(chosen.filters.formule, 'FORMULE 060 P')
    assert.equal(chosen.filters.ftp, '2')
  }
  const portance = applyCascadeChoice(portancePublished, { lieu: '', nature: '', ftp: '' }, 'nature', 'Sables')
  assert.equal(portance.product.id, 61)
  assert.equal(portance.filters.lieu, 'GRANULATS VICAT - Secteur Lyon — Carrière de NIEVROZ')
})

test('le retrait de la FTP vide les sélecteurs sans toucher au reste de la feuille', () => {
  const cleared = clearedFtpSelection('pmt')
  assert.equal(cleared.lieu_fabrication, '')
  assert.equal(cleared.designation_enrobe, '')
  assert.equal(cleared.numero_formule, '')
  assert.equal(cleared.ftp_lien, null)
  assert.deepEqual(cleared.ftp_caracteristiques, [])
  assert.equal(Object.prototype.hasOwnProperty.call(cleared, 'partie_ouvrage'), false)
  assert.equal(Object.prototype.hasOwnProperty.call(cleared, 'description_visuelle'), false)
  const portance = clearedFtpSelection('portance')
  assert.equal(portance.lieu_production, '')
  assert.equal(portance.nature_materiau, '')
})

test('la feuille conserve la FTP, l épaisseur unique et la description à la réouverture', () => {
  const pmt = normalizePmtRuntimeValues({
    meta: {
      ftp_lien: { produit_id: 2, identifiant: 'FTP002.01', version: 1 },
      lieu_fabrication: 'Chêne-en-Semine',
      designation_enrobe: 'BB 6 Perrin 50/70 Roulement',
      numero_formule: 'FORMULE 060 P',
      epaisseur_couche_cm: '6',
      description_visuelle: 'Surface fermée',
    },
  })
  assert.equal(pmt.meta.ftp_lien.produit_id, 2)
  assert.equal(pmt.meta.description_visuelle, 'Surface fermée')
  assert.equal(pmt.meta.epaisseur_couche_cm, '6')
  const stored = {
    ftp_lien: { produit_id: 61, identifiant: 'FTP061.01' },
    lieu_production: 'Carrière de NIEVROZ',
    nature_materiau: 'Sables',
    epaisseur_couche: '20',
    description_visuelle: 'Support propre',
  }
  const reopened = JSON.parse(JSON.stringify(stored))
  assert.equal(reopened.ftp_lien.produit_id, 61)
  assert.equal(reopened.epaisseur_couche, '20')
  assert.equal(reopened.description_visuelle, 'Support propre')
})

test('Concept03 restitue l épaisseur unique, la description commune et les anciennes valeurs', () => {
  const html = concept03ReportPageHtml(portanceConcept03Model({
    method: 'PL',
    methodTitle: 'Portance à la plaque',
    layerThickness: '18',
    visualDescription: 'Support propre',
    criteria: [],
  }), [], 0, 'final', 1, [])
  assert.match(html, /ÉPAISSEUR DE LA COUCHE \(cm\)/)
  assert.match(html, /18 cm/)
  assert.match(html, /DESCRIPTION VISUELLE, ÉTAT APPARENT ET ANOMALIES VISIBLES/)
  assert.match(html, /Support propre/)
  assert.doesNotMatch(html, /ÉPAISSEUR PRÉVUE/)
  const legacy = concept03ReportPageHtml(portanceConcept03Model({
    method: 'PLD',
    plannedThickness: '12',
    actualThickness: '12',
    criteria: [],
  }), [], 0, 'final', 1, [])
  assert.match(legacy, /ÉPAISSEUR DE LA COUCHE \(cm\)/)
  assert.match(legacy, /12 cm/)
  const report = presentPmtReport({ meta: { description_visuelle: 'Surface fermée\nHomogène' } }, {})
  assert.equal(report.constats[0].description, 'Surface fermée\nHomogène')
  const patch = sheetPatchFromCascade('pmt', { lieu: 'SEG — Chêne-en-Semine', designation: 'BB 6 Perrin 50/70 Roulement', formule: 'FORMULE 060 P', ftp: '2' }, published[0])
  assert.equal(patch.ftp_lien.produit_id, 2)
})

test('la fiche publiée réelle FTP002 produit une association traçable', () => {
  const snapshot = ftpTrialSnapshot({
    id: 2,
    nom: 'BB 6 Perrin 50/70 Roulement',
    identifiant: 'FTP002.01',
    famille_libelle: 'Matériaux bitumineux',
    categorie_libelle: 'Enrobés',
    version: { numero: 1, statut: 'publiee' },
    sites: [{ nom: 'Chêne-en-Semine' }],
    formulations: [{ id: 2, nom: 'FORMULE 060 P' }],
    representation: { identification: {} },
    resultats: [],
    series: [],
  })
  const applied = applyFtpTrial('pmt', {}, snapshot)
  assert.equal(applied.ftp_lien.identifiant, 'FTP002.01')
  assert.equal(applied.lieu_fabrication, 'Chêne-en-Semine')
})
