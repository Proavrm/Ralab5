import { createContext, useContext, useMemo, useState } from 'react'
import {
  INITIAL_DOCUMENTS,
  INITIAL_PRODUCTS,
  INITIAL_USES,
  INITIAL_VALUES,
  MANUFACTURERS,
  SITES,
  SUPPLIERS,
} from '@/lib/ftp/demoData'

const FtpDemoContext = createContext(null)

const KNOWN_HASHES = {
  'gb014-exemple-revc.pdf': 'illustration-gb014',
  'bbsg010-exemple-revb.pdf': 'illustration-bbsg',
  'gnt-exemple-dop.pdf': 'illustration-gnt',
  'liant-exemple.pdf': 'illustration-liant',
  'couple-exemple.pdf': 'illustration-couple',
}

export function illustrationHash(fileName) {
  const key = String(fileName || '').trim().toLowerCase()
  if (KNOWN_HASHES[key]) return KNOWN_HASHES[key]
  const slug = key.replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 48)
  return `illustration-${slug || 'fichier'}`
}

function nextId(prefix) {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`
}

export function FtpDemoProvider({ children }) {
  const [products, setProducts] = useState(INITIAL_PRODUCTS)
  const [values, setValues] = useState(INITIAL_VALUES)
  const [documents, setDocuments] = useState(INITIAL_DOCUMENTS)
  const [uses] = useState(INITIAL_USES)
  const [manufacturers, setManufacturers] = useState(MANUFACTURERS)
  const [suppliers, setSuppliers] = useState(SUPPLIERS)
  const [sites, setSites] = useState(SITES)

  const api = useMemo(() => {
    function findDocumentByHash(hash) {
      return documents.find((item) => item.hash === hash) || null
    }

    function registerDeposit({ fileName, familyCode }) {
      const hash = illustrationHash(fileName)
      const known = documents.find((item) => item.hash === hash)
      if (known) return { document: known, created: false }
      const document = {
        id: nextId('doc'),
        fileName,
        hash,
        status: 'en_attente',
        revision: '',
        documentDate: '',
        promptVersion: '',
        familyCode: familyCode || 'inconnue',
        productIds: [],
        excerpt: 'Fichier d’illustration reçu dans cette session. Aucun fichier n’est enregistré sur le disque.',
        detected: [],
      }
      setDocuments((current) => [document, ...current])
      return { document, created: true }
    }

    function integrateParsed({ documentId, parsed, selectedTempIds }) {
      const selected = new Set(selectedTempIds)
      const chosen = parsed.products.filter((item) => selected.has(item.tempId))
      const created = []
      const nextValues = []
      chosen.forEach((item) => {
        const productId = nextId('prd')
        const versionId = nextId('ver')
        const formulationId = item.formulationLabel ? nextId('frm') : null
        const product = {
          id: productId,
          designation: item.designation,
          reference: item.reference || 'FTP-EX-NOUV',
          familyCode: item.familyCode || parsed.document.detectedFamily || 'bitumineux',
          categoryCode: item.categoryCode || 'liant',
          manufacturerId: '',
          manufacturerName: item.manufacturerName,
          supplierIds: [],
          supplierName: item.supplierName,
          siteIds: [],
          siteNames: item.sites,
          status: 'a_verifier',
          domaineEmploi: '',
          formulations: formulationId ? [{ id: formulationId, label: item.formulationLabel, siteIds: [] }] : [],
          versions: [{
            id: versionId,
            label: item.versionLabel || 'Illustration',
            formulationId,
            status: 'a_verifier',
            validFrom: parsed.document.documentDate || '',
          }],
          composition: [],
          history: [{ id: nextId('hist'), at: 'session', label: 'Intégré depuis un collage d’illustration' }],
          documentIds: [documentId],
        }
        created.push(product)
        parsed.values
          .filter((value) => value.productTempId === item.tempId)
          .forEach((value) => {
            nextValues.push({
              id: nextId('val'),
              productId,
              versionId,
              parameterCode: value.parameterCode,
              label: value.label,
              value: value.value,
              originalValue: value.value == null ? '' : String(value.value),
              originalUnit: value.originalUnit,
              normalizedUnit: value.normalizedUnit,
              conditions: value.conditions,
              method: value.method,
              page: value.page,
              location: value.location,
              documentId,
              status: value.status,
              confidence: value.confidence,
            })
          })
      })
      setProducts((current) => [...created, ...current])
      setValues((current) => [...nextValues, ...current])
      setDocuments((current) => current.map((item) => (
        item.id === documentId
          ? {
              ...item,
              status: 'extrait',
              familyCode: parsed.document.detectedFamily || item.familyCode,
              revision: parsed.document.revision || item.revision,
              promptVersion: item.familyCode && item.familyCode !== 'inconnue' ? `${item.familyCode}-v1` : 'universel-v1',
              productIds: [...item.productIds, ...created.map((product) => product.id)],
              detected: parsed.products,
            }
          : item
      )))
      return { products: created, values: nextValues }
    }

    function integrateDetected({ documentId, tempIds }) {
      const document = documents.find((item) => item.id === documentId)
      if (!document) return []
      const selected = new Set(tempIds)
      const parsed = {
        document: {
          detectedFamily: document.familyCode,
          documentDate: document.documentDate,
          revision: document.revision,
        },
        products: document.detected.filter((item) => selected.has(item.tempId)),
        values: [],
      }
      return integrateParsed({ documentId, parsed, selectedTempIds: [...selected] })
    }

    function correctValue(valueId, patch) {
      setValues((current) => current.map((item) => (
        item.id === valueId ? { ...item, ...patch, status: patch.status || 'a_verifier' } : item
      )))
      const value = values.find((item) => item.id === valueId)
      if (!value) return
      setProducts((current) => current.map((product) => (
        product.id === value.productId
          ? {
              ...product,
              history: [
                { id: nextId('hist'), at: 'session', label: 'Correction humaine. Le document original et les utilisations déjà capturées restent inchangés.' },
                ...product.history,
              ],
            }
          : product
      )))
    }

    function validateProduct(productId) {
      const blocking = values.some((item) => item.productId === productId && item.status === 'contredit')
      if (blocking) return { ok: false, message: 'Une contradiction reste à trancher avant la publication.' }
      setProducts((current) => current.map((product) => (
        product.id === productId
          ? {
              ...product,
              status: 'publiee',
              versions: product.versions.map((version) => ({ ...version, status: 'publiee' })),
              history: [
                { id: nextId('hist'), at: 'session', label: 'Version publiée dans la session d’illustration' },
                ...product.history,
              ],
            }
          : product
      )))
      setValues((current) => current.map((item) => (
        item.productId === productId && item.status === 'a_verifier'
          ? { ...item, status: 'publiee' }
          : item
      )))
      setDocuments((current) => current.map((item) => (
        item.productIds.includes(productId) ? { ...item, status: 'verifie' } : item
      )))
      return { ok: true, message: 'Version publiée dans cette session.' }
    }

    function addManualProduct(draft) {
      const product = {
        id: nextId('prd'),
        designation: draft.designation,
        reference: draft.reference,
        familyCode: draft.familyCode,
        categoryCode: draft.categoryCode,
        manufacturerId: draft.manufacturerId,
        supplierIds: draft.supplierId ? [draft.supplierId] : [],
        siteIds: draft.siteId ? [draft.siteId] : [],
        status: 'brouillon',
        domaineEmploi: '',
        formulations: [],
        versions: [{
          id: nextId('ver'),
          label: 'Brouillon',
          formulationId: null,
          status: 'brouillon',
          validFrom: '',
        }],
        composition: [],
        history: [{ id: nextId('hist'), at: 'session', label: 'Ajout manuel d’illustration' }],
        documentIds: [],
      }
      setProducts((current) => [product, ...current])
      return product
    }

    function addActor(kind, name) {
      const label = String(name || '').trim()
      if (!label) return null
      if (kind === 'manufacturer') {
        const actor = { id: nextId('fab'), name: label }
        setManufacturers((current) => [...current, actor])
        return actor
      }
      if (kind === 'supplier') {
        const actor = { id: nextId('fou'), name: label }
        setSuppliers((current) => [...current, actor])
        return actor
      }
      const actor = { id: nextId('site'), manufacturerId: '', name: label }
      setSites((current) => [...current, actor])
      return actor
    }

    function capture(productId, versionId, formulationId) {
      return values
        .filter((item) => item.productId === productId && (!versionId || item.versionId === versionId))
        .map((item) => ({
          parameterCode: item.parameterCode,
          value: item.value,
          unit: item.normalizedUnit,
          status: item.status,
          documentId: item.documentId,
          page: item.page,
        }))
    }

    return {
      products,
      values,
      documents,
      uses,
      manufacturers,
      suppliers,
      sites,
      findDocumentByHash,
      registerDeposit,
      integrateParsed,
      integrateDetected,
      correctValue,
      validateProduct,
      addManualProduct,
      addActor,
      capture,
    }
  }, [documents, manufacturers, products, sites, suppliers, uses, values])

  return <FtpDemoContext.Provider value={api}>{children}</FtpDemoContext.Provider>
}

export function useFtpDemo() {
  const value = useContext(FtpDemoContext)
  if (!value) {
    throw new Error('Le référentiel FTP d’illustration n’est pas disponible.')
  }
  return value
}
