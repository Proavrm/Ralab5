import { tracedValueOf } from '@/lib/tracedValue'

export const GEL_RESULT_KEYS = new Set([
  'Qng',
  'Qg',
  'Qm',
  'QPF',
  'qpf_level',
  'thermal_above_level',
  'epsZ_level',
  'simplifie',
  'IA_simplifiee',
  'IA_calculee',
  'IA_alize',
  'alize_1d',
  'IR',
  'verdict_externe',
  'verdict_simplifie_ralab',
  'ecart_methode',
  'conforme',
  'conformite_methode',
  'conclusion',
  'hn_hint',
  'ok',
  'missing',
  'result_status',
  'input_signature',
  'calculation_input_signature',
  'detail',
  'thermal_layers_used',
  'comparaison_climatique',
])

export function thermalLayersMode(gel) {
  const mode = String(gel?.thermal_layers_mode || '').trim().toLowerCase()
  if (mode === 'user_input' || mode === 'user' || mode === 'manuel' || mode === 'manual') return 'user_input'
  return 'structure_snapshot'
}

function layerField(layer, ...names) {
  const meta = layer?.meta && typeof layer.meta === 'object' ? layer.meta : {}
  for (const name of names) {
    if (layer?.[name] != null && layer[name] !== '') return layer[name]
    if (meta[name] != null && meta[name] !== '') return meta[name]
  }
  return ''
}

function foldToken(value) {
  return String(value || '')
    .trim()
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[\s\-/]+/g, '_')
}

function isThermalExcluded(layer) {
  const family = foldToken(layerField(layer, 'material_family', 'famille'))
  if (family === 'machefer' || family.startsWith('machefer')) return true
  if (family.includes('plateforme') || family.includes('arase') || family === 'pf') return true

  const role = foldToken(layerField(layer, 'role', 'fonction'))
  if (role === 'plateforme' || role === 'arase') return true

  const niveau = foldToken(layerField(layer, 'niveau'))
  if (['qpf', 'plateforme', 'tete_plateforme', 'sous_qpf', 'below_qpf', 'sommet_machefer'].includes(niveau)) {
    return true
  }

  const code = String(layer?.materiau || '').trim().toUpperCase()
  if (code.startsWith('PF')) return true

  const blob = `${layerField(layer, 'materiau')} ${layerField(layer, 'fonction')} ${layerField(layer, 'famille')} ${layerField(layer, 'material_family')}`
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
  return blob.includes('machefer')
}

export function structureThermalDeps(layers) {
  return (layers || [])
    .filter((layer) => !isThermalExcluded(layer) && Number(layer?.epaisseur) > 0)
    .map((layer, ordre) => ({
      layer_id: layer.id ?? layer.ordre ?? null,
      material: layer.materiau || '',
      thickness: Number(layer.epaisseur),
      famille: layer.famille || '',
      ordre,
    }))
}

export function persistableGel(gel) {
  const mode = thermalLayersMode(gel)
  const out = {}
  Object.entries(gel || {}).forEach(([key, value]) => {
    if (GEL_RESULT_KEYS.has(key)) return
    if (key === 'thermal_layers') {
      if (mode !== 'user_input') return
      const user = (value || []).filter((layer) => layer && !layer.inferred)
      if (user.length) out[key] = user
      return
    }
    out[key] = value
  })
  out.thermal_layers_mode = mode
  if (mode !== 'user_input') delete out.thermal_layers
  return out
}

export function suggestHnM(layers) {
  const mac = (layers || []).find((layer) => {
    const blob = `${layer.materiau || ''} ${layer.fonction || ''}`.toLowerCase()
    return blob.includes('machefer') || blob.includes('mâchefer')
  })
  const ep = Number(mac?.epaisseur)
  if (!Number.isFinite(ep) || ep <= 0) return null
  const value = ep / 100
  return {
    value,
    unit: 'm',
    kind: 'placeholder_hint',
    label: `suggestion : ${String(value).replace('.', ',')} m`,
  }
}

export function applyGelDocumentReference(gel, reference, { sourceType = 'document_reference', sourceReference = '' } = {}) {
  const next = persistableGel(gel)
  const fields = ['ir', 'an', 'hn_m', 'qg', 'qm', 'ia_etude']
  fields.forEach((key) => {
    const raw = reference?.[key]
    if (raw === '' || raw == null) return
    const current = next[key]
    if (current && typeof current === 'object' && 'value' in current) {
      next[key] = {
        ...current,
        value: raw,
        source_type: sourceType,
        source_reference: sourceReference,
      }
    } else {
      next[key] = {
        value: raw,
        source_type: sourceType,
        source_reference: sourceReference,
      }
    }
  })
  if (reference?.sol_a_assumed != null) next.sol_a_assumed = Boolean(reference.sol_a_assumed)
  if (reference?.methode_conformite_retenue != null) {
    next.methode_conformite_retenue = reference.methode_conformite_retenue
  }
  next.source_type = sourceType
  if (sourceReference) next.source_reference = sourceReference
  return next
}

