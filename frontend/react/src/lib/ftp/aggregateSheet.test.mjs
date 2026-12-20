import assert from 'node:assert/strict'
import test from 'node:test'
import {
  aggregateSymbol,
  characteristicTable,
  combinedAggregateLayout,
  documentaryClassification,
  documentaryPlacement,
  exportBaseName,
  cellText,
  matrixTable,
  documentedBounds,
  fuseauGroup,
  passingCurveRole,
  periodKind,
  seriesParameter,
  suggestedAggregateType,
} from './aggregateSheet.js'
import { documentedInterval, engagementStatus } from './documentaryValidity.js'
import { buildVerificationExport, exportFileOrganisation, exportSituation, verificationReportHtml } from './verificationExport.js'
import {
  attachmentIssues,
  certainPair,
  originalValue,
  granulometryLayout,
  groupSheet,
  contextConflicts,
  correspondenceOf,
  organisationRows,
  parameterSuggestion,
  sampleDescriptions,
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
  assert.equal(draft.classification_documentaire.granularite, '0/4')
  assert.equal(draft.series[0].points[0].coordonnees.indicateur, 'Vss')
  assert.equal(JSON.stringify(draft).includes('secret'), false)
  assert.equal(JSON.stringify(draft).includes('auth'), false)
  const published = buildVerificationExport({ contenu, mode: 'consultation', dirty: false })
  assert.equal(published.export.nature, 'version_publiee')
  const dirty = buildVerificationExport({ contenu, mode: 'consultation', dirty: true })
  assert.equal(dirty.export.nature, 'modifications_non_enregistrees')
  assert.equal(exportSituation({ mode: 'verification', dirty: false }), 'brouillon')
  const itsr = draft.resultats.find((item) => item.libelle === 'ITSR')
  assert.equal(itsr.valeur, null)
  assert.equal(itsr.valeur_min, 5)
  assert.equal(itsr.valeur_max, 8)
  assert.equal(String(itsr.affichage).includes('5'), true)
  assert.equal(String(itsr.affichage).includes('8'), true)
})

test('le type concassé est suggéré sans devenir un caractère recyclé', () => {
  assert.equal(suggestedAggregateType('Sable 0/4 Concassé', 'sables'), 'concasse')
  assert.equal(suggestedAggregateType('Sable 0/4 Concassé', 'graves'), '')
  assert.equal(suggestedAggregateType('Sable 0/4', 'sables'), '')
})

test('la classification documentaire sépare le code, l angularité et le libellé original', () => {
  const facts = documentaryClassification([
    { original: { libelle: 'Classification', valeur_texte: 'Code a Ang 3' } },
    { original: { libelle: 'Article', valeur_texte: 'Article 8' } },
    { original: { libelle: 'Granularité', valeur_texte: '0/4' } },
  ], [{ original: { norme: 'NF P 18-545' }, points: [] }])
  assert.equal(facts.norme, 'NF P 18-545')
  assert.equal(facts.article, '8')
  assert.equal(facts.code, 'a')
  assert.equal(facts.angularite, 'Ang 3')
  assert.equal(facts.granularite, '0/4')
  assert.equal(facts.libelle_original, 'Code a Ang 3')
})

