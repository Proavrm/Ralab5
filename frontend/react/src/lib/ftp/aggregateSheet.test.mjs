import assert from 'node:assert/strict'
import test from 'node:test'
import {
  aggregateSymbol,
  characteristicTable,
  documentaryPlacement,
  matrixTable,
  passingCurveRole,
  periodKind,
} from './aggregateSheet.js'
import { buildVerificationExport, exportSituation } from './verificationExport.js'
import {
  granulometryLayout,
  groupSheet,
  organisationRows,
  sourceReport,
  unitRecognized,
} from './verificationSheet.js'

function point(rowAxis, row, columnAxis, column, valeur, extra = {}) {
  return {
    resolution: 'attente',
    original: {
      presence: extra.presence || 'connue',
      nature: extra.nature || 'information',
      valeur,
      unite_originale: extra.unite || '%',
      libelle: column,
      coordonnees: { [rowAxis]: row, [columnAxis]: column },
      conditions: extra.conditions || [],
      methode: extra.methode || '',
    },
  }
}

test('le tableau normatif garde les colonnes distinctes, les vides et les zéros', () => {
  const series = {
    original: { libelle: 'Partie normative', axes: [{ nom: 'tamis' }, { nom: 'indicateur' }] },
    points: [
      point('tamis', '2', 'indicateur', 'Vss', 70),
      point('tamis', '2', 'indicateur', 'Vss+u', 81),
      point('tamis', '2', 'indicateur', 'Vsi', 0),
      point('tamis', '4', 'indicateur', 'Vss', null, { presence: 'absente' }),
      point('tamis', '4', 'indicateur', 'U', 3),
    ],
  }
  const table = matrixTable(series)
  assert.deepEqual(table.columns.slice(0, 4), ['Vss+u', 'Vss', 'Vsi', 'U'])
  const row = table.rows.find((item) => item.label === '2')
  assert.equal(row.cells.Vss, '70')
  assert.equal(row.cells['Vss+u'], '81')
  assert.equal(row.cells.Vsi, '0')
  const missing = table.rows.find((item) => item.label === '4')
  assert.equal(missing.cells.Vss, '')
  assert.equal(missing.cells.U, '3')
})

test('les statistiques documentaires ne sont pas fusionnées ni recalculées', () => {
  const series = {
    original: { libelle: 'Partie informative', axes: [{ nom: 'caracteristique' }, { nom: 'statistique' }] },
    points: [
      point('caracteristique', 'f', 'statistique', 'Moyenne Xf', 12.5),
      point('caracteristique', 'f', 'statistique', 'Xf+1,25sf', 14),
      point('caracteristique', 'f', 'statistique', 'Xf-1,25sf', 11),
      point('caracteristique', 'f', 'statistique', 'Nombre de valeurs', 20),
      point('caracteristique', 'FM', 'statistique', 'Moyenne Xf', 2.6),
    ],
  }
  const table = matrixTable(series)
  assert.deepEqual(table.columns, ['Xf+1,25sf', 'Moyenne Xf', 'Xf-1,25sf', 'Nombre de valeurs'])
  const fines = table.rows.find((item) => item.label === 'f')
  assert.equal(fines.cells['Moyenne Xf'], '12.5')
  assert.equal(fines.cells['Xf+1,25sf'], '14')
  assert.equal(fines.cells['Xf-1,25sf'], '11')
  assert.equal(fines.cells['Nombre de valeurs'], '20')
  assert.notEqual(fines.cells['Xf+1,25sf'], fines.cells['Xf-1,25sf'])
})

