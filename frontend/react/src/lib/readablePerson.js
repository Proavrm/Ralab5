export function readablePerson(value) {
  if (value && typeof value === 'object') {
    return String(value.display_name || value.nom || value.name || value.email || '').trim()
  }
  const text = String(value ?? '').trim()
  if (!text.startsWith('{') && !text.startsWith('[')) return text
  const name = text.match(/['"]display_name['"]\s*:\s*['"]([^'"]*)['"]/)
    || text.match(/['"]nom['"]\s*:\s*['"]([^'"]*)['"]/)
    || text.match(/['"]name['"]\s*:\s*['"]([^'"]*)['"]/)
  const email = text.match(/['"]email['"]\s*:\s*['"]([^'"]*)['"]/)
  return String((name && name[1]) || (email && email[1]) || '').trim()
}
