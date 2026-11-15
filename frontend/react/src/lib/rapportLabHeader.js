/** Ligne laboratoire pour en-tête de rapports NGE. */

export const FALLBACK_BY_CODE = {
  PDC: "Laboratoire Pont-du-Château — Avenue de l'Europe ZA du Petit-Champ, 63430 Pont-du-Château",
  AUV: "Laboratoire Pont-du-Château (AUV) — Avenue de l'Europe ZA du Petit-Champ, 63430 Pont-du-Château",
  SP: "Laboratoire Rhône Auvergne — 29-31 rue des tâches — ZI mi-plaine — 69800 SAINT PRIEST",
}

export function normalizeLaboCode(value) {
  const code = String(value || '').trim().toUpperCase()
  if (code === 'AUV') return 'PDC'
  return code
}

export function buildLaboratoryHeaderLine(laboCode, labs = []) {
  const raw = String(laboCode || '').trim().toUpperCase()
  const resolved = normalizeLaboCode(raw)
  const list = Array.isArray(labs) ? labs : (labs?.laboratoires || [])
  const match = list.find((lab) => {
    const code = String(lab?.code || '').trim().toUpperCase()
    return code === resolved || code === raw
  })
  if (match) {
    const name = String(match.name || match.nom || resolved).trim()
    const address = String(match.report_header || match.address || match.adresse || '').trim()
    const alias = raw === 'AUV' ? ' (AUV)' : ''
    if (address) return `Laboratoire ${name}${alias} — ${address}`
    return `Laboratoire ${name}${alias}`
  }
  return FALLBACK_BY_CODE[raw] || FALLBACK_BY_CODE[resolved] || FALLBACK_BY_CODE.SP
}

export function buildRapportSiteTitle({
  chantier = '',
  localisation = '',
  designation = '',
  reference = '',
} = {}) {
  const lines = [chantier, localisation || designation].map((v) => String(v || '').trim()).filter(Boolean)
  if (lines.length) return lines.join('\n')
  return String(reference || '').trim() || '—'
}
