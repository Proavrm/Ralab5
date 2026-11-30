import assert from 'node:assert/strict'
import test from 'node:test'
import {
  groupSheet,
  isDocumentary,
  pendingLabels,
  performanceGroup,
  retainValue,
  validateRow,
  visibleRow,
} from './verificationSheet.js'

const hydrovia = [
  ['Date étude', 'information', 'connue', ''],
  ['Norme produit', 'information', 'connue', ''],
  ['Niveau', 'information', 'connue', ''],
  ['N° Dossier', 'information', 'connue', ''],
  ['N° Étude', 'information', 'connue', ''],
  ['Poste / Client', 'information', 'connue', ''],
  ['N° Automate', 'information', 'absente', ''],
  ['Liant total', 'nominale', 'connue', ''],
  ['Module de richesse K', 'information', 'connue', ''],
  ['Pente K', 'information', 'absente', 'Essai PCG'],
  ['i/C', 'mesure', 'absente', 'DURIEZ'],
  ['i/C', 'exigence', 'connue', 'DURIEZ'],
  ['ITSR', 'mesure', 'connue', 'ITSR'],
  ['T° essai', 'information', 'connue', "Résistance à l'orniérage"],
  ['ε6', 'mesure', 'absente', 'Résistance à la fatigue'],
].map(([libelle, nature, presence, methode], index) => ({
  cle: `resultats[${index}]`,
  resolution: 'attente',
  original: { libelle, nature, presence, methode },
}))

test('les métadonnées documentaires ne sont pas des paramètres', () => {
  assert.equal(isDocumentary('N° Dossier'), true)
  assert.equal(isDocumentary('Date étude'), true)
  assert.equal(isDocumentary('Module de richesse K'), false)
  const sheet = groupSheet({ resultats: hydrovia, series: [] })
  assert.equal(sheet.documentary.length, 7)
  assert.equal(validateRow(sheet.documentary[0]).resolution, 'documentaire')
  assert.equal(sheet.mixture.some((item) => item.original.libelle === 'Module de richesse K'), true)
})

test('les essais Hydrovia sont regroupés et une exigence absente de mesure reste visible', () => {
  const sheet = groupSheet({ resultats: hydrovia, series: [] })
  const duriez = sheet.performances.find((item) => item.id === 'duriez')
  assert.equal(duriez.rows.length, 2)
  assert.equal(visibleRow(duriez.rows[0], false), false)
  assert.equal(visibleRow(duriez.rows[1], false), true)
  assert.equal(performanceGroup(hydrovia.find((item) => item.original.libelle === 'Module de richesse K')), null)
  const ornierage = sheet.performances.find((item) => item.id === 'ornierage')
  assert.equal(ornierage.conditions[0].original.libelle, 'T° essai')
})

test('une correspondance est préselectionnée sans être validée', () => {
  const item = { resolution: 'attente', parametre_code: '', propositions: [{ code: 'penetrabilite', libelle: 'Pénétrabilité' }], original: { libelle: 'Pénétrabilité' } }
  const validated = validateRow(item, [])
  assert.equal(item.resolution, 'attente')
  assert.equal(validated.resolution, 'associe')
  assert.equal(validated.parametre_code, 'penetrabilite')
})

test('modifier la valeur retenue annule la validation', () => {
  const item = { resolution: 'associe', parametre_code: 'itsr', original: { valeur: 82, presence: 'connue' }, corrige: {} }
  const next = retainValue(item, '80')
  assert.equal(next.resolution, 'attente')
  assert.equal(next.corrige.valeur, '80')
  assert.equal(next.original.valeur, 82)
  assert.equal(pendingLabels({ resultats: [next], series: [] }).length, 1)
})
