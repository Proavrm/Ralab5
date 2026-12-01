/** Bibliothèque graphique commune. Un symbole n'entraîne aucun type de fiche. */

export const PERSISTED_GRAPHIC_FIELDS = Object.freeze(['symbole', 'couleur', 'etat', 'identification'])

export const DEMONSTRATION_GRAPHIC_FIELDS = Object.freeze([
  'filled',
  'strokeColor',
  'fillColor',
  'textColor',
  'size',
  'strokeWidth',
  'rotation',
  'labelVisible',
  'textSize',
  'labelPosition',
  'labelOffset',
  'textRotation',
])

export const SYMBOL_CATEGORIES = Object.freeze([
  { id: 'forme', label: 'Formes' },
  { id: 'reperage', label: 'Repérage' },
  { id: 'representation', label: 'Représentations' },
])

export const COMMON_COLORS = Object.freeze(['#003170', '#1f8a4c', '#7a5b00', '#9b1c1c', '#172033'])

const LEGACY_CIRCLE = Object.freeze([{ type: 'circle', cx: 8, cy: 8, r: 5.5 }])
const LEGACY_SQUARE = Object.freeze([{ type: 'rect', x: 2, y: 2, width: 12, height: 12 }])
const LEGACY_TRIANGLE = Object.freeze([{ type: 'polygon', points: '8,1.5 15,14.5 1,14.5' }])
const LEGACY_CROSS = Object.freeze([{ type: 'path', d: 'M3 3 L13 13 M13 3 L3 13', fill: false }])

export const SYMBOLS = Object.freeze([
  symbol('cercle', 'Cercle plein', 'forme', true, LEGACY_CIRCLE),
  symbol('cercle_vide', 'Cercle vide', 'forme', false, [{ type: 'circle', cx: 8, cy: 8, r: 5.5, fill: false }]),
  symbol('carre', 'Carré', 'forme', true, LEGACY_SQUARE),
  symbol('triangle', 'Triangle', 'forme', true, LEGACY_TRIANGLE),
  symbol('losange', 'Losange', 'forme', true, [{ type: 'polygon', points: '8,1.5 14.5,8 8,14.5 1.5,8' }]),
  symbol('croix_droite', 'Croix droite', 'forme', false, [{ type: 'path', d: 'M8 2 V14 M2 8 H14', fill: false }]),
  symbol('croix', 'Croix diagonale', 'forme', false, LEGACY_CROSS),
  symbol('cible', 'Cible', 'forme', false, [
    { type: 'circle', cx: 8, cy: 8, r: 6, fill: false },
    { type: 'circle', cx: 8, cy: 8, r: 2.5, fill: false },
    { type: 'path', d: 'M8 2 V14 M2 8 H14', fill: false },
  ]),
  symbol('etoile', 'Étoile', 'forme', true, [{ type: 'polygon', points: '8,1.2 9.7,5.8 14.6,6.1 10.8,9.2 12.1,14 8,11.3 3.9,14 5.2,9.2 1.4,6.1 6.3,5.8' }]),
  symbol('hexagone', 'Hexagone', 'forme', true, [{ type: 'polygon', points: '8,1.5 13.5,4.5 13.5,11.5 8,14.5 2.5,11.5 2.5,4.5' }]),
  symbol('sondage', 'Sondage', 'representation', false, [
    { type: 'circle', cx: 8, cy: 4, r: 2.2, fill: false },
    { type: 'path', d: 'M8 6.2 V14', fill: false },
  ]),
  symbol('carottage', 'Carottage', 'representation', false, [
    { type: 'rect', x: 5, y: 3, width: 6, height: 10, fill: false },
    { type: 'path', d: 'M5 6 H11 M5 9 H11', fill: false },
  ]),
  symbol('portance', 'Portance', 'representation', false, [
    { type: 'path', d: 'M8 2 V8', fill: false },
    { type: 'polygon', points: '8,9 11,6 5,6' },
    { type: 'rect', x: 3, y: 11, width: 10, height: 3, fill: false },
  ]),
  symbol('penetrometre', 'Pénétromètre', 'representation', false, [
    { type: 'path', d: 'M8 1.5 V9', fill: false },
    { type: 'polygon', points: '8,14.5 12,8.5 4,8.5' },
  ]),
  symbol('prelevement', 'Prélèvement', 'representation', false, [
    { type: 'rect', x: 6, y: 1.5, width: 4, height: 2, fill: false },
    { type: 'path', d: 'M5 3.5 H11 L12.5 14 H3.5 Z', fill: false },
  ]),
  symbol('nivellement', 'Nivellement', 'representation', false, [
    { type: 'path', d: 'M2 8 H14 M8 3 V13', fill: false },
    { type: 'polygon', points: '8,3 10,6 6,6' },
  ]),
  symbol('deflexion', 'Déflexion', 'representation', false, [
    { type: 'path', d: 'M2 11 Q8 2 14 11', fill: false },
    { type: 'polygon', points: '14,11 10.5,9.5 11.5,13' },
  ]),
  symbol('repere', 'Repère', 'reperage', false, [
    { type: 'circle', cx: 8, cy: 8, r: 5.5, fill: false },
    { type: 'path', d: 'M8 4 V12 M4 8 H12', fill: false },
  ]),
  symbol('observation', 'Observation', 'reperage', false, [
    { type: 'path', d: 'M1.5 8 Q8 2.5 14.5 8 Q8 13.5 1.5 8 Z', fill: false },
    { type: 'circle', cx: 8, cy: 8, r: 1.6 },
  ]),
  symbol('localisation', 'Localisation', 'reperage', true, [
    { type: 'path', d: 'M8 1.5 C5 1.5 3 3.6 3 6.2 C3 9.4 8 14.5 8 14.5 C8 14.5 13 9.4 13 6.2 C13 3.6 11 1.5 8 1.5 Z' },
    { type: 'circle', cx: 8, cy: 6.1, r: 1.5, fill: false },
  ]),
])

