export const APPROVED_EMAIL_DOMAINS = ['nge.fr', 'guintoli.fr', 'nge-routes.fr']

const LOCAL_PART = /^[a-z0-9](?:[a-z0-9._+-]{0,62}[a-z0-9])?$/

export function approvedUserEmailError(value) {
  const email = String(value || '').trim().toLowerCase()
  const parts = email.split('@')
  if (parts.length !== 2 || /\s/.test(email)) {
    return 'Email professionnel invalide.'
  }
  const [localPart, domain] = parts
  if (!APPROVED_EMAIL_DOMAINS.includes(domain)) {
    return 'Seuls les emails @nge.fr, @guintoli.fr et @nge-routes.fr sont acceptés.'
  }
  if (!localPart || localPart.includes('..') || !LOCAL_PART.test(localPart)) {
    return 'Email professionnel invalide.'
  }
  return ''
}
