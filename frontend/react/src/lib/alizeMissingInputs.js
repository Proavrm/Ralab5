function num(value) {
  if (value == null || value === '') return null
  const n = Number(String(value).replace(',', '.'))
  return Number.isFinite(n) ? n : null
}

function isPlatformLayer(layer) {
  const code = String(layer?.materiau || '').toUpperCase()
  const famille = String(layer?.famille || '').toLowerCase()
  const fonction = String(layer?.fonction || '').toLowerCase()
  return code.startsWith('PF')
    || famille.includes('plateforme')
    || famille.includes('arase')
    || fonction === 'plateforme'
    || fonction === 'arase'
}

const FATIGUE_FIELDS = [
  ['eps6', 'ε6 manquant'],
  ['b', 'b manquant'],
  ['kc', 'kc manquant'],
  ['sn', 'SN manquant'],
  ['e10', 'E10 manquant'],
  ['e_theta', 'Eθ manquant'],
]

function isBituminousLayer(layer) {
  const code = String(layer?.materiau || '').toUpperCase().replace(/\s/g, '')
  const famille = String(layer?.famille || '').toLowerCase()
  if (famille.includes('plateforme') || code.startsWith('PF')) return false
  if (famille.includes('gnt') || code.startsWith('GNT')) return false
  if (['BB', 'GB', 'EME', 'BBTM', 'BBME'].some((prefix) => code.startsWith(prefix))) return true
  return famille.includes('bitum')
}

function pushField(fields, field, label) {
  if (!fields.some((item) => item.field === field)) fields.push({ field, label })
}

function fatigueRoleApplies(layer) {
  if (!isBituminousLayer(layer)) return false
  const explicit = String(layer?.fonction_structurale || '').trim().toLowerCase().replace(/ /g, '_')
  if (explicit) return explicit === 'assise' || explicit === 'couche_unique'
  const fn = String(layer?.fonction || '').trim().toLowerCase()
  if (fn === 'assise' || fn.includes('assise')) return true
  return Boolean(layer?.assise)
}

function materialSnapshot(params, layer) {
  const mats = params?.materiaux && typeof params.materiaux === 'object' ? params.materiaux : {}
  for (const key of [layer?.materiau, layer?.material_id, layer?.code]) {
    const found = key ? mats[key] : null
    if (!found || typeof found !== 'object') continue
    if (found._orphaned || found.orphaned) continue
    if (String(found.status || '').toLowerCase() === 'orphaned') continue
    return found
  }
  return {}
}

const CONVENTIONAL_CODES = ['GB3', 'GB4', 'BBSG3']

function fatigueValuePresent(layer, params, field) {
  if (num(layer?.[field]) != null) return true
  if (num(materialSnapshot(params, layer)[field]) != null) return true
  const mode = String(params?.mode_caracterisation || '').trim().toLowerCase()
  if (mode !== 'conventionnel' && mode !== 'normatif') return false
  const code = String(layer?.materiau || '').toUpperCase().replace(/\s/g, '')
  const known = CONVENTIONAL_CODES.some((item) => code === item || code.startsWith(item))
  if (!known) return false
  if (field === 'b' || field === 'sn' || field === 'kc') return true
  return false
}

function recognizedPf(value) {
  const key = String(value || '').toUpperCase().replace(/\s/g, '')
  return ['PF1', 'PF2', 'PF2+', 'PF2QS', 'PF3', 'PF4'].includes(key)
}

