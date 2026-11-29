/** Message lisible quand le serveur ne renvoie pas de JSON. */

export function messageFromPlainBody(text) {
  const plain = String(text || '').replace(/^\uFEFF/, '').trim()
  if (!plain) return 'Le serveur n’a pas renvoyé de réponse exploitable.'
  if (/^internal server error\b/i.test(plain)) return 'Le serveur a rencontré une erreur interne.'
  return plain.slice(0, 300)
}
