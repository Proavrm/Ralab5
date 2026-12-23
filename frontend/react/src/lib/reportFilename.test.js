import test from 'node:test'
import assert from 'node:assert/strict'
import { buildReportFilename, reportFilenameFromConsultation, shortChrono } from './reportFilename.js'

test('le nom définitif suit la convention A80', () => {
  assert.equal(
    buildReportFilename({
      reportDate: '2026-12-21',
      affaireRalab: '2026-RA-008',
      affaireNge: 'RAP67C',
      chrono: '2026-SP-PMT0004',
      chantier: 'Piste Cyclable VL4T7',
      indice: 2,
    }),
    '20261221 - 2026-RA-008 - RAP67C - PMT0004 - Piste Cyclable VL4T7 - Ind02.pdf',
  )
})

test('le brouillon ajoute la mention BROUILLON', () => {
  assert.equal(
    buildReportFilename({
      reportDate: '20261221',
      affaireRalab: '2026-RA-008',
      affaireNge: 'RAP67C',
      chrono: 'PMT0004',
      chantier: 'Piste Cyclable VL4T7',
      indice: 2,
      draft: true,
    }),
    '20261221 - 2026-RA-008 - RAP67C - PMT0004 - Piste Cyclable VL4T7 - Ind02 - BROUILLON.pdf',
  )
})

test('le chrono court retire le préfixe et les valeurs absentes ne laissent pas de séparateur', () => {
  assert.equal(shortChrono('2026-SP-PMT0004'), 'PMT0004')
  assert.equal(
    buildReportFilename({
      reportDate: '2026-12-21',
      affaireRalab: '2026-RA-008',
      chrono: 'PMT0004',
      indice: 1,
    }),
    '20261221 - 2026-RA-008 - PMT0004 - Ind01.pdf',
  )
})

test('la version validée conserve le nom figé même si le chantier courant change', () => {
  assert.equal(
    reportFilenameFromConsultation({
      feuille: {
        report_filename: '20261223 - 2026-RA-008 - RAP67C - PMT0017 - Piste Cyclable VL4T7 - Ind01.pdf',
        affaire_chantier: 'Chantier modifié après validation DOC01',
        validated_at: '2026-12-23 15:24:06',
        lifecycle_status: 'Émis',
      },
      draft: false,
      indice: 1,
    }),
    '20261223 - 2026-RA-008 - RAP67C - PMT0017 - Piste Cyclable VL4T7 - Ind01.pdf',
  )
})

test('une date absente prend le jour de génération à Paris', () => {
  const name = buildReportFilename({
    affaireRalab: '2026-RA-008',
    chrono: 'PMT0004',
    indice: 2,
    draft: true,
  })
  assert.match(name, /^\d{8} - 2026-RA-008 - PMT0004 - Ind02 - BROUILLON\.pdf$/)
})
