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