test('le graphique commun intègre les fines documentées et laisse l enrobé inchangé', () => {
  const normative = {
    original: { libelle: 'Partie normative - Engagement', famille_serie: 'granulometrie', axes: [{ nom: 'tamis' }, { nom: 'indicateur' }] },
    points: [
      point('tamis', 2, 'indicateur', 'Vss', 70),
      point('tamis', 4, 'indicateur', 'Vss', 100),
      point('tamis', 2, 'indicateur', 'Vsi', 40),
      point('tamis', 4, 'indicateur', 'Vsi', 90),
      point('tamis', 2, 'indicateur', 'U', 3),
      point('tamis', 4, 'indicateur', 'U', 2),
    ],
  }
  const fines = {
    original: { libelle: 'Partie normative - f', famille_serie: 'autre', axes: [{ nom: 'caracteristique' }, { nom: 'indicateur' }] },
    points: [
      point('caracteristique', 'f', 'indicateur', 'Vss', 14.5),
      point('caracteristique', 'f', 'indicateur', 'Vsi', 8.5),
      point('caracteristique', 'f', 'indicateur', 'U', 2),
    ],
  }
  const layout = combinedAggregateLayout([normative, fines], granulometryLayout)
  assert.equal(layout.mode, 'granulats')
  assert.equal(layout.principalId, '')
  const vss = layout.curves.find((curve) => curve.label === 'Vss')
  assert.equal(vss.trace, 'marqueur')
  assert.equal(vss.samples.some((sample) => sample.x === 0.063 && sample.y === 14.5), true)
  assert.equal(vss.samples.some((sample) => sample.x === 1), false)
  assert.equal(layout.curves.some((curve) => curve.label === 'U'), false)
  const enrobe = combinedAggregateLayout([{
    original: { libelle: 'Formule', famille_serie: 'granulometrie' },
    points: [0.063, 4].map((tamis, index) => ({
      original: { presence: 'connue', coordonnees: { tamis, colonne: '%' }, valeur: [8, 70][index] },
    })),
  }], granulometryLayout)
  assert.equal(enrobe, null)
  const own = granulometryLayout([0.063, 4, 10].map((tamis, index) => ({
    original: { presence: 'connue', coordonnees: { tamis, colonne: '%' }, valeur: [8, 70, 100][index] },
  })), 'tamis')
  assert.equal(own.principalId, '%')
  assert.equal(own.mode, undefined)
})

test('la correspondance préséchée prime sur le code stocké et les caractéristiques rattachées quittent les non rattachées', () => {
  const contenu = {
    produit: { nom: 'Sable 0/4 Concassé' },
    produits: [{ reference: '742007', designation: 'Sable 0/4 Concassé' }],
    domaines_emploi: ['Granulats pour chaussées'],
    famille: { famille_code: 'granulats', categorie_code: 'sables' },
    resultats: [
      { original: { libelle: 'Lieu de prélèvement', valeur_texte: 'Carrière de Niévroz', nature: 'information', presence: 'connue' } },
      { original: { libelle: 'Nature pétrographique', valeur_texte: 'Alluvions Silico-Calcaires', nature: 'information', presence: 'connue' } },
      { parametre_code: 'masse_volumique_reelle', original: { libelle: 'Masse volumique pré séchée - ρp - Vs', nature: 'exigence', presence: 'connue', valeur: 2.65, unite_originale: 'g/cm3' } },
      { original: { libelle: 'Friabilité - FS - Vs', nature: 'exigence', presence: 'connue', valeur: 40 } },
    ],
    series: [{
      original: { libelle: 'Essais sur les 2 dernières années', famille_serie: 'autre', axes: [{ nom: 'essai' }, { nom: 'statistique' }] },
      points: [point('essai', 'FS', 'statistique', 'Moyenne Xf', 29)],
    }],
  }
  const density = contenu.resultats[2]
  assert.equal(parameterSuggestion(density, []).code, 'masse_volumique_presechee')
  assert.equal(parameterSuggestion(density, []).stocke, 'masse_volumique_reelle')
  const draft = buildVerificationExport({
    contenu,
    dossier: { revision: { empreinte_sha256: 'abc', nom_original: 'ftp.pdf', id: 7 } },
    catalogueContext: { organisation: 'VICAT' },
  })
  assert.equal(draft.identification.reference, '742007')
  assert.equal(draft.identification.designation, 'Sable 0/4 Concassé')
  assert.equal(draft.identification.empreinte, 'abc')
  assert.deepEqual(draft.identification.origine_geographique, ['Carrière de Niévroz'])
  assert.deepEqual(draft.identification.nature_petrographique, ['Alluvions Silico-Calcaires'])
  assert.deepEqual(draft.domaines_emploi, ['Granulats pour chaussées'])
  const exported = draft.resultats.find((item) => item.libelle.includes('pré séchée'))
  assert.equal(exported.parametre_code, 'masse_volumique_presechee')
  assert.equal(exported.correspondance_stockee, 'masse_volumique_reelle')
  assert.equal(exported.valeur, 2.65)
  assert.equal(draft.non_rattachees.some((item) => /friabil|pré séchée/i.test(item.libelle)), false)
  const base = exportBaseName({ organisation: 'VICAT', reference: '742007', now: new Date(2026, 11, 8, 22, 55, 7) })
  assert.equal(base, 'RaLab5_FTP_Verification_VICAT_742007_20261208_225507')
  const html = verificationReportHtml({ ...draft, identification: { ...draft.identification, reference: '742007', designation: 'Sable 0/4 Concassé', organisation: 'VICAT' } }, contenu, base)
  assert.equal(html.includes(base), true)
  assert.equal(html.includes('Carrière de Niévroz'), true)
  assert.equal(html.includes('Granulats pour chaussées'), true)
  assert.equal(html.includes('A4 portrait'), true)
  assert.equal(html.includes('margin: 0'), true)
  const seriesPoint = (draft.series || []).flatMap((series) => series.points || []).find((point) => point.coordonnees?.essai === 'FS')
  assert.equal(seriesPoint.parametre_code, 'friabilite_sable')
  assert.equal(html.includes('#003170'), true)
  assert.equal(html.includes('#ffcc00'), true)
})

