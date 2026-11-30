import { useEffect, useRef, useState } from 'react'
import { createAssembly, createEditHistory, markPersisted } from '@/lib/implantation/assemblyModel'
import {
  AUTOSAVE_DELAY_MS,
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
  listAssemblages,
  openAssemblage,
  renameAssemblage,
  saveAssemblage,
  saveAssemblageAs,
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
    })
    setNotice('')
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
      applyPersistence(persistenceReducer(
        { ...persistenceRef.current, status: 'saving' },
        {
          type: 'saved',
          id: result.id,
          writeVersion: result.write_version,
          name: result.nom,
          savedAt: result.saved_at,
          dirty: changed,
        },
      ))
      setNotice('')
      return true
    } catch (error) {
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
      return true
    } catch (error) {
      fail(error)
      return false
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
      return true
    } catch (error) {
      fail(error)
      return false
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

  useEffect(() => {
    if (!shouldAutosave(persistence, dirty)) return undefined
    const timer = window.setTimeout(() => { void saveRef.current('auto') }, AUTOSAVE_DELAY_MS)
    return () => window.clearTimeout(timer)
  }, [dirty, persistence.id, persistence.status, persistence.writeVersion])

  return {
    persistence,
    catalog,
    catalogOpen,
    setCatalogOpen,
    notice,
    statusLabel: statusText(persistence, dirty),
    save: () => save('manuel'),
    createNamed,
    saveCurrentAs,
    rename,
    open,
    refresh,
  }
}
