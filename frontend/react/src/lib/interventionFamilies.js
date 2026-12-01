export const INTERVENTION_FAMILIES = [
  {
    value: 'Essais et contrôles terrain',
    description: 'Contrôles et essais réalisés sur site. Les méthodes se choisissent dans la fiche.',
  },
  {
    value: 'Prélèvements',
    description: 'Prise d’échantillons ou de carottes, sans choisir ici la méthode de laboratoire.',
  },
  {
    value: 'Visites et constats',
    description: 'Présence, constat, recontrôle, contre-visite, visite G3 ou réunion sur site.',
  },
  {
    value: 'Reconnaissances géotechniques',
    description: 'Sondages, descriptions et reconnaissances de terrain.',
  },
  {
    value: 'Suivi et assistance technique',
    description: 'Suivi d’exécution, assistance ou accompagnement technique.',
  },
  {
    value: 'Instrumentation et matériel',
    description: 'Pose, relève ou suivi d’un matériel sur site.',
  },
  {
    value: 'Relevés topographiques',
    description: 'Levés et relevés de géométrie, distincts des essais.',
  },
  {
    value: 'Autre intervention',
    description: 'Intervention qui ne relève d’aucune des familles précédentes.',
  },
]

export const VISIT_QUALIFICATIONS = [
  'Visite chantier',
  'Visite de constat',
  'Recontrôle',
  'Contre-visite',
  'Visite G3',
  'Réunion technique sur site',
]

export const DIMENSIONING_STUDY_TYPE = 'Note dimensionnement (Variante)'

export const INTERVENTION_FAMILY_VALUES = INTERVENTION_FAMILIES.map((item) => item.value)

const FAMILY_BY_CAMPAIGN_CODE = {
  ENR: 'Suivi et assistance technique',
  DE: 'Suivi et assistance technique',
  DF: 'Suivi et assistance technique',
  SC: 'Suivi et assistance technique',
  CFE: 'Suivi et assistance technique',
  PLT: 'Essais et contrôles terrain',
  PL: 'Essais et contrôles terrain',
  PDL: 'Essais et contrôles terrain',
  PLD: 'Essais et contrôles terrain',
  WES: 'Essais et contrôles terrain',
  CMP: 'Essais et contrôles terrain',
  DS: 'Essais et contrôles terrain',
  ETA: 'Essais et contrôles terrain',
  'EA-EAU': 'Essais et contrôles terrain',
  'EA-AIR': 'Essais et contrôles terrain',
  ECA: 'Essais et contrôles terrain',
  PER: 'Essais et contrôles terrain',
  'PO-PER': 'Essais et contrôles terrain',
  GEO: 'Reconnaissances géotechniques',
  PA: 'Reconnaissances géotechniques',
  SO: 'Reconnaissances géotechniques',
  'INF-FOR': 'Reconnaissances géotechniques',
  'INF-MAT': 'Reconnaissances géotechniques',
  TOPO: 'Relevés topographiques',
}

const FAMILY_BY_CAMPAIGN_LABEL = {
  'Suivi d’enrobés': 'Suivi et assistance technique',
  "Suivi d'enrobés": 'Suivi et assistance technique',
  'Contrôle de plateforme': 'Essais et contrôles terrain',
  'Contrôle de compactage': 'Essais et contrôles terrain',
  'Contrôle de réseaux / étanchéité': 'Essais et contrôles terrain',
  'Infiltration / perméabilité': 'Essais et contrôles terrain',
  'Reconnaissance géotechnique': 'Reconnaissances géotechniques',
  'Relevé topographique': 'Relevés topographiques',
}

const CAMPAIGN_CONTEXT = {
  ENR: { finalite: 'Contrôle de matériaux', materiau: 'Enrobé' },
  DE: { finalite: 'Contrôle de matériaux', materiau: 'Enrobé' },
  DF: { finalite: 'Contrôle de matériaux', materiau: 'Enrobé' },
  SC: { finalite: 'Contrôle de matériaux', materiau: 'Enrobé' },
  CFE: { finalite: 'Contrôle de matériaux', materiau: 'Enrobé' },
  PLT: { finalite: 'Contrôle de plateforme / portance', materiau: 'Plateforme' },
  PL: { finalite: 'Contrôle de plateforme / portance', materiau: 'Plateforme' },
  PDL: { finalite: 'Contrôle de plateforme / portance', materiau: 'Plateforme' },
  PLD: { finalite: 'Contrôle de plateforme / portance', materiau: 'Plateforme' },
  WES: { finalite: 'Contrôle de plateforme / portance', materiau: 'Plateforme' },
  CMP: { finalite: 'Contrôle de compactage', materiau: 'Matériau de terrassement' },
  DS: { finalite: 'Contrôle de compactage', materiau: 'Matériau de terrassement' },
  ETA: { finalite: 'Étanchéité', materiau: 'Réseau / canalisation' },
  'EA-EAU': { finalite: 'Étanchéité', materiau: 'Réseau / canalisation' },
  'EA-AIR': { finalite: 'Étanchéité', materiau: 'Réseau / canalisation' },
  ECA: { finalite: 'Étanchéité', materiau: 'Réseau / canalisation' },
  PER: { finalite: 'Percolation', materiau: 'Ouvrage' },
  'PO-PER': { finalite: 'Percolation', materiau: 'Ouvrage' },
  PA: { finalite: 'Diagnostic d’anomalie', materiau: 'Sol' },
  SO: { finalite: 'Diagnostic d’anomalie', materiau: 'Sol' },
  GEO: { finalite: 'Diagnostic d’anomalie', materiau: 'Sol' },
  'INF-FOR': { finalite: 'Infiltration / perméabilité', materiau: 'Sol' },
  'INF-MAT': { finalite: 'Infiltration / perméabilité', materiau: 'Sol' },
}