test('les courbes granulats excluent écart-type, U et effectif et retiennent la moyenne', () => {
  const role = (label) => passingCurveRole(label)
  assert.equal(role('Ecart-type sf'), 'hors_courbe')
  assert.equal(role('U'), 'hors_courbe')
  assert.equal(role('Nombre de valeurs'), 'hors_courbe')
  assert.equal(role('Vss+u'), 'limite')
  assert.equal(role('Vss'), 'limite')
  assert.equal(role('Moyenne Xf'), 'statistique')
  const points = ['Vss', 'Vss+u', 'U', 'Moyenne Xf', 'Maximum', 'Ecart-type sf'].flatMap((label) => ([
    point('tamis', 0.063, 'statistique', label, label === 'U' ? 2 : 20),
    point('tamis', 4, 'statistique', label, label === 'U' ? 1 : 90),
  ]))
  const layout = granulometryLayout(points, 'tamis')
  assert.equal(layout.principalId, 'Moyenne Xf')
  assert.equal(layout.logarithmic, true)
  assert.equal(layout.curves.some((curve) => curve.id === 'U'), false)
  assert.equal(layout.curves.some((curve) => curve.id === 'Ecart-type sf'), false)
  assert.equal(layout.curves.find((curve) => curve.id === 'Vss').family, 'limite')
  assert.equal(layout.curves.find((curve) => curve.id === 'Moyenne Xf').family, 'statistique')
  assert.equal(layout.table.columns.some((column) => column.id === 'U'), true)
  assert.equal(layout.curves.find((curve) => curve.id === 'Moyenne Xf').samples.length, 2)
})

test('la granulométrie d enrobé conserve sa courbe principale', () => {
  const points = [0.063, 4, 10].map((tamis, index) => ({
    original: { presence: 'connue', coordonnees: { tamis, colonne: '%' }, valeur: [8, 70, 100][index] },
  }))
  const layout = granulometryLayout(points, 'tamis')
  assert.equal(layout.principalId, '%')
  assert.equal(layout.curves[0].role, 'principale')
  assert.equal(layout.curves[0].family, '')
})

test('la classification documentaire et les périodes restent distinctes', () => {
  const item = (cle, libelle, valeur) => ({
    cle,
    original: { libelle, valeur_texte: valeur, nature: 'information', presence: 'connue' },
  })
  const sheet = groupSheet({
    resultats: [
      item('classe', 'Classification', 'Code a Ang 3'),
      item('article', 'Article', 'Article 8'),
      item('grain', 'Granularité', '0/4'),
      item('engagement', 'Engagement du producteur', 'du 16 Octobre 2024 au 15 Avril 2025'),
      item('controle', 'Contrôle de fabrication', 'Synthèse 1er Avril 2024 au 30 Septembre 2024'),
      item('version', 'Version', 'Version 2-0'),
      item('type', 'Type de produit', 'GB'),
    ],
    series: [],
  })
  assert.deepEqual(sheet.normative.map((entry) => entry.cle), ['classe', 'article', 'grain'])
  assert.equal(periodKind(sheet.periods[0]), 'engagement')
  assert.equal(periodKind(sheet.periods[1]), 'controle')
  assert.equal(sheet.periods[0].original.valeur_texte.includes('16 Octobre 2024'), true)
  assert.equal(sheet.periods[1].original.valeur_texte.includes('1er Avril 2024'), true)
  assert.equal(sheet.documentary[0].cle, 'version')
  assert.equal(sheet.classification[0].cle, 'type')
  assert.equal(sheet.unassigned.length, 0)
  assert.equal(documentaryPlacement(sheet.normative[0]), 'classification-documentaire')
})

test('les organisations répétées ne sont affichées qu une fois', () => {
  const rows = organisationRows({
    acteurs: [
      { nom: 'Producteur', role: 'fabricant' },
      { nom: 'Producteur', role: 'fabricant' },
      { nom: 'Carrière', role: 'site' },
    ],
  }, { organisation: 'Producteur', site: 'Autre site' })
  assert.deepEqual(rows.map((row) => `${row.role}|${row.name}`), [
    'Site de production|Autre site',
    'fabricant|Producteur',
    'site|Carrière',
  ])
})

