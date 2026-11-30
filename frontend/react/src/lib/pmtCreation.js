import { emptyPmtCriteria } from '@/lib/terrainPreparation'

export function isoDateOnly(value) {
  const match = String(value || '').match(/\d{4}-\d{2}-\d{2}/)
  return match ? match[0] : ''
}

export function plannedPeople(source = {}) {
  if (Array.isArray(source.techniciens_prevus) && source.techniciens_prevus.length) {
    return source.techniciens_prevus.map((item) => String(item || '').trim()).filter(Boolean)
  }
  return String(source.technicien_prevu || '')
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean)
}

export function emptyPmtCreationForm(context = {}) {
  const people = plannedPeople({ technicien_prevu: context.technicien })
  return {
    date_prevue: isoDateOnly(context.date),
    date_fin_prevue: '',
    plusieurs_jours: false,
    heure_debut: '',
    heure_fin: '',
    nb_points_prevus: '',
    techniciens_prevus: people,
    technicien_prevu: people.join(', '),
    techniciens_prevus_identites: [],
    equipement_prevu: null,
    instructions: '',
    identification: String(context.zone || '').trim(),
    couche: '',
    nature_revetement: String(context.materiau || '').trim(),
    type_enrobe: '',
    reference_formulation: '',
    date_mise_en_oeuvre: '',
    profils_prevus: '',
    positions_prevues: [],
    plan_uid: '',
    plan_reference: '',
    lieu_fabrication: '',
    ftp_stored_path: '',
    criteres: emptyPmtCriteria(),
  }
}

function mergeCriteria(source) {
  const base = emptyPmtCriteria()
  const incoming = source && typeof source === 'object' ? source : {}
  return {
    ...incoming,
    individuel: { ...base.individuel, ...(incoming.individuel || {}) },
    moyenne: { ...base.moyenne, ...(incoming.moyenne || {}) },
    statistique: { ...base.statistique, ...(incoming.statistique || {}) },
  }
}

function text(value) {
  return String(value ?? '').trim()
}

function peopleFromSheet(payload = {}, record = {}) {
  const meta = payload?.meta && typeof payload.meta === 'object' ? payload.meta : {}
  const fromList = plannedPeople({ techniciens_prevus: meta.operateurs })
  if (fromList.length) return fromList
  const fromMeta = plannedPeople({ technicien_prevu: meta.operateur })
  if (fromMeta.length) return fromMeta
  return plannedPeople({ technicien_prevu: record?.operateur })
}

function sharedRowValues(rows, read) {
  const values = []
  rows.forEach((row) => {
    const value = read(row)
    if (Array.isArray(value) ? value.length : text(value)) values.push(JSON.stringify(value))
  })
  const unique = [...new Set(values)]
  if (unique.length !== 1) return null
  return JSON.parse(unique[0])
}

export function pmtFormFromPayload(payload = {}, fallback = {}, record = {}) {
  const preparation = payload?.preparation && typeof payload.preparation === 'object' ? payload.preparation : {}
  const surface = Array.isArray(preparation.surfaces) ? (preparation.surfaces[0] || {}) : {}
  const meta = payload?.meta && typeof payload.meta === 'object' ? payload.meta : {}
  const rows = Array.isArray(payload?.points_rows) ? payload.points_rows : []
  const end = isoDateOnly(preparation.date_fin_prevue)
  const storedCount = text(preparation.nb_points_prevus) || text(surface.nb_points_prevus)
  const people = peopleFromSheet(payload, record)
  const produit = text(meta.produit_controle) || text(surface.nature_revetement) || text(surface.type_enrobe)
  const legacyType = text(surface.type_enrobe)
  const criteres = mergeCriteria(meta.criteres)
  const sharedProfile = sharedRowValues(rows, (row) => text(row?.profil))
  const sharedPositions = sharedRowValues(rows, (row) => (Array.isArray(row?.position_codes) ? row.position_codes : []))
  const distinctProfiles = [...new Set(rows.map((row) => text(row?.profil)).filter(Boolean))]
  return {
    ...emptyPmtCreationForm(fallback),
    date_essai: text(meta.date_essai),
    date_prevue: isoDateOnly(preparation.date_prevue) || isoDateOnly(fallback.date),
    date_fin_prevue: end,
    plusieurs_jours: Boolean(end),
    heure_debut: text(preparation.heure_debut),
    heure_fin: text(preparation.heure_fin),
    nb_points_prevus: storedCount || (rows.length ? String(rows.length) : ''),
    techniciens_prevus: people,
    technicien_prevu: people.join(', '),
    techniciens_prevus_identites: Array.isArray(preparation.techniciens_prevus_identites) ? preparation.techniciens_prevus_identites : [],
    equipement_prevu: meta.equipement_utilise || preparation.equipement_prevu || null,
    instructions: text(preparation.instructions) || text(surface.observations),
    identification: text(meta.section_controlee) || text(meta.emplacement) || text(surface.identification),
    couche: text(meta.couche) || text(surface.couche),
    nature_revetement: produit,
    type_enrobe: legacyType && legacyType !== produit ? legacyType : '',
    reference_formulation: text(meta.numero_formule) || text(surface.reference_formulation),
    date_mise_en_oeuvre: text(meta.date_mise_en_oeuvre) || text(surface.date_mise_en_oeuvre),
    profils_prevus: sharedProfile || (distinctProfiles.length ? distinctProfiles.join(', ') : text(surface.profils_prevus)),
    positions_prevues: Array.isArray(sharedPositions) ? sharedPositions : (Array.isArray(surface.positions_prevues) ? surface.positions_prevues : []),
    plan_uid: text(surface.plan_uid),
    plan_reference: text(surface.plan_reference),
    lieu_fabrication: text(meta.lieu_fabrication) || text(surface.lieu_fabrication),
    ftp_stored_path: text(meta.ftp_stored_path) || text(surface.ftp_stored_path),
    criteres,
    seuil_historique: text(meta.criteria_pmt_min),
  }
}

export function pmtCreationPayload(form = {}) {
  const criteres = form.criteres || emptyPmtCriteria()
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
    identification: form.identification || '',
    couche: form.couche || '',
    nature_revetement: form.nature_revetement || '',
    type_enrobe: form.type_enrobe || '',
    reference_formulation: form.reference_formulation || '',
    date_mise_en_oeuvre: form.date_mise_en_oeuvre || '',
    profils_prevus: form.profils_prevus || '',
    positions_prevues: form.positions_prevues || [],
    plan_uid: form.plan_uid || '',
    plan_reference: form.plan_reference || '',
    lieu_fabrication: form.lieu_fabrication || '',
    ftp_stored_path: form.ftp_stored_path || '',
    criteres,
  }
}
