import { isoDateOnly, plannedPeople } from '@/lib/pmtCreation'

const EQUIPMENT_ROLES = {
  PMT: 'macrotexture',
  PL: 'plaque_statique',
  PLD: 'plaque_dynamique',
  WES: 'westergaard',
}

export function equipmentRoleForMethod(code) {
  return EQUIPMENT_ROLES[String(code || '').trim().toUpperCase()] || ''
}

export function quantityLabelForMethod(code) {
  const normalized = String(code || '').trim().toUpperCase()
  if (normalized === 'PMT') return "Nombre d'essais ponctuels prévus"
  if (normalized === 'PL' || normalized === 'PLD' || normalized === 'WES') return 'Nombre de points prévus'
  return 'Quantité prévue'
}

function zoneQuantity(preparation) {
  const zones = Array.isArray(preparation?.zones) ? preparation.zones : []
  let total = 0
  let seen = false
  zones.forEach((zone) => {
    const raw = String(zone?.nb_points_prevus ?? '').trim()
    const count = Number.parseInt(raw, 10)
    if (raw && Number.isInteger(count)) {
      total += count
      seen = true
    }
  })
  return seen ? String(total) : ''
}

export function commonFormFromPayload(payload = {}, record = {}) {
  const preparation = payload?.preparation && typeof payload.preparation === 'object' ? payload.preparation : {}
  const zones = Array.isArray(preparation.zones) ? preparation.zones : []
  const end = isoDateOnly(preparation.date_fin_prevue)
  const recorded = plannedPeople({ technicien_prevu: record?.operateur })
  const stored = plannedPeople(preparation)
  const people = recorded.length ? recorded : stored
  return {
    date_prevue: isoDateOnly(preparation.date_prevue),
    date_fin_prevue: end,
    plusieurs_jours: Boolean(end),
    heure_debut: String(preparation.heure_debut || '').trim(),
    heure_fin: String(preparation.heure_fin || '').trim(),
    nb_points_prevus: zones.length ? zoneQuantity(preparation) : String(preparation.nb_points_prevus || '').trim(),
    quantity_locked: zones.length > 1,
    techniciens_prevus: people,
    technicien_prevu: people.join(', '),
    techniciens_prevus_identites: Array.isArray(preparation.techniciens_prevus_identites) ? preparation.techniciens_prevus_identites : [],
    equipement_prevu: preparation.equipement_prevu || null,
    instructions: String(preparation.instructions || ''),
  }
}

export function commonPreparationPayload(form = {}) {
  return {
    date_prevue: form.date_prevue || '',
    date_fin_prevue: form.plusieurs_jours ? (form.date_fin_prevue || '') : '',
    plusieurs_jours: Boolean(form.plusieurs_jours),
    heure_debut: form.heure_debut || '',
    heure_fin: form.heure_fin || '',
    nb_points_prevus: form.nb_points_prevus || '',
    techniciens_prevus: plannedPeople(form),
    technicien_prevu: plannedPeople(form).join(', '),
    techniciens_prevus_identites: Array.isArray(form.techniciens_prevus_identites) ? form.techniciens_prevus_identites : [],
    equipement_prevu: form.equipement_prevu || null,
    instructions: form.instructions || '',
  }
}
