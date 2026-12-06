import { LABEL_POSITIONS, historicalGlyphStyle, symbolById } from './symbolLibrary.js'

const HEX = /^#[0-9A-Fa-f]{6}$/

export const STYLE_FIELDS = Object.freeze([
  'symbol',
  'color',
  'strokeColor',
  'fillColor',
  'textColor',
  'filled',
  'size',
  'strokeWidth',
  'rotation',
  'labelVisible',
  'textSize',
  'labelPosition',
  'labelOffset',
  'textRotation',
])

export const PROTECTED_FIELDS = Object.freeze([
  'id',
  'client_key',
  'identification',
  'x',
  'y',
  'etat',
  'realized',
  'selected',
  'objet_kind',
  'feuille_id',
  'objet_cle',
  'referentiel_id',
  'affaire_rst_id',
])

export const SCREEN_LIMITS = Object.freeze({
  size: Object.freeze({ min: 8, max: 48, unit: 'px', default: 16 }),
  strokeWidth: Object.freeze({ min: 1, max: 4, unit: 'viewBox', default: 2 }),
  rotation: Object.freeze({ min: -180, max: 180, unit: 'deg', default: 0 }),
  textSize: Object.freeze({ min: 8, max: 24, unit: 'px', default: 11 }),
  textRotation: Object.freeze({ min: -180, max: 180, unit: 'deg', default: 0 }),
  labelOffset: Object.freeze({ min: 0, max: 24, unit: 'px', default: 4 }),
})

export const PERSISTENCE_PROPOSAL = Object.freeze({
  tables: Object.freeze(['implantation.point', 'implantation.restitution_point']),
  implemented: false,
  fields: Object.freeze([
    field('identification', 'identification', 'text', false, "''", 'metier', null, 'longueur 1 a 80'),
    field('symbole', 'symbol', 'text', false, "'cercle'", 'ecran', null, 'un des 20 identifiants ; aujourd’hui seulement cercle, carre, triangle, croix'),
    field('couleur', 'color', 'text', false, "'#003170'", 'ecran', null, HEX.source),
    field('etat', 'etat', 'text', false, "'previsionnel'", 'metier', null, 'previsionnel ou realise'),
    field('x', 'x', 'numeric', false, null, 'referentiel', 'unite_du_referentiel', 'fini'),
    field('y', 'y', 'numeric', false, null, 'referentiel', 'unite_du_referentiel', 'fini'),
    field('remplissage', 'filled', 'boolean', true, null, 'ecran', null, 'nul = defaut du catalogue'),
    field('couleur_contour', 'strokeColor', 'text', true, null, 'ecran', null, 'nul = couleur ; sinon ' + HEX.source),
    field('couleur_remplissage', 'fillColor', 'text', true, null, 'ecran', null, 'nul = couleur ; sinon ' + HEX.source),
    field('couleur_texte', 'textColor', 'text', true, null, 'ecran', null, 'nul = couleur ; sinon ' + HEX.source),
    field('taille', 'size', 'numeric', false, '16', 'ecran', 'px', '8 a 48'),
    field('epaisseur', 'strokeWidth', 'numeric', false, '2', 'ecran', 'viewBox', '1 à 4 ; px écran = épaisseur × taille / 16'),
    field('rotation', 'rotation', 'numeric', false, '0', 'ecran', 'deg', '-180 a 180'),
    field('libelle_visible', 'labelVisible', 'boolean', false, 'true', 'ecran', null, 'le viewport affiche deja le libelle'),
    field('taille_texte', 'textSize', 'numeric', false, '11', 'ecran', 'px', '8 a 24'),
    field('position_libelle', 'labelPosition', 'text', false, "'est'", 'ecran', null, 'nord, nord-est, est, sud-est, sud, sud-ouest, ouest, nord-ouest'),
    field('decalage_libelle', 'labelOffset', 'numeric', false, '4', 'ecran', 'px', '0 a 24'),
    field('rotation_texte', 'textRotation', 'numeric', false, '0', 'ecran', 'deg', '-180 a 180'),
    field('taille_rapport', 'reportSize', 'numeric', true, null, 'rapport', 'mm', 'nul = conserver le glyphe fixe de 16 px dans la figure'),
    field('epaisseur_rapport', 'reportStrokeWidth', 'numeric', true, null, 'rapport', 'mm', 'nul = ne pas convertir l’épaisseur écran'),
    field('taille_texte_rapport', 'reportTextSize', 'numeric', true, null, 'rapport', 'pt', 'nul = le texte de légende reste en 8 pt'),
    field('decalage_libelle_rapport', 'reportLabelOffset', 'numeric', true, null, 'rapport', 'mm', 'nul = ne pas convertir le décalage écran'),
  ].map((item) => Object.freeze(item))),
})

