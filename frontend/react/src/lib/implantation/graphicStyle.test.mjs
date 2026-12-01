import assert from 'node:assert/strict'
import test from 'node:test'
import {
  PERSISTENCE_PROPOSAL,
  PROTECTED_FIELDS,
  SCREEN_LIMITS,
  applyGraphicStyle,
  applyGraphicStyleToMany,
  contrastRatio,
  createGraphicStyle,
  demonstrationStyles,
  graphicStyleIssues,
  resolveGraphicColors,
  screenStrokePixels,
  textIsReadable,
  withGraphicOverride,
} from './graphicStyle.js'

const point = {
  id: 4,
  client_key: 'point-4',
  identification: 'S1',
  x: 12.5,
  y: 8,
  etat: 'realise',
  realized: true,
  selected: false,
  objet_kind: 'pmt_ligne',
  feuille_id: 90,
  objet_cle: '17',
  referentiel_id: 2,
  affaire_rst_id: 26,
  symbol: 'cercle',
  color: '#003170',
}

test('une couleur absente reprend la couleur principale', () => {
  const colors = resolveGraphicColors({ color: '#1f8a4c', strokeColor: null, fillColor: '', textColor: '#9b1c1c' })
  assert.equal(colors.main, '#1f8a4c')
  assert.equal(colors.stroke, '#1f8a4c')
  assert.equal(colors.fill, '#1f8a4c')
  assert.equal(colors.text, '#9b1c1c')
  assert.deepEqual(resolveGraphicColors({ color: 'bleu' }), {
    main: '#003170',
    stroke: '#003170',
    fill: '#003170',
    text: '#003170',
  })
})

test('un style graphique ne change ni l’association ni l’identification', () => {
  const style = createGraphicStyle('Contraste', {
    symbol: 'losange',
    color: '#172033',
    fillColor: '#ffcc00',
    filled: true,
    size: 20,
    objet_kind: 'sondage',
    feuille_id: 1,
    identification: 'P9',
    x: 0,
    y: 0,
  })
  assert.equal(style.methode, undefined)
  assert.equal(style.fiche, undefined)
  assert.equal(style.codeFeuille, undefined)
  assert.equal(style.objet_kind, undefined)
  const styled = applyGraphicStyle(style, point)
  for (const key of PROTECTED_FIELDS) assert.equal(styled[key], point[key])
  assert.equal(styled.symbol, 'losange')
  assert.equal(styled.fillColor, '#ffcc00')
  assert.equal(styled.size, 20)
  const changed = withGraphicOverride(styled, { size: 24, objet_cle: '99', identification: 'Z' })
  assert.equal(changed.size, 24)
  assert.equal(changed.objet_cle, '17')
  assert.equal(changed.identification, 'S1')
})

test('le même style s’applique à plusieurs implantations sans les confondre', () => {
  const style = demonstrationStyles().find((item) => item.label === 'Compact')
  const second = { ...point, id: 5, identification: 'S2', x: 30, objet_cle: '18' }
  const [first, other] = applyGraphicStyleToMany(style, [point, second])
  assert.equal(first.identification, 'S1')
  assert.equal(other.identification, 'S2')
  assert.equal(first.x, 12.5)
  assert.equal(other.x, 30)
  assert.equal(first.size, style.size)
  assert.equal(other.size, style.size)
  assert.equal(first.objet_cle, '17')
  assert.equal(other.objet_cle, '18')
})

test('les styles de démonstration restent graphiques et dans les limites', () => {
  const styles = demonstrationStyles()
  assert.deepEqual(styles.map((item) => item.label), ['Standard', 'Contour', 'Contraste clair', 'Contraste foncé', 'Compact'])
  for (const style of styles) {
    assert.equal(style.persistence, 'demonstration')
    assert.equal(style.id, null)
    assert.deepEqual(graphicStyleIssues(style), [])
    assert.equal(Object.hasOwn(style, 'objet_kind'), false)
  }
  assert.equal(screenStrokePixels(SCREEN_LIMITS.strokeWidth.default, SCREEN_LIMITS.size.default), 2)
  assert.equal(screenStrokePixels(2, 32), 4)
})

test('le contrat distingue l’écran du rapport et ajoute les couleurs indépendantes', () => {
  assert.equal(PERSISTENCE_PROPOSAL.implemented, false)
  assert.deepEqual(PERSISTENCE_PROPOSAL.tables, ['implantation.point', 'implantation.restitution_point'])
  const byColumn = Object.fromEntries(PERSISTENCE_PROPOSAL.fields.map((item) => [item.column, item]))
  assert.equal(byColumn.couleur_remplissage.property, 'fillColor')
  assert.equal(byColumn.couleur_remplissage.nullable, true)
  assert.equal(byColumn.couleur_remplissage.default, null)
  assert.equal(byColumn.couleur_texte.property, 'textColor')
  assert.equal(byColumn.couleur_contour.fallback ?? byColumn.couleur_contour.default, null)
  assert.equal(byColumn.position_libelle.default, "'est'")
  assert.equal(byColumn.libelle_visible.default, 'true')
  assert.equal(byColumn.taille.unit, 'px')
  assert.equal(byColumn.taille.scope, 'ecran')
  assert.equal(byColumn.taille_rapport.unit, 'mm')
  assert.equal(byColumn.taille_rapport.scope, 'rapport')
  assert.equal(byColumn.taille_rapport.default, null)
  assert.equal(byColumn.taille_texte_rapport.unit, 'pt')
  assert.equal(byColumn.epaisseur.unit, 'viewBox')
  for (const item of PERSISTENCE_PROPOSAL.fields) {
    if (item.scope === 'ecran' && item.unit) assert.notEqual(item.unit, 'mm')
    if (item.scope === 'rapport') assert.equal(item.nullable, true)
  }
  assert.equal(textIsReadable('#172033', '#f4f7fb'), true)
  assert.equal(textIsReadable('#f4f7fb', '#f4f7fb'), false)
  assert.ok(contrastRatio('#f4f7fb', '#172033') >= 4.5)
})
