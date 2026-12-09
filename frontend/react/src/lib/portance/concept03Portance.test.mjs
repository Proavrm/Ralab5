import assert from 'node:assert/strict'
import test from 'node:test'
import { portanceConcept03PageHtml } from './concept03Portance.js'

test('le Concept03 portance reprend la coquille sans le contenu PMT ni une page d implantation', () => {
  const html = portanceConcept03PageHtml({
    method: 'PL',
    methodTitle: 'Portance à la plaque',
    norm: 'NF P 94-117-1',
    reference: '2026-SP-PL0001',
    revisionLabel: '01',
    affaire: '2026-RA-001',
    affaireRst: '2026-RA-001',
    demande: '2026-SP-D0001',
    testDate: '2026-12-09',
    operators: 'Marco',
    criteria: [{ designation: 'EV2 minimal', seuil: '50', unite: 'MPa', source: 'CCTP', reference: '§3', actif: true }],
    conclusionLabel: 'Conforme',
    comments: 'Observation',
    columns: [{ key: 'point', label: 'Point' }, { key: 'ev2', label: 'EV2 (MPa)', align: 'center' }],
    stats: ['Population · 1 mesure'],
    laboratoryName: 'LABORATOIRE',
  }, [{ point: '1', ev2: '45' }], 0, 'final', 1)
  assert.match(html, /RAPPORT D’ESSAI • PL/)
  assert.match(html, /NF P 94-117-1/)
  assert.match(html, /EV2 minimal/)
  assert.match(html, /Page 1 \/ 1/)
  assert.match(html, /VISAS ET VALIDATION/)
  assert.doesNotMatch(html, /macrotexture/i)
  assert.doesNotMatch(html, /PmtImplantation/)
  assert.match(html, /pages d’implantation seront ajoutées/)
})

test('une feuille sans point reste explicite', () => {
  const html = portanceConcept03PageHtml({
    method: 'PL',
    columns: [],
    criteria: [],
    stats: [],
  }, [], 0, 'final', 1)
  assert.match(html, /Aucun point/)
})
