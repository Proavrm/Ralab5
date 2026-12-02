/** Résolution physique IMP09-D. Le facteur du plan ne multiplie pas les glyphes. */

export const MM_PER_PX = 25.4 / 96
export const PT_PER_PX = 72 / 96

export const HISTORICAL_PRINT = Object.freeze({
  symboleMm: 16 * MM_PER_PX,
  contourMm: 2 * MM_PER_PX,
  textePt: 11 * PT_PER_PX,
  decalageMm: 4 * MM_PER_PX,
})

export function resolvePrintProperties(point = {}) {
  return {
    taille_mm: explicit(point.taille_rapport, HISTORICAL_PRINT.symboleMm),
    epaisseur_mm: explicit(point.epaisseur_rapport, HISTORICAL_PRINT.contourMm),
    texte_pt: explicit(point.taille_texte_rapport, HISTORICAL_PRINT.textePt),
    decalage_mm: explicit(point.decalage_libelle_rapport, HISTORICAL_PRINT.decalageMm, true),
    position: point.position_libelle || 'est',
    sources: {
      taille: point.taille_rapport == null ? 'repli' : 'explicite',
      epaisseur: point.epaisseur_rapport == null ? 'repli' : 'explicite',
      texte: point.taille_texte_rapport == null ? 'repli' : 'explicite',
      decalage: point.decalage_libelle_rapport == null ? 'repli' : 'explicite',
    },
  }
}

export function printedMarkSize(point, facteur) {
  const physical = resolvePrintProperties(point)
  return {
    taille_mm: physical.taille_mm,
    texte_pt: physical.texte_pt,
    facteur_ignore: facteur,
  }
}

function explicit(value, fallback, allowZero = false) {
  const number = Number(value)
  if (!Number.isFinite(number)) return fallback
  if (allowZero ? number < 0 : number <= 0) return fallback
  return number
}
