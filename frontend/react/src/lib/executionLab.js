import { moduleAllowed } from '@/lib/moduleAccess'

let cachedAuthorizations = null

export function rememberAuthorizations(authorizations) {
  cachedAuthorizations = authorizations || null
}

export function currentAuthorizations() {
  return cachedAuthorizations
}

export function canPerformLabAction(authorizations, actionCode) {
  return moduleAllowed(authorizations || cachedAuthorizations, 'laboratoire', actionCode) === true
}

export function canCreateLabExecution(user, authorizations) {
  if (!user) return false
  const resolved = authorizations || cachedAuthorizations
  if (!resolved) return false
  return (
    canPerformLabAction(resolved, 'intervention_create')
    || canPerformLabAction(resolved, 'campaign_create')
    || canPerformLabAction(resolved, 'create')
  )
}

export function canCreateLabSheet(user, authorizations) {
  if (!user) return false
  const resolved = authorizations || cachedAuthorizations
  if (!resolved) return false
  return canPerformLabAction(resolved, 'sheet_create') || canPerformLabAction(resolved, 'create')
}

export function authorizedLabsForAction(authorizations, actionCode) {
  const resolved = authorizations || cachedAuthorizations
  const labs = resolved?.authorized_labs?.[actionCode]
  return Array.isArray(labs) ? labs : []
}
