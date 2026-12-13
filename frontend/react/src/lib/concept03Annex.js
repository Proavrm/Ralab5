/** Page « Plan d'implantation » du rapport, commune aux méthodes. */

export const ANNEX_CARTOUCHE_LABELS = Object.freeze([
  'AFFAIRE',
  'CHANTIER',
  'RAPPORT',
  'SURFACE',
  'PLAN DE RÉFÉRENCE',
  'DATE D’ESSAI',
])

export function annexPageClass(orientation) {
  return orientation === 'landscape' ? 'page annex landscape' : 'page annex'
}

export function annexDocumentClass(orientation, official = true) {
  const base = annexPageClass(orientation)
  return official ? base : `${base} annex-preview`
}

/** Pages réellement associées. Aucune page n’est inventée. */
export function officialImplantationPages(pages) {
  const supplied = Array.isArray(pages) ? pages.filter((page) => page && typeof page === 'object') : []
  return supplied.filter((page) => page.preview !== true && page.official !== false)
}

/** Cadre de prévisualisation, absent du décompte officiel tant qu’aucun plan n’est associé. */
export function implantationPreviewPage(pages, orientation = 'portrait') {
  if (officialImplantationPages(pages).length) return null
  return {
    orientation: orientation === 'landscape' ? 'landscape' : 'portrait',
    preview: true,
  }
}

export function annexPreviewChangesDocument() {
  return false
}

export function suppliedPlanOrientation(pages) {
  const supplied = Array.isArray(pages) ? pages.filter((page) => page && typeof page === 'object') : []
  for (const page of supplied) {
    const orientation = String(page.orientation || '').trim().toLowerCase()
    if (orientation === 'landscape' || orientation === 'portrait') return orientation
  }
  return ''
}

export function reportImplantationPages(pages) {
  const supplied = Array.isArray(pages) ? pages.filter((page) => page && typeof page === 'object') : []
  return supplied.length ? supplied : [{ orientation: 'portrait' }]
}
