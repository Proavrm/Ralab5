import { num, rnd } from '@/components/essais/essaiFormUi'

export const TX_FRACTIONS = [
  { key: 'argiles', label: 'Argiles < 2 µm', unit: '%' },
  { key: 'limons_fins', label: 'Limons fins 2 à 20 µm', unit: '%' },
  { key: 'limons_grossiers', label: 'Limons grossiers 20 à 50 µm', unit: '%' },
  { key: 'sables_fins', label: 'Sables fins 50 à 200 µm', unit: '%' },
  { key: 'sables_grossiers', label: 'Sables grossiers 200 à 2000 µm', unit: '%' },
  { key: 'fraction_inf_2mm', label: 'Fraction < 2 mm', unit: '%' },
  { key: 'fraction_sup_2mm', label: 'Fraction > 2 mm', unit: '%' },
]

export function unwrapTxResultats(raw) {
  let parsed = raw
  if (typeof raw === 'string') {
    try { parsed = JSON.parse(raw || '{}') } catch { parsed = {} }
  }
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) parsed = {}
  return {
    methode: String(parsed.methode || '').trim(),
    norme: String(parsed.norme || '').trim(),
    argiles: parsed.argiles ?? '',
    limons_fins: parsed.limons_fins ?? '',
    limons_grossiers: parsed.limons_grossiers ?? '',
    sables_fins: parsed.sables_fins ?? '',
    sables_grossiers: parsed.sables_grossiers ?? '',
    fraction_inf_2mm: parsed.fraction_inf_2mm ?? '',
    fraction_sup_2mm: parsed.fraction_sup_2mm ?? '',
    observations: String(parsed.observations || '').trim(),
  }
}

/**
 * Composition A / L / S normalisée à 100 % (terre fine).
 * L = limons totaux, S = sables totaux, A = argiles.
 */
export function buildTxTextureComposition(values = {}) {
  const base = unwrapTxResultats(values)
  const argiles = num(base.argiles)
  const limonsFins = num(base.limons_fins)
  const limonsGrossiers = num(base.limons_grossiers)
  const sablesFins = num(base.sables_fins)
  const sablesGrossiers = num(base.sables_grossiers)

  const limons = (() => {
    if (limonsFins == null && limonsGrossiers == null) return null
    return (limonsFins || 0) + (limonsGrossiers || 0)
  })()
  const sables = (() => {
    if (sablesFins == null && sablesGrossiers == null) return null
    return (sablesFins || 0) + (sablesGrossiers || 0)
  })()

  if (argiles == null || limons == null || sables == null) {
    return {
      argiles_pct: null,
      limons_pct: null,
      sables_pct: null,
      sum_raw: null,
      ready: false,
    }
  }

  const sum = argiles + limons + sables
  if (!(sum > 0)) {
    return {
      argiles_pct: null,
      limons_pct: null,
      sables_pct: null,
      sum_raw: sum,
      ready: false,
    }
  }

  return {
    argiles_pct: rnd((argiles / sum) * 100, 1),
    limons_pct: rnd((limons / sum) * 100, 1),
    sables_pct: rnd((sables / sum) * 100, 1),
    sum_raw: rnd(sum, 2),
    ready: true,
  }
}

/**
 * Classification texturale (logique USDA → libellés FR).
 * Entrées en % déjà normalisés (somme ≈ 100).
 */
export function classifyTxTexture(argilesPct, limonsPct, sablesPct) {
  const clay = Number(argilesPct)
  const silt = Number(limonsPct)
  const sand = Number(sablesPct)
  if (![clay, silt, sand].every((v) => Number.isFinite(v))) return ''

  if (clay >= 40) {
    if (sand <= 45 && silt < 40) return 'Argile'
    if (silt >= 40) return 'Argile limoneuse'
    return 'Argile sableuse'
  }
  if (clay >= 35 && sand > 45) return 'Argile sableuse'
  if (clay >= 27 && sand <= 20 && silt >= 40 && silt < 60) return 'Limon argileux'
  if (clay >= 27 && sand > 20 && sand <= 45 && silt >= 15 && silt < 53) return 'Limon argilo-sableux'
  if (clay >= 20 && clay < 35 && silt >= 40 && sand <= 45) {
    if (clay < 27) return 'Limon argileux'
    return 'Limon argileux'
  }
  if (clay >= 7 && clay < 27 && sand > 52 && silt + 2 * clay < 30) return 'Sable limono-argileux'
  if (clay < 20 && silt >= 50 && sand <= 50) {
    if (clay >= 12) return 'Limon'
    return 'Limon'
  }
  if (clay < 7 && silt < 50 && sand >= 85) return 'Sable'
  if (clay < 7 && sand >= 70 && sand < 85) return 'Sable limoneux'
  if (clay < 20 && sand >= 52) {
    if (clay >= 7) return 'Sable limono-argileux'
    return 'Sable limoneux'
  }
  if (silt >= 80 && clay < 12) return 'Limon'
  if (clay >= 27 && silt >= 50 && sand <= 20) return 'Argile limoneuse'
  if (silt >= 50) return 'Limon'
  if (sand >= 70) return 'Sable limoneux'
  if (clay >= 20 && clay < 35) return 'Limon argilo-sableux'
  return 'Limon sableux'
}

export function computeTxResultats(values = {}) {
  const base = unwrapTxResultats(values)
  const limons_totaux = (() => {
    const a = num(base.limons_fins)
    const b = num(base.limons_grossiers)
    if (a == null && b == null) return null
    return rnd((a || 0) + (b || 0), 2)
  })()
  const sables_totaux = (() => {
    const a = num(base.sables_fins)
    const b = num(base.sables_grossiers)
    if (a == null && b == null) return null
    return rnd((a || 0) + (b || 0), 2)
  })()
  const composition = buildTxTextureComposition(base)
  const classe_texture = composition.ready
    ? classifyTxTexture(composition.argiles_pct, composition.limons_pct, composition.sables_pct)
    : ''

  return {
    ...base,
    limons_totaux,
    sables_totaux,
    texture_argiles_pct: composition.argiles_pct,
    texture_limons_pct: composition.limons_pct,
    texture_sables_pct: composition.sables_pct,
    texture_sum_raw: composition.sum_raw,
    texture_ready: composition.ready,
    classe_texture,
  }
}

export function serializeTxResultats(values = {}) {
  return computeTxResultats(values)
}
