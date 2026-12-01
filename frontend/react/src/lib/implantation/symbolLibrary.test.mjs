import assert from 'node:assert/strict'
import test from 'node:test'
import {
  DEMONSTRATION_GRAPHIC_FIELDS,
  LABEL_POSITIONS,
  PERSISTED_GRAPHIC_FIELDS,
  SYMBOLS,
  demoGraphicStyle,
  historicalGlyphStyle,
  labelStyle,
  resetGraphicStyle,
  symbolById,
} from './symbolLibrary.js'

const REQUIRED = [
  ['cercle', 'Cercle plein', 'forme'],
  ['cercle_vide', 'Cercle vide', 'forme'],
  ['carre', 'Carré', 'forme'],
  ['triangle', 'Triangle', 'forme'],
  ['losange', 'Losange', 'forme'],
  ['croix_droite', 'Croix droite', 'forme'],
  ['croix', 'Croix diagonale', 'forme'],
  ['cible', 'Cible', 'forme'],
  ['etoile', 'Étoile', 'forme'],
  ['hexagone', 'Hexagone', 'forme'],
  ['sondage', 'Sondage', 'representation'],
  ['carottage', 'Carottage', 'representation'],
  ['portance', 'Portance', 'representation'],
  ['penetrometre', 'Pénétromètre', 'representation'],
  ['prelevement', 'Prélèvement', 'representation'],
  ['nivellement', 'Nivellement', 'representation'],
  ['deflexion', 'Déflexion', 'representation'],
  ['repere', 'Repère', 'reperage'],
  ['observation', 'Observation', 'reperage'],
  ['localisation', 'Localisation', 'reperage'],
]

test('la bibliothèque couvre les symboles demandés sans les lier à une fiche', () => {
  assert.equal(new Set(SYMBOLS.map((item) => item.id)).size, SYMBOLS.length)
  for (const [id, label, category] of REQUIRED) {
    const item = symbolById(id)
    assert.equal(item.id, id)
    assert.equal(item.label, label)
    assert.equal(item.category, category)
    assert.equal(item.fiche, undefined)
    assert.equal(item.codeFeuille, undefined)
    assert.equal(item.methode, undefined)
  }
  assert.equal(symbolById('PMT').id, 'cercle')
  assert.equal(symbolById('').id, 'cercle')
})

test('les quatre symboles historiques conservent leur géométrie', () => {
  assert.deepEqual(symbolById('cercle').shapes, [{ type: 'circle', cx: 8, cy: 8, r: 5.5 }])
  assert.deepEqual(symbolById('carre').shapes, [{ type: 'rect', x: 2, y: 2, width: 12, height: 12 }])
  assert.deepEqual(symbolById('triangle').shapes, [{ type: 'polygon', points: '8,1.5 15,14.5 1,14.5' }])
  assert.equal(symbolById('croix').shapes[0].d, 'M3 3 L13 13 M13 3 L3 13')
  assert.equal(symbolById('croix').filled, false)
  const historical = historicalGlyphStyle()
  assert.equal(historical.size, 16)
  assert.equal(historical.textSize, 11)
  assert.equal(historical.strokeWidth, 2)
  assert.equal(historical.labelVisible, false)
  assert.equal(historical.rotation, 0)
})

test('le libellé se place sur huit directions et la démonstration se réinitialise', () => {
  assert.equal(LABEL_POSITIONS.length, 8)
  const east = labelStyle('est', 4, 0)
  assert.equal(east.left, '100%')
  assert.equal(east.top, '50%')
  assert.match(east.transform, /translate\(4px, -50%\)/)
  const turned = labelStyle('nord', 6, 90)
  assert.match(turned.transform, /rotate\(90deg\)/)
  const fresh = resetGraphicStyle()
  assert.equal(fresh.persistence, 'demonstration')
  assert.deepEqual(fresh, demoGraphicStyle())
  assert.deepEqual(PERSISTED_GRAPHIC_FIELDS, ['symbole', 'couleur', 'etat', 'identification'])
  for (const field of DEMONSTRATION_GRAPHIC_FIELDS) {
    assert.equal(PERSISTED_GRAPHIC_FIELDS.includes(field), false)
  }
})
