/** Cache applicatif des images atelier — évite de retélécharger à chaque mutation. */

const cache = new Map()

function keyOf(sourceId, niveau) {
  return `${sourceId}@${Number(niveau) || 100}`
}

export function representationNiveau(source) {
  const niveau = Number(source?.representation?.niveau)
  return [100, 75, 50, 25].includes(niveau) ? niveau : 100
}

export async function syncSourceUrls(sources, fetchUrl, options = {}) {
  const list = Array.isArray(sources) ? sources : []
  const wanted = new Map()
  const progress = options.onProgress
  let loaded = 0

  for (const source of list) {
    const niveau = representationNiveau(source)
    wanted.set(String(source.id), { source, niveau, key: keyOf(source.id, niveau) })
  }

  const next = {}
  const missing = []
  wanted.forEach((entry, id) => {
    const hit = cache.get(entry.key)
    if (hit?.url) next[id] = hit.url
    else missing.push(entry)
  })

  for (const entry of missing) {
    progress?.({
      current: loaded + 1,
      total: list.length,
      message: list.length > 1
        ? `Chargement des calques ${loaded + 1}/${list.length}…`
        : 'Chargement des plans…',
    })
    const url = await fetchUrl(entry.source.id, entry.niveau)
    cache.set(entry.key, { url, sourceId: entry.source.id, niveau: entry.niveau })
    next[String(entry.source.id)] = url
    loaded += 1
  }

  // Révoquer seulement les entrées dont la source a disparu de l'espace.
  const alive = new Set([...wanted.values()].map((entry) => entry.key))
  ;[...cache.entries()].forEach(([key, value]) => {
    if (alive.has(key)) return
    if (value?.url) URL.revokeObjectURL(value.url)
    cache.delete(key)
  })

  return next
}

export function bustSource(sourceId) {
  ;[...cache.keys()].forEach((key) => {
    if (!key.startsWith(`${sourceId}@`)) return
    const value = cache.get(key)
    if (value?.url) URL.revokeObjectURL(value.url)
    cache.delete(key)
  })
}

export function clearImageStore() {
  cache.forEach((value) => {
    if (value?.url) URL.revokeObjectURL(value.url)
  })
  cache.clear()
}