const CAMPAIGN_LABEL_CONTEXT = {
  'Suivi d’enrobés': CAMPAIGN_CONTEXT.ENR,
  "Suivi d'enrobés": CAMPAIGN_CONTEXT.ENR,
  'Contrôle de plateforme': CAMPAIGN_CONTEXT.PLT,
  'Contrôle de compactage': CAMPAIGN_CONTEXT.CMP,
  'Contrôle de réseaux / étanchéité': CAMPAIGN_CONTEXT.ETA,
  'Infiltration / perméabilité': CAMPAIGN_CONTEXT.PER,
  'Reconnaissance géotechnique': CAMPAIGN_CONTEXT.GEO,
}

const STORED_TYPE_FAMILY = {
  'Essai de plaque': 'Essais et contrôles terrain',
  'Diagnostic de chaussée': 'Essais et contrôles terrain',
  'Contrôle béton frais': 'Essais et contrôles terrain',
  'Contrôle de plateforme': 'Essais et contrôles terrain',
  'Contrôle de compactage': 'Essais et contrôles terrain',
  'Contrôle de réseaux / étanchéité': 'Essais et contrôles terrain',
  'Infiltration / perméabilité': 'Essais et contrôles terrain',
  'Controle DE gammadensimetre': 'Essais et contrôles terrain',
  'Contrôle densité enrobés': 'Essais et contrôles terrain',
  'Portances dynaplaque': 'Essais et contrôles terrain',
  'PMT import': 'Essais et contrôles terrain',
  'Macrotexture PMT': 'Essais et contrôles terrain',
  'Essais d’eau': 'Essais et contrôles terrain',
  "Essais d'eau": 'Essais et contrôles terrain',
  'Pénétromètres dynamiques': 'Essais et contrôles terrain',
  Prélèvement: 'Prélèvements',
  Carottage: 'Prélèvements',
  Sondage: 'Reconnaissances géotechniques',
  'Sondage carotté': 'Reconnaissances géotechniques',
  'Sondages à la pelle': 'Reconnaissances géotechniques',
  'Coupes de sondages': 'Reconnaissances géotechniques',
  'Campagne de description géotechnique': 'Reconnaissances géotechniques',
  'Reconnaissance géotechnique': 'Reconnaissances géotechniques',
  'Suivi d’enrobés': 'Suivi et assistance technique',
  "Suivi d'enrobés": 'Suivi et assistance technique',
  'Pose de matériel': 'Instrumentation et matériel',
  'Relevé de matériel': 'Instrumentation et matériel',
  'Relevé topographique': 'Relevés topographiques',
  Autre: 'Autre intervention',
  'Intervention urgente': 'Autre intervention',
}

export function campaignInterventionDefaults(campaign = {}) {
  const code = String(campaign?.code || '').trim().toUpperCase()
  const label = String(campaign?.label || '').trim()
  return CAMPAIGN_CONTEXT[code] || CAMPAIGN_LABEL_CONTEXT[label] || {}
}

export function familyForStoredType(value = '') {
  const normalized = String(value || '').trim()
  if (!normalized) return ''
  if (INTERVENTION_FAMILY_VALUES.includes(normalized)) return normalized
  if (VISIT_QUALIFICATIONS.includes(normalized)) return 'Visites et constats'
  if (normalized === DIMENSIONING_STUDY_TYPE || /note technique/i.test(normalized)) return ''
  return STORED_TYPE_FAMILY[normalized] || ''
}

export function suggestInterventionFamily({ campaign = null, storedType = '' } = {}) {
  const code = String(campaign?.code || '').trim().toUpperCase()
  const label = String(campaign?.label || '').trim()
  if (code && FAMILY_BY_CAMPAIGN_CODE[code]) return FAMILY_BY_CAMPAIGN_CODE[code]
  if (label && FAMILY_BY_CAMPAIGN_LABEL[label]) return FAMILY_BY_CAMPAIGN_LABEL[label]
  return familyForStoredType(storedType)
}

export function selectableInterventionTypes(currentValue = '') {
  const options = [
    ...INTERVENTION_FAMILY_VALUES,
    ...VISIT_QUALIFICATIONS,
    DIMENSIONING_STUDY_TYPE,
  ]
  const normalized = String(currentValue || '').trim()
  if (normalized && !options.includes(normalized)) return [normalized, ...options]
  return options
}
