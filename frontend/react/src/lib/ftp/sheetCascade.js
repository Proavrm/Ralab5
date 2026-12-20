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

function organisationLabels(product) {
  const fromRows = (rows) => (Array.isArray(rows) ? rows : [])
    .map((item) => text(item?.libelle || item?.nom || item))
    .filter(Boolean)
  const fabricants = fromRows(product.fabricants)
  if (fabricants.length) return unique(fabricants)
  const fournisseurs = fromRows(product.fournisseurs)
  if (fournisseurs.length) return unique(fournisseurs)
  const listed = text(product.fournisseur).split(' · ').map(text).filter(Boolean)
  if (listed.length) return unique(listed)
  const organisation = text(product.organisation)
  return organisation ? [organisation] : []
}

function siteNamesOf(product) {
  if (Array.isArray(product.sites)) {
    return unique(product.sites.map((item) => text(item?.nom || item)))
  }
  return unique(text(product.centrale).split(' · '))
}

export function lieuLabelsForProduct(product) {
  const organisations = organisationLabels(product)
  const sites = siteNamesOf(product)
  if (organisations.length && sites.length) {
    if (organisations.length === 1) return sites.map((site) => `${organisations[0]} — ${site}`)
    if (sites.length === 1) return organisations.map((organisation) => `${organisation} — ${sites[0]}`)
    return organisations.flatMap((organisation) => sites.map((site) => `${organisation} — ${site}`))
  }
  if (organisations.length) return organisations
  return sites
}

export const FTP_METHODOLOGY_SCOPE = {
  pmt: {
    familles: ['bitumineux'],
    categories: ['enrobes'],
    familleLibelle: 'Matériaux bitumineux',
    categorieLibelle: 'Enrobés',
  },
  portance: {
    familles: ['sols', 'granulats', 'materiaux_traites', 'materiaux_alternatifs', 'bitumineux', 'betons', 'produits_routiers'],
    categories: [],
  },
}

export function methodologyScope(profile) {
  return profile === 'pmt' ? FTP_METHODOLOGY_SCOPE.pmt : FTP_METHODOLOGY_SCOPE.portance
}

export function productAllowedForMethodology(product, profile) {
  const scope = methodologyScope(profile)
  const famille = text(product?.famille_code)
  const categorie = text(product?.categorie_code)
  if (!famille) return false
  if (scope.familles.length && !scope.familles.includes(famille)) return false
  if (scope.categories.length && !scope.categories.includes(categorie)) return false
  return true
}

export function productsForMethodology(products, profile) {
  return (Array.isArray(products) ? products : []).filter((product) => productAllowedForMethodology(product, profile))
}

export function catalogContextForMethodology(profile) {
  const scope = methodologyScope(profile)
  const context = {
    label: 'Feuille d’essai',
    familles: scope.familles,
    categories: scope.categories,
  }
  if (scope.familles.length === 1) {
    context.famille = scope.familles[0]
    context.familleLibelle = scope.familleLibelle || scope.familles[0]
  }
  if (scope.categories.length === 1) {
    context.categorie = scope.categories[0]
    context.categorieLibelle = scope.categorieLibelle || scope.categories[0]
  }
  return context
}

export function libraryItemAllowed(item, context, dimension = '') {
  const families = Array.isArray(context?.familles) ? context.familles.filter(Boolean) : []
  const categories = Array.isArray(context?.categories) ? context.categories.filter(Boolean) : []
  if (!families.length && !categories.length) return true
  if (dimension === 'family') {
    const code = text(item?.code || item?.famille_code)
    return Boolean(code) && (!families.length || families.includes(code))
  }
  if (dimension === 'category') {
    const code = text(item?.code || item?.categorie_code)
    return Boolean(code) && (!categories.length || categories.includes(code))
  }
  const famille = text(item?.famille_code)
  const categorie = text(item?.categorie_code)
  if (families.length && (!famille || !families.includes(famille))) return false
  if (categories.length && (!categorie || !categories.includes(categorie))) return false
  return true
}

export function ftpCascadeProduct(product) {
  if (!product || typeof product !== 'object') return null
  const siteNames = siteNamesOf(product)
  const sites = lieuLabelsForProduct(product)
  const formulations = text(product.formulation).split(' · ').map(text).filter(Boolean)
  return {
    id: Number(product.id) || null,
    identifiant: text(product.identifiant) || text(product.reference) || text(product.nom),
    designation: text(product.nom),
    sites,
    siteNames,
    formulations,
    nature: text(product.categorie_libelle) || text(product.famille_libelle),
    famille_code: text(product.famille_code),
    categorie_code: text(product.categorie_code),
    label: [text(product.identifiant), text(product.nom)].filter(Boolean).join(' — '),
  }
}

export const FTP_CASCADE_FIELDS = {
  pmt: [
    { key: 'lieu', label: 'Lieu de fabrication' },
    { key: 'designation', label: 'Désignation de l’enrobé' },
    { key: 'formule', label: 'Numéro de formule' },
    { key: 'ftp', label: 'FTP' },
  ],
  portance: [
    { key: 'lieu', label: 'Origine du matériau' },
    { key: 'nature', label: 'Nature du matériau' },
    { key: 'ftp', label: 'FTP' },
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

function lieuMatches(product, lieu) {
  if (!lieu) return true
  return product.sites.includes(lieu) || product.siteNames.includes(lieu)
}

function productMatches(product, filters) {
  if (filters.ftp && String(product.id) !== String(filters.ftp)) return false
  if (filters.lieu && !lieuMatches(product, filters.lieu)) return false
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

export function resolveCascadeLieu(products, lieu) {
  const current = text(lieu)
  if (!current) return ''
  const rows = Array.isArray(products) ? products : []
  if (rows.some((product) => product.sites.includes(current))) return current
  const matched = rows.filter((product) => product.siteNames.includes(current))
  const labels = unique(matched.flatMap((product) => product.sites))
  return labels.length === 1 ? labels[0] : current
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

export function clearedFtpSelection(profile) {
  const cascade = profile === 'pmt'
    ? {
      lieu_fabrication: '',
      designation_enrobe: '',
      produit_controle: '',
      numero_formule: '',
    }
    : {
      lieu_production: '',
      nature_materiau: '',
    }
  return {
    ...cascade,
    ftp_lien: null,
    ftp_caracteristiques: [],
    ftp_identifiant: '',
    ftp_version: '',
    ftp_designation: '',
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
