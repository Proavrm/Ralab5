import { useEffect, useRef, useState } from 'react'
import { getDocument } from 'pdfjs-dist'
import Button from '@/components/ui/Button'
import Input from '@/components/ui/Input'
import { getTokenFromStorage } from '@/services/api'
import { WIDTH_KEY, fitScale, initialPaneWidth, zoomAround } from '@/lib/documents/viewerState'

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
    })
  }
  return pdfEngineReady
}

const MODES = [
  ['split', 'Côte à côte'],
  ['sheet', 'Fiche seule'],
  ['document', 'Document'],
]

export default function DocumentWorkspace({ url = '', fileName = 'document.pdf', focus = null, fill = false, initialFit = 'width', children }) {
  const [mode, setMode] = useState('split')
  const [width, setWidth] = useState(() => initialPaneWidth(
    globalThis.localStorage?.getItem(WIDTH_KEY),
    globalThis.innerWidth,
  ))
  const drag = useRef(null)

  function startResize(event) {
    drag.current = { x: event.clientX, width }
    function move(next) {
      if (!drag.current) return
      const view = window.innerWidth || 1280
      const raw = drag.current.width - (next.clientX - drag.current.x)
      const max = Math.max(360, Math.round(view * 0.72))
      setWidth(Math.min(max, Math.max(320, raw)))
    }
    function stop() {
      drag.current = null
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', stop)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', stop)
  }

  useEffect(() => {
    try {
      localStorage.setItem(WIDTH_KEY, String(width))
    } catch {
      /* préférence locale indisponible */
    }
  }, [width])

  return (
    <div className={fill ? 'flex h-full min-h-0 min-w-0 flex-1 flex-col overflow-hidden' : 'flex h-[calc(100dvh-4.5rem)] min-h-[36rem] min-w-0 flex-col overflow-hidden'}>
      {url ? (
        <div className="mb-2 flex flex-wrap items-center gap-2">
          {MODES.map(([id, label]) => (
            <Button key={id} size="sm" variant={mode === id ? 'primary' : undefined} onClick={() => setMode(id)}>{label}</Button>
          ))}
        </div>
      ) : null}
      <div className="flex min-h-0 min-w-0 flex-1 overflow-hidden">
        <div className={url && mode === 'document' ? 'hidden' : 'min-w-0 flex-1 overflow-x-hidden overflow-y-auto pr-2'}>
          {children}
        </div>
        {mode === 'split' && url ? (
          <button
            type="button"
            aria-label="Redimensionner le document"
            className="w-2 shrink-0 cursor-col-resize border-x border-[#dbe1ea] bg-[#f4f7fb]"
            onPointerDown={startResize}
          />
        ) : null}
        {url ? (
          <PdfViewer
            url={url}
            fileName={fileName}
            focus={focus}
            hidden={mode === 'sheet'}
            wide={mode === 'document'}
            width={width}
            initialFit={initialFit}
          />
        ) : null}
      </div>
    </div>
  )
}

