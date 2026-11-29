import assert from 'node:assert/strict'
import {
  PMT_ENGINE,
  evaluatePmtPoint,
  individualDiameterSeries,
  integratePmtPoint,
  pmtCriteriaSignals,
  pmtFromVolumeAndMean,
  summarizePmtSheet,
} from './engine.js'
import { normalizePmtRuntimeValues } from './normalize.js'

const expected200 = (4 * 25000) / (Math.PI * 200 * 200)
const expected250 = (4 * 25000) / (Math.PI * 250 * 250)
assert.ok(Math.abs(pmtFromVolumeAndMean(25000, 200).pmt - 0.795775) < 1e-6)
assert.equal(pmtFromVolumeAndMean('25 000', '200').pmt, expected200)
assert.ok(Math.abs(pmtFromVolumeAndMean(25000, 250).pmt - 0.509296) < 1e-6)
assert.equal(pmtFromVolumeAndMean(25000, 250).pmt, expected250)

const four = individualDiameterSeries(['200', '198', '202', '200'])
assert.equal(four.mean, 200)
assert.equal(four.complete, true)
assert.equal(individualDiameterSeries(['200', '200', '200', '200', '210']).mean, 202)
const incomplete = individualDiameterSeries(['200', '198', '202'])
assert.equal(incomplete.complete, false)
assert.equal(pmtFromVolumeAndMean('', 200).reason, 'volume_absent')
assert.equal(pmtFromVolumeAndMean(0, 200).reason, 'volume_nul')
assert.equal(pmtFromVolumeAndMean(-1, 200).reason, 'volume_negatif')
assert.equal(pmtFromVolumeAndMean(25000, '').reason, 'diametre_absent')
assert.equal(pmtFromVolumeAndMean(25000, 0).reason, 'diametre_nul')
assert.equal(pmtFromVolumeAndMean(25000, -5).reason, 'diametre_negatif')
assert.equal(pmtFromVolumeAndMean('25,5', '200,5').pmt, (4 * 25.5) / (Math.PI * 200.5 * 200.5))

const calculated = integratePmtPoint({
  acquisition: 'diametres_individuels',
  diametres_mm: ['200', '198', '202', '200'],
}, '25000')
assert.equal(calculated.provenance_pmt, 'calcule_ralab')
assert.equal(calculated.moteur, PMT_ENGINE.id)
assert.equal(calculated.volume_utilise_mm3, String(expected200 * 0 + 25000))
assert.equal(Number(calculated.profondeur_macrotexture_mm), expected200)
assert.equal(calculated.diametres_mm.length, 4)

const partial = integratePmtPoint({
  acquisition: 'diametres_individuels',
  diametres_mm: ['200', '198', '202'],
}, '25000')
assert.equal(partial.profondeur_macrotexture_mm || '', '')
assert.notEqual(partial.provenance_pmt, 'calcule_ralab')

const meanOnly = integratePmtPoint({
  acquisition: 'diametre_moyen',
  diametre_moyen_saisi_mm: '200',
}, '25000')
assert.equal(Number(meanOnly.profondeur_macrotexture_mm), expected200)
assert.equal(meanOnly.diametres_mm, undefined)

const direct = integratePmtPoint({
  acquisition: 'pmt_directe',
  pmt_saisie_mm: '0,80',
  volume_utilise_mm3: '111',
  diametre_moyen_tache_mm: '180',
}, '25000')
assert.equal(direct.provenance_pmt, 'saisi')
assert.equal(direct.moteur, '')
assert.equal(direct.volume_utilise_mm3, '111')
assert.equal(direct.diametre_moyen_tache_mm, '180')
assert.equal(direct.profondeur_macrotexture_mm, '0,80')

const specific = integratePmtPoint({
  acquisition: 'diametre_moyen',
  diametre_moyen_saisi_mm: '200',
  volume_specifique_mm3: '12500',
}, '25000')
assert.equal(Number(specific.volume_utilise_mm3), 12500)
assert.equal(Number(specific.profondeur_macrotexture_mm), expected200 / 2)

const locked = integratePmtPoint(calculated, '99999')
assert.equal(Number(locked.profondeur_macrotexture_mm), expected200)
assert.equal(locked.volume_utilise_mm3, '25000')

const historical = {
  profondeur_macrotexture_mm: '0.72',
  diametre_moyen_tache_mm: '200',
}
const kept = integratePmtPoint(historical, '25000')
assert.equal(kept.profondeur_macrotexture_mm, '0.72')
assert.equal(kept.moteur || '', '')
assert.equal(evaluatePmtPoint(kept, '25000').provenance_pmt, 'importe')
assert.notEqual(evaluatePmtPoint(kept, '25000').pmt, expected200)