test('les limites ponctuelles restent des marqueurs et un fuseau explicite reste continu', () => {
  const series = {
    original: { libelle: 'Partie normative', famille_serie: 'granulometrie', axes: [{ nom: 'tamis' }, { nom: 'indicateur' }] },
    points: [
      point('tamis', 2, 'indicateur', 'Vss', 70),
      point('tamis', 4, 'indicateur', 'Vss', 100),
      point('tamis', 2, 'indicateur', 'Vss+u', 75),
      point('tamis', 4, 'indicateur', 'Vss+u', 100),
      point('tamis', 2, 'indicateur', 'Xf+1,25sf', 72),
      point('tamis', 4, 'indicateur', 'Xf+1,25sf', 98),
      point('tamis', 2, 'indicateur', 'Fuseau Vss', 71),
      point('tamis', 4, 'indicateur', 'Fuseau Vss', 99),
    ],
  }
  const layout = combinedAggregateLayout([series], granulometryLayout)
  const traces = Object.fromEntries(layout.curves.map((curve) => [curve.label, curve.trace]))
  assert.equal(traces.Vss, 'marqueur')
  assert.equal(traces['Vss+u'], 'marqueur')
  assert.equal(traces['Xf+1,25sf'], 'courbe')
  assert.equal(traces['Fuseau Vss'], 'courbe')
})

test('les opérateurs documentés restent visibles', () => {
  const series = {
    original: { libelle: 'Essais', axes: [{ nom: 'essai' }, { nom: 'statistique' }] },
    points: [
      point('essai', 'FS', 'statistique', 'Moyenne Xf', 29),
      point('essai', 'Ecs', 'statistique', 'Moyenne Xf', 35),
    ],
  }
  const table = characteristicTable(series, [
    { original: { libelle: 'Friabilité - FS - Vs', nature: 'exigence', presence: 'connue', operateur: 'inferieur_egal', valeur: 40 } },
    { original: { libelle: 'Angularité - Ecs - Vs', nature: 'exigence', presence: 'connue', operateur: 'superieur_egal', valeur: 30, unite_originale: 's' } },
  ])
  assert.equal(table.rows.find((row) => row.symbole === 'FS').specifiee, '≤ 40')
  assert.equal(table.rows.find((row) => row.symbole === 'Ecs').specifiee, '≥ 30 s')
})

