const PREFIX = 'ralab5.reprise.'

function identityOf(user) {
  return String(user || '').trim().toLowerCase()
}

export function recoveryKey(user, revisionId, scope) {
  const identity = identityOf(user)
  if (!identity || revisionId === undefined || revisionId === null || revisionId === '' || !scope) return ''
  return `${PREFIX}${identity}.${revisionId}.${scope}`
}

export function writeRecovery(storage, { user, revisionId, scope, payload }) {
  const key = recoveryKey(user, revisionId, scope)
  if (!key || !storage) return null
  const record = {
    user: identityOf(user),
    revisionId: String(revisionId),
    scope,
    payload,
    enregistre_le: new Date().toISOString(),
    kind: 'reprise',
  }
  storage.setItem(key, JSON.stringify(record))
  return record
}

export function readRecovery(storage, { user, revisionId, scope }) {
  const key = recoveryKey(user, revisionId, scope)
  if (!key || !storage) return null
  const raw = storage.getItem(key)
  if (!raw) return null
  let record
  try {
    record = JSON.parse(raw)
  } catch {
    return null
  }
  if (!record || record.kind !== 'reprise') return null
  if (record.user !== identityOf(user)) return null
  if (String(record.revisionId) !== String(revisionId) || record.scope !== scope) return null
  return record
}

export function clearRecovery(storage, query) {
  const key = recoveryKey(query.user, query.revisionId, query.scope)
  if (key && storage) storage.removeItem(key)
}

export function recoveryIsNewer(record, officialStamp) {
  if (!record?.enregistre_le) return false
  const recovered = Date.parse(record.enregistre_le)
  if (Number.isNaN(recovered)) return false
  if (!officialStamp) return true
  const official = Date.parse(officialStamp)
  if (Number.isNaN(official)) return true
  return recovered > official
}
