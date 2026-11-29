/** Jeu d'illustration du référentiel FTP. Aucune de ces fiches n'est une donnée de production. */

export const FTP_ILLUSTRATION = true

export const FAMILIES = [
  { code: 'bitumineux', label: 'Bitumineux' },
  { code: 'granulats', label: 'Granulats' },
  { code: 'betons', label: 'Bétons' },
  { code: 'inconnue', label: 'Famille inconnue' },
]

export const CATEGORIES = [
  { code: 'grave-bitume', label: 'Grave-bitume', familyCode: 'bitumineux' },
  { code: 'beton-bitumineux', label: 'Béton bitumineux', familyCode: 'bitumineux' },
  { code: 'liant', label: 'Liant', familyCode: 'bitumineux' },
  { code: 'gnt', label: 'GNT', familyCode: 'granulats' },
]

export const MANUFACTURERS = [
  { id: 'fab-val', name: 'Carrière du Val exemple' },
  { id: 'fab-raff', name: 'Raffinerie exemple' },
]

export const SITES = [
  { id: 'site-sv', manufacturerId: 'fab-val', name: 'Poste de Saint-Vulbas exemple' },
  { id: 'site-ly', manufacturerId: 'fab-val', name: 'Poste de Lyon exemple' },
  { id: 'site-raff', manufacturerId: 'fab-raff', name: 'Dépôt raffinerie exemple' },
]

export const SUPPLIERS = [
  { id: 'fou-rhone', name: 'Négoce Rhône exemple' },
  { id: 'fou-alpes', name: 'Négoce Alpes exemple' },
]

export const PARAMETERS = [
  { code: 'module', label: 'Module', unit: 'MPa', nature: 'performance', familyCodes: ['bitumineux', 'betons'] },
  { code: 'eps6', label: 'ε6', unit: 'µdef', nature: 'performance', familyCodes: ['bitumineux'] },
  { code: 'teneur_liant', label: 'Teneur en liant', unit: '%', nature: 'composition', familyCodes: ['bitumineux'] },
  { code: 'penetrabilite', label: 'Pénétrabilité', unit: '1/10 mm', nature: 'caracteristique', familyCodes: ['bitumineux'] },
  { code: 'los', label: 'Los Angeles', unit: '1', nature: 'caracteristique', familyCodes: ['granulats'] },
  { code: 'vide_pcg', label: 'Vides PCG', unit: '%', nature: 'performance', familyCodes: ['bitumineux'] },
]

export const INITIAL_PRODUCTS = [
  {
    id: 'prd-gb',
    designation: 'GB 0/14 exemple',
    reference: 'FTP-EX-014',
    familyCode: 'bitumineux',
    categoryCode: 'grave-bitume',
    manufacturerId: 'fab-val',
    supplierIds: ['fou-rhone'],
    siteIds: ['site-sv', 'site-ly'],
    status: 'publiee',
    domaineEmploi: 'Couches d’assise, trafic illustratif T2.',
    formulations: [
      { id: 'frm-f117', label: 'F117 exemple', siteIds: ['site-sv'] },
    ],
    versions: [
      { id: 'ver-gb-2024a', label: '2024-A', formulationId: 'frm-f117', status: 'publiee', validFrom: '2024-03-12' },
    ],
    composition: [
      { label: 'Granulats 0/14', value: '94,8 %' },
      { label: 'Bitume 35/50', value: '4,2 %' },
    ],
    history: [
      { id: 'hist-gb-1', at: '2024-03-12', label: 'Version 2024-A publiée depuis la révision C' },
      { id: 'hist-gb-2', at: '2026-01-08', label: 'Module corrigé de 10 500 à 11 000 MPa. Les utilisations antérieures conservent 10 500 MPa.' },
    ],
  },
  {
    id: 'prd-bbsg',
    designation: 'BBSG 0/10 exemple',
    reference: 'FTP-EX-010',
    familyCode: 'bitumineux',
    categoryCode: 'beton-bitumineux',
    manufacturerId: 'fab-val',
    supplierIds: ['fou-rhone', 'fou-alpes'],
    siteIds: ['site-ly'],
    status: 'a_verifier',
    domaineEmploi: 'Couche de roulement illustratif.',
    formulations: [
      { id: 'frm-bbsg', label: 'Formule B exemple', siteIds: ['site-ly'] },
    ],
    versions: [
      { id: 'ver-bbsg-2023b', label: '2023-B', formulationId: 'frm-bbsg', status: 'a_verifier', validFrom: '2023-11-02' },
    ],
    composition: [],
    history: [
      { id: 'hist-bbsg-1', at: '2026-02-02', label: 'Extraction collée, en attente de vérification' },
    ],
  },
  {
    id: 'prd-gnt',
    designation: 'GNT 0/31,5 exemple',
    reference: 'FTP-EX-031',
    familyCode: 'granulats',
    categoryCode: 'gnt',
    manufacturerId: 'fab-val',
    supplierIds: ['fou-alpes'],
    siteIds: ['site-sv'],
    status: 'publiee',
    domaineEmploi: 'Couche de forme illustratif.',
    formulations: [],
    versions: [
      { id: 'ver-gnt-2025a', label: '2025-A', formulationId: null, status: 'publiee', validFrom: '2025-01-15' },
    ],
    composition: [
      { label: 'Passant à 63 µm', value: '8 %' },
    ],
    history: [
      { id: 'hist-gnt-1', at: '2025-01-15', label: 'Version technique 2025-A, sans formulation' },
    ],
  },
]