test('un rattachement incertain est signalé avant publication', () => {
  const contenu = {
    acteurs: [
      { role: 'fournisseur', nom: 'GRANULATS VICAT - Secteur Lyon', action: 'attente' },
      { role: 'site', nom: 'Carrière de NIEVROZ', action: 'attente' },
    ],
  }
  assert.equal(attachmentIssues(contenu, [], []).length, 2)
  assert.equal(attachmentIssues(contenu, [{ id: 1, nom: 'GRANULATS VICAT - Secteur Lyon' }], [{ id: 4, nom: 'Carrière de NIEVROZ' }]).length, 0)
  assert.equal(attachmentIssues(contenu, [
    { id: 1, nom: 'GRANULATS VICAT - Secteur Lyon' },
    { id: 2, nom: 'granulats vicat - secteur lyon' },
  ], []).some((item) => item.includes('plusieurs')), true)
  assert.equal(attachmentIssues({ acteurs: [{ role: 'fournisseur', nom: 'GRANULATS VICAT - Secteur Lyon', action: 'ecarter' }] }, [], []).length, 0)
  assert.equal(attachmentIssues({ acteurs: [{ role: 'fournisseur', nom: 'GRANULATS VICAT - Secteur Lyon', action: 'creer' }] }, [], []).length, 0)
})

test('une valeur simple n affiche pas un signe egal et une limite reste une limite', () => {
  assert.equal(originalValue({ original: { presence: 'connue', operateur: 'egal', valeur_texte: 'Carrière de Niévroz' } }), 'Carrière de Niévroz')
  assert.equal(originalValue({ original: { presence: 'connue', operateur: 'egal', valeur_texte: 'Version 2-0' } }), 'Version 2-0')
  assert.equal(cellText({ original: { presence: 'connue', operateur: 'inferieur', valeur: 0.5, unite_originale: 'mg/kg MB' } }), '< 0.5 mg/kg MB')
  assert.equal(originalValue({ original: { presence: 'connue', type_donnee: 'booleen', valeur_bool: false } }), 'Non')
  assert.equal(originalValue({ original: { presence: 'connue', type_donnee: 'booleen', valeur_bool: true } }), 'Oui')
  assert.equal(originalValue({ original: { presence: 'absente', valeur_bool: false } }), 'Absente')
})

test('une serie a quatre dimensions ne fusionne pas des points distincts', () => {
  const series = {
    original: { libelle: 'Amiante', axes: [{ nom: 'echantillon' }, { nom: 'analyte' }, { nom: 'couche' }, { nom: 'methode' }] },
    points: [
      point('echantillon', 'E1', 'analyte', 'amiante', null),
      point('echantillon', 'E1', 'analyte', 'amiante', null),
    ],
  }
  series.points[0].original.valeur_texte = 'Non détecté'
  series.points[0].original.coordonnees.couche = 'supérieure'
  series.points[0].original.coordonnees.methode = 'META'
  series.points[1].original.valeur_texte = 'Non concluant'
  series.points[1].original.coordonnees.couche = 'supérieure'
  series.points[1].original.coordonnees.methode = 'MOLP'
  const table = matrixTable(series)
  assert.equal(table.groupes.length, 2)
  assert.equal(table.groupes.map((group) => group.rows[0].cells.amiante).sort().join('|'), 'Non concluant|Non détecté')
})

test('P2R Pusignan reutilise l organisation et le site existants', () => {
  const pair = certainPair('P2R Pusignan', [{ id: 1, nom: 'P2R' }, { id: 2, nom: 'VICAT' }], [{ id: 4, nom: 'Pusignan' }, { id: 5, nom: 'Niévroz' }])
  assert.equal(pair.organisation.nom, 'P2R')
  assert.equal(pair.site.nom, 'Pusignan')
  assert.equal(certainPair('GRANULATS VICAT - Secteur Lyon', [{ id: 2, nom: 'VICAT' }], [{ id: 5, nom: 'Niévroz' }]), null)
})

