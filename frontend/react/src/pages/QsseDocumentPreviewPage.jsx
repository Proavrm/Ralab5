import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { getDocument } from 'pdfjs-dist'
import { getTokenFromStorage } from '@/services/api'

let pdfEngineReady = null

function ensurePdfEngine() {
  if (globalThis.pdfjsWorker?.WorkerMessageHandler) return Promise.resolve()
  if (!pdfEngineReady) {
    pdfEngineReady = fetch('/pdf.worker.min.mjs').then(async (response) => {
      if (!response.ok) throw new Error('Le moteur PDF est indisponible.')
      const code = await response.text()
      const blob = new Blob([code], { type: 'text/javascript' })
      const url = URL.createObjectURL(blob)
      try {
        await import(/* @vite-ignore */ url)
      } finally {
        URL.revokeObjectURL(url)
      }
      if (!globalThis.pdfjsWorker?.WorkerMessageHandler) {
        throw new Error('Le moteur PDF est indisponible.')
      }
    })
  }
  return pdfEngineReady
}

function normalizePreviewSrc(value) {
  const raw = String(value || '').trim()
  if (!raw) return ''
  if (raw.startsWith('/api/storage/qsse/fnc/')) return raw
  if (raw.startsWith('/storage/qsse/fnc/')) return raw
  return ''
}

export default function QsseDocumentPreviewPage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const canvasRef = useRef(null)
  const documentRef = useRef(null)
  const [blobUrl, setBlobUrl] = useState('')
  const [pageCount, setPageCount] = useState(0)
  const [pageNumber, setPageNumber] = useState(1)
  const [byteLength, setByteLength] = useState(0)
  const [error, setError] = useState('')

  const previewSrc = useMemo(() => normalizePreviewSrc(searchParams.get('src')), [searchParams])
  const title = useMemo(() => String(searchParams.get('name') || 'Document QSSE').trim() || 'Document QSSE', [searchParams])

  useEffect(() => {
    let cancelled = false
    let objectUrl = ''
    async function load() {
      setBlobUrl('')
      setError('')
      setPageCount(0)
      setPageNumber(1)
      setByteLength(0)
      documentRef.current = null
      if (!previewSrc) return
      try {
        const headers = {}
        const token = getTokenFromStorage()
        if (token) headers.Authorization = `Bearer ${token}`
        const response = await fetch(previewSrc, { headers, credentials: 'same-origin' })
        if (!response.ok) throw new Error(`Document ${response.status}`)
        const bytes = await response.arrayBuffer()
        const head = new TextDecoder().decode(bytes.slice(0, 5))
        if (head !== '%PDF-') throw new Error('Le fichier reçu n’est pas un PDF.')
        objectUrl = URL.createObjectURL(new Blob([bytes], { type: 'application/pdf' }))
        await ensurePdfEngine()
        const loaded = await getDocument({ data: bytes.slice(0) }).promise
        if (cancelled) {
          URL.revokeObjectURL(objectUrl)
          await loaded.destroy()
          return
        }
        documentRef.current = loaded
        setBlobUrl(objectUrl)
        setByteLength(bytes.byteLength)
        setPageCount(loaded.numPages)
      } catch (err) {
        if (!cancelled) setError(err?.message || 'PDF indisponible')
      }
    }
    load()
    return () => {
      cancelled = true
      if (objectUrl) URL.revokeObjectURL(objectUrl)
      const loaded = documentRef.current
      documentRef.current = null
      if (loaded) loaded.destroy()
    }
  }, [previewSrc])

  useEffect(() => {
    const loaded = documentRef.current
    const canvas = canvasRef.current
    if (!loaded || !canvas || !pageCount) return undefined
    let cancelled = false
    const task = { current: null }
    async function paint() {
      const page = await loaded.getPage(pageNumber)
      if (cancelled) return
      const viewport = page.getViewport({ scale: 1.05 })
      const context = canvas.getContext('2d')
      canvas.width = viewport.width
      canvas.height = viewport.height
      task.current = page.render({ canvasContext: context, viewport })
      await task.current.promise
    }
    paint().catch((err) => {
      if (!cancelled) setError(err?.message || 'Page PDF illisible')
    })
    return () => {
      cancelled = true
      task.current?.cancel()
    }
  }, [pageCount, pageNumber])

  const status = pageCount
    ? `Page ${pageNumber} sur ${pageCount} · ${byteLength.toLocaleString('fr-FR')} octets`
    : ''

  return (
    <div className="flex h-full min-h-screen flex-col bg-[#f5f7fa] text-[#1f2630]">
      <div className="flex items-center justify-between gap-3 border-b border-[#d8dde6] bg-white px-5 py-4">
        <div className="min-w-0">
          <div className="text-[11px] font-black uppercase tracking-[0.08em] text-[#003275]">Visualisation PDF</div>
          <h1 className="truncate text-[18px] font-bold">{title}</h1>
          {status ? <p className="text-[12px] text-[#6f7681]">{status}</p> : null}
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            className="h-[34px] rounded-[6px] border border-[#d8dde6] bg-white px-3 text-[12px] font-bold text-[#1f2630] disabled:opacity-40"
            disabled={pageNumber <= 1}
            onClick={() => setPageNumber((current) => Math.max(1, current - 1))}
          >
            Page précédente
          </button>
          <button
            type="button"
            className="h-[34px] rounded-[6px] border border-[#d8dde6] bg-white px-3 text-[12px] font-bold text-[#1f2630] disabled:opacity-40"
            disabled={!pageCount || pageNumber >= pageCount}
            onClick={() => setPageNumber((current) => current + 1)}
          >
            Page suivante
          </button>
          <button
            type="button"
            className="h-[34px] rounded-[6px] border border-[#d8dde6] bg-white px-3 text-[12px] font-bold text-[#1f2630]"
            onClick={() => navigate(-1)}
          >
            Retour
          </button>
          {blobUrl ? (
            <a
              className="inline-flex h-[34px] items-center justify-center rounded-[6px] border border-[#003275] bg-[#003275] px-3 text-[12px] font-bold text-white no-underline"
              href={blobUrl}
              target="_blank"
              rel="noreferrer"
            >
              Ouvrir le PDF seul
            </a>
          ) : null}
        </div>
      </div>

      <div className="flex-1 p-5">
        {!previewSrc ? (
          <div className="flex h-full min-h-[320px] items-center justify-center rounded-[16px] border border-[#d8dde6] bg-white p-8 text-center text-[14px] text-[#6f7681]">
            URL de document invalide ou absente.
          </div>
        ) : error ? (
          <div className="flex h-full min-h-[320px] items-center justify-center rounded-[16px] border border-[#d8dde6] bg-white p-8 text-center text-[14px] text-[#6f7681]">
            {error}
          </div>
        ) : (
          <div className="flex min-h-[640px] justify-center overflow-auto rounded-[16px] border border-[#d8dde6] bg-white p-4 shadow-[0_18px_40px_rgba(31,38,48,0.08)]">
            <canvas ref={canvasRef} className="max-w-full bg-white" />
          </div>
        )}
      </div>
    </div>
  )
}
