import assert from 'node:assert/strict'
import test from 'node:test'
import { concept03PageFits, concept03ReportPageHtml, splitRowsByFit } from './concept03Document.js'

const empty = {
  reference: '',
  revisionLabel: '',
  visuals: [],
  criteria: [],
  conclusionLabel: '',
  provisional: false,
}

test('an empty Concept 03 page keeps the V8 structure and official labels', () => {
  const html = concept03ReportPageHtml(empty, [], 0, true, 1, [])
  for (const label of ['RENSEIGNEMENTS GÉNÉRAUX', 'SURFACE ET PRODUIT CONTRÔLÉS', 'CRITÈRES DE RÉCEPTION', 'RÉSULTATS', 'CONCLUSION ET OBSERVATIONS', 'VISAS ET VALIDATION', 'ANOMALIES VISIBLES', 'Affaire']) {
    assert.match(html, new RegExp(label))
  }
  assert.match(html, /class="page"|class="head"|class="fields"|class="siggrid"/)
  assert.doesNotMatch(html, /MAQUETTE|Schéma fictif/)
  assert.match(html, /class="conclusion is-plain"/)
  assert.equal(html.match(/<tr class="manual">/g).length, 1)
  assert.match(html, /class="fields paired"/)
  assert.match(html, /class="fields product-line"/)
  assert.match(html, /class="fields workshop-line"/)
  assert.doesNotMatch(html, /—/)
})

test('PMT results and statistics are displayed with two decimals', () => {
  const html = concept03ReportPageHtml({
    ...empty,
    summary: { count: 25, meanMm: 0.7219999999999999, minMm: 0.6, maxMm: 0.88, stdevMm: 0.07466592261534041 },
  }, [{ point: '1', depth: 0.6, diameter: 186.5, volume: '' }], 0, true, 1, [])
  assert.match(html, />0,60</)
  assert.match(html, /0,72 mm/)
  assert.match(html, /0,88 mm/)
  assert.match(html, /0,07 mm/)
  assert.match(html, />186,5</)
  assert.equal(html.match(/<tr class="manual"><td><\/td><td><\/td><td><\/td><td><\/td><td><\/td><td><\/td>/g), null)
})

test('result pages keep the signature page and include the implantation pages in the total', () => {
  const html = concept03ReportPageHtml(empty, [{ point: 'P1' }], 0, true, 2, [], 1)
  assert.match(html, /Page 1 \/ 2/)
  assert.match(html, /plan d’implantation compris/)
})

test('Concept 03 shows the frozen signature and not a live profile', () => {
  const html = concept03ReportPageHtml({
    ...empty,
    documentSignatures: {
      applicable: {
        realisation: [{ signature_display_name: 'Léa Martin', signature_role_title: 'Technicienne', signed_at: '2026-11-29' }],
        redaction: [{ signature_display_name: 'Paul Rédac', signature_role_title: 'Rédacteur', signed_at: '2026-11-29' }],
        validation: [{ signature_display_name: 'Inès Val', signature_role_title: 'Responsable technique', signed_at: '2026-11-29' }],
      },
    },
  }, [{ point: 'P1' }], 0, true, 2, [], 1)
  assert.match(html, /Léa Martin/)
  assert.match(html, /Paul Rédac/)
  assert.match(html, /Inès Val/)
  assert.match(html, /Technicienne/)
  const continued = concept03ReportPageHtml({
    ...empty,
    documentSignatures: { applicable: { validation: [{ signature_display_name: 'Inès Val', signature_role_title: 'Responsable technique' }] } },
  }, [{ point: 'P1' }], 0, false, 2, [{ point: 'P2' }], 2)
  assert.match(continued, /VISA DU/)
  assert.match(continued, /Inès Val/)
})

test('page fit helper is available for measured pagination', () => {
  assert.equal(typeof concept03PageFits, 'function')
  assert.equal(concept03PageFits(null), false)
})

test('pagination follows the measured fit and does not invent an annex page', () => {
  const rows = Array.from({ length: 10 }, (_, index) => ({ point: `P${index + 1}` }))
  const pages = splitRowsByFit(rows, (chunk, _index, final) => chunk.length + (final ? 4 : 0) <= 6)
  const kept = pages.flatMap((page) => page.rows || [])
  assert.equal(kept.length, 10)
  assert.ok(pages.every((page) => (page.rows || []).length <= 6))
  assert.ok(pages.length < 11)
  assert.equal(pages.some((page) => page.mode === 'annex'), false)
})
