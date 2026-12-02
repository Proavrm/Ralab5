/** Légende horizontale déterministe. Une seule déduction de hauteur. */

import { SYMBOLS } from './symbolLibrary.js'
import { resolvePrintProperties } from './restitutionGraphic.js'
import { textWidthMm } from './restitutionProjection.js'

export const TEXT_MEASURE = Object.freeze({
  contrat: 'ralab5.mesure_texte',
  version: 1,
  largeurEm: 0.5,
  police: null,
  statut: 'provisoire',
})

export const RENDERING_ENGINE = Object.freeze({
  id: 'ralab5.composition',
  version: 1,
  catalogue: 'implantation.symbolLibrary',
  symboles: SYMBOLS.length,
  mesureTexte: `${TEXT_MEASURE.contrat}.${TEXT_MEASURE.version}`,
})

export function legendSignature(point, physical = resolvePrintProperties(point)) {
  return [
    point.symbole || 'cercle',
    String(point.couleur || '').toLowerCase(),
    String(point.couleur_contour || ''),
    String(point.couleur_remplissage || ''),
    point.remplissage == null ? '' : String(Boolean(point.remplissage)),
    physical.epaisseur_mm,
    point.etat === 'realise' ? 'realise' : 'previsionnel',
    significationOf(point),
  ].join('|')
}

export function groupLegend(points) {
  const groups = new Map()
  for (const point of points || []) {
    const physical = resolvePrintProperties(point)
    const signature = legendSignature(point, physical)
    if (!groups.has(signature)) {
      groups.set(signature, {
        signature,
        symbole: point.symbole || 'cercle',
        couleur: point.couleur || '#003170',
        etat: point.etat === 'realise' ? 'realise' : 'previsionnel',
        signification: significationOf(point),
        epaisseur_mm: physical.epaisseur_mm,
        taille_mm: physical.taille_mm,
        texte_pt: physical.texte_pt,
        ordre: sortKey(point, physical),
      })
    }
  }
  return [...groups.values()].sort((left, right) => left.ordre.localeCompare(right.ordre, 'fr'))
}

export function composeLegend({ points = [], zone, legende }) {
  const groups = groupLegend(points)
  const reserved = legende?.hauteur_reservee_mm
  const mode = reserved == null ? 'calculee' : 'reservee'
  const spacing = Number(legende?.espacement_mm) || 0
  const gap = Number(legende?.interligne_mm) || 0
  const gutter = Number(legende?.gouttiere_mm) || 0
  const symbolGap = Number(legende?.espacement_symbole_mm)
  const content = groups.length === 0
    ? { hauteur_mm: 0, lignes: [] }
    : wrapLegend(groups, zone.largeur, legende, gap, gutter, Number.isFinite(symbolGap) ? symbolGap : 0)
  const used = groups.length === 0 ? 0 : (mode === 'reservee' ? reserved : content.hauteur_mm)
  const hauteur = zone.hauteur - (groups.length === 0 ? 0 : spacing) - used
  const depassement = (mode === 'reservee' && content.hauteur_mm > reserved) || hauteur <= 0
  return {
    mode,
    espacement_mm: groups.length === 0 ? 0 : spacing,
    hauteur_mm: used,
    hauteur_contenu_mm: content.hauteur_mm,
    hauteur_reservee_mm: reserved ?? null,
    depassement,
    lignes: content.lignes,
    cadre_mm: { largeur: zone.largeur, hauteur },
    mesure: {
      contrat: TEXT_MEASURE.contrat,
      version: TEXT_MEASURE.version,
      police: legende?.police || null,
      statut: 'provisoire',
    },
  }
}

function wrapLegend(groups, width, legende, gap, gutter, symbolGap) {
  const lignes = []
  let current = []
  let used = 0
  for (const group of groups) {
    const itemWidth = group.taille_mm + symbolGap + textWidthMm(group.signification, group.texte_pt, TEXT_MEASURE.largeurEm)
    const next = used === 0 ? itemWidth : used + gutter + itemWidth
    if (current.length > 0 && next > width) {
      lignes.push(current)
      current = [group]
      used = itemWidth
    } else {
      current.push(group)
      used = next
    }
  }
  if (current.length) lignes.push(current)
  const hauteur_mm = lignes.reduce((sum, row) => sum + entryHeight(row, legende), 0) + Math.max(0, lignes.length - 1) * gap
  return { lignes, hauteur_mm }
}

function entryHeight(entries, legende) {
  const typographic = Number(legende?.hauteur_ligne_mm) || 0
  const minimum = Number(legende?.hauteur_entree_min_mm) || 0
  const configured = Number(legende?.taille_symbole_mm) || 0
  const content = entries.reduce((max, group) => {
    const textHeight = (group.texte_pt * 25.4) / 72
    return Math.max(max, group.taille_mm, textHeight)
  }, 0)
  return Math.max(typographic, minimum, configured, content)
}

function significationOf(point) {
  const explicit = String(point.signification || '').trim()
  if (explicit) return explicit
  return point.etat === 'realise' ? 'Implantation réalisée' : 'Implantation prévisionnelle'
}

function sortKey(point, physical) {
  const state = point.etat === 'realise' ? '1' : '0'
  const symbol = String(SYMBOLS.findIndex((item) => item.id === point.symbole)).padStart(3, '0')
  return `${state}|${symbol}|${String(point.couleur || '').toLowerCase()}|${physical.epaisseur_mm}|${significationOf(point)}`
}
