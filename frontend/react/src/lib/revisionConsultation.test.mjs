import assert from 'node:assert/strict'
import test from 'node:test'
import { presentPmtReport } from './pmt/reportPresentation.js'
import { consultFrozenRevision } from './revisionConsultation.js'

test('consulting an official revision uses only its frozen content', () => {
  const currentSheet = {
    reference: 'COURANTE',
    chantier: 'Chantier courant',
    payload: {
      meta: {
        date_essai: '2026-12-02',
        lieu_fabrication: 'CENTRALE_PTC',
        lieu_fabrication_designation: 'Centrale courante',
      },
      points_rows: [{ point: 'P9', profondeur_macrotexture_mm: 1.2 }],
      document_signatures: { applicable: { realisation: [{ email: 'courant@example.com' }] } },
    },
  }
  const revision = {
    revision_no: 1,
    reference: '2026-SP-PMT0004',
    validated_at: '2026-12-06 17:23:33',
    context: { chantier: 'Piste figée' },
    payload: {
      captured_at: '2026-12-06 17:23:33',
      subject_row: { id: 124, reference: '2026-SP-PMT0004', statut: 'Terminé' },
      payload: {
        meta: { date_essai: '', lieu_fabrication: 'CENTRALE_SP', conclusion_courte: 'Figée' },
        points_rows: [{ point: 'P1', profondeur_macrotexture_mm: 0.72 }],
        document_signatures: { applicable: { realisation: [{ email: 'fige@example.com' }] } },
      },
      related: {
        implantation: { publication_nom: 'Publication figée', points: [{ point_id: 5, identification: 'P1' }] },
      },
    },
  }

  const consulted = consultFrozenRevision(revision)
  const report = presentPmtReport(consulted.results, { historical: true, chantier: consulted.documentary.chantier })
  const serialized = JSON.stringify({ consulted, report })

  assert.equal(consulted.results.points_rows[0].point, 'P1')
  assert.equal(consulted.results.points_rows[0].profondeur_macrotexture_mm, 0.72)
  assert.equal(consulted.signatures.applicable.realisation[0].email, 'fige@example.com')
  assert.equal(consulted.documentary.dateEssai, '')
  assert.equal(consulted.documentary.lieuFabrication, 'CENTRALE_SP')
  assert.equal(consulted.documentary.lieuDesignation, '')
  assert.equal(consulted.documentary.chantier, 'Piste figée')
  assert.equal(consulted.restitution.publication_nom, 'Publication figée')
  assert.equal(consulted.restitution.points[0].identification, 'P1')
  assert.equal(report.general.manufacturingLocation, 'CENTRALE_SP')
  assert.equal(report.general.testDate, '')
  assert.equal(report.rows[0].depth, 0.72)
  assert.equal(serialized.includes(currentSheet.chantier), false)
  assert.equal(serialized.includes('courant@example.com'), false)
  assert.equal(serialized.includes('CENTRALE_PTC'), false)
  assert.equal(serialized.includes('P9'), false)
})
