import assert from 'node:assert/strict'
import test from 'node:test'
import {
  applyCascadeChoice,
  cascadeOptions,
  catalogFilters,
  combinedVisualDescription,
  displayedLayerThickness,
  ftpCascadeProduct,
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

const published = [
  { id: 2, identifiant: 'FTP002.01', nom: 'BB 6 Perrin 50/70 Roulement', formulation: 'FORMULE 060 P', categorie_libelle: 'Enrobés', famille_libelle: 'Matériaux bitumineux', sites: [{ nom: 'Chêne-en-Semine' }] },
  { id: 37, identifiant: 'FTP037.01', nom: 'GB 0/14 CL 4 - 30% AE', formulation: 'FORMULE 160', categorie_libelle: 'Enrobés', famille_libelle: 'Matériaux bitumineux', sites: [{ nom: 'Pusignan' }] },
  { id: 61, identifiant: 'FTP061.01', nom: 'Sable 0/4 Concassé', formulation: '', categorie_libelle: 'Sables', famille_libelle: 'Granulats', sites: [{ nom: 'Carrière de NIEVROZ' }] },
  { id: 62, identifiant: 'FTP062.01', nom: 'Gravillon 4/6 Concassé', formulation: '', categorie_libelle: 'Gravillons', famille_libelle: 'Granulats', sites: [{ nom: 'Carrière de NIEVROZ' }] },
  { id: 63, identifiant: 'FTP063.01', nom: 'Gravillon 6,3/10 Concassé', formulation: '', categorie_libelle: 'Gravillons', famille_libelle: 'Granulats', sites: [{ nom: 'Carrière de NIEVROZ' }] },
  { id: 64, identifiant: 'FTP064.01', nom: 'AE Stock 11 P2R', formulation: '', categorie_libelle: "Agrégats d'enrobés", famille_libelle: 'Matériaux bitumineux', sites: [{ nom: 'Pusignan' }] },
].map(ftpCascadeProduct)

test('une formule héritée hors catalogue ne vide pas la liste FTP réelle', () => {
  const filters = catalogFilters(published, { lieu: '', designation: 'BBSG proposé', formule: 'F-PLAN', ftp: '' })
  assert.equal(filters.designation, '')
  assert.equal(filters.formule, '')
  assert.equal(cascadeOptions(published, { designation: 'BBSG proposé', formule: 'F-PLAN' }, 'ftp').length, 6)
})

test('chaque liste réelle peut retrouver la FTP 002 et renseigner les autres', () => {
  for (const [key, value] of [['lieu', 'Chêne-en-Semine'], ['designation', 'BB 6 Perrin 50/70 Roulement'], ['formule', 'FORMULE 060 P'], ['ftp', '2']]) {
    const chosen = applyCascadeChoice(published, { lieu: '', designation: '', formule: '', ftp: '' }, key, value)
    assert.equal(chosen.product.id, 2)
    assert.equal(chosen.filters.lieu, 'Chêne-en-Semine')
    assert.equal(chosen.filters.designation, 'BB 6 Perrin 50/70 Roulement')
    assert.equal(chosen.filters.formule, 'FORMULE 060 P')
    assert.equal(chosen.filters.ftp, '2')
  }
  const portance = applyCascadeChoice(published, { lieu: '', nature: '', ftp: '' }, 'nature', 'Sables')
  assert.equal(portance.product.id, 61)
  assert.equal(portance.filters.lieu, 'Carrière de NIEVROZ')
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
  const patch = sheetPatchFromCascade('pmt', { lieu: 'Chêne-en-Semine', designation: 'BB 6 Perrin 50/70 Roulement', formule: 'FORMULE 060 P', ftp: '2' }, published[0])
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
