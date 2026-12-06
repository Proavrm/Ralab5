import assert from 'node:assert/strict'
import test from 'node:test'
import { toSheetModel } from './publishedSheet.js'
import { sheetContent, visibleSections } from './sections.js'

test('la fiche publiée reprend les mesures, les conditions et la courbe sans donnée d’illustration', () => {
  const model = toSheetModel({
    id: 7,
    nom: 'Hydrovia',
    famille_code: 'bitumineux',
    famille_libelle: 'Matériaux bitumineux',
    categorie_code: 'enrobes',
    categorie_libelle: 'Enrobés',
    reference: '24DTL0221-04',
    fabricants: [],
    fournisseurs: [],
    sites: [],
    emetteurs: ['Laboratoire'],
    formulations: [],
    domaine: 'couche de roulement',
    version: { id: 1, numero: 1, statut: 'publiee' },
    resultats: [
      { id: 1, libelle: 'ITS_D à 15°C', nature: 'mesure', presence: 'connue', valeur: 836, unite: 'kPa', methode: 'ITSR', norme: 'NF EN 12697-12', conditions: [{ libelle: 'Conditionnement', valeur: 'sec' }, { libelle: 'Température', valeur: '15' }] },
      { id: 2, libelle: 'Pénétrabilité', nature: 'mesure', presence: 'connue', valeur: 42, unite: '1/10 mm', methode: '', norme: '', conditions: [] },
    ],
    series: [{
      id: 3,
      famille_serie: 'granulometrie',
      libelle: 'Mélange',
      axes: [{ nom: 'tamis', unite: 'mm' }],
      points: [
        { id: 4, libelle: 'Passant', presence: 'connue', valeur: 8, unite: '%', coordonnees: { tamis: 0.063 } },
        { id: 5, libelle: 'Passant', presence: 'connue', valeur: 40, unite: '%', coordonnees: { tamis: 2 } },
      ],
    }, {
      id: 8,
      famille_serie: 'composition',
      libelle: 'Constituants',
      points: [{ id: 9, libelle: '0/2c Rhyolite', presence: 'connue', valeur: 17.1, unite: '% int' }],
    }, {
      id: 10,
      famille_serie: 'pcg',
      libelle: 'Essai PCG',
      points: [],
    }],
    documents: [{ id: 9, nom_original: 'Hydrovia.pdf', numero: 1 }],
    versions: [{ id: 1, numero: 1, statut: 'publiee', date_publication: '2026-12-01' }],
    historique: [{ type: 'publication', auteur: 'marco', survenu_le: '2026-12-01', detail: 'Publication explicite' }],
  })
  const frames = visibleSections(model.product, model.values).map((item) => item.id)
  const content = sheetContent(model.product, model.values)
  assert.equal(model.product.designation, 'Hydrovia')
  assert.ok(frames.includes('mesures'))
  assert.ok(frames.includes('courbes'))
  assert.ok(frames.includes('documents'))
  assert.equal(content.performances[0].label, 'ITS_D à 15°C')
  assert.match(content.performances[0].conditions, /Conditionnement sec/)
  assert.equal(content.characteristics[0].label, 'Pénétrabilité')
  assert.equal(content.curves[0].chart.logarithmic, true)
  assert.equal(content.curves.length, 1)
  assert.equal(content.formulation.composition[0].label, '0/2c Rhyolite')
  assert.equal(model.product.documents[0].nom_original, 'Hydrovia.pdf')
})

test('une exigence intervalle connue est restituee par ses bornes', () => {
  const model = toSheetModel({
    id: 8,
    nom: 'Intervalle',
    famille_code: 'granulats',
    famille_libelle: 'Granulats',
    categorie_code: 'sables',
    categorie_libelle: 'Sables',
    fabricants: [],
    fournisseurs: [],
    sites: [],
    emetteurs: [],
    formulations: [],
    version: { id: 1, numero: 1, statut: 'publiee' },
    resultats: [{
      id: 1,
      libelle: 'Vides',
      nature: 'exigence',
      presence: 'connue',
      type_donnee: 'intervalle',
      operateur: 'intervalle',
      valeur: null,
      valeur_min: 5,
      valeur_max: 8,
      unite: '%',
      methode: 'Annexe C IT-CY',
      norme: 'NF EN 12697-26',
      conditions: [],
    }],
    series: [],
    documents: [],
    versions: [],
    historique: [],
  })
  assert.equal(model.values[0].value, '5 – 8')
  assert.equal(model.values[0].originalValue, '5 – 8')
})
