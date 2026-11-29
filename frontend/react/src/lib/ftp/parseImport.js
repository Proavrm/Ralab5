export const FTP_SCHEMA = 'ralab5.ftp.import.v1'

function extractJson(rawText) {
  const text = String(rawText || '').trim()
  if (!text) {
    throw new Error('Collez le JSON produit par Copilot.')
  }
  const fenced = text.match(/```(?:json)?\s*([\s\S]*?)```/i)
  const source = fenced ? fenced[1].trim() : text
  const start = source.indexOf('{')
  const end = source.lastIndexOf('}')
  if (start < 0 || end <= start) {
    throw new Error('Le collage ne contient pas un objet JSON.')
  }
  try {
    return JSON.parse(source.slice(start, end + 1))
  } catch {
    throw new Error('JSON invalide. Vérifiez le collage avant de continuer.')
  }
}

function asList(value) {
  return Array.isArray(value) ? value : []
}

export function parseFtpImport(rawText) {
  const data = extractJson(rawText)
  const schema = String(data?.schema_version || '')
  if (schema !== FTP_SCHEMA) {
    throw new Error(`Schéma attendu : ${FTP_SCHEMA}. Reçu : ${schema || 'aucun'}.`)
  }
  const products = asList(data.products).map((item, index) => ({
    tempId: String(item?.temp_id || `P${index + 1}`),
    designation: String(item?.designation || '').trim(),
    reference: String(item?.reference || '').trim(),
    familyCode: String(item?.family_code || data?.document?.detected_family || '').trim(),
    categoryCode: String(item?.category || '').trim(),
    manufacturerName: String(item?.manufacturer || '').trim(),
    supplierName: String(item?.supplier || '').trim(),
    sites: asList(item?.sites).map((site) => String(site || '').trim()).filter(Boolean),
    formulationLabel: item?.formulation ? String(item.formulation).trim() : null,
    versionLabel: String(item?.technical_version || '').trim(),
    confidence: item?.confidence == null || item.confidence === '' ? null : Number(item.confidence),
  })).filter((item) => item.designation)
  const values = asList(data.values).map((item) => ({
    productTempId: String(item?.product_temp_id || ''),
    parameterCode: String(item?.parameter_code || '').trim(),
    label: String(item?.label || '').trim(),
    value: item?.value == null || item.value === '' ? null : item.value,
    originalUnit: String(item?.original_unit || '').trim(),
    normalizedUnit: String(item?.normalized_unit || item?.original_unit || '').trim(),
    conditions: String(item?.conditions || '').trim(),
    method: String(item?.method || '').trim(),
    page: item?.page == null || item.page === '' ? null : item.page,
    location: String(item?.location || '').trim(),
    confidence: item?.confidence == null || item.confidence === '' ? null : Number(item.confidence),
    status: item?.value == null || item.value === '' ? 'absent' : 'a_verifier',
  }))
  return {
    schema,
    document: {
      fileName: String(data?.document?.file_name || '').trim(),
      detectedFamily: String(data?.document?.detected_family || '').trim(),
      documentType: String(data?.document?.document_type || '').trim(),
      revision: String(data?.document?.revision || '').trim(),
      documentDate: data?.document?.document_date || '',
    },
    products,
    values,
    missing: asList(data.missing).map((item) => String(item || '').trim()).filter(Boolean),
    contradictions: asList(data.contradictions),
    warnings: asList(data.warnings).map((item) => String(item || '').trim()).filter(Boolean),
  }
}

export const ILLUSTRATION_PASTE = `{
  "schema_version": "ralab5.ftp.import.v1",
  "document": {
    "file_name": "liant-exemple.pdf",
    "detected_family": "bitumineux",
    "document_type": "FTP",
    "revision": "A",
    "document_date": "2024-06-01"
  },
  "products": [
    {
      "temp_id": "P1",
      "designation": "Bitume 35/50 exemple",
      "reference": "FTP-EX-3550",
      "family_code": "bitumineux",
      "category": "liant",
      "manufacturer": "Raffinerie exemple",
      "supplier": "Négoce Rhône exemple",
      "sites": ["Dépôt raffinerie exemple"],
      "formulation": null,
      "technical_version": "2024-A",
      "confidence": 0.66
    }
  ],
  "values": [
    {
      "product_temp_id": "P1",
      "parameter_code": "penetrabilite",
      "label": "Pénétrabilité",
      "value": 42,
      "original_unit": "1/10 mm",
      "normalized_unit": "1/10 mm",
      "conditions": "25 °C",
      "method": "EN 1426",
      "page": 2,
      "location": "tableau 1",
      "confidence": 0.62
    },
    {
      "product_temp_id": "P1",
      "parameter_code": "module",
      "label": "Module",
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
  "missing": ["module"],
  "contradictions": [],
  "warnings": ["Jeu d'illustration. La confiance ne valide pas la valeur."]
}`

export function illustrationPasteFor(fileName) {
  const data = JSON.parse(ILLUSTRATION_PASTE)
  if (fileName) data.document.file_name = fileName
  return JSON.stringify(data, null, 2)
}
