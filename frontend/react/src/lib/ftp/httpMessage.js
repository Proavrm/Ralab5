/** Message lisible quand le serveur ne renvoie pas de JSON. */

export function messageFromPlainBody(text) {
  const plain = String(text || '').replace(/^\uFEFF/, '').trim()
  if (!plain) return 'Le serveur n’a pas renvoyé de réponse exploitable.'
  if (/^internal server error\b/i.test(plain)) return 'Le serveur a rencontré une erreur interne.'
  return plain.slice(0, 300)
}

export function messageFromHtmlBody(html) {
  const text = String(html || '')
  const access = /cloudflare access/i.test(text)
    || /cloudflareaccess\.com/i.test(text)
    || (/302\s+found/i.test(text) && /cloudflare/i.test(text))
  if (access) {
    return { kind: 'access', message: 'Session Cloudflare Access requise. Rechargez la page.' }
  }
  if (/id=["']root["']/i.test(text)) {
    return { kind: 'spa', message: 'La requête n’a pas atteint l’API. La page de l’application a été renvoyée à la place.' }
  }
  return { kind: 'html', message: 'Le serveur a renvoyé une page HTML inattendue.' }
}
