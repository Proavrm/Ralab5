import assert from 'node:assert/strict'
import test from 'node:test'
import {
  CONCEP04_PMT_DOCUMENT_FOOTER,
  concep04PageFits,
  concep04ReportPageHtml,
  splitRowsByFit,
} from './concep04Document.js'

const empty = {
  reference: '',
  revisionLabel: '',
  visuals: [],
  criteria: [],
  conclusionLabel: '',
  provisional: false,
}

test('le pied CONCEP04 porte la référence documentaire et non la désignation interne', () => {
  const html = concep04ReportPageHtml(empty, [], 0, true, 1, [])
  assert.equal(CONCEP04_PMT_DOCUMENT_FOOTER, 'DST-LAB-PMT-001 · Ind. 01')
  assert.match(html, /DST-LAB-PMT-001 · Ind\. 01/)
  assert.match(html, /Édité par RaLab/)
  assert.doesNotMatch(html, /CONCEP04/)
  assert.doesNotMatch(html, /Ind\. 00/)
})

test('l indice documentaire du modèle reste distinct de l indice du rapport', () => {
  const html = concep04ReportPageHtml({
    ...empty,
    reference: '2026-SP-PMT0004',
    revisionLabel: '02',
    affaireRst: '2026-RA-008',
    demande: '2026-SP-D0068',
  }, [{ point: 'P1' }], 0, true, 2, [], 1)
  assert.match(html, /2026-SP-PMT0004/)
  assert.match(html, /Indice 02/)
  assert.match(html, /DST-LAB-PMT-001 · Ind\. 01/)
  assert.match(html, /Affaire : <b>2026-RA-008<\/b>/)
  assert.match(html, /Demande : <b>2026-SP-D0068<\/b>/)
  assert.doesNotMatch(html, /2026-SP-PMT0004 · Indice/)
})

test('les titres de résultats restent Résultats et Résultats (suite)', () => {
  const first = concep04ReportPageHtml({ ...empty, surfaceLabel: 'Voie droite' }, [{ point: 'P1' }], 0, 'open', 3, [{ point: 'P2' }], 2)
  const suite = concep04ReportPageHtml({ ...empty, surfaceLabel: 'Voie droite' }, [{ point: 'P2' }], 1, 'final', 3, [], 2)
  assert.match(first, /<span>Résultats<\/span>/)
  assert.doesNotMatch(first, /SURFACE/)
  assert.match(suite, /<span>Résultats \(suite\)<\/span>/)
  assert.match(suite, /Suite de la page 1/)
})

test('une page CONCEP04 conserve les champs, les signatures et la norme renseignée', () => {
  const html = concep04ReportPageHtml({
    ...empty,
    affaire: 'RAP67C',
    chantier: 'Piste',
    criteriaStandard: 'NF EN 13036-1:2010',
    norm: 'NF EN 13036-1:2010',
    conclusionLabel: 'Conforme',
    summary: { count: 2, meanMm: 0.72, minMm: 0.6, maxMm: 0.88, stdevMm: 0.07 },
    documentSignatures: {
      applicable: {
        realisation: [{ signature_display_name: 'Léa Martin', signature_role_title: 'Technicienne', signed_at: '2026-11-29' }],
        redaction: [{ signature_display_name: 'Paul Rédac', signature_role_title: 'Rédacteur', signed_at: '2026-11-29' }],
        validation: [{ signature_display_name: 'Inès Val', signature_role_title: 'Responsable technique', signed_at: '2026-11-29' }],
      },
    },
  }, [{ point: 'P1', profil: 'Rue', positionCodes: ['G'], diameter: 200, depth: 0.69 }], 0, true, 2, [], 1)
  for (const label of ['Renseignements généraux', 'Surface et produit contrôlés', 'Critères de réception', 'Synthèse des mesures', 'Conclusion et observations', 'Visas et validation', 'Référence normative renseignée']) {
    assert.match(html, new RegExp(label))
  }
  assert.match(html, /NF EN 13036-1:2010/)
  assert.match(html, /Léa Martin/)
  assert.match(html, /Paul Rédac/)
  assert.match(html, /Inès Val/)
  assert.match(html, />0,69</)
  assert.match(html, /0,72 mm/)
  assert.match(html, /\/assets\/logos\/nge-logo\.png/)
  assert.doesNotMatch(html, /data:image\/jpeg/)
})

test('la pagination mesurée reste disponible et ne fige pas le partage de la maquette', () => {
  const rows = Array.from({ length: 25 }, (_, index) => ({ point: `P${index + 1}` }))
  const pages = splitRowsByFit(rows, (chunk, index, mode) => {
    if (index === 0) return mode === 'open' && chunk.length <= 18
    return mode === 'final' && chunk.length <= 18
  })
  assert.equal(pages.flatMap((page) => page.rows).length, 25)
  assert.equal(typeof concep04PageFits, 'function')
  assert.equal(concep04PageFits(null), false)
})
