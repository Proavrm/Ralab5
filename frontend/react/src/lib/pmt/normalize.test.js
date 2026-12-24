import test from 'node:test'
import assert from 'node:assert/strict'
import { normalizePmtRuntimeValues } from './normalize.js'

test('la normalisation PMT conserve le rédacteur et les signatures', () => {
  const normalized = normalizePmtRuntimeValues({
    meta: { date_essai: '2026-12-20' },
    points_rows: [{ id: 7, point: 'P1', profondeur_macrotexture_mm: 0.72 }],
    redacteur: { email: 'redacteur@labo.fr', role: 'redacteur' },
    document_signatures: { applicable: { realisation: [{ email: 'tech@labo.fr' }] } },
  })
  assert.equal(normalized.redacteur.email, 'redacteur@labo.fr')
  assert.equal(normalized.document_signatures.applicable.realisation[0].email, 'tech@labo.fr')
  assert.equal(normalized.points_rows[0].id, 7)
})
