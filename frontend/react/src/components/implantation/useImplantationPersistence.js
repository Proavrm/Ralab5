import { useEffect, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { createAssembly, createEditHistory, markPersisted } from '@/lib/implantation/assemblyModel'
import {
  AUTOSAVE_DELAY_MS,
  applySpatialResult,
  assemblyDocument,
  assemblyFromDocument,
  failureEvent,
  initialPersistence,
  persistenceReducer,
  shouldAutosave,
  statusText,
} from '@/lib/implantation/assemblyPersistence'
import {
  ImplantationRequestError,
  createAssemblage,
  describePublication,
  listAssemblages,
  openAssemblage,
  renameAssemblage,
  AFFAIRE_AVAILABILITY_KEY,
  cancelSpatialRecalage,
  publishAssemblage,
  saveAssemblage,
  saveAssemblageAs,
  validateSpatialOrigin,
  validateSpatialRecalage,
} from '@/services/implantationApi'

const STORAGE_KEY = 'ralab.implantation.assemblage'

function readStored(affaireUid) {
  try {
    const parsed = JSON.parse(sessionStorage.getItem(STORAGE_KEY) || '')
    if (String(parsed.affaireUid) !== String(affaireUid)) return null
    return parsed.id || null
  } catch {
    return null
  }
}

function remember(affaireUid, id) {
  if (!affaireUid || !id) {
    sessionStorage.removeItem(STORAGE_KEY)
    return
  }
  sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ affaireUid, id }))
}