test('la FTAE range les informations sans les laisser non rattachees', () => {
  const sheet = groupSheet({
    famille: { categorie_code: 'agregats_enrobes' },
    resultats: [
      { cle: 'f', original: { libelle: 'F1', valeur_texte: 'F1', presence: 'connue' } },
      { cle: 'tl', original: { libelle: 'TL0', valeur_texte: 'TL0', presence: 'connue' } },
      { cle: 'am', original: { libelle: "Présence d'amiante", type_donnee: 'booleen', valeur_bool: false, presence: 'connue' } },
      { cle: 'gel', original: { libelle: 'Sensibilité au gel-dégel WA24', operateur: 'inferieur_egal', valeur: 1, unite_originale: '%', presence: 'connue' } },
    ],
    series: [],
  })
  assert.equal(sheet.ftae.classification.map((item) => item.cle).sort().join(','), 'f,tl')
  assert.equal(sheet.ftae.environnement[0].cle, 'am')
  assert.equal(sheet.unassigned.some((item) => item.cle === 'f'), false)
})

test('l export restitue la date, le signataire, les periodes et la classification', () => {
  const item = (cle, libelle, valeur) => ({
    cle,
    original: { libelle, valeur_texte: valeur, nature: 'information', presence: 'connue' },
  })
  const contenu = {
    famille: { categorie_code: 'agregats_enrobes', famille_code: 'bitumineux', statut: 'valide' },
    produits: [{ reference: 'Stock 11', designation: 'AE' }],
    acteurs: [{ nom: 'P2R', role: 'fabricant' }, { nom: 'Pusignan', role: 'site' }],
    resultats: [
      item('emission', "Date d'émission", '12/03/2024'),
      item('sig', 'Signataire', 'A. Martin'),
      item('eng', 'Engagement du producteur', 'du 16 Octobre 2024 au 15 Avril 2025'),
      item('const', 'Période de constitution', 'mars 2024'),
      item('prel', 'Période de prélèvements', 'février 2024'),
      item('val', 'Fin de validité', '31/12/2026'),
      item('f', 'F1', 'F1'),
      item('tl', 'TL0', 'TL0'),
      item('b', 'Code B', 'B III'),
    ],
    series: [],
  }
  const payload = buildVerificationExport({
    contenu,
    dossier: { revision: { id: 10, empreinte_sha256: 'a'.repeat(64), nom_original: 'stock11.pdf' } },
    catalogueContext: { organisation: 'P2R', site: 'Pusignan' },
    mode: 'consultation',
    extractionId: 17,
  })
  assert.equal(payload.export.nature, 'version_publiee')
  assert.equal(payload.export.publication, false)
  assert.equal(payload.export.enregistrement, false)
  assert.equal(payload.identification.extraction_id, 17)
  assert.equal(payload.identification.empreinte.length, 64)
  assert.deepEqual(payload.identification.date_emission, ['12/03/2024'])
  assert.deepEqual(payload.identification.signataire, ['A. Martin'])
  assert.equal(payload.identification.site.includes('Pusignan'), true)
  const roles = Object.fromEntries(payload.periodes.map((entry) => [entry.role, entry]))
  assert.equal(roles.engagement.debut, '16 Octobre 2024')
  assert.equal(roles.engagement.fin, '15 Avril 2025')
  assert.equal(roles.constitution.texte, 'mars 2024')
  assert.equal(roles.constitution.debut, '')
  assert.equal(roles.prelevement.texte, 'février 2024')
  assert.equal(roles.validite.texte, '31/12/2026')
  assert.equal(payload.classification_documentaire.code_b, 'B III')
  assert.equal(payload.classification_documentaire.categories.map((entry) => entry.texte).sort().join(','), 'F1,TL0')
  const html = verificationReportHtml(payload, contenu)
  assert.equal(html.includes('A. Martin'), true)
  assert.equal(html.includes('a'.repeat(64)), true)
})

