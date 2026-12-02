/** Contexte d'une référence de catalogue pendant le parcours documentaire FTP. */

function text(value) {
  return String(value ?? '').trim()
}

function fold(value) {
  return text(value).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
}

function agrees(left, right) {
  const a = fold(left)
  const b = fold(right)
  if (!a || !b) return true
  if (a === b) return true
  const short = a.length <= b.length ? a : b
  const long = a.length <= b.length ? b : a
  return short.length >= 3 && long.includes(short)
}

function exact(left, right) {
  const a = fold(left)
  const b = fold(right)
  if (!a || !b) return true
  return a === b
}

function fromCatalogue(valeur, source = 'catalogue') {
  return { valeur, provenance: 'catalogue', auteur: '', date: '', source }
}

export function depositPath(context = {}) {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(context)) {
    const shown = text(value)
    if (shown) params.set(key, shown)
  }
  const query = params.toString()
  return query ? `/ftp?${query}` : '/ftp'
}

export function readDepositContext(searchParams) {
  const catalogueId = text(searchParams?.get?.('catalogue'))
  const referenceId = text(searchParams?.get?.('reference'))
  if (!catalogueId || !referenceId) return null
  return {
    catalogueId,
    catalogueTitle: text(searchParams.get('catalogueTitre')),
    siteId: text(searchParams.get('site')),
    site: text(searchParams.get('siteNom')),
    organisationId: text(searchParams.get('organisation')),
    organisation: text(searchParams.get('organisationNom')),
    referenceId,
    code: text(searchParams.get('code')),
    famille: text(searchParams.get('famille')),
    categorie: text(searchParams.get('categorie')),
    action: text(searchParams.get('action')) || 'deposer',
    revisionId: text(searchParams.get('revision')),
    retour: text(searchParams.get('retour')) || `/ftp/catalogues/${catalogueId}?reference=${referenceId}`,
  }
}

export function pendingRevision(documents, referenceId) {
  const id = text(referenceId)
  if (!id) return null
  return (documents || []).find((item) => {
    if (item?.statut === 'traitee' || item?.statut === 'ecartee') return false
    return (item?.liens || []).some((link) => text(link.reference_id) === id)
  }) || null
}

const FAMILY_ALIASES = [
  ['bitumineux', ['enrobe', 'bitume', 'bitumineux']],
  ['granulats', ['granulat']],
  ['betons', ['beton', 'mortier']],
  ['liants_hydrauliques', ['liant hydraulique', 'ciment']],
  ['geosynthetiques', ['geosynthet']],
  ['sols', ['sol']],
  ['metaux', ['metal', 'acier']],
  ['adjuvants', ['adjuvant', 'additif']],
  ['materiaux_traites', ['traite']],
  ['materiaux_alternatifs', ['alternatif']],
  ['produits_routiers', ['routier']],
]

export function familyMatch(families, label) {
  const needle = fold(label)
  if (!needle) return ''
  const known = families || []
  const exact = known.find((item) => fold(item.code) === needle || fold(item.libelle) === needle)
  if (exact) return exact.code
  const alias = FAMILY_ALIASES.find(([, words]) => words.some((word) => needle.includes(fold(word))))
  if (!alias) return ''
  return known.some((item) => item.code === alias[0]) ? alias[0] : ''
}

const OPEN_STATUSES = new Set(['recue', 'interpretee'])

export function openFtpDocuments(reference) {
  return (reference?.documents || []).filter((item) => item?.usage !== 'justificatif' && OPEN_STATUSES.has(item?.statut))
}

export function referencePublished(reference) {
  return Boolean(reference?.version_id || reference?.produit_id || text(reference?.identifiant))
}

export function documentaryState(reference) {
  const open = openFtpDocuments(reference)
  const published = referencePublished(reference)
  if (open.length > 1) return 'plusieurs'
  if (open.length === 1) return published ? 'revision' : (open[0].statut === 'interpretee' ? 'verification' : 'depose')
  return published ? 'publiee' : 'sans'
}

export const DOCUMENTARY_LABELS = {
  sans: 'Sans document',
  depose: 'Document déposé',
  verification: 'Vérification en cours',
  publiee: 'FTP publiée',
  revision: 'Révision en cours',
  plusieurs: 'Plusieurs documents',
}

export const DOCUMENT_STATUS_LABELS = {
  recue: 'Document déposé',
  interpretee: 'Vérification en cours',
  traitee: 'Traitement terminé',
  ecartee: 'Écarté',
}

export function documentaryAction(reference, document = null) {
  if (document) {
    if (document.statut === 'interpretee') {
      return referencePublished(reference) ? 'Reprendre la révision' : 'Reprendre la vérification'
    }
    if (document.statut === 'recue') {
      return referencePublished(reference) ? 'Reprendre la révision' : 'Préparer ou reprendre l’extraction'
    }
    return ''
  }
  const state = documentaryState(reference)
  if (state === 'plusieurs') return 'Choisir le document'
  if (state === 'depose') return 'Préparer ou reprendre l’extraction'
  if (state === 'verification') return 'Reprendre la vérification'
  if (state === 'revision') return 'Reprendre la révision'
  if (state === 'publiee') return 'Consulter la FTP'
  return 'Déposer une FTP'
}

