import { documentaryNumber } from './designation.js'
import { granulometryLayout, performanceGroup } from './verificationSheet.js'

export function formatConditions(conditions) {
  return (conditions || [])
    .map((condition) => [condition.libelle, condition.valeur, condition.unite].filter((part) => part !== undefined && part !== null && String(part) !== '').join(' '))
    .filter(Boolean)
    .join(', ')
}

function actorNames(list) {
  return (list || []).map((item) => (typeof item === 'string' ? item : item?.nom)).filter(Boolean).join(', ')
}

function actorRecords(list) {
  return (list || []).map((item) => (typeof item === 'string' ? { id: null, nom: item } : item)).filter((item) => item?.nom)
}

function intervalLabel(item) {
  if (item?.type_donnee !== 'intervalle') return null
  if (item.valeur_min == null && item.valeur_max == null) return null
  return `${item.valeur_min ?? '—'} – ${item.valeur_max ?? '—'}`
}

function restitutedValue(item) {
  if (item.presence === 'absente' || item.presence === 'inconnue') return null
  return intervalLabel(item) ?? item.valeur
}

function sheetPoint(point) {
  return {
    id: point.id,
    libelle: point.libelle,
    x: Object.values(point.coordonnees || {})[0],
    valeur: point.valeur,
    original: {
      presence: point.presence || 'connue',
      type_donnee: point.type_donnee || '',
      valeur: point.valeur,
      valeur_min: point.valeur_min ?? null,
      valeur_max: point.valeur_max ?? null,
      coordonnees: point.coordonnees || {},
    },
  }
}

export function toSheetModel(payload) {
  if (!payload) return null
  const composition = []
  const series = []
  for (const item of payload.series || []) {
    if (!(item.points || []).length) continue
    if (item.famille_serie === 'composition') {
      for (const point of item.points || []) {
        composition.push({
          label: [point.libelle, point.coordonnees?.origine].filter(Boolean).join(' · ') || item.libelle,
          value: intervalLabel(point) || (point.valeur == null ? 'Absent' : `${point.valeur} ${point.unite || ''}`.trim()),
        })
      }
      continue
    }
    series.push({
      ...item,
      points: (item.points || []).map(sheetPoint),
      chart: item.famille_serie === 'granulometrie' ? granulometryLayout((item.points || []).map(sheetPoint), item.axes?.[0]?.nom || 'tamis') : null,
    })
  }
  const product = {
    id: String(payload.id),
    designation: payload.nom,
    familyCode: payload.famille_code,
    categoryCode: payload.categorie_code,
    familyLabel: payload.famille_libelle,
    categoryLabel: payload.categorie_libelle,
    reference: payload.reference || '',
    documentaryNumber: payload.numero_document || '',
    identifiant: payload.identifiant || '',
    sourceIndex: (payload.documents || []).map((item) => item.indice_texte).filter(Boolean).join(', '),
    manufacturerName: actorNames(payload.fabricants),
    supplierName: actorNames(payload.fournisseurs),
    siteNames: actorNames(payload.sites).split(', ').filter(Boolean),
    manufacturers: actorRecords(payload.fabricants),
    suppliers: actorRecords(payload.fournisseurs),
    productionSites: actorRecords(payload.sites),
    complements: payload.complements || [],
    emitterName: (payload.emetteurs || []).join(', '),
    formulations: (payload.formulations || []).map((item) => ({ id: item.id, label: item.nom })),
    composition,
    series,
    documents: payload.documents || [],
    versions: (payload.versions || []).map((item) => ({
      id: item.id,
      label: documentaryNumber(item.identifiant) || (item.numero ? `Révision ${item.numero}` : 'Révision'),
      status: item.statut,
      validFrom: item.date_publication || '',
    })),
    history: (payload.historique || []).map((item, index) => ({
      id: `${item.type}-${index}`,
      at: item.survenu_le,
      label: `${item.type}${item.detail ? ` · ${item.detail}` : ''}${item.auteur ? ` · ${item.auteur}` : ''}`,
    })),
    domaineEmploi: payload.domaine || '',
    status: payload.version?.statut || payload.statut,
    versionLabel: documentaryNumber(payload.identifiant),
  }
  const values = (payload.resultats || []).map((item) => ({
    id: item.id,
    nature: performanceGroup({ original: { libelle: item.libelle, methode: item.methode, norme: item.norme } }) ? 'performance' : 'caracteristique',
    label: item.libelle,
    value: restitutedValue(item),
    originalValue: restitutedValue(item),
    originalUnit: item.unite || '',
    conditions: formatConditions(item.conditions),
    method: [item.methode, item.norme].filter(Boolean).join(' · '),
    status: item.statut,
  }))
  return { product, values }
}