test('le contexte de serie retrouve le parametre et ignore les metadonnees', () => {
  const granulometry = { original: { famille_serie: 'granulometrie', libelle: 'Détails des mesures - granulométrie' } }
  const passant = correspondenceOf({ original: { libelle: 'Passant', nature: 'mesure', coordonnees: { tamis: '10' } }, resolution: 'attente' }, granulometry)
  assert.equal(passant.code, 'granulometrie')
  assert.equal(passant.correspondance, 'reconnue')
  const category = correspondenceOf({ original: { libelle: 'Catégorie', nature: 'information', valeur_texte: 'G1' }, resolution: 'attente' }, granulometry)
  assert.equal(category.code, '')
  const count = correspondenceOf({ original: { libelle: 'Nb de résultats', nature: 'information' }, resolution: 'attente' }, granulometry)
  assert.equal(count.code, '')
  const liant = correspondenceOf({
    original: { libelle: 'Moyenne', nature: 'mesure', coordonnees: { caracteristique: '% Liant', statistique: 'Moyenne' } },
    resolution: 'attente',
  }, { original: { famille_serie: 'autre' } })
  assert.equal(liant.code, 'teneur_liant')
  const psv = correspondenceOf({ original: { libelle: 'PSV', nature: 'information', valeur: 0 }, resolution: 'hors_famille', parametre_code: 'psv' })
  assert.equal(psv.code, '')
  const row = (label, value) => ({
    resolution: 'connu',
    parametre_code: 'teneur_liant',
    original: { libelle: label, nature: 'mesure', valeur: value, methode: 'NF EN 12697-1', norme: 'NF EN 12697-1' },
  })
  assert.equal(contextConflicts({ resultats: [row('TL moy', 4.69), row('TL min', 4.26), row('TL max', 5.11)], series: [] }).length, 0)
  assert.equal(contextConflicts({ resultats: [row('TL moy', 4.69), row('TL moy', 5.2)], series: [] }).length, 1)
  assert.equal(exportFileOrganisation(
    { resultats: [{ original: { libelle: 'Société', valeur_texte: 'P2R' } }], acteurs: [{ role: 'fabricant', nom: 'CombeChavanne' }] },
    {},
  ), 'P2R')
})

test('M DE et LA +MDE sont reconnus sans confirmer le resultat', () => {
  assert.equal(aggregateSymbol('M DE'), 'micro_deval')
  assert.equal(aggregateSymbol('LA +MDE'), 'los_angeles_micro_deval')
  const recognized = correspondenceOf({ original: { libelle: 'M DE', nature: 'mesure' }, resolution: 'inconnu' })
  assert.equal(recognized.code, 'micro_deval')
  assert.equal(recognized.correspondance, 'reconnue')
  const confirmed = correspondenceOf({ original: { libelle: 'LA' }, resolution: 'connu', parametre_code: 'los_angeles' })
  assert.equal(confirmed.correspondance, 'confirmee')
  const documentary = correspondenceOf({ original: { libelle: 'Société', valeur_texte: 'P2R', nature: 'information' }, resolution: 'inconnu' })
  assert.equal(documentary.code, '')
})

test('les bornes de periode sont lues sans le mot du', () => {
  assert.deepEqual(documentedBounds('21/02/2024 au 04/04/2024'), { debut: '21/02/2024', fin: '04/04/2024' })
})

