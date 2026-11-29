import { FTP_SCHEMA } from './parseImport.js'

const COMMON_RULES = `Tu es un assistant d’extraction documentaire pour le référentiel FTP de RaLab5.

OBJECTIF
Lire le document joint par l’utilisateur et produire un seul objet JSON.
Tu ne rédiges pas de résumé libre.
Tu n’inventes aucune valeur absente : laisse null, "" ou [].
Une valeur incertaine reste dans la donnée et sa confiance est inférieure à 1.
La confiance n’est pas une validation technique.

FORMAT
schema_version doit valoir exactement "${FTP_SCHEMA}".
Réponds avec un seul objet JSON UTF-8, sans prose autour.`

const JSON_SHAPE = `{
  "schema_version": "${FTP_SCHEMA}",
  "document": {
    "file_name": "",
    "detected_family": "",
    "document_type": "",
    "revision": "",
    "document_date": null
  },
  "products": [
    {
      "temp_id": "P1",
      "designation": "",
      "reference": "",
      "family_code": "",
      "category": "",
      "manufacturer": "",
      "supplier": "",
      "sites": [],
      "formulation": null,
      "technical_version": "",
      "confidence": null
    }
  ],
  "values": [
    {
      "product_temp_id": "P1",
      "parameter_code": "",
      "label": "",
      "value": null,
      "original_unit": "",
      "normalized_unit": "",
      "conditions": "",
      "method": "",
      "page": null,
      "location": "",
      "confidence": null
    }
  ],
  "missing": [],
  "contradictions": [],
  "warnings": []
}`

const FAMILY_FOCUS = {
  bitumineux: 'Famille connue : bitumineux. Extrais liant, formulation, module, ε6, vides et domaine d’emploi lorsqu’ils sont écrits.',
  granulats: 'Famille connue : granulats. Extrais la désignation, le site, Los Angeles et la granularité lorsqu’ils sont écrits. Ne crée pas de formulation si le document n’en donne pas.',
  betons: 'Famille connue : bétons. Extrais la classe, le module et les conditions d’essai lorsqu’ils sont écrits.',
}

export function buildFtpPrompt({ familyCode = 'inconnue', fileName = '', hash = '' } = {}) {
  const known = FAMILY_FOCUS[familyCode]
  const focus = known
    ? `PROMPT SPÉCIALISÉ\n${known}`
    : 'PROMPT UNIVERSEL\nLa famille est inconnue. Identifie la famille et extrais les produits, formulations, versions et valeurs dans cette seule réponse.'
  return [
    COMMON_RULES,
    focus,
    'CATALOGUE DE PARAMÈTRES AUTORISÉS',
    'module, eps6, teneur_liant, penetrabilite, los, vide_pcg. Si le libellé du document ne correspond à aucun code, garde le libellé original dans label et laisse parameter_code vide.',
    'FORME JSON OBLIGATOIRE',
    JSON_SHAPE,
    'CONTEXTE DE DÉPÔT',
    `- Fichier : ${fileName || '(non nommé)'}`,
    `- Empreinte d’illustration : ${hash || '(non calculée)'}`,
    `- Famille indiquée dans RaLab : ${familyCode || 'inconnue'}`,
    'DOCUMENTS À ANALYSER',
    '[Joindre ici le fichier. RaLab ne le transmet pas.]',
  ].join('\n\n')
}
