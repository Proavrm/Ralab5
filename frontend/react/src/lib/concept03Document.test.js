import test from 'node:test'
import assert from 'node:assert/strict'
import { concept03ReportPageHtml, splitRowsByFit } from './concept03Document.js'

function rows(count) {
  return Array.from({ length: count }, (_, index) => ({ point: `P${index + 1}` }))
}

test('neuf mesures restent sur la première page si elles y tiennent', () => {
  const chunks = splitRowsByFit(rows(9), (chunk, _index, mode) => {
    if (mode === 'final') return chunk.length <= 6
    if (mode === 'conclusion' || mode === 'stats') return chunk.length <= 9
    return chunk.length <= 12
  })
  assert.deepEqual(chunks[0].rows.map((row) => row.point), ['P1', 'P2', 'P3', 'P4', 'P5', 'P6', 'P7', 'P8', 'P9'])
  assert.equal(chunks[0].mode, 'conclusion')
  assert.deepEqual(chunks[1], { rows: [], mode: 'signatures' })
})

test('la conclusion attend la fin de tous les points', () => {
  const chunks = splitRowsByFit(rows(26), (_chunk, _index, mode) => {
    if (mode === 'final') return false
    if (mode === 'conclusion' || mode === 'stats') return _chunk.length > 0 && _chunk.length <= 6
    return _chunk.length <= 10
  })
  assert.deepEqual(chunks.map((chunk) => [chunk.rows.length, chunk.mode]), [
    [10, 'open'],
    [10, 'open'],
    [6, 'conclusion'],
    [0, 'signatures'],
  ])
})

test('vingt-cinq mesures tiennent en vingt points puis cinq avec la clôture', () => {
  const chunks = splitRowsByFit(rows(25), (chunk, index, mode) => {
    if (index === 0) return mode === 'open' && chunk.length <= 20
    return mode === 'final' && chunk.length <= 20
  })
  assert.deepEqual(chunks.map((chunk) => [chunk.rows.length, chunk.mode]), [
    [20, 'open'],
    [5, 'final'],
  ])
})

test('aucune page ne dépasse vingt mesures', () => {
  const chunks = splitRowsByFit(rows(41), () => true)
  assert.deepEqual(chunks.map((chunk) => [chunk.rows.length, chunk.mode]), [
    [20, 'open'],
    [20, 'open'],
    [1, 'final'],
  ])
  assert.ok(chunks.every((chunk) => chunk.rows.length <= 20))
})

test('une page unique conserve résultats, conclusion et signatures ensemble', () => {
  const chunks = splitRowsByFit(rows(3), () => true)
  assert.equal(chunks.length, 1)
  assert.equal(chunks[0].mode, 'final')
  assert.equal(chunks[0].rows.length, 3)
})

test('chaque page de résultats répète l en-tête et place les signatures seulement à la fin', () => {
  const model = { reference: '2026-SP-PMT0002', revisionLabel: '01' }
  const open = concept03ReportPageHtml(model, rows(2), 1, 'open', 3, rows(1), 2)
  const tail = concept03ReportPageHtml(model, rows(9), 0, 'conclusion', 3, [], 2)
  const finalPage = concept03ReportPageHtml(model, rows(1), 1, 'final', 3, [], 2)
  assert.match(open, /<thead>/)
  assert.match(open, /VISA DU/)
  assert.doesNotMatch(open, /CONCLUSION ET OBSERVATIONS/)
  assert.doesNotMatch(open, /VISAS ET VALIDATION/)
  assert.match(tail, /<thead>/)
  assert.match(tail, /CONCLUSION ET OBSERVATIONS/)
  assert.match(tail, /VISA DU/)
  assert.doesNotMatch(tail, /VISAS ET VALIDATION/)
  assert.match(finalPage, /<thead>/)
  assert.match(finalPage, /CONCLUSION ET OBSERVATIONS/)
  assert.match(finalPage, /VISAS ET VALIDATION/)
  assert.match(finalPage, /Page 2 \/ 3/)
})

test('la présentation approuvée aligne les mesures, le constat et les dates de signature', () => {
  const html = concept03ReportPageHtml({
    reference: '2026-SP-PMT0002',
    revisionLabel: '01',
    commonVolume: '25000',
    visuals: [{ description: 'Uniforme et continu sur toute la largeur utile de la bande', etatApparent: 'Cole homogene', anomalies: 'RAS' }],
    documentSignatures: {
      applicable: {
        realisation: [{ signature_display_name: 'Marco', signature_role_title: 'Technicien', signed_at: '2026-11-30 09:03:18', signature_image_data: 'data:image/png;base64,AAAA' }],
        redaction: [{ signature_display_name: 'Marco', signed_at: '2026-11-30T09:05:00' }],
        validation: [{ signature_display_name: 'Marco', signed_at: '2026-11-30 09:05:16' }],
      },
    },
  }, [{ point: 'P1', profil: '1+500', positionCodes: ['G'], diameter: '200', depth: '0.8' }], 0, 'final', 1, [], 1)
  assert.match(html, /<th>Point<\/th><th>Profil<\/th><th class="center">Position<\/th>/)
  assert.match(html, /<td class="center">G<\/td>/)
  assert.match(html, /class="center">200</)
  assert.match(html, /DESCRIPTION VISUELLE, ÉTAT APPARENT ET ANOMALIES VISIBLES/)
  assert.match(html, /Uniforme et continu/)
  assert.match(html, /volume-inline/)
  assert.doesNotMatch(html, /Opérateur\(s\)/)
  assert.match(html, /30\/11\/2026 à 09:03/)
  assert.match(html, /30\/11\/2026 à 09:05/)
  assert.match(html, /<img alt="" src="data:image\/png;base64,AAAA"/)
  assert.equal(html.match(/<p><b>Nom<\/b>/g).length, 3)
  assert.equal(html.match(/<p><b>Fonction<\/b>/g).length, 3)
  assert.equal(html.match(/<p><b>Date<\/b>/g).length, 3)
})