function PdfViewer({ url, fileName, focus, hidden, wide, width, initialFit = 'width' }) {
  const scrollRef = useRef(null)
  const canvasRef = useRef(null)
  const documentRef = useRef(null)
  const scaleRef = useRef(1)
  const pendingScroll = useRef(null)
  const seenFocus = useRef(0)
  const scrolledFocus = useRef(0)
  const [page, setPage] = useState(1)
  const [pageCount, setPageCount] = useState(0)
  const [rotation, setRotation] = useState(0)
  const [fit, setFit] = useState(initialFit)
  const [customScale, setCustomScale] = useState(1)
  const [shownScale, setShownScale] = useState(1)
  const [zone, setZone] = useState(null)
  const [thumbnails, setThumbnails] = useState(false)
  const [query, setQuery] = useState('')
  const [matches, setMatches] = useState([])
  const [matchIndex, setMatchIndex] = useState(-1)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [renderTick, setRenderTick] = useState(0)

  useEffect(() => {
    let cancelled = false
    setError('')
    setNotice('')
    setPage(1)
    setPageCount(0)
    setMatches([])
    setMatchIndex(-1)
    async function load() {
      await ensurePdfEngine()
      const headers = {}
      const token = getTokenFromStorage()
      if (token && !String(url).startsWith('blob:')) headers.Authorization = `Bearer ${token}`
      const response = await fetch(url, { headers, credentials: 'same-origin' })
      if (!response.ok) throw new Error('Le document original est indisponible.')
      const bytes = await response.arrayBuffer()
      const loaded = await getDocument({ data: bytes }).promise
      if (cancelled) {
        await loaded.destroy()
        return
      }
      documentRef.current = loaded
      setPageCount(loaded.numPages)
      setRenderTick((value) => value + 1)
    }
    load().catch((reason) => {
      if (!cancelled) setError(reason?.message || 'Le document original est indisponible.')
    })
    return () => {
      cancelled = true
      const loaded = documentRef.current
      documentRef.current = null
      if (loaded) loaded.destroy()
    }
  }, [url])

  useEffect(() => {
    if (!focus?.token || focus.token === seenFocus.current) return
    seenFocus.current = focus.token
    if (focus.page) setPage(focus.page)
    setZone(focus.zone || null)
    if (!focus.zone) pendingScroll.current = { left: 0, top: 0 }
  }, [focus])

  useEffect(() => {
    const loaded = documentRef.current
    const canvas = canvasRef.current
    const scroller = scrollRef.current
    if (!loaded || !canvas || !scroller || hidden || !pageCount) return undefined
    let cancelled = false
    let task = null
    async function paint() {
      const current = await loaded.getPage(Math.min(Math.max(page, 1), loaded.numPages))
      if (cancelled) return
      const base = current.getViewport({ scale: 1, rotation })
      const scale = fit === 'custom'
        ? customScale
        : fitScale(fit, base, { width: Math.max(1, scroller.clientWidth - 16), height: Math.max(1, scroller.clientHeight - 16) })
      const viewport = current.getViewport({ scale, rotation })
      const context = canvas.getContext('2d')
      canvas.width = viewport.width
      canvas.height = viewport.height
      task = current.render({ canvasContext: context, viewport })
      await task.promise
      if (cancelled) return
      scaleRef.current = scale
      setShownScale(scale)
      const mark = zoneBox(viewport, zone)
      const overlay = canvas.parentElement?.querySelector('[data-zone]')
      if (overlay) {
        overlay.style.display = mark ? 'block' : 'none'
        if (mark) {
          overlay.style.left = `${mark.left}px`
          overlay.style.top = `${mark.top}px`
          overlay.style.width = `${mark.width}px`
          overlay.style.height = `${mark.height}px`
        }
      }
      if (pendingScroll.current) {
        scroller.scrollLeft = pendingScroll.current.left
        scroller.scrollTop = pendingScroll.current.top
        pendingScroll.current = null
      } else if (mark && focus?.token && focus.token !== scrolledFocus.current) {
        scroller.scrollLeft = Math.max(0, mark.left - 24)
        scroller.scrollTop = Math.max(0, mark.top - 24)
        scrolledFocus.current = focus.token
      }
    }
    paint().catch((reason) => {
      if (!cancelled && reason?.name !== 'RenderingCancelledException') setError(reason?.message || 'La page n’a pas pu être affichée.')
    })
    return () => {
      cancelled = true
      task?.cancel()
    }
  }, [page, pageCount, rotation, fit, customScale, zone, hidden, renderTick, focus?.token])

  useEffect(() => {
    const scroller = scrollRef.current
    if (!scroller || hidden || fit === 'custom') return undefined
    const lastBox = { width: scroller.clientWidth }
    const observer = new ResizeObserver(() => {
      const next = scroller.clientWidth
      if (Math.abs(next - lastBox.width) < 2) return
      lastBox.width = next
      setRenderTick((value) => value + 1)
    })
    observer.observe(scroller)
    return () => observer.disconnect()
  }, [fit, hidden])

  function zoom(direction) {
    const scroller = scrollRef.current
    if (!scroller) return
    const next = Math.min(4, Math.max(0.4, scaleRef.current * (direction > 0 ? 1.25 : 0.8)))
    pendingScroll.current = zoomAround({
      scale: scaleRef.current,
      scrollLeft: scroller.scrollLeft,
      scrollTop: scroller.scrollTop,
      clientWidth: scroller.clientWidth,
      clientHeight: scroller.clientHeight,
    }, next)
    setFit('custom')
    setCustomScale(next)
  }

  async function search(event) {
    event?.preventDefault()
    const needle = query.trim().toLowerCase()
    const loaded = documentRef.current
    if (!needle || !loaded) return
    const found = []
    for (let index = 1; index <= loaded.numPages; index += 1) {
      const current = await loaded.getPage(index)
      const text = await current.getTextContent()
      for (const item of text.items || []) {
        if (!String(item.str || '').toLowerCase().includes(needle)) continue
        const x = Number(item.transform?.[4])
        const y = Number(item.transform?.[5])
        const w = Number(item.width) || 0
        const h = Math.hypot(Number(item.transform?.[2]) || 0, Number(item.transform?.[3]) || 0) || 0
        found.push({
          page: index,
          zone: Number.isFinite(x) && Number.isFinite(y) && w > 0 && h > 0 ? [x, y, x + w, y + h] : null,
        })
      }
    }
    setMatches(found)
    setMatchIndex(found.length ? 0 : -1)
    setNotice(found.length ? `${found.length} occurrence(s).` : 'Aucune occurrence dans le texte du document.')
    if (found[0]) {
      setPage(found[0].page)
      setZone(found[0].zone)
    }
  }

  function showMatch(offset) {
    if (!matches.length) return
    const index = (matchIndex + offset + matches.length) % matches.length
    setMatchIndex(index)
    setPage(matches[index].page)
    setZone(matches[index].zone)
  }

  function openOriginal() {
    window.open(url, 'ralab5-document-original', 'popup,width=1040,height=1200')
  }

  return (
    <section
      className={hidden ? 'hidden' : 'flex min-h-0 min-w-0 shrink-0 flex-col overflow-hidden border border-[#dbe1ea] bg-[#eef2f6]'}
      style={wide ? { width: '100%' } : { width }}
      aria-label="Document original"
    >
      <div className="flex flex-wrap items-center gap-1 border-b border-[#dbe1ea] bg-white px-2 py-1.5">
        <Button size="sm" onClick={() => setFit('width')}>Largeur</Button>
        <Button size="sm" onClick={() => setFit('page')}>Page</Button>
        <Button size="sm" onClick={() => zoom(-1)} aria-label="Zoom arrière">−</Button>
        <span className="px-1 text-xs text-text-muted">{Math.round(shownScale * 100)} %</span>
        <Button size="sm" onClick={() => zoom(1)} aria-label="Zoom avant">+</Button>
        <Button size="sm" onClick={() => setPage((value) => Math.max(1, value - 1))} aria-label="Page précédente">‹</Button>
        <span className="text-xs">{page} / {pageCount || '—'}</span>
        <Button size="sm" onClick={() => setPage((value) => Math.min(pageCount || value, value + 1))} aria-label="Page suivante">›</Button>
        <Button size="sm" onClick={() => setRotation((value) => (value + 90) % 360)}>Tourner</Button>
        <Button size="sm" onClick={() => setThumbnails((value) => !value)}>{thumbnails ? 'Masquer les miniatures' : 'Miniatures'}</Button>
        <form className="flex items-center gap-1" onSubmit={search}>
          <Input className="w-36" aria-label="Rechercher dans le document" value={query} placeholder="Recherche" onChange={(event) => setQuery(event.target.value)} />
          <Button size="sm" type="submit">Chercher</Button>
        </form>
        {matches.length > 1 ? (
          <>
            <Button size="sm" onClick={() => showMatch(-1)}>Précédent</Button>
            <Button size="sm" onClick={() => showMatch(1)}>Suivant</Button>
          </>
        ) : null}
        <Button size="sm" onClick={openOriginal}>Fenêtre</Button>
        <a className="text-xs text-nge" href={url} download={fileName}>Télécharger</a>
      </div>
      {notice ? <p className="px-2 py-1 text-xs text-text-muted">{notice}</p> : null}
      {error ? <p className="px-2 py-1 text-xs text-red-700">{error}</p> : null}
      <div className="flex min-h-0 flex-1">
        {thumbnails ? <ThumbnailStrip documentRef={documentRef} pageCount={pageCount} page={page} onPick={setPage} /> : null}
        <div ref={scrollRef} className="min-h-0 min-w-0 flex-1 overflow-auto">
          <div className="relative m-2 inline-block bg-white shadow">
            <canvas ref={canvasRef} />
            <div data-zone className="pointer-events-none absolute border-2 border-[#c45500] bg-[#c45500]/10" style={{ display: 'none' }} />
          </div>
        </div>
      </div>
    </section>
  )
}