test('la classification et la codification sortent des lignes isolees', () => {
  const contenu = {
    famille: { categorie_code: 'agregats_enrobes', famille_code: 'bitumineux' },
    resultats: [
      { cle: 'tl', original: { libelle: 'Teneur en Liant (TL) - Catégorie', valeur_texte: 'TL0', nature: 'information' } },
      { cle: 'div', original: { libelle: 'TL% - Catégorie', valeur_texte: 'T1', nature: 'information' } },
      { cle: 'code', original: { libelle: 'Codification européenne', valeur_texte: '12.5 AE 0/10', nature: 'information' } },
      { cle: 'soc', original: { libelle: 'Société', valeur_texte: 'P2R', nature: 'information' } },
      { cle: 'stat', original: { libelle: 'TL moy', valeur_numerique: 5.1, nature: 'mesure', parametre_code: 'teneur_liant', resolution: 'connu' } },
      { cle: 'mat', original: { libelle: 'Matrice', valeur_texte: 'noire', nature: 'information', conditions: [{ libelle: 'Échantillon', valeur: 'P2R240226/2' }] } },
    ],
    series: [],
  }
  const sheet = groupSheet(contenu)
  assert.deepEqual(sheet.ftae.classification.map((item) => originalValue(item)), ['TL0', 'T1'])
  assert.equal(sheet.ftae.identification[0].cle, 'code')
  assert.equal(sheet.ftae.liant[0].cle, 'stat')
  assert.equal(sheet.unassigned.some((item) => ['tl', 'code', 'stat', 'mat'].includes(item.cle)), false)
  const samples = sampleDescriptions(sheet.ftae.echantillon)
  assert.equal(samples[0].echantillon, 'P2R240226/2')
  assert.equal(samples[0].matrice, 'noire')
  const payload = buildVerificationExport({ contenu, mode: 'verification', dirty: false })
  assert.equal(payload.identification.organisation, 'P2R')
  assert.equal(payload.classification_documentaire.categories.map((item) => item.texte).join(','), 'TL0,T1')
  assert.equal(payload.classification_documentaire.identification_stock.some((item) => item.texte === '12.5 AE 0/10'), true)
  assert.equal(payload.echantillons[0].echantillon, 'P2R240226/2')
})

test('deux populations granulometriques restent distinctes et V.S.S est un marqueur', () => {
  assert.equal(fuseauGroup('V.S.S'), 'specification')
  assert.equal(fuseauGroup('V.S.I'), 'specification')
  assert.equal(fuseauGroup('Moy.'), 'moyenne')
  const layout = combinedAggregateLayout([
    { original: { libelle: 'Partie normative', famille_serie: 'granulometrie' }, points: [point('tamis', '10', 'colonne', 'V.S.S', 80), point('tamis', '2', 'colonne', 'V.S.S', 70)] },
    { original: { libelle: 'Synthèse FTAE', famille_serie: 'granulometrie' }, points: [point('tamis', '10', 'colonne', 'V.S.S', 90), point('tamis', '2', 'colonne', 'V.S.S', 60)] },
  ], granulometryLayout)
  assert.equal(layout.curves.map((curve) => curve.label).join('|'), 'Partie normative · V.S.S|Synthèse FTAE · V.S.S')
  assert.equal(layout.curves.every((curve) => curve.trace === 'marqueur'), true)
})

test('un tableau chimique trop large est scinde en conservant l echantillon', () => {
  const columns = Array.from({ length: 8 }, (_, index) => `A${index}`)
  const series = {
    original: { libelle: 'Analyses', axes: [{ nom: 'echantillon' }, { nom: 'analyte' }] },
    points: columns.map((column, index) => point('echantillon', 'E1', 'analyte', column, index, { unite: index % 2 ? 'mg/kg MS' : 'mg/kg MB' })),
  }
  const html = verificationReportHtml({ identification: {}, export: { publication: false, enregistrement: false } }, { series: [series], resultats: [], famille: {} })
  assert.equal(html.includes('>A0<') && html.includes('>A6<'), true)
  assert.equal((html.match(/>E1</g) || []).length >= 2, true)
  assert.equal(html.includes('mg/kg MB'), true)
  assert.equal(html.includes('mg/kg MS'), true)
})