/** Saisies qui empêchent le calcul, pour n'importe quelle couche ou hypothèse. */
export function collectBlockingGaps({ layers = [], traffic = {}, platform = {}, params = {} } = {}) {
  const layerGaps = []
  const trafficFields = []
  const platformFields = []
  const chargeFields = []
  const byIndex = new Map()

  function layerBucket(index, layer) {
    if (!byIndex.has(index)) {
      byIndex.set(index, {
        index,
        layer,
        materiau: layer?.materiau || layer?.fonction || `Couche ${index + 1}`,
        fields: [],
      })
    }
    return byIndex.get(index)
  }

  if (num(traffic.cam) == null && num(traffic.ne_retenu) == null) {
    pushField(trafficFields, 'cam', 'CAM manquant')
  }
  if (num(traffic.duree_ans) == null && num(traffic.mja_pl) != null && num(traffic.ne_retenu) == null) {
    pushField(trafficFields, 'duree_ans', 'Durée manquante')
  }
  if (num(traffic.mja_pl) != null && num(traffic.mja_pl) < 0) {
    pushField(trafficFields, 'mja_pl', 'MJA PL invalide')
  }
  if (num(traffic.duree_ans) != null && num(traffic.duree_ans) <= 0) {
    pushField(trafficFields, 'duree_ans', 'Durée invalide')
  }
  if (layers.some(fatigueRoleApplies) && num(traffic.risque) == null) {
    pushField(trafficFields, 'risque', 'Risque manquant')
  }

  const chargeType = String(params?.charge_type || 'jumelage_fr')
  if (chargeType === 'charge_speciale') {
    const wheels = Array.isArray(params?.special_load?.wheels) ? params.special_load.wheels : []
    const ready = wheels.some((wheel) => (
      num(wheel?.x_m) != null
      && num(wheel?.y_m) != null
      && num(wheel?.force_kn) != null
      && num(wheel?.pressure_mpa) != null
    ))
    if (!ready) pushField(chargeFields, 'special_load', 'Roues de la charge spéciale manquantes')
  } else if (chargeType !== 'jumelage_fr') {
    if (num(params.charge_pression) == null || num(params.charge_pression) <= 0) {
      pushField(chargeFields, 'charge_pression', 'Pression manquante')
    }
    if (num(params.charge_poids_roue) == null || num(params.charge_poids_roue) <= 0) {
      pushField(chargeFields, 'charge_poids_roue', 'Poids par roue manquant')
    }
    if (chargeType !== 'roue_isolee' && (num(params.charge_entraxe) == null || num(params.charge_entraxe) <= 0)) {
      pushField(chargeFields, 'charge_entraxe', 'Entraxe manquant')
    }
  }

  layers.forEach((layer, index) => {
    if (isPlatformLayer(layer)) return
    const bucket = layerBucket(index, layer)
    const ep = num(layer.epaisseur)
    if (ep == null || ep <= 0) pushField(bucket.fields, 'epaisseur', ep === 0 ? 'Épaisseur nulle' : 'Épaisseur manquante')
    const module = num(layer.module)
    if (module == null || module <= 0) pushField(bucket.fields, 'module', 'E manquant')
    if (num(layer.poisson) == null) pushField(bucket.fields, 'poisson', 'ν manquant')
    const iface = String(layer.interface_inf || '').trim().toLowerCase()
    if (!iface || iface === 'unknown' || iface === 'a_definir') {
      pushField(bucket.fields, 'interface_inf', 'Interface manquante')
    }
    if (fatigueRoleApplies(layer)) {
      FATIGUE_FIELDS.forEach(([field, label]) => {
        if (!fatigueValuePresent(layer, params, field)) pushField(bucket.fields, field, label)
      })
    }
  })

  const arase = platform?.arase && typeof platform.arase === 'object' ? platform.arase : {}
  const pfObj = platform?.plateforme && typeof platform.plateforme === 'object' ? platform.plateforme : {}
  const pfE = num(arase.E != null && arase.E !== '' ? arase.E : arase.module)
    ?? num(platform?.module_pf)
  const pfLayer = layers.find(isPlatformLayer)
  if (num(pfLayer?.poisson) == null && num(platform?.poisson) == null) {
    pushField(platformFields, 'poisson', 'ν plateforme manquant')
    if (pfLayer) pushField(layerBucket(layers.indexOf(pfLayer), pfLayer).fields, 'poisson', 'ν manquant')
  }
  const src = String(platform?.module_source || arase.module_source || '')
  const classe = String(
    platform?.classe
    || pfObj.classe_plateforme_visee
    || pfObj.classe_visee
    || platform?.classe_visee
    || '',
  )
  if (pfE != null && pfE <= 0) {
    pushField(platformFields, 'arase_e', 'E arase invalide')
  } else if (pfE == null) {
    const hsE = num(pfLayer?.module)
    if (src === 'from_ev2' || src === 'ev2') {
      if (num(platform?.ev2) == null) pushField(platformFields, 'ev2', 'EV2 manquant')
    } else if (hsE == null && !classe && !['catalogue_accepte', 'catalog_accepted', 'classe_acceptee'].includes(src)) {
      pushField(platformFields, 'arase_e', 'E arase manquant')
    }
  }
  if (pfLayer && num(pfLayer.module) == null && pfE == null) {
    pushField(layerBucket(layers.indexOf(pfLayer), pfLayer).fields, 'module', 'E manquant')
  }
  const pfCalcul = platform?.plateforme?.classe_plateforme
    || platform?.classe_plateforme
    || pfObj.classe
    || platform?.classe
  if (
    layers.some(fatigueRoleApplies)
    && !recognizedPf(pfCalcul)
    && num(pfObj.module_plateforme_calcul) == null
  ) {
    pushField(platformFields, 'module_plateforme_calcul', 'ks non calculable — module PF de calcul manquant')
  }

  byIndex.forEach((item) => {
    if (item.fields.length) layerGaps.push(item)
  })
  layerGaps.sort((a, b) => a.index - b.index)

  return { layerGaps, trafficFields, platformFields, chargeFields }
}

export function gapFieldsForLayer(gaps, layer) {
  return (gaps?.layerGaps || []).find((item) => item.layer === layer)?.fields || []
}
