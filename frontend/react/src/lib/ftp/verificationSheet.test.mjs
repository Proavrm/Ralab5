import assert from 'node:assert/strict'
import test from 'node:test'
import {
  addConstituent,
  addManualResult,
  addSeriesPoint,
  cancelReclassify,
  correctNature,
  discardEntry,
  formulationLevel,
  performanceHasResult,
  granulometryLayout,
  blocksVerification,
  conditionProposal,
  decisionText,
  technicalRole,
  contextConflicts,
  groupSheet,
  seriesTable,
  binderColumnLabel,
  binderGrid,
  visibleBinderColumns,
  compositionTable,
  contactTable,
  isDocumentary,
  organisationRows,
  recycledAggregate,
  visibleClassification,
  activeProblems,
  pendingLabels,
  performanceGroup,
  reclassify,
  removeSeriesPoint,
  restoreEntry,
  rowEditors,
  retainValue,
  retainedValue,
  originalValue,
  updateConditions,
  sourceReport,
  validateRow,
  validateSeriesPoint,
  valueNature,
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
  assert.equal(sheet.documentary.length, 6)
  assert.equal(sheet.normative.some((item) => item.original.libelle === 'Norme produit'), true)
  assert.equal(validateRow(sheet.documentary[0]).resolution, 'documentaire')
  assert.equal(sheet.formule.some((item) => item.original.libelle === 'Module de richesse K'), true)
  assert.equal(sheet.formule.some((item) => item.original.libelle === 'Liant total'), true)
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

test('une mesure absente ne bloque pas et une exigence reste distincte', () => {
  const mesure = { resolution: 'attente', original: { libelle: 'ITSR', nature: 'mesure', presence: 'connue', operateur: 'egal', valeur: 83.5 } }
  const exigence = { resolution: 'attente', original: { libelle: 'ITSR', nature: 'exigence', presence: 'connue', operateur: 'superieur_egal', valeur: 80 } }
  const absente = { resolution: 'attente', original: { libelle: 'Pente K', nature: 'information', presence: 'absente' } }
  assert.equal(valueNature(mesure).natureLabel, 'Résultat mesuré')
  assert.equal(valueNature(mesure).operatorLabel, '=')
  assert.equal(valueNature(exigence).natureLabel, 'Exigence figurant dans le document')
  assert.equal(valueNature(exigence).operatorLabel, '≥')
  assert.deepEqual(pendingLabels({ resultats: [absente], series: [] }), [])
  assert.deepEqual(pendingLabels({ resultats: [exigence], series: [] }), [])
  const report = sourceReport({
    resultats: [mesure, exigence, absente],
    avertissements: ['Paramètre non catalogué : Date étude.', 'Paramètre non catalogué : Date étude.', 'Unité non cataloguée : Mg/m³.'],
    famille: { statut: 'valide' },
    produit: { action: 'creer' },
    contradictions: [{ sujet: 'Teneur', detail: 'Deux valeurs' }],
  }, [])
  assert.equal(report.bloquants.includes('Produit à décider'), false)
  assert.equal(report.contradictions.length, 1)
  assert.equal(report.absentes.length, 1)
  assert.equal(report.historiques.some((item) => item.message.includes('Date étude')), false)
  assert.equal(report.historiques.find((item) => item.message.includes('Mg/m³')), undefined)
})

test('la courbe granulométrique est logarithmique et les autres séries ne le sont pas', () => {
  const points = [0.063, 1, 10].map((tamis, index) => ({
    original: { presence: 'connue', coordonnees: { tamis }, valeur: [20, 60, 100][index] },
  }))
  const layout = granulometryLayout(points, 'tamis')
  assert.equal(layout.logarithmic, true)
  assert.equal(layout.ticksY[0].value, 0)
  assert.equal(layout.ticksY.at(-1).value, 100)
  assert.ok(layout.samples[0].px < layout.samples[2].px)
  const spanSmall = layout.samples[1].px - layout.samples[0].px
  const spanLarge = layout.samples[2].px - layout.samples[1].px
  assert.ok(spanSmall > spanLarge)
  const corrected = granulometryLayout([
    { original: { presence: 'connue', coordonnees: { tamis: 2 }, valeur: 40 }, corrige: { valeur: '55', coordonnees: { tamis: '4' } } },
    { original: { presence: 'connue', coordonnees: { tamis: 10 }, valeur: 90 } },
  ], 'tamis')
  assert.equal(corrected.samples[0].x, 4)
  assert.equal(corrected.samples[0].y, 55)
  assert.equal(corrected.curves.length, 1)
  assert.equal(corrected.curves[0].role, 'principale')
  assert.equal(granulometryLayout([{ original: { presence: 'connue', coordonnees: { nombre_girations: 10 }, valeur: 4 } }], 'nombre_girations'), null)
  const seriesPoint = { resolution: 'attente', original: { presence: 'connue', valeur: 17.1 } }
  assert.equal(validateSeriesPoint(seriesPoint, 'composition').resolution, 'documentaire')
  assert.equal(validateSeriesPoint({ ...seriesPoint, original: { presence: 'absente' } }, 'granulometrie').resolution, 'attente')
})

test('une saisie manuelle complète la fiche sans modifier l’information extraite', () => {
  const extracted = { cle: 'resultats[0]', resolution: 'associe', parametre_code: 'itsr', original: { libelle: 'ITSR', nature: 'mesure', presence: 'connue', valeur: 83.5 } }
  const contenu = { resultats: [extracted], series: [] }
  const frozen = JSON.stringify(contenu)
  const next = addManualResult(contenu, { author: 'marco@nge.fr', source: 'laboratoire', libelle: 'Compacité', nature: 'mesure', section: 'melange', valeur: '4', unite: '%' })
  assert.equal(JSON.stringify(contenu), frozen)
  assert.equal(next.resultats[0].resolution, 'associe')
  assert.equal(next.resultats[1].origine_saisie, 'manuelle')
  assert.equal(next.resultats[1].saisie.auteur, 'marco@nge.fr')
  assert.equal(next.resultats[1].saisie.source, 'laboratoire')
  assert.ok(next.resultats[1].saisie.saisi_le)
  const moved = reclassify(extracted, 'documentaire')
  assert.equal(extracted.resolution, 'associe')
  assert.equal(groupSheet({ resultats: [moved], series: [] }).documentary[0].original.libelle, 'ITSR')
  const discarded = discardEntry(extracted, 'Hors sujet')
  assert.equal(extracted.resolution, 'associe')
  assert.equal(discarded.resolution, 'ecarte')
  assert.equal(discarded.original.valeur, 83.5)
  const series = { cle: 's1', original: { famille_serie: 'granulometrie', libelle: 'Mélange', axes: [{ nom: 'tamis', unite: 'mm' }] }, points: [{ cle: 'p1', resolution: 'attente', original: { presence: 'connue', valeur: 100, coordonnees: { tamis: 10 } } }] }
  const withPoint = addSeriesPoint(series, { author: 'marco@nge.fr', x: '2', valeur: '40', unite: '%' })
  assert.equal(series.points.length, 1)
  assert.equal(withPoint.points[1].origine_saisie, 'manuelle')
  const removed = removeSeriesPoint(withPoint, withPoint.points[1].cle)
  assert.equal(removed.points.length, 1)
  const kept = removeSeriesPoint(series, 'p1')
  assert.equal(kept.points[0].resolution, 'ecarte')
  assert.equal(kept.points[0].motif, 'Point retiré')
  assert.equal(removeSeriesPoint(series, 'p1', 'Hors courbe').points[0].motif, 'Hors courbe')
  assert.equal(series.points[0].resolution, 'attente')
  const constituents = addConstituent({ series: [] }, { author: 'marco@nge.fr', libelle: '0/2', valeur: '17', unite: '%' })
  assert.equal(constituents.series[0].original.famille_serie, 'composition')
  assert.equal(constituents.series[0].points[0].origine_saisie, 'manuelle')
})

test('reclasser une information en identification retire le blocage sans modifier la ligne d’origine', () => {
  const item = { resolution: 'attente', original: { libelle: 'Spécif. Norme', presence: 'connue', nature: 'information' } }
  const moved = reclassify(item, 'documentaire')
  assert.equal(item.resolution, 'attente')
  assert.equal(moved.section, 'documentaire')
  assert.equal(moved.resolution, 'documentaire')
  assert.equal(blocksVerification(item), false)
  assert.equal(blocksVerification(moved), false)
  const restored = reclassify(moved, 'melange')
  assert.equal(restored.resolution, 'attente')
  assert.equal(blocksVerification(restored), false)
})

test('une information d’applicabilité reste dans l’essai d’origine et peut être restaurée', () => {
  const item = {
    resolution: 'attente',
    original: { libelle: 'Spécif. Norme', methode: "Résistance à l'orniérage", norme: 'NF EN 12697-22', presence: 'connue', nature: 'information', valeur_texte: 'Sans objet' },
  }
  const moved = reclassify(item, 'applicabilite')
  assert.equal(item.resolution, 'attente')
  assert.equal(moved.section, 'applicabilite')
  assert.equal(moved.groupe, 'ornierage')
  assert.equal(moved.resolution, 'documentaire')
  assert.equal(blocksVerification(moved), false)
  const sheet = groupSheet({ resultats: [moved], series: [] })
  const orni = sheet.performances.find((group) => group.id === 'ornierage')
  assert.equal(orni.applicability.length, 1)
  assert.equal(orni.rows.length, 0)
  const condition = reclassify(item, 'condition')
  assert.equal(groupSheet({ resultats: [condition], series: [] }).performances.find((group) => group.id === 'ornierage').conditions.length, 1)
  const cancelled = cancelReclassify(moved)
  assert.equal(cancelled.section, '')
  assert.equal(cancelled.resolution, 'attente')
  assert.equal(groupSheet({ resultats: [cancelled], series: [] }).performances.find((group) => group.id === 'ornierage').rows.length, 1)
  const legacy = cancelReclassify({ ...item, section: 'documentaire', resolution: 'documentaire' })
  assert.equal(legacy.section, '')
  assert.equal(legacy.resolution, 'attente')
  const validated = { resolution: 'associe', parametre_code: 'itsr', original: { libelle: 'ITSR', presence: 'connue', nature: 'mesure' } }
  const shifted = reclassify(validated, 'itsr')
  const undone = cancelReclassify(shifted)
  assert.equal(undone.resolution, 'associe')
  assert.equal(undone.parametre_code, 'itsr')
  const discarded = discardEntry(shifted, 'Hors sujet')
  assert.equal(shifted.resolution, 'associe')
  const restored = restoreEntry(discarded)
  assert.equal(restored.resolution, 'associe')
  assert.equal(restored.section, 'itsr')
  assert.equal(cancelReclassify(discarded).resolution, 'associe')
})

test('la température commune de ITS_D et ITS_W reste un conflit tant que le conditionnement n’est pas validé', () => {
  const temperature = [{ libelle: 'Température', valeur: '15', unite: '°C' }]
  const dry = {
    resolution: 'associe',
    parametre_code: 'resistance_traction_indirecte',
    original: { libelle: 'ITS_D à 15°C', nature: 'mesure', presence: 'connue', valeur: 836, conditions: temperature },
    corrige: {},
  }
  const wet = {
    resolution: 'associe',
    parametre_code: 'resistance_traction_indirecte',
    original: { libelle: 'ITS_W à 15°C', nature: 'mesure', presence: 'connue', valeur: 698, conditions: temperature.map((item) => ({ ...item })) },
    corrige: {},
  }
  assert.deepEqual(conditionProposal(dry), [
    { libelle: 'Conditionnement', valeur: 'sec', unite: '' },
    { libelle: 'Température', valeur: '15', unite: '°C' },
  ])
  assert.equal(conditionProposal(wet)[0].valeur, 'humide')
  assert.equal(conditionProposal({ original: { libelle: 'ITSR' } }).length, 0)
  const conflicts = contextConflicts({ resultats: [dry, wet], series: [] })
  assert.equal(conflicts.length, 1)
  assert.match(conflicts[0], /ITS_D à 15°C/)
  assert.match(conflicts[0], /ITS_W à 15°C/)
  assert.equal(pendingLabels({ resultats: [dry, wet], series: [] }).length, 1)
  const retainedDry = updateConditions(dry, conditionProposal(dry))
  const retainedWet = updateConditions(wet, conditionProposal(wet))
  assert.equal(dry.resolution, 'associe')
  assert.deepEqual(dry.original.conditions, temperature)
  assert.equal(dry.parametre_code, 'resistance_traction_indirecte')
  assert.equal(retainedDry.resolution, 'associe')
  assert.equal(retainedDry.parametre_code, retainedWet.parametre_code)
  assert.equal(contextConflicts({ resultats: [retainedDry, retainedWet], series: [] }).length, 0)
  const requirement = { resolution: 'associe', parametre_code: 'sensibilite_eau_itsr', original: { libelle: 'ITSR', nature: 'exigence', presence: 'connue', conditions: [] } }
  const measure = { ...requirement, original: { ...requirement.original, nature: 'mesure' } }
  assert.equal(contextConflicts({ resultats: [requirement, measure], series: [] }).length, 0)
})

test('les éditeurs de ligne restent fermés tant qu’une action n’est pas choisie', () => {
  assert.deepEqual(rowEditors(''), { modifier: false, nature: false, reclasser: false, ecarter: false, source: false, conditions: false })
  assert.equal(rowEditors('nature').nature, true)
  assert.equal(rowEditors('retirer').ecarter, true)
  assert.equal(rowEditors('reclasser').reclasser, true)
  assert.equal(rowEditors('reclasser').modifier, false)
  assert.equal(rowEditors('modifier').modifier, true)
  assert.equal(rowEditors('source').source, true)
})

test('modifier la valeur retenue annule la validation', () => {
  const item = { resolution: 'associe', parametre_code: 'itsr', original: { valeur: 82, presence: 'connue' }, corrige: {} }
  const next = retainValue(item, '80')
  assert.equal(next.resolution, 'attente')
  assert.equal(next.corrige.valeur, '80')
  assert.equal(next.original.valeur, 82)
  assert.equal(pendingLabels({ resultats: [next], series: [] }).length, 0)
  const cleared = retainValue(item, '')
  assert.equal(cleared.corrige.valeur, '')
  assert.equal(retainedValue(cleared), '')
  assert.equal(originalValue(cleared), '82')
})

test('la granulométrie SEG 060 P sépare la formule des constituants', () => {
  const point = (colonne, tamis, valeur, presence = 'connue') => ({
    cle: `${colonne}-${tamis}`,
    original: { presence, coordonnees: { tamis, colonne }, valeur, libelle: colonne },
  })
  const points = [
    point('0/4', 0.063, 12), point('0/4', 4, 100),
    point('4/6', 0.063, 1), point('4/6', 6.3, 100),
    point('%', 0.063, 8), point('%', 6.3, 95), point('%', 10, 100),
    point('6/10', 4, null, 'absente'), point('6/10', 10, null, 'absente'),
  ]
  const layout = granulometryLayout(points, 'tamis')
  assert.equal(layout.principalId, '%')
  assert.equal(layout.uncertain, false)
  assert.equal(layout.samples.every((item) => [8, 95, 100].includes(item.y)), true)
  assert.equal(layout.curves.find((curve) => curve.id === '0/4').role, 'constituant')
  assert.equal(layout.curves.some((curve) => curve.id === '6/10'), false)
  assert.equal(layout.table.columns.some((column) => column.id === '6/10'), true)
  assert.equal(layout.table.rows.some((row) => row.cells['6/10'].y === 0), false)
  const joined = layout.curves.map((curve) => curve.samples.map((item) => item.y).join(',')).join('|')
  assert.equal(joined.includes('12,100') && joined.includes('8,95,100'), true)
  const chosen = granulometryLayout(points, 'tamis', '0/4')
  assert.equal(chosen.principalId, '0/4')
  assert.equal(chosen.uncertain, false)
  const ambiguous = granulometryLayout([point('0/4', 1, 20), point('0/4', 4, 80), point('4/6', 1, 10), point('4/6', 6, 90)], 'tamis')
  assert.equal(ambiguous.uncertain, true)
  assert.equal(ambiguous.principalId, '')
  assert.equal(ambiguous.samples.length, 0)
})

test('060 P classe le niveau, le grade, la densité et la condition d orniérage', () => {
  const sheet = groupSheet({
    resultats: [
      { cle: 'niveau', original: { libelle: 'Etude de formulation de niveau 0', nature: 'information', presence: 'connue' } },
      { cle: 'grade', original: { libelle: 'BITUME 50/70', nature: 'information', presence: 'connue', valeur: null } },
      { cle: 'dosage', original: { libelle: 'BITUME 50/70', nature: 'nominale', presence: 'connue', valeur: 5.8 } },
      { cle: 'densite', original: { libelle: 'Densité', nature: 'information', presence: 'connue', valeur: 1.025 } },
      { cle: 'vides', original: { libelle: '7,5% VIDES', nature: 'information', presence: 'connue', valeur: 7.5, methode: "ESSAI D'ORNIERAGE" } },
      { cle: 'mvrg', original: { libelle: 'MVRG', nature: 'information', presence: 'connue', valeur: 2.668, unite_originale: 't/m³' } },
    ],
    series: [{ cle: 'mv', original: { famille_serie: 'autre', libelle: 'MVRG', axes: [{ nom: 'fraction' }] }, points: [] }],
  })
  assert.equal(sheet.formulation[0].cle, 'niveau')
  assert.equal(sheet.binderIdentity[0].cle, 'grade')
  assert.equal(sheet.binder[0].cle, 'densite')
  assert.equal(sheet.constituentRows.some((item) => item.cle === 'dosage'), true)
  assert.equal(sheet.formule.some((item) => item.cle === 'mvrg'), true)
  assert.equal(sheet.constituentRows.some((item) => item.cle === 'mvrg'), false)
  assert.equal(sheet.performances.find((item) => item.id === 'ornierage').conditions[0].cle, 'vides')
  assert.equal(sheet.fractions[0].cle, 'mv')
  assert.equal(technicalRole(sheet.formulation[0]), 'formulation')
  assert.equal(blocksVerification(sheet.formulation[0]), false)
  assert.equal(blocksVerification(sheet.binderIdentity[0]), false)
  assert.equal(blocksVerification(sheet.performances[0].conditions[0]), false)
  assert.equal(decisionText({ resolution: 'attente' }, { code: 'masse_volumique', libelle: 'Masse volumique' }), 'Reconnu : Masse volumique')
  assert.equal(decisionText({ resolution: 'associe' }, { code: 'masse_volumique', libelle: 'Masse volumique' }), 'Reconnu')
  const report = sourceReport({
    resultats: [],
    avertissements: ['Unité non cataloguée : t/m³.'],
    famille: { statut: 'valide' },
    produit: { action: 'creer' },
  }, [])
  assert.equal(report.historiques.length, 0)
  assert.equal(formulationLevel(sheet.formulation[0]), 0)
  assert.equal(performanceHasResult(sheet.performances.find((item) => item.id === 'ornierage')), false)
  const removed = discardEntry(sheet.performances.find((item) => item.id === 'ornierage').conditions[0], 'Retirée de la fiche')
  assert.equal(removed.resolution, 'ecarte')
  assert.equal(removed.original.valeur, 7.5)
  assert.equal(restoreEntry(removed).resolution, 'attente')
  const conditioned = correctNature(sheet.constituentRows.find((item) => item.cle === 'dosage'), 'condition_essai')
  assert.equal(conditioned.section, 'condition')
  assert.equal(conditioned.original.valeur, 5.8)
})

test('une reconnaissance automatique n est pas une verification utilisateur', () => {
  assert.equal(decisionText({ resolution: 'connu', parametre_code: 'penetrabilite' }), 'Reconnu')
  assert.equal(decisionText({ resolution: 'associe', confirme: true }), 'Vérifié')
})

test('les resultats se repartissent selon le contexte technique', () => {
  const row = (libelle, extra = {}) => ({ cle: libelle, original: { libelle, nature: 'mesure', presence: 'connue', valeur: 1, ...extra } })
  const sheet = groupSheet({
    resultats: [
      row('Date', { nature: 'information', valeur: '22-sept-22' }),
      row('Etude MB IR', { nature: 'information', valeur: '08' }),
      row('Type de produit', { nature: 'information', valeur: 'GB' }),
      row('Tél', { nature: 'information', valeur: '01' }),
      row('MVRG', { norme: 'EN 1097-6', conditions: [{ libelle: 'Constituant', valeur: '0/4' }] }),
      row('COMPACITE', { norme: 'EN 12697-12', emplacement: "Sensibilité à l'Eau" }),
      row('MVR', { norme: 'NF EN 12697-5', methode: 'Par calcul' }),
      row('Pénétrabilite à 25°C', { emplacement: 'BITUME', conditions: [{ libelle: 'Liant', valeur: '50/70' }] }),
      row('E 15°C - 10Hz', { norme: 'NF EN 12697-26', emplacement: 'Module de rigidité' }),
      row('Déformation relative', { norme: 'EN 12697-24', emplacement: 'ESSAI DE FATIGUE' }),
      row('Note libre', { nature: 'information', valeur: 'a conserver' }),
    ],
    series: [],
  })
  assert.equal(sheet.documentary.some((item) => item.cle === 'Date'), true)
  assert.equal(sheet.documentary.some((item) => item.cle === 'Etude MB IR'), true)
  assert.equal(sheet.classification.some((item) => item.cle === 'Type de produit'), true)
  assert.equal(sheet.contacts.some((item) => item.cle === 'Tél'), true)
  assert.equal(sheet.constituentRows.some((item) => item.cle === 'MVRG'), true)
  assert.equal(sheet.performances.find((item) => item.id === 'sensibilite').rows[0].cle, 'COMPACITE')
  assert.equal(sheet.performances.find((item) => item.id === 'masses').rows[0].cle, 'MVR')
  assert.equal(sheet.binder[0].cle, 'Pénétrabilite à 25°C')
  assert.equal(sheet.performances.find((item) => item.id === 'module').rows[0].cle, 'E 15°C - 10Hz')
  assert.equal(sheet.performances.find((item) => item.id === 'fatigue').rows[0].cle, 'Déformation relative')
  assert.equal(sheet.unassigned[0].cle, 'Note libre')
  assert.equal(sheet.mixture.length, 0)
  const grid = binderGrid(sheet.binder)
  assert.equal(grid.columns[0], '50/70')
  assert.equal(binderColumnLabel("Liant d'apport 1", { recycled: false, populated: 1 }), 'Liant')
  assert.equal(binderColumnLabel("Liant d'apport 1", { recycled: true, populated: 2 }), "Liant d'apport")
  assert.equal(binderColumnLabel('Liant issu des AE', { recycled: true, populated: 2 }), "Liant issu des agrégats d'enrobés")
  assert.equal(binderColumnLabel('Liant total', { recycled: true, populated: 2 }), 'Liant total')
  const columns = visibleBinderColumns([
    { original: { coordonnees: { liant: "Liant d'apport 1" }, valeur: 66 } },
    { original: { coordonnees: { liant: "Liant d'apport 2" }, valeur: null, valeur_texte: '' } },
  ], { recycled: false })
  assert.deepEqual(columns.map((column) => column.label), ['Liant'])
})

test('pcg et ornierage deviennent une ligne par repere', () => {
  const point = (family, axis, coord, libelle, valeur, nature = 'mesure', operateur = 'egal') => ({
    cle: family + coord + libelle,
    original: { libelle, nature, presence: 'connue', valeur, operateur, unite_originale: '%', coordonnees: { [axis]: coord } },
  })
  const pcg = seriesTable({
    original: { famille_serie: 'pcg', axes: [{ nom: 'N.Girations' }] },
    points: [
      point('pcg', 'N.Girations', 1, 'Compacité', 78.2),
      point('pcg', 'N.Girations', 1, '% Vides', 21.8),
      point('pcg', 'N.Girations', 1, 'Specific.', null, 'exigence', ''),
      point('pcg', 'N.Girations', 100, 'Compacité', 93),
      point('pcg', 'N.Girations', 100, '% Vides', 7),
      point('pcg', 'N.Girations', 100, 'Specific.', 9, 'exigence', 'inferieur_egal'),
    ],
  })
  assert.equal(pcg.axis, 'Girations')
  assert.equal(pcg.rows.length, 2)
  assert.equal(pcg.rows[1].measures['% Vides'], '7')
  assert.equal(pcg.rows[1].specification.includes('9'), true)
  assert.equal(pcg.rows[0].specification, '')
  const composition = compositionTable({
    original: { famille_serie: 'composition' },
    points: [{ original: { libelle: '0/4', valeur: 24.8, unite_originale: '%', coordonnees: { constituant: '0/4' }, conditions: [{ libelle: 'Origine', valeur: 'Nievroz' }], presence: 'connue' } }],
  })
  assert.equal(composition[0].origin, 'Nievroz')
})

test('la methode et la norme distinguent les faux doublons, pas la page', () => {
  const row = (label, code, nature, method, standard, value, extra = {}) => ({
    resolution: 'connu',
    parametre_code: code,
    original: { libelle: label, nature, methode: method, norme: standard, valeur: value, presence: 'connue', conditions: [], page: 1, emplacement: 'page', ...extra },
  })
  const contenu = {
    resultats: [
      row('INDICE VIDES', 'teneur_vides', 'mesure', 'Méthode B', 'EN 12697-12', 8.6, { emplacement: "Sensibilité à l'eau" }),
      row('Vides', 'teneur_vides', 'mesure', 'Annexe C IT-CY', 'NF EN 12697-26', 6.5),
      row('% de vides', 'teneur_vides', 'mesure', '', 'EN 12697-22', 6.4),
      row('Vides fatigue', 'teneur_vides', 'mesure', 'Annexe D 4PB-BR', 'EN 12697-24', 6.1),
      row('MVR', 'masse_volumique_reelle_enrobe', 'mesure', 'Par calcul', 'NF EN 12697-5', 2.471),
      row('MVR', 'masse_volumique_reelle_enrobe', 'mesure', 'Par volumetrique', 'NF EN 12697-5', 2.475),
      row('Vides exigence module', 'teneur_vides', 'exigence', 'Annexe C IT-CY', 'NF EN 12697-26', null),
      row('Vides exigence fatigue', 'teneur_vides', 'exigence', 'Annexe D 4PB-BR', 'EN 12697-24', null),
    ],
    series: [],
    famille: { statut: 'valide' },
  }
  assert.equal(contextConflicts(contenu).length, 0)
  assert.equal(activeProblems(contenu).length, 0)
  const repeated = {
    resultats: [
      row('INDICE VIDES', 'teneur_vides', 'mesure', 'Méthode B', 'EN 12697-12', 8.6, { page: 1, emplacement: 'Haut' }),
      row('Indice vides', 'teneur_vides', 'mesure', 'Méthode B', 'EN 12697-12', 8.6, { page: 2, emplacement: 'Bas' }),
    ],
    series: [],
  }
  assert.equal(contextConflicts(repeated).length, 1)
  assert.match(contextConflicts(repeated)[0], /même résultat/)
  const contradicted = {
    resultats: [
      row('INDICE VIDES', 'teneur_vides', 'mesure', 'Méthode B', 'EN 12697-12', 8.6, { page: 1 }),
      row('INDICE VIDES', 'teneur_vides', 'mesure', 'Méthode B', 'EN 12697-12', 9.1, { page: 2 }),
    ],
    series: [],
  }
  assert.match(contextConflicts(contradicted)[0], /se contredisent/)
})

test('les agregats, la classification et la composition utilisent les donnees presentes', () => {
  const contenu = {
    produit: { nom: 'GB 0/14 Classe 4 - 30% AE' },
    formulations: [{ laboratoire_formulateur: 'EPSILON', designation: 'FORMULE 160' }],
    series: [{
      original: { famille_serie: 'composition' },
      points: [
        { original: { libelle: 'AE', valeur: 30, coordonnees: { constituant: 'AE' }, conditions: [], presence: 'connue' } },
        { original: { libelle: '0/4', valeur: 24.8, coordonnees: { constituant: '0/4' }, conditions: [{ libelle: 'Origine', valeur: 'Nievroz' }], presence: 'connue' } },
      ],
    }],
    resultats: [
      { cle: 'type', original: { libelle: 'Type de produit', valeur_texte: 'GB', nature: 'information', presence: 'connue' } },
      { cle: 'tel', original: { libelle: 'Tél', valeur_texte: '04 78 31 38 94', nature: 'information', presence: 'connue' } },
      { cle: 'fax', original: { libelle: 'Fax', valeur_texte: '04 78 31 38 85', nature: 'information', presence: 'connue' } },
      { cle: 'mvrg', original: { libelle: 'MVRG', valeur: 2.636, norme: 'EN 1097-6', conditions: [{ libelle: 'Constituant', valeur: '0/4' }], presence: 'connue', nature: 'mesure' } },
    ],
    avertissements: ['Paramètre non catalogué : Type de produit.', 'Paramètre non catalogué : Tél.'],
    famille: { statut: 'valide' },
  }
  const aggregate = recycledAggregate(contenu, null)
  assert.equal(aggregate.label, '30 %')
  assert.equal(aggregate.provenance, 'Composition extraite')
  assert.equal(recycledAggregate({ produit: {} }, null).label, 'Non indiquée')
  assert.equal(visibleClassification(contenu.resultats, 'GB', 'GB').some((item) => item.cle === 'type'), false)
  const rows = organisationRows(contenu, { organisation: 'P2R', site: 'Pusignan' })
  assert.equal(rows.find((item) => item.role === 'fabricant').name, '')
  assert.equal(rows.find((item) => item.role === 'site').name, '')
  assert.equal(rows.find((item) => item.role === 'laboratoire_formulateur').name, 'EPSILON')
  const contacts = contactTable(groupSheet(contenu).contacts)
  assert.equal(contacts.telephone, '04 78 31 38 94')
  assert.equal(contacts.fax, '04 78 31 38 85')
  const composition = compositionTable(contenu.series[0], contenu.resultats.filter((item) => item.cle === 'mvrg'))
  assert.equal(composition.find((item) => item.name === '0/4').features.MVRG, '2,636')
  assert.equal(composition.find((item) => item.name === 'AE').features.MVRG, undefined)
  const report = sourceReport(contenu, [])
  assert.equal(report.historiques.length, 0)
  assert.equal(report.historiquesRetires, 2)
})

test('un code de recyclage reste tel quel et un taux absent n est pas zero', async () => {
  const { recycledAggregate } = await import('./verificationSheet.js')
  const absent = recycledAggregate({ produit: {} }, { taux_recyclage: '' })
  assert.equal(absent.label, 'Non indiquée')
  const coded = recycledAggregate({ produit: {} }, { taux_recyclage: 'R10' })
  assert.equal(coded.label, 'R10')
  const stated = recycledAggregate({ produit: {} }, { taux_recyclage: '30%' })
  assert.equal(stated.label, '30%')
})

