function text(value) {
  return String(value ?? '').trim()
}

function unique(values) {
  const seen = new Set()
  const result = []
  values.forEach((value) => {
    const label = text(value)
    if (!label || seen.has(label)) return
    seen.add(label)
    result.push(label)
  })
  return result
}

export function ftpCascadeProduct(product) {
  if (!product || typeof product !== 'object') return null
  const sites = Array.isArray(product.sites)
    ? product.sites.map((item) => text(item?.nom || item)).filter(Boolean)
    : text(product.centrale).split(' · ').map(text).filter(Boolean)
  const formulations = text(product.formulation).split(' · ').map(text).filter(Boolean)
  return {
    id: Number(product.id) || null,
    identifiant: text(product.identifiant) || text(product.reference) || text(product.nom),
    designation: text(product.nom),
    sites,
    formulations,
    nature: text(product.categorie_libelle) || text(product.famille_libelle),
    label: [text(product.identifiant), text(product.nom)].filter(Boolean).join(' — '),
  }
}

export const FTP_CASCADE_FIELDS = {
  pmt: [
    { key: 'lieu', label: 'Lieu de fabrication', manual: true },
    { key: 'designation', label: 'Désignation de l’enrobé', manual: true },
    { key: 'formule', label: 'Numéro de formule', manual: false },
    { key: 'ftp', label: 'FTP', manual: false },
  ],
  portance: [
    { key: 'lieu', label: 'Origine du matériau', manual: true },
    { key: 'nature', label: 'Nature du matériau', manual: true },
    { key: 'ftp', label: 'FTP', manual: false },
  ],
}

export function cascadeValuesFromSheet(profile, values = {}) {
  if (profile === 'pmt') {
    return {
      lieu: text(values.lieu_fabrication),
      designation: text(values.designation_enrobe) || text(values.produit_controle),
      formule: text(values.numero_formule),
      ftp: text(values.ftp_lien?.produit_id || ''),
    }
  }
  return {
    lieu: text(values.lieu_production),
    nature: text(values.nature_materiau),
    ftp: text(values.ftp_lien?.produit_id || ''),
  }
}

function productMatches(product, filters) {
  if (filters.ftp && String(product.id) !== String(filters.ftp)) return false
  if (filters.lieu && !product.sites.includes(filters.lieu)) return false
  if (filters.designation && product.designation !== filters.designation) return false
  if (filters.formule && !product.formulations.includes(filters.formule)) return false
  if (filters.nature && product.nature !== filters.nature) return false
  return true
}

export function filterCascadeProducts(products, filters = {}) {
  return (Array.isArray(products) ? products : []).filter((product) => productMatches(product, filters))
}

export function catalogFilters(products, filters = {}) {
  const next = { ...filters }
  Object.keys(next).forEach((key) => {
    if (!text(next[key])) return
    if (key === 'ftp') {
      if (!(Array.isArray(products) ? products : []).some((product) => String(product.id) === String(next[key]))) next[key] = ''
      return
    }
    const probe = { lieu: '', designation: '', formule: '', nature: '', ftp: '', [key]: next[key] }
    if (!filterCascadeProducts(products, probe).length) next[key] = ''
  })
  return next
}

export function cascadeOptions(products, filters, key) {
  const others = { ...catalogFilters(products, filters), [key]: '' }
  const matched = filterCascadeProducts(products, others)
  if (key === 'ftp') {
    return matched.map((product) => ({ value: String(product.id), label: product.label }))
  }
  if (key === 'lieu') return unique(matched.flatMap((product) => product.sites)).map((label) => ({ value: label, label }))
  if (key === 'designation') return unique(matched.map((product) => product.designation)).map((label) => ({ value: label, label }))
  if (key === 'formule') return unique(matched.flatMap((product) => product.formulations)).map((label) => ({ value: label, label }))
  if (key === 'nature') return unique(matched.map((product) => product.nature)).map((label) => ({ value: label, label }))
  return []
}

export function applyCascadeChoice(products, current, key, value) {
  const source = key === 'ftp' && text(value)
    ? { lieu: '', designation: '', formule: '', nature: '', ftp: '' }
    : catalogFilters(products, current)
  const next = { ...source, [key]: text(value) }
  if (!text(value)) return { filters: next, product: null }
  const matched = filterCascadeProducts(products, next)
  const filled = { ...next }
  const keys = ['lieu', 'designation', 'formule', 'nature', 'ftp']
  keys.forEach((field) => {
    if (field === key || filled[field]) return
    const options = cascadeOptions(matched, filled, field)
    if (options.length === 1) filled[field] = options[0].value
  })
  const remaining = filterCascadeProducts(products, filled)
  const product = remaining.length === 1 ? remaining[0] : null
  if (product) filled.ftp = String(product.id)
  return { filters: filled, product }
}

export function sheetPatchFromCascade(profile, filters, linked) {
  if (profile === 'pmt') {
    return {
      lieu_fabrication: filters.lieu || '',
      designation_enrobe: filters.designation || '',
      produit_controle: filters.designation || '',
      numero_formule: filters.formule || '',
      ftp_lien: linked ? { produit_id: linked.id } : null,
    }
  }
  return {
    lieu_production: filters.lieu || '',
    nature_materiau: filters.nature || '',
    ftp_lien: linked ? { produit_id: linked.id } : null,
  }
}

export function displayedLayerThickness(values = {}) {
  const single = text(values.epaisseur_couche_cm || values.epaisseur_couche)
  const planned = text(values.epaisseur_prevue)
  const actual = text(values.epaisseur_reelle)
  if (single) return { value: single, conflict: false, planned, actual }
  if (planned && actual && planned !== actual) return { value: '', conflict: true, planned, actual }
  return { value: actual || planned, conflict: false, planned, actual }
}

export function combinedVisualDescription(source = {}) {
  const direct = text(source.description_visuelle)
  if (direct) return direct
  const constat = source.constat_visuel && typeof source.constat_visuel === 'object' ? source.constat_visuel : source
  return [constat.description, constat.etat_apparent, constat.anomalies].map(text).filter(Boolean).join('\n')
}