function zoneBox(viewport, zone) {
  if (!zone) return null
  const [x1, y1, x2, y2] = viewport.convertToViewportRectangle(zone)
  const left = Math.min(x1, x2)
  const top = Math.min(y1, y2)
  return { left, top, width: Math.abs(x2 - x1), height: Math.abs(y2 - y1) }
}

function ThumbnailStrip({ documentRef, pageCount, page, onPick }) {
  const host = useRef(null)
  useEffect(() => {
    const loaded = documentRef.current
    const node = host.current
    if (!loaded || !node || !pageCount) return undefined
    let cancelled = false
    node.replaceChildren()
    async function paint() {
      for (let index = 1; index <= loaded.numPages; index += 1) {
        if (cancelled) return
        const current = await loaded.getPage(index)
        const viewport = current.getViewport({ scale: 0.16 })
        const canvas = document.createElement('canvas')
        canvas.width = viewport.width
        canvas.height = viewport.height
        canvas.className = 'mb-2 block cursor-pointer border border-[#e5e9f0]'
        canvas.setAttribute('aria-label', `Miniature ${index}`)
        canvas.onclick = () => onPick(index)
        node.appendChild(canvas)
        await current.render({ canvasContext: canvas.getContext('2d'), viewport }).promise
      }
    }
    paint().catch(() => {})
    return () => { cancelled = true }
  }, [documentRef, pageCount, onPick])
  return <div ref={host} className="w-28 shrink-0 overflow-y-auto border-r border-[#dbe1ea] bg-white p-2" />
}