export const LABEL_POSITIONS = Object.freeze([
  { id: 'nord', label: 'Nord' },
  { id: 'nord-est', label: 'Nord-est' },
  { id: 'est', label: 'Est' },
  { id: 'sud-est', label: 'Sud-est' },
  { id: 'sud', label: 'Sud' },
  { id: 'sud-ouest', label: 'Sud-ouest' },
  { id: 'ouest', label: 'Ouest' },
  { id: 'nord-ouest', label: 'Nord-ouest' },
])

export function symbolById(id) {
  const key = String(id || '').trim().toLowerCase()
  return SYMBOLS.find((item) => item.id === key) || SYMBOLS[0]
}

export function symbolsByCategory(categoryId) {
  return SYMBOLS.filter((item) => item.category === categoryId)
}

export function historicalGlyphStyle() {
  return {
    size: 16,
    textSize: 11,
    strokeWidth: 2,
    rotation: 0,
    textRotation: 0,
    labelVisible: false,
    labelPosition: 'est',
    labelOffset: 4,
    filled: null,
    strokeColor: null,
    fillColor: null,
    textColor: null,
  }
}

/** Le viewport dessine le libellé. Le glyphe ne le répète pas. */
export function historicalHostLabel() {
  const glyphSizePx = historicalGlyphStyle().size
  const cssLeftPx = 20
  const offsetPx = cssLeftPx - glyphSizePx
  return Object.freeze({
    drawnBy: 'viewport',
    glyphDrawsLabel: false,
    visibleWhenIdentification: true,
    position: offsetPx >= 0 ? 'est' : 'ouest',
    offsetPx: Math.abs(offsetPx),
    textSizePx: historicalGlyphStyle().textSize,
    textColor: '#172033',
    glyphSizePx,
    cssLeftClass: 'left-5',
    cssLeftPx,
  })
}

export function demoGraphicStyle() {
  return {
    persistence: 'demonstration',
    symbol: 'cercle',
    color: '#003170',
    strokeColor: null,
    fillColor: null,
    textColor: null,
    filled: true,
    size: 16,
    strokeWidth: 2,
    rotation: 0,
    identification: 'P1',
    labelVisible: true,
    textSize: 11,
    labelPosition: 'est',
    labelOffset: 4,
    textRotation: 0,
    realized: false,
    selected: false,
  }
}

export function resetGraphicStyle() {
  return demoGraphicStyle()
}

export function labelStyle(position, offset = 4, textRotation = 0) {
  const gap = Number.isFinite(Number(offset)) ? Number(offset) : 4
  const placements = {
    nord: ['50%', '0%', `translate(-50%, calc(-100% - ${gap}px))`],
    'nord-est': ['100%', '0%', `translate(${gap}px, calc(-100% - ${gap}px))`],
    est: ['100%', '50%', `translate(${gap}px, -50%)`],
    'sud-est': ['100%', '100%', `translate(${gap}px, ${gap}px)`],
    sud: ['50%', '100%', `translate(-50%, ${gap}px)`],
    'sud-ouest': ['0%', '100%', `translate(calc(-100% - ${gap}px), ${gap}px)`],
    ouest: ['0%', '50%', `translate(calc(-100% - ${gap}px), -50%)`],
    'nord-ouest': ['0%', '0%', `translate(calc(-100% - ${gap}px), calc(-100% - ${gap}px))`],
  }
  const [left, top, translate] = placements[position] || placements.est
  const rotation = Number(textRotation)
  return {
    position: 'absolute',
    left,
    top,
    transform: rotation ? `${translate} rotate(${rotation}deg)` : translate,
  }
}

function symbol(id, label, category, filled, shapes) {
  return Object.freeze({
    id,
    label,
    category,
    filled,
    shapes: Object.freeze(shapes.map((shape) => Object.freeze({ ...shape }))),
  })
}