const empty = Array.from({ length: 20 }, () => ({ previsionnel: true, profondeur_macrotexture_mm: '' }))
const emptySummary = summarizePmtSheet(empty, { commonVolume: '25000' })
assert.equal(emptySummary.mesures, 0)
assert.equal(emptySummary.conformite, 'non_evaluee')
assert.equal(emptySummary.pourcentage_conformes, null)

const mixed = summarizePmtSheet([
  ...empty,
  calculated,
  { profondeur_macrotexture_mm: '1.2' },
], {})
assert.equal(mixed.mesures, 2)
assert.equal(mixed.conformite, 'non_evaluee')
assert.ok(mixed.moyenne > 0)

const separated = summarizePmtSheet([
  { surface_id: 's1', profondeur_macrotexture_mm: '1' },
  { surface_id: 's2', profondeur_macrotexture_mm: '3' },
], {
  surfaces: [
    { id: 's1', criteres: { individuel: { actif: true, pmt_min_mm: '0.8' } } },
    { id: 's2', criteres: { individuel: { actif: true, pmt_min_mm: '1.2' } } },
  ],
})
assert.equal(separated.synthese_unique, false)
assert.equal(separated.moyenne, null)
assert.equal(separated.par_surface[0].moyenne, 1)
assert.equal(separated.par_surface[1].moyenne, 3)

const reloaded = evaluatePmtPoint(JSON.parse(JSON.stringify(calculated)), '1')
assert.equal(reloaded.pmt, expected200)
assert.equal(reloaded.provenance_pmt, 'calcule_ralab')
assert.equal(reloaded.calculable, true)
assert.equal(reloaded.exploitable, true)
assert.equal(reloaded.validite_technique, 'non_verifiee')

const seized = evaluatePmtPoint({ acquisition: 'pmt_directe', pmt_saisie_mm: '0.80' }, '')
assert.equal(seized.calculable, false)
assert.equal(seized.exploitable, true)
assert.equal(seized.validite_technique, 'non_verifiee')
const rejected = evaluatePmtPoint({ acquisition: 'pmt_directe', pmt_saisie_mm: '-1' }, '')
assert.equal(rejected.exploitable, false)

const untouched = evaluatePmtPoint(kept, '25000')
assert.equal(untouched.calculable, false)
assert.equal(untouched.exploitable, true)
assert.equal(untouched.pmt, 0.72)
assert.equal(untouched.validite_technique, 'non_verifiee')

const none = summarizePmtSheet([
  { profondeur_macrotexture_mm: '0.9' },
  { profondeur_macrotexture_mm: '1.1' },
], {})
assert.equal(none.conformite, 'non_evaluee')
assert.equal(none.recommandation_54, true)
assert.equal(none.ecart_type_convention, 'experimental_n_moins_1')

const singleSpread = summarizePmtSheet([{ profondeur_macrotexture_mm: '0.9' }], {})
assert.equal(singleSpread.ecart_type, null)
assert.equal(singleSpread.ecart_type_convention, '')

const exact = summarizePmtSheet([
  { profondeur_macrotexture_mm: '0.8' },
  { profondeur_macrotexture_mm: '1.2' },
], { criteres: { individuel: { actif: true, pmt_min_mm: '0.8', source: 'CCTP', reference: 'art. 3' } } })
assert.equal(exact.conformite, 'conforme')
assert.equal(exact.evaluation.individuel.etat, 'conforme')
assert.equal(exact.evaluation.individuel.atteints, 2)

const keptOut = summarizePmtSheet([
  { profondeur_macrotexture_mm: '0.2' },
  { profondeur_macrotexture_mm: '1.0' },
], { criteres: { individuel: { actif: true, pmt_min_mm: '0.5', source: 'FTP', reference: '' } } })
assert.equal(keptOut.mesures, 2)
assert.equal(keptOut.moyenne, 0.6)
assert.equal(keptOut.conformite, 'non_conforme')

const meanOnlyCriterion = summarizePmtSheet([
  { profondeur_macrotexture_mm: '0.2' },
  { profondeur_macrotexture_mm: '1.0' },
], { criteres: { moyenne: { actif: true, pmt_moyenne_min_mm: '0.6', source: 'CLIENT', reference: '' } } })
assert.equal(meanOnlyCriterion.conformite, 'conforme')

const share = summarizePmtSheet([
  { profondeur_macrotexture_mm: '0.4' },
  { profondeur_macrotexture_mm: '1.0' },
], { criteres: { statistique: { actif: true, seuil_pmt_mm: '0.5', proportion_min_pct: '50', source: 'CCTP', reference: '' } } })
assert.equal(share.conformite, 'conforme')
assert.equal(share.evaluation.statistique.atteints, 1)

const incompleteCriterion = summarizePmtSheet([
  { profondeur_macrotexture_mm: '1' },
], { criteres: {
  individuel: { actif: true, pmt_min_mm: '0.5', source: '', reference: '' },
  moyenne: { actif: true, pmt_moyenne_min_mm: '', source: '', reference: '' },
} })
assert.equal(incompleteCriterion.conformite, 'non_evaluee')
assert.equal(incompleteCriterion.evaluation.individuel.etat, 'conforme')

