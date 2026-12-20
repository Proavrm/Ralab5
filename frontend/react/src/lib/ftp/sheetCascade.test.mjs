import assert from 'node:assert/strict'
import test from 'node:test'
import {
  applyCascadeChoice,
  combinedVisualDescription,
  displayedLayerThickness,
  ftpCascadeProduct,
} from './sheetCascade.js'

const products = [
  ftpCascadeProduct({
    id: 1,
    identifiant: 'FTP-1',
    nom: 'BBSG 0/10',
    formulation: 'F12',
    categorie_libelle: 'BBSG',
    sites: [{ nom: 'Centrale A' }],
  }),
  ftpCascadeProduct({
    id: 2,
    identifiant: 'FTP-2',
    nom: 'GB 0/14',
    formulation: 'F20',
    categorie_libelle: 'Grave bitume',
    sites: [{ nom: 'Centrale B' }],
  }),
]

test('un choix unique renseigne les autres listes et la FTP', () => {
  const chosen = applyCascadeChoice(products, { lieu: '', designation: '', formule: '', ftp: '' }, 'lieu', 'Centrale A')
  assert.equal(chosen.product.id, 1)
  assert.equal(chosen.filters.designation, 'BBSG 0/10')
  assert.equal(chosen.filters.formule, 'F12')
  assert.equal(chosen.filters.ftp, '1')
})

test('deux épaisseurs différentes ne sont pas fusionnées', () => {
  const shown = displayedLayerThickness({ epaisseur_prevue: '12', epaisseur_reelle: '11' })
  assert.equal(shown.conflict, true)
  assert.equal(shown.value, '')
  assert.equal(displayedLayerThickness({ epaisseur_reelle: '11' }).value, '11')
})

test('les trois anciens champs visuels restent lisibles', () => {
  assert.equal(combinedVisualDescription({
    constat_visuel: { description: 'Surface fermée', etat_apparent: 'Homogène', anomalies: 'Aucune' },
  }), 'Surface fermée\nHomogène\nAucune')
})
