function isSafeReturnTo(value) {
  return typeof value === 'string' && value.startsWith('/') && !value.startsWith('//')
}

export function buildLocationTarget(locationLike) {
  if (!locationLike?.pathname) return ''
  return `${locationLike.pathname}${locationLike.search || ''}`
}

export function resolveReturnTo(searchParams, fallback = '') {
  const raw = typeof searchParams?.get === 'function' ? searchParams.get('return_to') : ''
  return isSafeReturnTo(raw) ? raw : fallback
}

export function buildPathWithReturnTo(path, returnTo) {
  if (!isSafeReturnTo(returnTo)) return path

  const [pathWithoutHash, hash = ''] = String(path || '').split('#')
  const [pathname, query = ''] = pathWithoutHash.split('?')
  const params = new URLSearchParams(query)
  params.set('return_to', returnTo)
  const nextQuery = params.toString()

  return `${pathname}${nextQuery ? `?${nextQuery}` : ''}${hash ? `#${hash}` : ''}`
}

export function navigateWithReturnTo(navigate, path, returnTo, options) {
  navigate(buildPathWithReturnTo(path, returnTo), options)
}

export function navigateBackWithFallback(navigate, searchParams, fallback = '') {
  const target = resolveReturnTo(searchParams, fallback)
  if (target) {
    navigate(target)
    return
  }
  navigate(-1)
}

export const LABO_ESSAIS_PATH = '/labo/workbench?tab=essais'

export function businessReturnPath(searchParams, { parentPath = '' } = {}) {
  const fromQuery = resolveReturnTo(searchParams, '')
  if (fromQuery) return fromQuery
  if (isSafeReturnTo(parentPath)) return parentPath
  return LABO_ESSAIS_PATH
}

export function reportNavigationTargets(searchParams, sheetPath = '') {
  const origin = resolveReturnTo(searchParams, '')
  const sheet = String(sheetPath || '').trim()
  const sheetPathname = sheet.split('?')[0].split('#')[0]
  const originPathname = origin.split('?')[0].split('#')[0]
  const returnTarget = origin || sheet
  const feuilleTarget = !sheet
    ? ''
    : (origin && originPathname === sheetPathname
      ? origin
      : (origin ? buildPathWithReturnTo(sheet, origin) : sheet))
  return { returnTarget, feuilleTarget }
}