import assert from 'node:assert/strict'
import { filterEssaiFiches } from './essaiQuickSearch.js'

const rows = [
  { identity: 'feuille:106', subject_kind: 'feuille', uid: 106, code: 'PMT', chrono: '2026-SP-PMT0003', designation: 'Macrotexture', chantier: 'Piste Cyclable VL4T7', affaire_reference: '2026-RA-008', demande_reference: '2026-SP-D0001', statut: 'Terminé', labo_code: 'SP' },
  { identity: 'feuille:83', subject_kind: 'feuille', uid: 83, code: 'PLD', chrono: '2026-SP-PLD0001', designation: 'Portance', chantier: 'Piste Cyclable VL4T7', affaire_reference: '2026-RA-008', demande_reference: '2026-SP-D0002', statut: 'Terminé', labo_code: 'SP' },
  { identity: 'essai:1009', subject_kind: 'essai', uid: 1009, code: 'IPI', chrono: '2026-SP-IPI1009', designation: 'Indice portant', chantier: 'Autre chantier', echantillon_reference: '2026-SP-E0012', statut: 'Brouillon', labo_code: 'SP' },
  { identity: 'feuille:85', subject_kind: 'feuille', uid: 85, code: 'PMT', chrono: '2026-SP-PMT0001', designation: 'Macrotexture', chantier: 'Piste Cyclable VL4T7', statut: 'Planifiée', labo_code: 'LY' },
]

assert.equal(filterEssaiFiches(rows, { query: '2026-SP-PLD0001' }).length, 1)
assert.equal(filterEssaiFiches(rows, { query: 'ipi' })[0].identity, 'essai:1009')
assert.equal(filterEssaiFiches(rows, { query: 'piste cyclable', scope: 'method', code: 'PMT' }).length, 2)
assert.equal(filterEssaiFiches(rows, { scope: 'method', code: 'PMT' }).every((row) => row.code === 'PMT'), true)
assert.equal(filterEssaiFiches(rows, { scope: 'chantier', code: 'PMT', chantier: 'Piste Cyclable VL4T7' }).length, 2)
assert.equal(filterEssaiFiches(rows, { scope: 'chantier', chantier: 'Piste Cyclable VL4T7' }).length, 0)
assert.equal(filterEssaiFiches(rows, { query: '2026-RA-008' }).length, 2)
assert.equal(filterEssaiFiches(rows, { query: '2026-SP-E0012' })[0].code, 'IPI')
assert.equal(filterEssaiFiches(rows, { query: 'brouillon' })[0].identity, 'essai:1009')
assert.equal(filterEssaiFiches(rows, { laboCode: 'LY' })[0].identity, 'feuille:85')
assert.equal(filterEssaiFiches(rows, { scope: 'chantier', chantier: '' }).length, 0)
assert.equal(filterEssaiFiches(rows, { scope: 'all', laboCode: 'SP' }).length, 3)
assert.equal(filterEssaiFiches(rows, { scope: 'all', laboCode: 'SP' }).some((row) => row.code === 'PLD'), true)
assert.equal(filterEssaiFiches(rows, { scope: 'all', laboCode: 'SP' }).some((row) => row.code === 'IPI'), true)

console.log('essai quick search ok')