test('les autres caractéristiques gardent leur population et la valeur spécifiée', () => {
  const series = {
    original: { libelle: 'Essais sur les 2 dernières années', axes: [{ nom: 'essai' }, { nom: 'statistique' }] },
    points: [
      point('essai', 'FS', 'statistique', 'Moyenne Xf', 29, { methode: 'Friabilité', conditions: [{ libelle: 'Date prlvt', valeur: '06/02/2024' }] }),
      point('essai', 'FS', 'statistique', 'maxi', 33),
      point('essai', 'FS', 'statistique', 'mini', 25),
      point('essai', 'FS', 'statistique', 'Nb valeurs', 8),
    ],
  }
  const specified = [{ original: { libelle: 'Friabilité - FS - Vs', nature: 'exigence', presence: 'connue', valeur: 40 } }]
  const table = characteristicTable(series, specified)
  assert.equal(table.rows.length, 1)
  assert.equal(table.rows[0].specifiee, '40')
  assert.equal(table.rows[0].moyenne, '29')
  assert.equal(table.rows[0].maximum, '33')
  assert.equal(table.rows[0].minimum, '25')
  assert.equal(table.rows[0].effectif, '8')
  assert.equal(table.rows[0].date, '06/02/2024')
  assert.equal(table.rows[0].contexte, 'Essais sur les 2 dernières années')
})

test('la masse préséchée n est pas une autre masse volumique et g/cm3 reste l unité d origine', () => {
  assert.equal(aggregateSymbol('Masse volumique pré séchée - ρp - Vs'), 'masse_volumique_presechee')
  assert.equal(aggregateSymbol('Masse volumique réelle'), '')
  assert.equal(aggregateSymbol('MVRg'), '')
  assert.equal(aggregateSymbol('Friabilité - FS - Vs'), 'friabilite_sable')
  assert.equal(aggregateSymbol('Module de finesse FM'), 'module_finesse')
  assert.equal(aggregateSymbol('Angularité / Ecoulement des sables - Ecs - Vs'), 'angularite')
  assert.equal(unitRecognized('g/cm³'), true)
  assert.equal(unitRecognized('g/cm3'), true)
  const report = sourceReport({
    resultats: [
      { original: { libelle: 'Classification', nature: 'information', presence: 'connue', valeur_texte: 'Code a Ang 3' } },
      { original: { libelle: 'Masse volumique pré séchée - ρp - Vs', nature: 'exigence', presence: 'absente', unite_originale: 'g/cm3' } },
    ],
    avertissements: [
      'Paramètre non catalogué : Classification.',
      'Paramètre non catalogué : Masse volumique pré séchée - ρp - Vs.',
      'Unité non cataloguée : g/cm3.',
    ],
    famille: { statut: 'valide' },
  }, [])
  assert.equal(report.historiques.length, 0)
})

test('l export décrit la représentation interprétée sans secret ni enregistrement', () => {
  const contenu = {
    produit: { nom: 'Sable 0/4', jeton: 'secret' },
    famille: { famille_code: 'granulats', categorie_code: 'sables', statut: 'valide' },
    resultats: [
      { original: { libelle: 'Granularité', valeur_texte: '0/4', nature: 'nominale', presence: 'connue' } },
      { original: { libelle: 'ITSR', nature: 'exigence', presence: 'connue', type_donnee: 'intervalle', valeur_min: 5, valeur_max: 8 } },
    ],
    series: [{
      original: { libelle: 'Partie normative', famille_serie: 'granulometrie', axes: [{ nom: 'tamis' }, { nom: 'indicateur' }] },
      points: [point('tamis', 2, 'indicateur', 'Vss', 70)],
    }],
    _situation: { type: 'nouvelle', token: 'auth' },
  }
  const draft = buildVerificationExport({ contenu, mode: 'verification', dirty: false })
  assert.equal(draft.export.nature, 'brouillon')
  assert.equal(draft.export.enregistrement, false)
  assert.equal(draft.export.publication, false)
  assert.equal(draft.classification_documentaire[0].valeur, '0/4')
  assert.equal(draft.series[0].points[0].coordonnees.indicateur, 'Vss')
  assert.equal(JSON.stringify(draft).includes('secret'), false)
  assert.equal(JSON.stringify(draft).includes('auth'), false)
  const published = buildVerificationExport({ contenu, mode: 'consultation', dirty: false })
  assert.equal(published.export.nature, 'version_publiee')
  const dirty = buildVerificationExport({ contenu, mode: 'consultation', dirty: true })
  assert.equal(dirty.export.nature, 'modifications_non_enregistrees')
  assert.equal(exportSituation({ mode: 'verification', dirty: false }), 'brouillon')
  assert.equal(draft.resultats.some((item) => item.libelle === 'ITSR' && item.valeur.includes('5')), true)
})
