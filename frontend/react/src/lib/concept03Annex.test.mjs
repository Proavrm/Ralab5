import assert from 'node:assert/strict'
import test from 'node:test'
import { ANNEX_CARTOUCHE_LABELS, annexDocumentClass, annexPageClass, annexPreviewChangesDocument, implantationPreviewPage, officialImplantationPages, reportImplantationPages } from './concept03Annex.js'

test('the annex cartouche keeps the six V8 labels', () => {
  assert.deepEqual(ANNEX_CARTOUCHE_LABELS, [
    'AFFAIRE',
    'CHANTIER',
    'RAPPORT',
    'SURFACE',
    'PLAN DE RÉFÉRENCE',
    'DATE D’ESSAI',
  ])
})

test('portrait and landscape are two page formats and the preview writes nothing', () => {
  assert.equal(annexPageClass('portrait'), 'page annex')
  assert.equal(annexPageClass('landscape'), 'page annex landscape')
  assert.equal(annexPreviewChangesDocument(), false)
  assert.equal(reportImplantationPages().length, 1)
  assert.equal(reportImplantationPages([{ orientation: 'landscape' }, { orientation: 'portrait' }]).length, 2)
  assert.equal(annexDocumentClass('portrait', true), 'page annex')
  assert.equal(annexDocumentClass('landscape', false), 'page annex landscape annex-preview')
})

test('sans plan associé, PL PLD et WES prévisualisent le cadre sans page officielle', () => {
  assert.deepEqual(officialImplantationPages(), [])
  assert.deepEqual(officialImplantationPages([{ preview: true, orientation: 'portrait' }]), [])
  assert.equal(implantationPreviewPage().preview, true)
  assert.equal(implantationPreviewPage([], 'landscape').orientation, 'landscape')
  assert.equal(implantationPreviewPage([{ orientation: 'portrait', planReference: 'Plan A' }]), null)
  assert.equal(officialImplantationPages([{ orientation: 'portrait', planReference: 'Plan A' }]).length, 1)
})
