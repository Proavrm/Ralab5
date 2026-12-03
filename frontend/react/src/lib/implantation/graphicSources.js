const IMAGE_EXTENSIONS = new Set(['.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp', '.tif', '.tiff'])

const EXE_DOCUMENT_TYPES = new Set([
  "plan d'execution",
  "plan d'exécution",
  'plan d’exécution',
  'plan exe',
  'plans exe',
  "plans d'execution",
  "plans d'exécution",
  'plans d’exécution',
])

function normalizeType(value) {
  return String(value || '').trim().toLowerCase()
}

export function fileExtension(name) {
  const text = String(name || '').trim().toLowerCase()
  const index = text.lastIndexOf('.')
  if (index <= 0) return ''
  return text.slice(index)
}

export function classifyGraphicSource({ documentType = '', name = '', storedPath = '' } = {}) {
  const type = normalizeType(documentType)
  const blob = `${name} ${storedPath}`.toLowerCase()
  const extension = fileExtension(name || storedPath)
  let family = 'autre'
  if (type === 'plan de situation' || blob.includes('plan_situation') || blob.includes('plan de situation')) {
    family = 'situation'
  } else if (type === 'itinéraire' || type === 'itineraire' || blob.includes('itineraire') || blob.includes('itinéraire')) {
    family = 'itineraire'
  } else if (EXE_DOCUMENT_TYPES.has(type)) {
    family = 'exe'
  } else if (type === 'plans' || type === 'plan' || blob.includes('/plans/')) {
    family = 'plan'
  }
  const kind = extension === '.pdf' ? 'pdf' : IMAGE_EXTENSIONS.has(extension) ? 'image' : 'fichier'
  return { family, kind, extension }
}

export function familyLabel(family) {
  switch (family) {
    case 'situation': return 'Plan de situation'
    case 'itineraire': return 'Itinéraire'
    case 'exe': return 'Plan EXE'
    case 'plan': return 'Plan'
    default: return 'Document graphique'
  }
}

function sourceKey(path) {
  return String(path || '').replaceAll('\\', '/').replace(/^\/+/, '').toLowerCase()
}

export function mergeGraphicSources({ documents = [], planFiles = [] } = {}) {
  const rows = new Map()

  function ensure(path, name) {
    const key = sourceKey(path)
    if (!key) return null
    if (!rows.has(key)) {
      rows.set(key, {
        key,
        name: name || path.split('/').pop(),
        path,
        origins: [],
        ...classifyGraphicSource({ name: name || path, storedPath: path }),
      })
    }
    return rows.get(key)
  }

  for (const file of planFiles) {
    const row = ensure(file?.path, file?.name)
    if (!row) continue
    row.origins.push({
      kind: 'dossier_plans',
      label: 'Dossier Plans de l’affaire',
      detail: file?.relative_path || file?.name || '',
    })
    if (file?.name) row.name = file.name
  }

  for (const document of documents) {
    const path = document?.stored_path
    const name = String(path || '').split('/').pop()
    const row = ensure(path, name)
    if (!row) continue
    const classified = classifyGraphicSource({
      documentType: document?.document_type,
      name,
      storedPath: path,
    })
    if (classified.family !== 'autre') row.family = classified.family
    row.kind = classified.kind
    row.extension = classified.extension
    row.origins.push({
      kind: 'demande_document',
      label: 'Document de demande',
      detail: [
        document?.document_type,
        document?.version ? `version ${document.version}` : '',
        document?.document_date || '',
      ].filter(Boolean).join(' · '),
      documentType: document?.document_type || '',
      version: document?.version || '',
      documentDate: document?.document_date || '',
      comment: document?.comment || '',
      demandeId: document?.demande_id ?? null,
      documentId: document?.uid ?? null,
    })
    if (document?.uid != null) row.documentId = document.uid
    if (document?.version) row.documentVersion = document.version
    if (document?.demande_id != null) row.demandeId = document.demande_id
  }

  return [...rows.values()].sort((a, b) => a.name.localeCompare(b.name, 'fr'))
}

export function admissiblePlanRows(rows = []) {
  return rows.filter((row) => row?.kind === 'image')
}