export const INITIAL_VALUES = [
  {
    id: 'val-gb-module',
    productId: 'prd-gb',
    versionId: 'ver-gb-2024a',
    parameterCode: 'module',
    value: 11000,
    originalValue: '11 000',
    originalUnit: 'MPa',
    normalizedUnit: 'MPa',
    conditions: '15 °C, 10 Hz',
    method: 'NF EN 12697-26',
    page: 6,
    location: 'tableau des performances',
    documentId: 'doc-gb',
    status: 'publiee',
    confidence: 0.91,
  },
  {
    id: 'val-gb-eps6',
    productId: 'prd-gb',
    versionId: 'ver-gb-2024a',
    parameterCode: 'eps6',
    value: 100,
    originalValue: '100',
    originalUnit: 'µdef',
    normalizedUnit: 'µdef',
    conditions: '10 °C, 25 Hz',
    method: 'NF EN 12697-24',
    page: 7,
    location: 'ligne ε6',
    documentId: 'doc-gb',
    status: 'publiee',
    confidence: 0.88,
  },
  {
    id: 'val-gb-liant',
    productId: 'prd-gb',
    versionId: 'ver-gb-2024a',
    parameterCode: 'teneur_liant',
    value: 4.2,
    originalValue: '4,2',
    originalUnit: '%',
    normalizedUnit: '%',
    conditions: 'Formule F117 exemple',
    method: 'NF EN 12697-1',
    page: 3,
    location: 'composition',
    documentId: 'doc-gb',
    status: 'publiee',
    confidence: 0.95,
  },
  {
    id: 'val-bbsg-module-a',
    productId: 'prd-bbsg',
    versionId: 'ver-bbsg-2023b',
    parameterCode: 'module',
    value: 7200,
    originalValue: '7 200',
    originalUnit: 'MPa',
    normalizedUnit: 'MPa',
    conditions: '15 °C, 10 Hz',
    method: 'NF EN 12697-26',
    page: 4,
    location: 'tableau 2',
    documentId: 'doc-bbsg',
    status: 'a_verifier',
    confidence: 0.74,
  },
  {
    id: 'val-bbsg-module-b',
    productId: 'prd-bbsg',
    versionId: 'ver-bbsg-2023b',
    parameterCode: 'module',
    value: 9800,
    originalValue: '9 800',
    originalUnit: 'MPa',
    normalizedUnit: 'MPa',
    conditions: '15 °C, 10 Hz',
    method: 'NF EN 12697-26',
    page: 9,
    location: 'annexe',
    documentId: 'doc-bbsg',
    status: 'contredit',
    confidence: 0.41,
  },
  {
    id: 'val-gnt-los',
    productId: 'prd-gnt',
    versionId: 'ver-gnt-2025a',
    parameterCode: 'los',
    value: 22,
    originalValue: '22',
    originalUnit: '1',
    normalizedUnit: '1',
    conditions: 'fraction 10/14',
    method: 'NF EN 1097-2',
    page: 1,
    location: 'déclaration',
    documentId: 'doc-gnt',
    status: 'publiee',
    confidence: 0.8,
  },
]

