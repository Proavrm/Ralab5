/**
 * Catalogues des rapports « dossier » (résumé / ensemble d’essais).
 * Impression / export PDF = page synthèse + annexes (un rapport par essai).
 */

export const DOSSIER_RAPPORTS = {
  TV: {
    code: 'TV',
    label: 'Terre végétale / substrat',
    summaryPath: '/rapports/tv/view',
    annexCodes: ['ID', 'TX', 'PH', 'MO', 'CA'],
    annexLabels: {
      ID: 'Identification GTR',
      TX: 'Texture / granulométrie pédologique',
      PH: 'pH',
      MO: 'Matière organique',
      CA: 'Calcaire actif',
    },
  },
}

export function getDossierRapportDef(code) {
  const key = String(code || '').trim().toUpperCase()
  return DOSSIER_RAPPORTS[key] || null
}

export function listDossierRapportCodes() {
  return Object.keys(DOSSIER_RAPPORTS)
}

export function isDossierRapportCode(code) {
  return Boolean(getDossierRapportDef(code))
}

export function getDossierAnnexCodes(code) {
  return getDossierRapportDef(code)?.annexCodes || []
}
