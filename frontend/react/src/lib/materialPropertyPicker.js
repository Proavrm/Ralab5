export function baseMaterialCode(code) {
  return String(code || '').trim().split(/\s+/)[0] || ''
}

export function catalogForCode(catalogs, code) {
  const byCode = catalogs?.catalog_by_code || {}
  const raw = String(code || '').trim()
  const base = baseMaterialCode(raw)
  return byCode[raw] || byCode[base] || null
}

function toNum(value) {
  if (value === '' || value == null) return null
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

const UNITS = {
  module: 'MPa',
  e: 'MPa',
  e15: 'MPa',
  e10: 'MPa',
  e_theta: 'MPa',
  ratio_E10_E15: '1',
  theta_eq: '°C',
  eps6: 'µdef',
  b: '1',
  kc: '1',
  sn: '1',
  poisson: '1',
}

export const PROPERTY_FIELDS = [
  { id: 'module', catalogKey: 'module', label: 'E mécanique (MPa)', hint: 'Module du solveur multicouche. Distinct de E15, Eθ et E10. Un module FTP non qualifié 15 °C n’est pas E15.' },
  { id: 'e15', catalogKey: 'e15', label: 'E15 (MPa)', bituminous: true, hint: 'Module de référence à 15 °C. Jamais déduit automatiquement de E mécanique.' },
  { id: 'ratio_E10_E15', catalogKey: 'ratio_E10_E15', label: 'ratio E10/E15', bituminous: true, hint: 'Ratio. Auto-appliqué seulement s’il est normatif qualifié. Sinon : Catalogue — à confirmer, sur sélection explicite.' },
  { id: 'e10', catalogKey: 'e10', label: 'E10 (MPa)', bituminous: true, hint: 'Module de fatigue à 10 °C. Dérivé de E15 × ratio si les deux sont qualifiés.' },
  { id: 'e_theta', catalogKey: 'e_theta', label: 'Eθ (MPa)', bituminous: true, hint: 'Module à θeq. Si θeq = 15 °C, la GUI peut proposer Eθ = E15 (règle explicite).' },
  { id: 'eps6', catalogKey: 'eps6', label: 'ε6 (µdef)', hint: 'FTP si la fiche en fournit une. Un seed catalogue to_confirm n’est pas un repli normatif.' },
  { id: 'b', catalogKey: 'b', label: 'b', hint: 'FTP si présent. Catalogue to_confirm : sélection explicite uniquement.' },
  { id: 'kc', catalogKey: 'kc', label: 'kc', hint: 'FTP si présent. Catalogue to_confirm : sélection explicite uniquement.' },
  { id: 'sn', catalogKey: 'sn', label: 'SN', hint: 'FTP si présent. Catalogue to_confirm : sélection explicite uniquement.' },
  { id: 'poisson', catalogKey: 'poisson', label: 'Poisson ν', hint: 'Sans ν renseigné, mécanique NON CALCULABLE. 0,35 bitumineux n’est pas auto-appliqué tant qu’il n’est pas normatif qualifié.' },
]

const DECIMAL_FIELDS = new Set(['b', 'kc', 'sn', 'poisson', 'ratio_E10_E15'])

export function formatNumber(value, field) {
  const n = toNum(value)
  if (n == null) return ''
  if (DECIMAL_FIELDS.has(field)) return n.toFixed(2).replace('.', ',')
  return String(Math.round(n) === n ? Math.round(n) : n)
}

function refRecord(field, value, sourceType, sourceReference, status, entryMode) {
  return {
    value: toNum(value),
    unit: UNITS[field] || '',
    source_type: sourceType,
    source_reference: sourceReference || '',
    source_version: '',
    entry_mode: entryMode,
    status: status || sourceType,
  }
}

export function materialFieldValue(mat, field) {
  if (!mat) return null
  if (field === 'e15') {
    if (mat.e15 != null && mat.e15 !== '') return mat.e15
    const rec = mat.properties?.e15
    if (rec && typeof rec === 'object' && rec.value != null) return rec.value
    const src = String(mat.source || '').toLowerCase()
    if (src.includes('ftp') || src === 'labo') return null
    if (mat.e != null && mat.e !== '') return mat.e
    const recE = mat.properties?.e
    if (recE && typeof recE === 'object' && recE.value != null) return recE.value
    return null
  }
  if (field === 'module' || field === 'e') {
    return mat.module != null && mat.module !== '' ? mat.module : null
  }
  const rec = mat.properties?.[field]
  if (rec && typeof rec === 'object' && rec.value != null) return rec.value
  return mat[field]
}

export function isBituminousFamily(layer, catalog) {
  const blob = `${layer?.famille || ''} ${catalog?.famille || ''} ${layer?.materiau || ''} ${catalog?.code || ''}`.toLowerCase()
  if (blob.includes('bitum')) return true
  const code = String(layer?.materiau || catalog?.code || '').toUpperCase()
  return /^(BB|GB|EME|BBTM|BBME)/.test(code)
}

const UNQUALIFIED_STATUSES = new Set(['to_confirm', 'unverified', 'legacy', 'assumed', 'provisional'])
const QUALIFIED_NORMATIVE_SOURCES = new Set(['normative'])
const QUALIFIED_NORMATIVE_STATUSES = new Set(['normative', 'verified'])

export function isQualifiedNormative(rec) {
  if (!rec) return false
  const source = String(rec.source_type || '').trim().toLowerCase()
  const status = String(rec.status || '').trim().toLowerCase()
  if (UNQUALIFIED_STATUSES.has(status)) return false
  return QUALIFIED_NORMATIVE_SOURCES.has(source) && QUALIFIED_NORMATIVE_STATUSES.has(status)
}

export function familyNormativeRecord(field, layer, catalog) {
  if (field !== 'poisson') return null
  if (!isBituminousFamily(layer, catalog)) return null
  return refRecord(field, 0.35, 'catalog', 'bitumineux', 'to_confirm', 'applied_from_catalog')
}

export function catalogFieldRecord(catalog, field) {
  if (!catalog) return null
  if (field === 'module') return null
  if (field === 'e10') {
    const ratio = materialFieldValue(catalog, 'ratio_E10_E15')
    if (ratio != null && ratio !== '') return null
  }
  const keys = field === 'e15' ? ['e15', 'e'] : [field]
  for (const key of keys) {
    const rec = catalog.properties?.[key]
    if (rec && rec.value != null && rec.value !== '') {
      return {
        value: toNum(rec.value),
        unit: rec.unit || UNITS[field] || '',
        source_type: rec.source_type || 'catalog',
        source_reference: rec.source_reference || catalog.code || '',
        source_version: rec.source_version || '',
        entry_mode: isQualifiedNormative({
          source_type: rec.source_type || 'catalog',
          status: rec.status || catalog.status || 'to_confirm',
        }) ? 'applied_from_normative' : 'applied_from_catalog',
        status: rec.status || catalog.status || 'to_confirm',
      }
    }
  }
  const raw = materialFieldValue(catalog, field)
  if (raw == null || raw === '') return null
  return refRecord(
    field,
    raw,
    catalog.source_type || 'catalog',
    catalog.source_reference || catalog.code || '',
    catalog.status || 'to_confirm',
    'applied_from_catalog',
  )
}

export function optionLabel(kind, rec, baseCode) {
  if (kind === 'ftp') return `FTP ${rec?.source_reference || ''}`.trim()
  if (kind === 'rule') {
    if (rec?.formula === 'E10 = E15 × ratio_E10_E15' || rec?.derived_from === 'E15' && rec?.ratio_used != null) {
      return `Calculé : ${formatNumber(rec.e15_value ?? rec.derived_e15, 'e15')} × ${formatNumber(rec.ratio_used, 'ratio_E10_E15')}`
    }
    if (rec?.rule) return rec.rule
    return 'Règle explicite'
  }
  if (kind === 'normative' || isQualifiedNormative(rec)) {
    const ref = String(rec?.source_reference || '').trim()
    if (ref.toLowerCase() === 'bitumineux') return 'Normatif bitumineux'
    return `Normatif ${baseCode || ref}`.trim()
  }
  if (kind === 'catalog') {
    const ref = String(rec?.source_reference || '').trim()
    if (ref.toLowerCase() === 'bitumineux') return 'Catalogue bitumineux — à confirmer'
    return `Catalogue ${baseCode || ref || 'matériau'} — à confirmer`
  }
  return 'Manuel'
}

export function derivedE10Record(layer) {
  const e15 = toNum(layer?.e15)
  const ratio = toNum(layer?.ratio_E10_E15)
  if (e15 == null || ratio == null) return null
  const e15Meta = layer?.meta?.e15 || {}
  const ratioMeta = layer?.meta?.ratio_E10_E15 || {}
  return {
    value: e15 * ratio,
    unit: 'MPa',
    source_type: ratioMeta.source_type || e15Meta.source_type || 'catalog',
    source_reference: ratioMeta.source_reference || e15Meta.source_reference || '',
    source_version: '',
    entry_mode: 'applied_rule',
    status: ratioMeta.status || e15Meta.status || 'to_confirm',
    rule: 'E10 = E15 × ratio_E10_E15',
    derived_from: 'E15',
    ratio_used: ratio,
    formula: 'E10 = E15 × ratio_E10_E15',
    e15_value: e15,
    e15_source_type: e15Meta.source_type || '',
    e15_source_reference: e15Meta.source_reference || '',
  }
}

export function derivedEThetaRecord(layer) {
  const theta = toNum(layer?.theta_eq)
  const e15 = toNum(layer?.e15)
  if (theta !== 15 || e15 == null) return null
  const e15Meta = layer?.meta?.e15 || {}
  return {
    value: e15,
    unit: 'MPa',
    source_type: e15Meta.source_type || 'catalog',
    source_reference: e15Meta.source_reference || '',
    source_version: '',
    entry_mode: 'applied_rule',
    status: e15Meta.status || 'to_confirm',
    rule: 'Eθ = E15 lorsque θeq = 15 °C',
    derived_from: 'E15',
    formula: 'Eθ = E15 lorsque θeq = 15 °C',
    theta_eq: theta,
  }
}

export function collectReferences(field, { ftpMat, catalog, existing, layer } = {}) {
  const prev = existing && typeof existing === 'object' ? { ...existing } : {}
  const refs = { ...prev }
  if (ftpMat) {
    const raw = materialFieldValue(ftpMat, field)
    if (raw != null && raw !== '') {
      refs.ftp = refRecord(
        field,
        raw,
        'ftp',
        ftpMat.formule || ftpMat.source_reference || ftpMat.label || ftpMat.code,
        'ftp',
        'applied_from_ftp',
      )
    } else {
      delete refs.ftp
    }
  } else {
    // Une FTP déjà stockée appartient à l'ancienne fiche. Elle ne suit pas un autre matériau.
    delete refs.ftp
  }
  const catRec = catalogFieldRecord(catalog, field)
  if (catRec) {
    if (isQualifiedNormative(catRec)) refs.normative = catRec
    else refs.catalog = catRec
  } else {
    const family = familyNormativeRecord(field, layer || {}, catalog)
    if (family) {
      if (isQualifiedNormative(family)) refs.normative = family
      else refs.catalog = family
    }
  }
  if (field === 'e10') {
    const derived = derivedE10Record(layer)
    if (derived) refs.rule = derived
  }
  if (field === 'e_theta') {
    const derived = derivedEThetaRecord(layer)
    if (derived) refs.rule = derived
  }
  return refs
}

export function pickApplied(refs, field) {
  if (refs?.ftp?.value != null) return { kind: 'ftp', rec: refs.ftp }
  if (field === 'module') return { kind: null, rec: null }
  if (field === 'e_theta') return { kind: null, rec: null }
  const normative = isQualifiedNormative(refs?.normative) ? refs.normative
    : isQualifiedNormative(refs?.catalog) ? refs.catalog
      : null
  if (normative?.value != null) return { kind: 'normative', rec: normative }
  return { kind: null, rec: null }
}

export function selectedKind(appliedValue, refs) {
  const n = toNum(appliedValue)
  if (n == null) return ''
  if (refs?.ftp?.value != null && Number(refs.ftp.value) === n && refs.ftp.source_type === 'ftp') return 'ftp'
  if (refs?.rule?.value != null && Number(refs.rule.value) === n) return 'rule'
  if (refs?.normative?.value != null && Number(refs.normative.value) === n) return 'normative'
  if (isQualifiedNormative(refs?.catalog) && Number(refs.catalog.value) === n) return 'normative'
  if (refs?.catalog?.value != null && Number(refs.catalog.value) === n) return 'catalog'
  return 'custom'
}

export function formatOption(kind, rec, baseCode, field) {
  if (kind === 'custom') return 'valeur personnalisée...'
  if (!rec || rec.value == null) return ''
  const unit = rec.unit && rec.unit !== '1' ? ` ${rec.unit}` : ''
  const n = formatNumber(rec.value, field)
  if (kind === 'ftp') return `${n}${unit} — FTP ${rec.source_reference || ''}`.trim()
  if (kind === 'rule') return `${n}${unit} — ${optionLabel('rule', rec, baseCode)}`
  if (kind === 'normative' || isQualifiedNormative(rec)) {
    return `${n}${unit} — ${optionLabel('normative', rec, baseCode)}`
  }
  if (kind === 'catalog') return `${n}${unit} — ${optionLabel('catalog', rec, baseCode)}`
  return `${n}${unit} — Manuel`
}

export function preferredReference(refs) {
  if (refs?.ftp?.value != null) return refs.ftp
  if (refs?.normative?.value != null) return refs.normative
  if (isQualifiedNormative(refs?.catalog) && refs.catalog.value != null) return refs.catalog
  if (refs?.catalog?.value != null) return refs.catalog
  return null
}

export function isFtpMaterial(mat) {
  const source = String(mat?.source || '').toLowerCase()
  return source.includes('ftp') || source === 'labo'
}

export function isLibraryMaterial(mat) {
  const source = String(mat?.source || '').toLowerCase()
  return source.includes('biblio') || source.includes('catalog') || source.includes('excel')
}

/** La fiche choisie. L'identifiant ne compte que s'il désigne ce code, pas une fiche précédente. */
export function resolveLayerMaterial(materials, layer) {
  if (!layer || !materials?.length) return null
  const code = String(layer.materiau || '').trim()
  const byId = layer.material_id
    ? materials.find((mat) => String(mat.id) === String(layer.material_id))
    : null
  if (byId && (!code || String(byId.code) === code || String(byId.label) === code)) return byId
  const matches = materials.filter((mat) => String(mat.code) === code || String(mat.label) === code)
  if (matches.length === 1) return matches[0]
  if (matches.length > 1 && layer.module != null && layer.module !== '') {
    const mod = Math.round(Number(layer.module))
    const byMod = matches.find((mat) => mat.module != null && Math.round(Number(mat.module)) === mod)
    if (byMod) return byMod
  }
  return null
}

export function materialOriginOf(mat) {
  if (isFtpMaterial(mat)) return 'ftp'
  if (isLibraryMaterial(mat)) return 'biblio'
  return 'manuel'
}

export function ftpRecordBelongsTo(record, mat) {
  if (!isFtpMaterial(mat)) return false
  const ref = String(record?.source_reference || '').trim()
  const tokens = [mat.formule, mat.code, mat.label, mat.source_reference]
    .map((value) => String(value || '').trim())
    .filter(Boolean)
  if (!ref) return true
  return tokens.some((token) => token === ref || token.includes(ref) || ref.includes(token))
}

/** Le module affiché vient-il de la fiche actuelle, d'une saisie, ou d'une autre fiche ? */
export function moduleProvenanceMatches(layer, mat) {
  if (!mat) return true
  const record = layer?.meta?.module || {}
  if (record.source_type === 'user_input' || record.entry_mode === 'manual_user_entry') return true
  if (record.source_type === 'catalog' || record.entry_mode === 'applied_from_catalog') return true
  if (record.source_type === 'normative' || record.entry_mode === 'applied_from_normative') return true
  const fromFtp = record.source_type === 'ftp' || record.entry_mode === 'applied_from_ftp'
  if (isFtpMaterial(mat)) {
    if (!fromFtp) return false
    return ftpRecordBelongsTo(record, mat)
  }
  return !fromFtp
}

export function alignLayerToSheet(layer, mat) {
  if (!layer || !mat || moduleProvenanceMatches(layer, mat)) return layer
  const ftp = isFtpMaterial(mat)
  const meta = { ...(layer.meta || {}) }
  const patch = {}
  PROPERTY_FIELDS.forEach((field) => {
    const record = meta[field.id]
    const fromFtp = record && (record.source_type === 'ftp' || record.entry_mode === 'applied_from_ftp')
    const belongs = fromFtp && ftpRecordBelongsTo(record, mat)
    if (fromFtp && !belongs) {
      meta[field.id] = { value: null, status: 'missing', references: {} }
      patch[field.id] = null
    }
    const sheetValue = ftp ? materialFieldValue(mat, field.id) : (field.id === 'module' ? mat.module : null)
    if (sheetValue == null || sheetValue === '' || belongs) return
    if (!ftp && !(fromFtp && !belongs)) return
    const value = Number(sheetValue)
    if (!Number.isFinite(value)) return
    const applied = ftp
      ? {
        value,
        unit: field.id === 'eps6' ? 'µdef' : 'MPa',
        source_type: 'ftp',
        source_reference: mat.formule || mat.source_reference || mat.label || mat.code || '',
        source_version: '',
        entry_mode: 'applied_from_ftp',
        status: 'ftp',
      }
      : {
        value,
        unit: 'MPa',
        source_type: 'catalog',
        source_reference: String(mat.code || ''),
        source_version: '',
        entry_mode: 'applied_from_catalog',
        status: 'to_confirm',
      }
    meta[field.id] = applied
    patch[field.id] = value
  })
  if (!Object.keys(patch).length) return layer
  const next = {
    ...layer,
    ...patch,
    meta,
    material_id: mat.id || layer.material_id || '',
    source: ftp ? (String(mat.source || '').toLowerCase().includes('ftp') ? 'ftp' : 'labo') : 'biblio',
    from_library: true,
    modified_manually: false,
    ftp_url: ftp ? (mat.ftp_url || '') : '',
  }
  return { ...next, ...materialSourceForLayer(next, ftp ? mat : null) }
}

export function appliedSheet(layer) {
  let ftpRef = ''
  let ftpAvailable = false
  for (const field of PROPERTY_FIELDS) {
    const record = layer?.meta?.[field.id]
    if (!record || record.value == null || record.value === '') continue
    if (record.source_type !== 'ftp' && record.entry_mode !== 'applied_from_ftp') continue
    ftpAvailable = true
    const ref = String(record.source_reference || record.references?.ftp?.source_reference || '').trim()
    if (ref) ftpRef = ref
  }
  return { ftpAvailable, ftpRef }
}

export function propertyOriginLabel(layer, fieldId, baseCode) {
  const record = layer?.meta?.[fieldId] || {}
  const value = layer?.[fieldId]
  if (value == null || value === '') return 'NON RENSEIGNÉ'
  if (record.source_type === 'ftp' || record.entry_mode === 'applied_from_ftp') {
    return optionLabel('ftp', record.references?.ftp || record, baseCode)
  }
  if (record.entry_mode === 'applied_rule') return optionLabel('rule', record, baseCode)
  if (record.source_type === 'normative' || record.entry_mode === 'applied_from_normative') {
    return optionLabel('normative', record, baseCode)
  }
  if (record.source_type === 'catalog' || record.entry_mode === 'applied_from_catalog') {
    return optionLabel('catalog', record, baseCode)
  }
  const refs = record.references
  const kind = selectedKind(value, refs)
  if (kind === 'ftp') return optionLabel('ftp', refs?.ftp, baseCode)
  if (kind === 'rule') return optionLabel('rule', refs?.rule || record, baseCode)
  if (kind === 'normative') return optionLabel('normative', refs?.normative || record, baseCode)
  if (kind === 'catalog') return optionLabel('catalog', refs?.catalog || record, baseCode)
  return 'Manuel'
}

export function ftpReferenceOf(ftpMat) {
  if (!ftpMat) return ''
  const ref = ftpMat.formule || ftpMat.source_reference || ftpMat.label || ''
  if (ref && !String(ref).toLowerCase().startsWith('gb')) return String(ref).trim()
  if (ftpMat.formule) return String(ftpMat.formule).trim()
  return String(ftpMat.code || '').trim()
}

export function layerFtpAvailable(layer, ftpMat) {
  if (ftpMat) return true
  const source = String(layer?.source || layer?.materiau_source || '').toLowerCase()
  return Boolean(layer?.ftp_url || source.includes('ftp') || source === 'labo')
}

export function computeMaterialSourceStatus({ ftpAvailable, hasNormativeApplied, hasCatalogApplied, hasManual, hasCatalogRef }) {
  if (ftpAvailable) return 'ftp_available'
  if (hasNormativeApplied) return 'no_ftp_normative_fallback'
  if (hasCatalogApplied) return 'catalog_to_confirm'
  if (hasManual) return 'manual_override'
  if (hasCatalogRef) return 'catalog_available'
  return 'manual_override'
}

export function principalSourceLabel({ ftpAvailable, ftpRef, status }) {
  if (ftpAvailable) return `FTP ${ftpRef || ''}`.trim()
  if (status === 'manual_override') return 'Manuel'
  if (status === 'no_ftp_normative_fallback') return 'Normatif'
  return 'Catalogue — à confirmer'
}

export function layerHasCatalogRef(layer) {
  const meta = layer?.meta || {}
  return PROPERTY_FIELDS.some((field) => meta[field.id]?.references?.catalog?.value != null
    || meta[field.id]?.references?.normative?.value != null)
}

export function layerHasNormativeApplied(layer) {
  const meta = layer?.meta || {}
  return PROPERTY_FIELDS.some((field) => {
    const rec = meta[field.id] || {}
    return rec.value != null && (isQualifiedNormative(rec) || rec.entry_mode === 'applied_from_normative')
  })
}

export function layerHasCatalogApplied(layer) {
  const meta = layer?.meta || {}
  return PROPERTY_FIELDS.some((field) => {
    const rec = meta[field.id] || {}
    return rec.value != null && (rec.source_type === 'catalog' || rec.status === 'to_confirm' || rec.entry_mode === 'applied_from_catalog')
      && !isQualifiedNormative(rec)
  })
}

export function layerHasManual(layer) {
  const meta = layer?.meta || {}
  return PROPERTY_FIELDS.some((field) => {
    const rec = meta[field.id] || {}
    return rec.source_type === 'user_input' || rec.entry_mode === 'manual_user_entry'
  })
}

export function materialSourceForLayer(layer, ftpMat) {
  const ftpAvailable = layerFtpAvailable(layer, ftpMat)
  const ftpRef = ftpReferenceOf(ftpMat, layer)
  const status = computeMaterialSourceStatus({
    ftpAvailable,
    hasNormativeApplied: layerHasNormativeApplied(layer),
    hasCatalogApplied: layerHasCatalogApplied(layer),
    hasManual: layerHasManual(layer),
    hasCatalogRef: layerHasCatalogRef(layer),
  })
  return {
    material_source_status: status,
    ftp_available: ftpAvailable,
    ftp_reference: ftpRef,
    principal_source: principalSourceLabel({ ftpAvailable, ftpRef, status }),
  }
}

export function provenanceLine(kind, rec, baseCode) {
  return optionLabel(kind, rec, baseCode)
}
