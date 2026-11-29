/**
 * Découpe des lignes selon les hauteurs mesurées.
 * Aucun nombre de mesures n'est imposé.
 */
export function paginateByHeight({
  rowCount = 0,
  pageHeight = 0,
  firstChrome = 0,
  nextChrome = 0,
  lastExtra = 0,
  rowHeight = 1,
} = {}) {
  const count = Math.max(0, Number(rowCount) || 0)
  const row = Math.max(1, Number(rowHeight) || 1)
  const page = Math.max(row, Number(pageHeight) || row)
  if (!count) return [[]]
  const capacity = (chrome, extra = 0) => Math.max(1, Math.floor((page - chrome - extra) / row))
  const chunks = []
  let cursor = 0
  while (cursor < count) {
    const first = chunks.length === 0
    const remaining = count - cursor
    const withEnd = capacity(first ? firstChrome : nextChrome, lastExtra)
    if (remaining <= withEnd) {
      chunks.push(Array.from({ length: remaining }, (_, index) => cursor + index))
      break
    }
    const room = capacity(first ? firstChrome : nextChrome, 0)
    const take = Math.min(remaining - 1, room)
    chunks.push(Array.from({ length: Math.max(1, take) }, (_, index) => cursor + index))
    cursor += Math.max(1, take)
  }
  return chunks
}
