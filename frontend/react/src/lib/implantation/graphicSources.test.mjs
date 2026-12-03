import assert from 'node:assert/strict'
import test from 'node:test'
import { admissiblePlanRows, classifyGraphicSource, mergeGraphicSources } from './graphicSources.js'

test('un plan de situation reste un document de situation', () => {
  const row = classifyGraphicSource({
    documentType: 'Plan de situation',
    name: 'plan_situation.png',
    storedPath: 'documents/AFFAIRE/plan_situation.png',
  })
  assert.equal(row.family, 'situation')
  assert.equal(row.kind, 'image')
})

test('un nom PRO-DCE ne classe pas le document comme plan EXE', () => {
  const row = classifyGraphicSource({
    documentType: 'Plan',
    name: '20301_PRO-DCE_PLA_Revetements-PL1_C.png',
    storedPath: 'Plans/AFFAIRE/20301_PRO-DCE_PLA_Revetements-PL1_C.png',
  })
  assert.equal(row.family, 'plan')
})

test('seul le type documentaire classe un plan d’exécution', () => {
  const row = classifyGraphicSource({
    documentType: "Plan d'exécution",
    name: 'plan.png',
    storedPath: 'Plans/AFFAIRE/plan.png',
  })
  assert.equal(row.family, 'exe')
})

test('le même fichier n’est pas dupliqué quand deux origines le citent', () => {
  const rows = mergeGraphicSources({
    planFiles: [{ name: 'plan.png', path: 'Plans/AFFAIRE/plan.png', relative_path: 'plan.png' }],
    documents: [{
      stored_path: 'Plans/AFFAIRE/plan.png',
      document_type: 'Plans',
      version: 'B',
      demande_id: 12,
    }],
  })
  assert.equal(rows.length, 1)
  assert.equal(rows[0].origins.length, 2)
  assert.equal(rows[0].origins[0].kind, 'dossier_plans')
  assert.equal(rows[0].origins[1].kind, 'demande_document')
})

test('l’atelier ne propose que les plans image', () => {
  const rows = mergeGraphicSources({
    planFiles: [
      { name: 'plan.png', path: 'Plans/AFFAIRE/plan.png' },
      { name: 'plan.pdf', path: 'Plans/AFFAIRE/plan.pdf' },
      { name: 'note.txt', path: 'Plans/AFFAIRE/note.txt' },
    ],
    documents: [],
  })
  const admissible = admissiblePlanRows(rows)
  assert.deepEqual(admissible.map((row) => row.name), ['plan.png'])
  assert.equal(rows.some((row) => row.kind === 'pdf'), true)
})
