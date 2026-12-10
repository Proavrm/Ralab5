const RESULT_FIELDS = {
  PL: ['ev1_mpa', 'ev2_mpa', 'provenance_ev1', 'provenance_ev2', 'rapport_ev2_ev1'],
  PLD: ['module_dyn_mpa', 'provenance_module', 'identification_mesure', 'validite_indiquee'],
  WES: ['valeur_originale', 'unite_originale', 'kw_mpa_m', 'provenance_kw'],
}

function pointKey(row, index) {
  if (row?.id == null || row.id === '') return `index-${index}`
  return String(row.id)
}

function snapshotPoints(points, fields) {
  return Object.fromEntries((points || []).map((row, index) => {
    const copy = {}
    fields.forEach((key) => { copy[key] = row?.[key] })
    return [pointKey(row, index), copy]
  }))
}

function clearedResult(key) {
  if (key === 'rapport_ev2_ev1') return null
  return ''
}

export function storedPointLabel(row, index) {
  const permanent = Number(row?.numero_permanent)
  if (Number.isInteger(permanent) && permanent >= 1) {
    return `P${String(permanent).padStart(2, '0')}`
  }
  const stored = String(row?.point_no || row?.point || row?.essai_no || '').trim()
  if (stored) return stored
  if (row?.allocation === 'pending') return ''
  return String(index + 1)
}

export function markPendingPoint(point) {
  return {
    ...point,
    point_no: '',
    point: '',
    numero_permanent: null,
    allocation: 'pending',
  }
}

export function nextPortancePointId(points) {
  const max = (points || []).reduce((acc, row) => Math.max(acc, Number(row?.id) || 0), 0)
  return max + 1
}

export function switchPortanceMode(payload, code, nextMode) {
  const source = payload && typeof payload === 'object' ? payload : {}
  const current = source.mode_acquisition === 'mesures_brutes' ? 'mesures_brutes' : 'resultats_mesures'
  const target = nextMode === 'mesures_brutes' ? 'mesures_brutes' : 'resultats_mesures'
  if (current === target) return source
  const fields = RESULT_FIELDS[code] || []
  const archives = { ...(source.saisies_par_mode || {}) }
  archives[current] = snapshotPoints(source.points, fields)
  const restored = archives[target] || {}
  const points = (source.points || []).map((row, index) => {
    const saved = restored[pointKey(row, index)]
    const next = { ...row }
    if (saved) {
      fields.forEach((key) => { next[key] = saved[key] })
    } else if (target === 'resultats_mesures') {
      fields.forEach((key) => { next[key] = clearedResult(key) })
    }
    return next
  })
  const avertissement_mode = target === 'mesures_brutes'
    ? 'Les résultats saisis sont conservés, mais ils ne sont plus le résultat actif. Les mesures brutes restent présentes.'
    : 'Les mesures brutes sont conservées. Le résultat actif redevient la saisie de ce mode, lorsqu’elle existe.'
  return {
    ...source,
    mode_acquisition: target,
    points,
    saisies_par_mode: archives,
    avertissement_mode,
  }
}

export function focusNextPortanceField(event) {
  if (event.key !== 'Enter' || event.shiftKey || event.altKey || event.ctrlKey || event.metaKey) return
  const target = event.target
  if (!target || target.tagName === 'TEXTAREA' || target.tagName === 'BUTTON') return
  const root = target.closest?.('[data-portance-entry]')
  if (!root) return
  const fields = [...root.querySelectorAll('input, select, textarea')].filter((element) => !element.disabled && element.tabIndex !== -1)
  const index = fields.indexOf(target)
  if (index < 0 || index + 1 >= fields.length) return
  event.preventDefault()
  const next = fields[index + 1]
  next.focus()
  if (typeof next.select === 'function' && next.tagName === 'INPUT') next.select()
}

export function portanceRowTone(row) {
  if (!row || row.validite === '') return ''
  if (row.validite === 'essai_non_valide') return 'bg-[#fcebeb]'
  if (row.conformite === 'non_conforme') return 'bg-[#fff6e8]'
  if (row.conformite === 'conforme') return 'bg-[#f3f8ec]'
  if (row.validite === 'mesures_incompletes') return 'bg-[#fff8e6]'
  if (row.validite === 'validite_non_verifiee') return 'bg-[#f3f8fd]'
  return ''
}