export function graphicStyle(partial = {}) {
  const historical = historicalGlyphStyle()
  return {
    id: null,
    label: '',
    persistence: 'demonstration',
    symbol: 'cercle',
    color: '#003170',
    strokeColor: null,
    fillColor: null,
    textColor: null,
    filled: null,
    size: historical.size,
    strokeWidth: historical.strokeWidth,
    rotation: historical.rotation,
    labelVisible: true,
    textSize: historical.textSize,
    labelPosition: historical.labelPosition,
    labelOffset: historical.labelOffset,
    textRotation: historical.textRotation,
    ...pick(partial, [...STYLE_FIELDS, 'id', 'label', 'persistence']),
  }
}

export function createGraphicStyle(label, partial = {}) {
  return graphicStyle({ ...partial, id: null, label: String(label || 'Style personnalisé'), persistence: 'demonstration' })
}

export function demonstrationStyles() {
  return [
    createGraphicStyle('Standard', { symbol: 'cercle', color: '#003170' }),
    createGraphicStyle('Contour', { symbol: 'cercle', color: '#003170', filled: false }),
    createGraphicStyle('Contraste clair', { symbol: 'losange', color: '#172033', strokeColor: '#172033', fillColor: '#ffcc00', textColor: '#172033' }),
    createGraphicStyle('Contraste foncé', { symbol: 'hexagone', color: '#f4f7fb', strokeColor: '#f4f7fb', fillColor: '#003170', textColor: '#f4f7fb' }),
    createGraphicStyle('Compact', { symbol: 'carre', color: '#003170', size: 12, textSize: 9, labelOffset: 2 }),
  ]
}

export function resolveGraphicColors(style = {}) {
  const main = normalizeHex(style.color) || '#003170'
  return {
    main,
    stroke: normalizeHex(style.strokeColor) || main,
    fill: normalizeHex(style.fillColor) || main,
    text: normalizeHex(style.textColor) || main,
  }
}

export function screenStrokePixels(strokeWidth, size) {
  return (Number(strokeWidth) * Number(size)) / historicalGlyphStyle().size
}

export function applyGraphicStyle(style, implantation = {}) {
  const next = { ...implantation }
  for (const key of STYLE_FIELDS) {
    if (Object.prototype.hasOwnProperty.call(style, key)) next[key] = style[key]
  }
  for (const key of PROTECTED_FIELDS) {
    if (Object.prototype.hasOwnProperty.call(implantation, key)) next[key] = implantation[key]
  }
  return next
}

export function applyGraphicStyleToMany(style, implantations) {
  return implantations.map((item) => applyGraphicStyle(style, item))
}

export function withGraphicOverride(implantation, patch) {
  const next = { ...implantation }
  for (const key of STYLE_FIELDS) {
    if (Object.prototype.hasOwnProperty.call(patch, key)) next[key] = patch[key]
  }
  return next
}

export function graphicStyleIssues(style) {
  const issues = []
  for (const [key, limit] of Object.entries(SCREEN_LIMITS)) {
    const value = Number(style?.[key])
    if (!Number.isFinite(value) || value < limit.min || value > limit.max) issues.push(key)
  }
  if (!LABEL_POSITIONS.some((item) => item.id === style?.labelPosition)) issues.push('labelPosition')
  if (!symbolById(style?.symbol) || !STYLE_SYMBOL_OK(style?.symbol)) issues.push('symbol')
  if (!HEX.test(String(style?.color || ''))) issues.push('color')
  for (const key of ['strokeColor', 'fillColor', 'textColor']) {
    if (style?.[key] != null && style[key] !== '' && !normalizeHex(style[key])) issues.push(key)
  }
  return issues
}

export function contrastRatio(foreground, background) {
  const light = Math.max(hexLuminance(foreground), hexLuminance(background))
  const dark = Math.min(hexLuminance(foreground), hexLuminance(background))
  return (light + 0.05) / (dark + 0.05)
}