export default function useImplantationPersistence({
  affaireUid,
  assemblyRef,
  setAssembly,
  setHistory,
  dirtyRef,
  dirty,
}) {
  const [persistence, setPersistence] = useState(initialPersistence)
  const [catalog, setCatalog] = useState([])
  const [catalogOpen, setCatalogOpen] = useState(false)
  const [notice, setNotice] = useState('')
  const persistenceRef = useRef(persistence)
  const flight = useRef(false)
  const rejectedSignature = useRef('')
  const queryClient = useQueryClient()
  function refreshAvailability() {
    void queryClient.invalidateQueries({ queryKey: AFFAIRE_AVAILABILITY_KEY })
  }
  const affaireRef = useRef(affaireUid)
  persistenceRef.current = persistence
  affaireRef.current = affaireUid

  function applyPersistence(next) {
    persistenceRef.current = next
    setPersistence(next)
  }

  function adopt(document) {
    const assembly = assemblyFromDocument(document)
    assemblyRef.current = assembly
    setAssembly(assembly)
    setHistory(createEditHistory(assembly))
    remember(affaireRef.current, document.id)
    applyPersistence({
      id: document.id,
      writeVersion: document.write_version,
      name: document.nom,
      status: 'saved',
      savedAt: document.saved_at,
      error: '',
      publications: Array.isArray(document.publications) ? document.publications : [],
      referentielId: document.referentiel_id ?? null,
      origineAValider: Boolean(document.origine_a_valider),
      divergences: document.divergences || [],
    })
    const reprise = (document.layers || []).some((layer) => layer.spatial?.statut === 'reprise')
    setNotice(reprise ? 'Positionnement spatial repris.' : (document.spatial_notices || [])[0] || '')
  }

  function fail(error) {
    const event = error instanceof ImplantationRequestError
      ? failureEvent(error.status, error.message)
      : failureEvent(0, 'Erreur réseau.')
    applyPersistence(persistenceReducer(persistenceRef.current, event))
    setNotice(event.message)
  }

  async function save(origin = 'manuel') {
    const meta = persistenceRef.current
    if (!meta.id || flight.current) return false
    if (origin === 'auto' && !dirtyRef.current) return false
    const sent = assemblyDocument(assemblyRef.current)
    flight.current = true
    applyPersistence({ ...meta, status: 'saving', error: '' })
    try {
      const result = await saveAssemblage(meta.id, {
        ...sent,
        nom: meta.name || sent.nom,
        write_version: meta.writeVersion,
        origine: origin,
      })
      const changed = JSON.stringify(assemblyDocument(assemblyRef.current)) !== JSON.stringify(sent)
      if (!changed) setHistory((history) => markPersisted(history, assemblyRef.current))
      applyPersistence({
        ...persistenceReducer(
          { ...persistenceRef.current, status: 'saving' },
          {
            type: 'saved',
            id: result.id,
            writeVersion: result.write_version,
            name: result.nom,
            savedAt: result.saved_at,
            dirty: changed,
          },
        ),
        origineAValider: Boolean(result.origine_a_valider),
        divergences: result.divergences || [],
      })
      if (result.spatial_notices?.length) setNotice(result.spatial_notices[0])
      else if (!(result.layers || []).some((layer) => layer.spatial?.statut === 'reprise')) setNotice('')
      const synced = applySpatialResult(assemblyRef.current, result)
      assemblyRef.current = synced
      setAssembly(synced)
      rejectedSignature.current = ''
      refreshAvailability()
      return true
    } catch (error) {
      if (error instanceof ImplantationRequestError && error.status === 422) {
        rejectedSignature.current = JSON.stringify(assemblyDocument(assemblyRef.current))
      }
      fail(error)
      return false
    } finally {
      flight.current = false
    }
  }

  async function createNamed(name, { blank = false } = {}) {
    if (!affaireUid || flight.current) return false
    const source = blank ? createAssembly() : assemblyRef.current
    flight.current = true
    applyPersistence({ ...persistenceRef.current, status: 'saving', error: '' })
    try {
      const result = await createAssemblage(affaireUid, { ...assemblyDocument(source), nom: name, origine: 'manuel' })
      adopt(result)
      refreshAvailability()
      return true
    } catch (error) {
      fail(error)
      return false
    } finally {
      flight.current = false
    }
  }

  async function publish(metadata) {
    const meta = persistenceRef.current
    if (!meta.id || flight.current || dirtyRef.current) return { ok: false, message: 'Enregistrez le brouillon avant de publier.' }
    flight.current = true
    applyPersistence({ ...meta, status: 'saving', error: '' })
    try {
      const result = await publishAssemblage(meta.id, metadata)
      adopt(result)
      const published = result.publication || {}
      setNotice(published.nom
        ? `${published.nom} · Rév. ${published.numero} publiée. Le brouillon reste modifiable.`
        : `Révision n° ${published.numero || ''} publiée. Le brouillon reste modifiable.`)
      return { ok: true }
    } catch (error) {
      fail(error)
      return { ok: false, message: error.message || 'La publication n’a pas abouti.' }
    } finally {
      flight.current = false
    }
  }

  async function namePublication(revisionId, metadata) {
    const meta = persistenceRef.current
    if (!meta.id || flight.current) return { ok: false, message: 'Publication indisponible.' }
    flight.current = true
    try {
      const result = await describePublication(revisionId, metadata)
      applyPersistence({
        ...persistenceRef.current,
        publications: (persistenceRef.current.publications || []).map((item) => (
          item.id === result.id ? { ...item, nom: result.nom, description: result.description } : item
        )),
      })
      setNotice(result.nom ? `${result.nom} enregistré.` : `Publiée n° ${result.numero}`)
      return { ok: true }
    } catch (error) {
      return { ok: false, message: error.message || 'Le nom n’a pas été enregistré.' }
    } finally {
      flight.current = false
    }
  }

  async function saveCurrentAs(name) {
    const meta = persistenceRef.current
    if (!meta.id || flight.current) return false
    const sent = assemblyDocument(assemblyRef.current)
    flight.current = true
    applyPersistence({ ...meta, status: 'saving', error: '' })
    try {
      const result = await saveAssemblageAs(meta.id, { ...sent, nom: name, origine: 'manuel' })
      adopt(result)
      refreshAvailability()
      return true
    } catch (error) {
      fail(error)
      return false
    } finally {
      flight.current = false
    }
  }

  async function runSpatial(action) {
    const meta = persistenceRef.current
    if (!meta.id || flight.current) return { ok: false, message: 'Assemblage indisponible.' }
    if (dirtyRef.current) {
      const saved = await save('manuel')
      if (!saved) return { ok: false, message: 'Enregistrement impossible.' }
    }
    flight.current = true
    try {
      const result = await action(persistenceRef.current.id)
      adopt(result)
      return { ok: true }
    } catch (error) {
      fail(error)
      return { ok: false, message: error.message || 'La transformation n’a pas été mise à jour.' }
    } finally {
      flight.current = false
    }
  }

  async function rename(name) {
    const meta = persistenceRef.current
    if (!meta.id || flight.current) return false
    flight.current = true
    applyPersistence({ ...meta, status: 'saving', error: '' })
    try {
      const result = await renameAssemblage(meta.id, { nom: name, write_version: meta.writeVersion })
      const nextAssembly = {
        ...assemblyRef.current,
        representation: { ...assemblyRef.current.representation, label: result.nom },
      }
      assemblyRef.current = nextAssembly
      setAssembly(nextAssembly)
      setHistory((history) => markPersisted(history, nextAssembly))
      applyPersistence({
        ...meta,
        name: result.nom,
        writeVersion: result.write_version,
        savedAt: result.saved_at,
        status: 'saved',
        error: '',
      })
      return true
    } catch (error) {
      fail(error)
      return false
    } finally {
      flight.current = false
    }
  }

  async function open(id) {
    if (flight.current) return false
    try {
      adopt(await openAssemblage(id))
      setCatalogOpen(false)
      return true
    } catch (error) {
      fail(error)
      return false
    }
  }

  async function refresh() {
    if (!affaireUid) return
    try {
      setCatalog(await listAssemblages(affaireUid))
      setCatalogOpen(true)
    } catch (error) {
      fail(error)
    }
  }

  const saveRef = useRef(save)
  saveRef.current = save

  useEffect(() => {
    let cancelled = false
    applyPersistence(initialPersistence())
    setCatalogOpen(false)
    if (!affaireUid) return undefined
    const stored = readStored(affaireUid)
    if (!stored) return undefined
    openAssemblage(stored).then((document) => {
      if (!cancelled) adopt(document)
    }).catch(() => {})
    return () => {
      cancelled = true
    }
  }, [affaireUid])

  const signature = JSON.stringify(assemblyDocument(assemblyRef.current))

  useEffect(() => {
    if (!shouldAutosave(persistence, dirty, { signature, rejectedSignature: rejectedSignature.current })) return undefined
    const timer = window.setTimeout(() => { void saveRef.current('auto') }, AUTOSAVE_DELAY_MS)
    return () => window.clearTimeout(timer)
  }, [dirty, persistence.id, persistence.status, persistence.writeVersion, signature])

  return {
    persistence,
    catalog,
    catalogOpen,
    setCatalogOpen,
    notice,
    statusLabel: statusText(persistence, dirty),
    save: () => save('manuel'),
    publish,
    validateOrigin: () => runSpatial(validateSpatialOrigin),
    validateRecalage: () => runSpatial(validateSpatialRecalage),
    cancelRecalage: () => runSpatial(cancelSpatialRecalage),
    namePublication,
    createNamed,
    saveCurrentAs,
    rename,
    open,
    refresh,
  }
}
