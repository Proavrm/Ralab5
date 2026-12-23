import assert from 'node:assert/strict'
import test from 'node:test'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { extractLiantMetrics, formatCompactNumber } from './liantMetrics.js'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')

function readSrc(relativePath) {
  return readFileSync(join(root, relativePath), 'utf8')
}

test('cbrEssai conserve les fonctions déjà utilisées par IPI et CBR', () => {
  const source = readSrc('lib/cbrEssai.js')
  assert.match(source, /export function initCBRLectures/)
  assert.match(source, /export function detectAutoCorrectionLine/)
  assert.match(source, /export const CBR_DEPTHS = \[1\.25, 2\.0, 2\.5, 3\.0, 5\.0, 7\.5, 10\.0, 12\.0\]/)
})

test('extractLiantMetrics lit le liant et le liant extrait sans recalcul métier', () => {
  assert.deepEqual(
    extractLiantMetrics({ teneur_liant_percent: '5,4', moyenne: { teneur_liant_ext_percent: 4.8 } }),
    { binder: 5.4, binderExt: 4.8 },
  )
  assert.deepEqual(extractLiantMetrics({}), { binder: null, binderExt: null })
})

test('formatCompactNumber affiche une valeur française compacte', () => {
  assert.equal(formatCompactNumber(5.4), '5,4')
  assert.equal(formatCompactNumber(18.26, 1), '18,3')
  assert.equal(formatCompactNumber(null), '—')
})

test('les fichiers HOTFIX02 restaurent les références auparavant indéfinies', () => {
  assert.match(readSrc('components/essais/IPICBRForm.jsx'), /initCBRLectures/)
  assert.match(readSrc('components/essais/IPICBRForm.jsx'), /detectAutoCorrectionLine/)
  assert.match(readSrc('components/essais/IPIForm.jsx'), /detectAutoCorrectionLine/)
  assert.match(readSrc('pages/EssaiPage.jsx'), /extractLiantMetrics/)
  assert.match(readSrc('pages/EssaiPage.jsx'), /formatCompactNumber/)
  assert.match(readSrc('pages/FeuilleTerrainPage.jsx'), /function handleDeletePoint\(pointUid\)/)
  assert.match(readSrc('pages/InterventionPage.jsx'), /await refreshLinkedChain\(\)/)
  assert.doesNotMatch(readSrc('pages/InterventionPage.jsx'), /fetchDirectLinkedEchantillons/)
  assert.match(readSrc('pages/InterventionPageCard.jsx'), /const ECH_STAT_CLS/)
  assert.match(readSrc('pages/InterventionPageCard.jsx'), /const ESSAI_STAT_CLS/)
  assert.doesNotMatch(readSrc('pages/modeles/ModeleDEPage.jsx'), /setSelectedFeuilleUid/)
})

test('HOTFIX01 reste en place dans le référentiel des normes', () => {
  const source = readSrc('components/qualite/NormesReferentiel.jsx')
  assert.doesNotMatch(source, /setVerifyDate/)
  assert.doesNotMatch(source, /setVerifyBy/)
  assert.match(source, /Nouvelle vérification/)
  assert.doesNotMatch(source, /Commencer la vérification/)
})

test('le prototype QSSE mockup reste hors production', () => {
  const app = readSrc('App.jsx')
  assert.doesNotMatch(app, /QsseFncRaLabMockupPage/)
})

test('les imports JSX manquants détectés par le contrôle permanent sont rétablis', () => {
  assert.match(readSrc('components/essais/BleuMethyleneForm.jsx'), /import Button from '@\/components\/ui\/Button'/)
  assert.match(readSrc('components/essais/GranulometrieForm.jsx'), /import Button from '@\/components\/ui\/Button'/)
  assert.match(readSrc('pages/PassationPage.jsx'), /FicheMain/)
})
