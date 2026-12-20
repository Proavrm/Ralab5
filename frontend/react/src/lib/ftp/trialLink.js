import { toSheetModel } from "./publishedSheet.js"

function text(value) {
  return String(value ?? "").trim()
}

function joined(values, separator) {
  return (values || []).map((item) => text(item)).filter(Boolean).join(separator)
}

function firstText(...values) {
  for (const value of values) {
    const kept = text(value)
    if (kept) return kept
  }
  return ""
}

function gradingFrom(model, payload) {
  const identification = payload?.representation?.identification || {}
  const stated = firstText(identification.granularite, identification.classe_granulaire)
  if (stated) return stated
  const measured = (model?.values || []).find((item) => /granular/i.test(text(item.label)))
  return text(measured?.value)
}

function designationFrom(model, payload) {
  const identification = payload?.representation?.identification || {}
  return firstText(
    identification.appellation_europeenne,
    identification.appellation_francaise,
    identification.designation_produit,
    identification.designation,
    model?.product?.designation,
    payload?.nom,
  )
}

export function ftpTrialSnapshot(payload, selection = null) {
  if (!payload || typeof payload !== "object") return null
  const version = payload.version || {}
  if (text(version.statut) !== "publiee") return null
  const model = toSheetModel(payload)
  if (!model?.product) return null
  let formulations = (model.product.formulations || [])
    .map((item) => ({ id: item.id, label: text(item.label) }))
    .filter((item) => item.label)
  const chosenId = selection?.formulation_id
  if (chosenId) {
    const chosen = formulations.filter((item) => String(item.id) === String(chosenId))
    if (chosen.length) formulations = chosen
  }
  const characteristics = (model.values || [])
    .filter((item) => text(item.label) && text(item.value))
    .map((item) => ({
      libelle: text(item.label),
      valeur: text(item.value),
      unite: text(item.originalUnit),
      methode: text(item.method),
    }))
  return {
    produit_id: Number(payload.id),
    version_id: version.id == null ? null : Number(version.id),
    identifiant: firstText(model.product.identifiant, payload.identifiant, model.product.documentaryNumber),
    reference: firstText(model.product.reference, model.product.documentaryNumber),
    version: version.numero ?? null,
    version_statut: "publiee",
    designation: designationFrom(model, payload),
    famille: text(model.product.familyLabel),
    categorie: text(model.product.categoryLabel),
    sites: (model.product.siteNames || []).map((item) => text(item)).filter(Boolean),
    formulations: formulations.map((item) => item.label),
    granularite: gradingFrom(model, payload),
    caracteristiques: characteristics,
  }
}

const PMT_FIELDS = {
  lieu_fabrication: (snapshot) => joined(snapshot.sites, ", "),
  numero_formule: (snapshot) => joined(snapshot.formulations, " · "),
  produit_controle: (snapshot) => snapshot.designation,
  designation_enrobe: (snapshot) => snapshot.designation,
  granularite: (snapshot) => snapshot.granularite,
}

const PORTANCE_FIELDS = {
  lieu_production: (snapshot) => joined(snapshot.sites, ", "),
  nature_materiau: (snapshot) => firstText(snapshot.categorie, snapshot.famille),
  produit_controle: (snapshot) => snapshot.designation,
  formulation_produit: (snapshot) => joined(snapshot.formulations, " · "),
  granularite: (snapshot) => snapshot.granularite,
}

const IDENTITY = {
  pmt: {
    ftp_identifiant: (snapshot) => snapshot.identifiant,
    ftp_version: (snapshot) => (snapshot.version == null ? "" : String(snapshot.version)),
  },
  portance: {
    ftp_identifiant: (snapshot) => snapshot.identifiant,
    ftp_version: (snapshot) => (snapshot.version == null ? "" : String(snapshot.version)),
    ftp_designation: (snapshot) => snapshot.designation,
  },
}

export const FTP_TRIAL_PROFILES = {
  pmt: { fields: PMT_FIELDS, identity: IDENTITY.pmt },
  pl: { fields: PORTANCE_FIELDS, identity: IDENTITY.portance },
  pld: { fields: PORTANCE_FIELDS, identity: IDENTITY.portance },
  wes: { fields: PORTANCE_FIELDS, identity: IDENTITY.portance },
}

export function applyFtpTrial(profile, current, snapshot) {
  const source = current && typeof current === "object" ? current : {}
  if (!snapshot) return { ftp_lien: null, ftp_caracteristiques: [] }
  const spec = FTP_TRIAL_PROFILES[profile]
  if (!spec) throw new Error("Profil FTP inconnu")
  const patch = {}
  Object.entries(spec.fields).forEach(([key, read]) => {
    const incoming = text(read(snapshot))
    if (!incoming || text(source[key])) return
    patch[key] = incoming
  })
  Object.entries(spec.identity).forEach(([key, read]) => {
    const incoming = text(read(snapshot))
    if (incoming) patch[key] = incoming
  })
  patch.ftp_lien = {
    produit_id: snapshot.produit_id,
    version_id: snapshot.version_id,
    identifiant: snapshot.identifiant,
    reference: snapshot.reference,
    version: snapshot.version,
    version_statut: snapshot.version_statut,
  }
  patch.ftp_caracteristiques = snapshot.caracteristiques.map((item) => ({ ...item }))
  return patch
}