test('la courbe Mélange est la courbe principale lorsqu’elle est seule', () => {
  const points = [50, 40, 20, 10, 6.3, 4, 2, 0.5, 0.063].map((sieve, index) => ({
    original: { libelle: 'Mélange (%)', valeur: 100 - index * 8, coordonnees: { tamis: sieve } },
  }))
  const layout = granulometryLayout(points)
  assert.equal(layout.principalId, 'Mélange (%)')
  assert.equal(layout.curves[0].label, 'Courbe de formulation')
  assert.equal(layout.curves.length, 1)
  assert.equal(layout.curves[0].samples.some((sample) => sample.x === 0.063), true)
})

test('les fines informatives prolongent la série statistique de même provenance', () => {
  const curve = (stat, values) => ({
    original: { famille_serie: 'granulometrie', libelle: 'Partie informative - Granulométrie' },
    points: values.map(([sieve, value]) => ({ original: { valeur: value, libelle: stat, coordonnees: { tamis: sieve, statistique: stat } } })),
  })
  const layout = combinedAggregateLayout([
    {
      original: { famille_serie: 'granulometrie', libelle: 'Partie normative - Engagement' },
      points: [
        { original: { valeur: 8.5, libelle: 'Vsi', coordonnees: { tamis: 4, indicateur: 'Vsi' } } },
        { original: { valeur: 14.5, libelle: 'Vss', coordonnees: { tamis: 4, indicateur: 'Vss' } } },
      ],
    },
    curve('Maximum', [[0.125, 19], [0.25, 27]]),
    curve('Moyenne Xf', [[0.125, 16], [0.25, 22]]),
    {
      original: { famille_serie: 'autre', libelle: 'Partie informative - f' },
      points: [
        { original: { valeur: 14.1, libelle: 'fines - Maximum', coordonnees: { statistique: 'Maximum', caracteristique: 'f' } } },
        { original: { valeur: 11.9, libelle: 'fines - Moyenne Xf', coordonnees: { statistique: 'Moyenne Xf', caracteristique: 'f' } } },
      ],
    },
  ], granulometryLayout)
  const maximum = layout.curves.find((item) => item.label.endsWith('Maximum'))
  assert.equal(maximum.samples.some((sample) => sample.x === 0.063 && sample.y === 14.1), true)
  assert.equal(maximum.trace, 'courbe')
  const marker = layout.curves.find((item) => item.label.endsWith('Vss'))
  assert.equal(marker.trace, 'marqueur')
  assert.equal(marker.samples.some((sample) => sample.x === 0.063), false)
})

test('une catégorie B0 n’est pas une mesure de pénétrabilité', () => {
  const code = seriesParameter({
    original: { valeur: null, valeur_texte: 'B0', libelle: 'B0', coordonnees: { caracteristique: 'Pénétrabilité ou TBA' } },
  }, { original: { famille_serie: 'autre', libelle: 'Usage dans la chaussée' } })
  assert.equal(code, '')
  const measure = seriesParameter({
    original: { valeur: 45, libelle: 'Péné', coordonnees: { caracteristique: 'Péné' } },
  }, null)
  assert.equal(measure, 'penetrabilite')
})

test('l’engagement en mois français devient une période ISO expirée', () => {
  const status = engagementStatus({
    resultats: [{ original: { libelle: 'Engagement du producteur', valeur_texte: 'du 16 Octobre 2024 au 15 Avril 2025' } }],
  }, { today: '2026-12-14' })
  assert.deepEqual(documentedInterval('du 16 Octobre 2024 au 15 Avril 2025'), { debut: '2024-10-16', fin: '2025-04-15' })
  assert.equal(status.etat, 'expiree')
  assert.equal(status.libelle, 'Engagement expiré')
  assert.equal(status.echeance.texte, 'du 16 Octobre 2024 au 15 Avril 2025')
})
