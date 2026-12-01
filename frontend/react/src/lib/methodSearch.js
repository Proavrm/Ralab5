function officialCode(row) {
  const code = String(row?.code || '').trim().toUpperCase()
  if (!code || code === '—' || code.startsWith('#')) return ''
  return code
}

function filled(value) {
  const text = String(value || '').trim()
  return text && text !== '—' ? text : ''
}

function combineMethodRows(code, terrain, competencies) {
  const first = competencies[0] || null
  const categories = [...new Set(competencies.map((row) => filled(row.groupTitle)).filter(Boolean))]
  const norme = filled(first?.reference) || filled(terrain?.reference)
  const designation = filled(first?.essai) || filled(terrain?.essai) || code
  return {
    key: `method::${code}`,
    kind: 'method',
    code,
    essai: designation,
    reference: norme || '—',
    groupTitle: categories.join(' · '),
    catalogItem: first?.catalogItem || null,
    documentEntry: terrain?.documentEntry || null,
    selected: Boolean(terrain?.selected) || competencies.some((row) => row.selected),
  }
}

export function mergeOfficialMethodRows(terrainRows = [], competencyRows = []) {
  const byCode = new Map()
  const withoutCode = []
  competencyRows.forEach((row) => {
    const code = officialCode(row)
    if (!code) {
      withoutCode.push(row)
      return
    }
    if (!byCode.has(code)) byCode.set(code, [])
    byCode.get(code).push(row)
  })

  const used = new Set()
  const methods = []
  terrainRows.forEach((row) => {
    const code = officialCode(row)
    const matches = code ? byCode.get(code) : null
    if (matches?.length) {
      used.add(code)
      methods.push(combineMethodRows(code, row, matches))
      return
    }
    methods.push(row)
  })
  byCode.forEach((rows, code) => {
    if (used.has(code)) return
    methods.push(combineMethodRows(code, null, rows))
  })
  return [...methods, ...withoutCode]
}