const together = summarizePmtSheet([
  { profondeur_macrotexture_mm: '0.4' },
  { profondeur_macrotexture_mm: '1.0' },
], { criteres: {
  individuel: { actif: true, pmt_min_mm: '0.5', source: 'CCTP', reference: '' },
  moyenne: { actif: true, pmt_moyenne_min_mm: '0.5', source: 'CCTP', reference: '' },
} })
assert.equal(together.conformite, 'non_conforme')
assert.equal(together.evaluation.moyenne.etat, 'conforme')

const missingMeasures = summarizePmtSheet([
  { previsionnel: true, profondeur_macrotexture_mm: '' },
], { criteres: { individuel: { actif: true, pmt_min_mm: '0.5', source: '', reference: '' } } })
assert.equal(missingMeasures.mesures, 0)
assert.equal(missingMeasures.conformite, 'non_evaluee')
assert.equal(missingMeasures.portee, 'provisoire')

const few = summarizePmtSheet([
  { profondeur_macrotexture_mm: '1' },
  { profondeur_macrotexture_mm: '1.1' },
  { profondeur_macrotexture_mm: '1.2' },
], { criteres: { individuel: { actif: true, pmt_min_mm: '0.8', source: '', reference: '' } } })
assert.equal(few.recommandation_54, true)
assert.equal(few.conformite, 'conforme')
assert.equal(few.portee, 'definitive')

const unfinished = summarizePmtSheet([
  { profondeur_macrotexture_mm: '1' },
  { previsionnel: true, profondeur_macrotexture_mm: '' },
], { criteres: { individuel: { actif: true, pmt_min_mm: '0.8', source: '', reference: '' } } })
assert.equal(unfinished.conformite, 'provisoire')
assert.equal(unfinished.conclusion_criteres, 'conforme')
assert.equal(unfinished.portee, 'provisoire')

const sameCriteria = summarizePmtSheet([
  { surface_id: 's1', profondeur_macrotexture_mm: '1' },
  { surface_id: 's2', profondeur_macrotexture_mm: '3' },
], { criteres: { individuel: { actif: true, pmt_min_mm: '0.8', source: 'CCTP', reference: '' } } })
assert.equal(sameCriteria.synthese_unique, false)
assert.equal(sameCriteria.moyenne, null)
assert.equal(sameCriteria.par_surface[0].moyenne, 1)
assert.equal(sameCriteria.par_surface[1].moyenne, 3)
assert.equal(sameCriteria.conformite, 'conforme')

const imposedCount = summarizePmtSheet([
  { profondeur_macrotexture_mm: '1' },
  { profondeur_macrotexture_mm: '1.1' },
], { criteres: { nombre_min_mesures: { actif: true, nombre: '4', source: 'CCTP', reference: 'article 12' } } })
assert.equal(imposedCount.conformite, 'non_conforme')
assert.equal(imposedCount.recommandation_54, true)

const signals = pmtCriteriaSignals({
  criteria_pmt_min: '0.4',
  criteres: { individuel: { actif: true, pmt_min_mm: '', source: '', reference: '' } },
}, [])
assert.equal(signals[0].code, 'historique_conserve')
const divergent = pmtCriteriaSignals({
  criteria_pmt_min: '0.4',
  criteres: { individuel: { actif: true, pmt_min_mm: '0.8', source: 'CCTP', reference: '' } },
}, [{ id: 's1', criteres: { individuel: { pmt_min_mm: '0.3' } } }])
assert.equal(divergent.length, 2)

const reread = normalizePmtRuntimeValues({
  meta: {
    criteria_pmt_min: '0.4',
    criteres: {
      individuel: { actif: true, pmt_min_mm: '0.8', source: 'CCTP', reference: 'art. 3' },
      moyenne: { actif: false, pmt_moyenne_min_mm: '', source: '', reference: '' },
      statistique: { actif: false, seuil_pmt_mm: '', proportion_min_pct: '', source: '', reference: '' },
    },
    statistiques_historiques: { pmt_moyenne_mm: '0.55', pmt_ecart_type_mm: '0.02' },
  },
  points_rows: [{ profondeur_macrotexture_mm: '0.9' }],
  preparation: { surfaces: [{ id: 's1', criteres: { individuel: { pmt_min_mm: '0.8' } } }] },
})
assert.equal(reread.meta.criteria_pmt_min, '0.4')
assert.equal(reread.meta.criteres.individuel.pmt_min_mm, '0.8')
assert.equal(reread.meta.statistiques_historiques.pmt_ecart_type_mm, '0.02')
assert.equal(reread.resume.conformite, 'conforme')
assert.equal(reread.resume.pourcentage_valeurs_conformes, null)