function categoryMatch(families, familyCode, label) {
  const needle = fold(label)
  if (!needle) return ''
  const family = (families || []).find((item) => item.code === familyCode) || null
  const pool = family ? family.categories || [] : (families || []).flatMap((item) => item.categories || [])
  const found = pool.find((item) => fold(item.code) === needle || fold(item.libelle) === needle)
  return found?.code || ''
}

export function catalogueSuggestions(contenu, context, families = []) {
  if (!context) return null
  const current = contenu || {}
  const complement = { ...(current.identification_complementaire || {}) }
  let changed = false
  if (!complement.code_production && context.code) {
    complement.code_production = fromCatalogue(context.code)
    changed = true
  }
  if (!complement.reference_catalogue && context.code) {
    complement.reference_catalogue = fromCatalogue(context.code, context.catalogueTitle || 'catalogue')
    changed = true
  }
  if (!(complement.sites || []).length && context.site) {
    complement.sites = [fromCatalogue(context.site, 'catalogue')]
    if (context.siteId) complement.sites[0].entite_id = Number(context.siteId)
    changed = true
  }
  if (!(complement.fabricants || []).length && context.organisation) {
    complement.fabricants = [fromCatalogue(context.organisation, 'catalogue')]
    if (context.organisationId) complement.fabricants[0].entite_id = Number(context.organisationId)
    changed = true
  }
  const suggestion = {}
  if (changed) suggestion.identification_complementaire = complement
  const family = current.famille || {}
  if (!family.famille_code && !family.extrait) {
    const code = familyMatch(families, context.famille)
    if (code) {
      suggestion.famille = { ...family, famille_code: code, statut: 'attente' }
      const category = categoryMatch(families, code, context.categorie)
      if (category) suggestion.famille.categorie_code = category
    }
  }
  return Object.keys(suggestion).length ? suggestion : null
}

function documentCode(contenu) {
  const complement = contenu?.identification_complementaire?.code_production
  if (complement?.provenance === 'extraite' && text(complement.valeur)) return complement.valeur
  return contenu?.identification?.reference || contenu?.produits?.[0]?.reference || ''
}

function documentFamily(contenu, families) {
  const code = contenu?.famille?.famille_code || ''
  const known = (families || []).find((item) => item.code === code)
  return contenu?.famille?.extrait || known?.libelle || code
}

function documentCategory(contenu, families) {
  const familyCode = contenu?.famille?.famille_code || ''
  const categoryCode = contenu?.famille?.categorie_code || contenu?.produits?.[0]?.categorie || ''
  const family = (families || []).find((item) => item.code === familyCode)
  const known = (family?.categories || []).find((item) => item.code === categoryCode)
  return known?.libelle || categoryCode
}

function names(contenu, roles) {
  return (contenu?.acteurs || [])
    .filter((item) => roles.includes(item.role) && item.action !== 'ecarter' && text(item.nom))
    .map((item) => item.nom)
}

export function catalogueContradictions(contenu, context, families = []) {
  if (!context) return []
  const issues = []
  const code = documentCode(contenu)
  if (!exact(context.code, code)) {
    issues.push({ champ: 'Code de production', catalogue: context.code, document: code })
  }
  const family = documentFamily(contenu, families)
  const catalogueFamilyCode = familyMatch(families, context.famille)
  const documentFamilyCode = contenu?.famille?.famille_code || ''
  const familyDiffers = catalogueFamilyCode && documentFamilyCode
    ? catalogueFamilyCode !== documentFamilyCode
    : !agrees(context.famille, family)
  if (fold(context.famille) && fold(family) && familyDiffers) {
    issues.push({ champ: 'Famille', catalogue: context.famille, document: family })
  }
  const category = documentCategory(contenu, families)
  if (fold(context.categorie) && fold(category) && !agrees(context.categorie, category)) {
    issues.push({ champ: 'Catégorie', catalogue: context.categorie, document: category })
  }
  const sites = names(contenu, ['site'])
  if (context.site && sites.length && !sites.some((item) => agrees(context.site, item))) {
    issues.push({ champ: 'Site de production', catalogue: context.site, document: sites.join(', ') })
  }
  const organisations = names(contenu, ['fabricant', 'fournisseur', 'emetteur'])
  if (context.organisation && organisations.length && !organisations.some((item) => agrees(context.organisation, item))) {
    issues.push({ champ: 'Organisation', catalogue: context.organisation, document: organisations.join(', ') })
  }
  return issues
}

export function contradictionMessage(issues, code) {
  const lines = (issues || []).map((item) => `${item.champ} : le catalogue indique « ${item.catalogue} », le document indique « ${item.document} ».`)
  return `${lines.join('\n')}\nRattacher cette FTP à la référence ${code} ?`
}