export function textIsReadable(foreground, background) {
  return contrastRatio(foreground, background) >= 4.5
}

export function normalizeHex(value) {
  const text = String(value || '').trim()
  return HEX.test(text) ? text.toLowerCase() : null
}

function STYLE_SYMBOL_OK(id) {
  const key = String(id || '').trim().toLowerCase()
  return Boolean(key) && symbolById(key).id === key
}

function pick(source, keys) {
  const result = {}
  for (const key of keys) {
    if (Object.prototype.hasOwnProperty.call(source, key)) result[key] = source[key]
  }
  return result
}

function field(column, property, sql, nullable, fallback, scope, unit, check) {
  return { column, property, sql, nullable, default: fallback, scope, unit, check }
}

export const HISTORICAL_TEXT_COLOR = '#172033'
const MILLIMETRE_IN_PX = 96 / 25.4
const POINT_IN_PX = 96 / 72

export function editorStyleFromPoint(point = {}) {
  return {
    symbol: point.symbole || 'cercle',
    color: point.couleur || '#003170',
    strokeColor: point.couleur_contour || null,
    fillColor: point.couleur_remplissage || null,
    textColor: point.couleur_texte || null,
    filled: point.remplissage == null ? null : Boolean(point.remplissage),
    size: finiteOr(point.taille, 16),
    strokeWidth: finiteOr(point.epaisseur, 2),
    rotation: finiteOr(point.rotation, 0),
    labelVisible: point.libelle_visible !== false,
    textSize: finiteOr(point.taille_texte, 11),
    labelPosition: point.position_libelle || 'est',
    labelOffset: finiteOr(point.decalage_libelle, 4),
    textRotation: finiteOr(point.rotation_texte, 0),
    identification: point.identification_metier || point.identification || '',
    realized: point.etat === 'realise',
    selected: false,
  }
}

export function markPropsFromPoint(point = {}, { presentation = false } = {}) {
  const editor = editorStyleFromPoint(point)
  const reportSize = point.taille_rapport == null ? null : Number(point.taille_rapport) * MILLIMETRE_IN_PX
  const size = presentation ? (reportSize == null ? 16 : reportSize) : editor.size
  const reportStroke = point.epaisseur_rapport == null ? null : Number(point.epaisseur_rapport) * MILLIMETRE_IN_PX
  return {
    ...editor,
    textColor: editor.textColor || HISTORICAL_TEXT_COLOR,
    size,
    strokeWidth: presentation
      ? (reportStroke == null ? 2 : (reportStroke * 16) / size)
      : editor.strokeWidth,
    textSize: presentation
      ? (point.taille_texte_rapport == null ? 11 : Number(point.taille_texte_rapport) * POINT_IN_PX)
      : editor.textSize,
    labelOffset: presentation
      ? (point.decalage_libelle_rapport == null ? 4 : Number(point.decalage_libelle_rapport) * MILLIMETRE_IN_PX)
      : editor.labelOffset,
  }
}

export function pointGraphicPatch(style) {
  const text = normalizeHex(style.textColor)
  return {
    symbole: style.symbol,
    couleur: style.color,
    couleur_contour: normalizeHex(style.strokeColor),
    couleur_remplissage: normalizeHex(style.fillColor),
    couleur_texte: text && text !== HISTORICAL_TEXT_COLOR ? text : null,
    remplissage: style.filled == null ? null : Boolean(style.filled),
    taille: style.size,
    epaisseur: style.strokeWidth,
    rotation: style.rotation,
    libelle_visible: style.labelVisible !== false,
    taille_texte: style.textSize,
    position_libelle: style.labelPosition,
    decalage_libelle: style.labelOffset,
    rotation_texte: style.textRotation,
  }
}

export function formatCoordinate(value) {
  const number = Number(value)
  if (!Number.isFinite(number)) return '—'
  return new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(number)
}

export function coordinateEditValue(text, stored) {
  if (String(text).trim() === formatCoordinate(stored)) return null
  const value = Number(String(text).trim().replace(',', '.'))
  return Number.isFinite(value) ? value : null
}

function finiteOr(value, fallback) {
  const number = Number(value)
  return Number.isFinite(number) ? number : fallback
}

function hexLuminance(value) {
  const hex = normalizeHex(value) || '#000000'
  const channels = [1, 3, 5].map((index) => {
    const channel = parseInt(hex.slice(index, index + 2), 16) / 255
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]
}