function numOf(payload) {
  const raw = tracedValueOf(payload)
  if (raw === '' || raw == null) return null
  const n = Number(raw)
  return Number.isFinite(n) ? n : null
}

export function gelInputCanonical(gel, layers) {
  const mode = thermalLayersMode(gel)
  const thermal = mode === 'user_input'
    ? (gel?.thermal_layers || []).filter((layer) => layer && !layer.inferred).map((layer, ordre) => ({
      layer_id: layer.layer_id ?? null,
      material: layer.material || layer.materiau || '',
      thickness: numOf(layer.thickness_m ?? layer.epaisseur_m ?? layer.epaisseur),
      ordre,
    }))
    : structureThermalDeps(layers)
  return {
    ir: numOf(gel?.ir),
    an: numOf(gel?.an),
    hn_m: numOf(gel?.hn_m),
    qg: numOf(gel?.qg),
    qm: numOf(gel?.qm),
    ia_etude: numOf(gel?.ia_etude),
    thermal_layers_mode: mode,
    thermal: thermal,
    sol_a_assumed: Boolean(gel?.sol_a_assumed || gel?.assimilate_sol_a),
    methode_conformite_retenue: gel?.methode_conformite_retenue || null,
    methode_conformite_justification: String(gel?.methode_conformite_justification || '').trim(),
    climat_fd: climatCanonical(gel?.climat_fd),
  }
}

function climatCanonical(climat) {
  if (!climat || typeof climat !== 'object') return null
  const rows = Array.isArray(climat.valeurs_importees) ? climat.valeurs_importees : []
  return {
    departement: String(climat.departement || ''),
    periode: String(climat.periode || ''),
    hiver: String(climat.hiver || ''),
    choix_moa: String(climat.choix_moa || ''),
    justification_moa: String(climat.justification_moa || '').trim(),
    saisie_valeur: numOf(climat.saisie_valeur),
    saisie_source: String(climat.saisie_source || '').trim(),
    saisie_verifiee: Boolean(climat.saisie_verifiee),
    import_n: rows.length,
  }
}

export function gelInputsChanged(gel, snapshotOrResults, layers) {
  const snap = snapshotOrResults?.gel || snapshotOrResults
  if (!snap) return false
  const current = gelInputCanonical(gel, layers)
  const storedThermal = (snap.thermal_layers || []).map((layer, ordre) => ({
    layer_id: layer.layer_id ?? null,
    material: layer.material || layer.materiau || '',
    thickness: modeThicknessCm(layer, current.thermal_layers_mode),
    ordre: layer.ordre ?? ordre,
  }))
  const stored = {
    ir: numOf(snap.ir),
    an: numOf(snap.an),
    hn_m: numOf(snap.hn_m),
    qg: numOf(snap.qg),
    qm: numOf(snap.qm),
    ia_etude: numOf(snap.ia_etude),
    thermal_layers_mode: thermalLayersMode(snap),
    thermal: current.thermal_layers_mode === 'user_input' ? storedThermal : storedThermal.map((layer) => ({
      layer_id: layer.layer_id,
      material: layer.material,
      thickness: layer.thickness,
      famille: '',
      ordre: layer.ordre,
    })),
    sol_a_assumed: Boolean(snap.sol_a_assumed),
    methode_conformite_retenue: snap.methode_conformite_retenue || null,
    methode_conformite_justification: String(snap.methode_conformite_justification || '').trim(),
    climat_fd: climatCanonical(snap.climat_fd),
  }
  if (current.thermal_layers_mode === 'structure_snapshot') {
    const now = current.thermal.map((layer) => `${layer.layer_id}|${layer.material}|${layer.thickness}`)
    const then = (snap.thermal_layers || []).map((layer) => `${layer.layer_id ?? ''}|${layer.material || layer.materiau || ''}|${thicknessToCm(layer)}`)
    if (JSON.stringify(now) !== JSON.stringify(then)) return true
  }
  return JSON.stringify({ ...current, thermal: undefined }) !== JSON.stringify({ ...stored, thermal: undefined })
}

function thicknessToCm(layer) {
  const m = numOf(layer?.thickness_m ?? layer?.epaisseur_m)
  if (m != null && m <= 2) return Math.round(m * 1000) / 10
  const cm = numOf(layer?.epaisseur ?? layer?.thickness)
  return cm
}

function modeThicknessCm(layer, mode) {
  if (mode === 'user_input') return numOf(layer.thickness_m ?? layer.epaisseur_m ?? layer.epaisseur)
  return thicknessToCm(layer)
}