export const INITIAL_USES = [
  {
    id: 'use-gb-1',
    productId: 'prd-gb',
    versionId: 'ver-gb-2024a',
    formulationId: 'frm-f117',
    label: 'Couche illustrée d’un dimensionnement',
    capturedAt: '2025-11-03',
    values: [{ parameterCode: 'module', value: '10 500', unit: 'MPa' }],
  },
]

export const INITIAL_DOCUMENTS = [
  {
    id: 'doc-gb',
    fileName: 'gb014-exemple-revc.pdf',
    hash: 'illustration-gb014',
    status: 'verifie',
    revision: 'C',
    documentDate: '2024-03-12',
    promptVersion: 'bitumineux-v1',
    familyCode: 'bitumineux',
    productIds: ['prd-gb'],
    excerpt: 'Page 6. Module à 15 °C et 10 Hz : 11 000 MPa. Page 7. ε6 : 100 µdef.',
    detected: [],
  },
  {
    id: 'doc-bbsg',
    fileName: 'bbsg010-exemple-revb.pdf',
    hash: 'illustration-bbsg',
    status: 'extrait',
    revision: 'B',
    documentDate: '2023-11-02',
    promptVersion: 'bitumineux-v1',
    familyCode: 'bitumineux',
    productIds: ['prd-bbsg'],
    excerpt: 'Page 4. Module 7 200 MPa. Page 9. Module 9 800 MPa. ε6 non indiqué.',
    detected: [],
  },
  {
    id: 'doc-gnt',
    fileName: 'gnt-exemple-dop.pdf',
    hash: 'illustration-gnt',
    status: 'verifie',
    revision: 'DoP',
    documentDate: '2025-01-15',
    promptVersion: 'granulats-v1',
    familyCode: 'granulats',
    productIds: ['prd-gnt'],
    excerpt: 'Page 1. Los Angeles : 22. Aucune formulation.',
    detected: [],
  },
  {
    id: 'doc-liant',
    fileName: 'liant-exemple.pdf',
    hash: 'illustration-liant',
    status: 'en_attente',
    revision: '',
    documentDate: '',
    promptVersion: '',
    familyCode: 'inconnue',
    productIds: [],
    excerpt: 'Fichier déposé. Empreinte connue. Extraction non commencée.',
    detected: [],
  },
  {
    id: 'doc-couple',
    fileName: 'couple-exemple.pdf',
    hash: 'illustration-couple',
    status: 'extrait',
    revision: 'A',
    documentDate: '2024-06-01',
    promptVersion: 'universel-v1',
    familyCode: 'bitumineux',
    productIds: [],
    excerpt: 'Le document décrit deux produits : un liant 35/50 et une émulsion illustratif.',
    detected: [
      {
        tempId: 'P1',
        designation: 'Bitume 35/50 exemple',
        reference: 'FTP-EX-3550',
        familyCode: 'bitumineux',
        categoryCode: 'liant',
        manufacturerName: 'Raffinerie exemple',
        formulationLabel: null,
        versionLabel: '2024-A',
        confidence: 0.66,
      },
      {
        tempId: 'P2',
        designation: 'Émulsion illustratif',
        reference: 'FTP-EX-EMU',
        familyCode: 'bitumineux',
        categoryCode: 'liant',
        manufacturerName: 'Raffinerie exemple',
        formulationLabel: null,
        versionLabel: '2024-A',
        confidence: 0.52,
      },
    ],
  },
]

export function parameterByCode(code) {
  return PARAMETERS.find((item) => item.code === code) || null
}

export function familyLabel(code) {
  return FAMILIES.find((item) => item.code === code)?.label || code || '—'
}

export function categoryLabel(code) {
  return CATEGORIES.find((item) => item.code === code)?.label || code || '—'
}

export function statusLabel(status) {
  const labels = {
    publiee: 'Publiée',
    a_verifier: 'À vérifier',
    en_attente: 'En attente',
    extrait: 'Extrait',
    verifie: 'Vérifié',
    contredit: 'Contredit',
    brouillon: 'Brouillon',
    absent: 'Absent',
  }
  return labels[status] || status || '—'
}
