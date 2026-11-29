import { useEffect, useRef, useState } from 'react'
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
    })
  }
  return pdfEngineReady
}

export default function PdfPageView({ url, pageNumber = 1, onPageCount, onError, onRendered }) {
  const [canvas, setCanvas] = useState(null)
  const callbacks = useRef({})
  callbacks.current = { onPageCount, onError, onRendered }

  useEffect(() => {
    let cancelled = false
    if (!url || !canvas) return undefined

    async function load() {
      callbacks.current.onError?.('')
      await ensurePdfEngine()
      const headers = {}
      const token = getTokenFromStorage()
      if (token) headers.Authorization = `Bearer ${token}`
      const response = await fetch(url, { headers, credentials: 'same-origin' })
      if (!response.ok) throw new Error('La page PDF n’a pas pu être lue.')
      const pdf = await getDocument({ data: await response.arrayBuffer() }).promise
      if (cancelled) return
      callbacks.current.onPageCount?.(pdf.numPages)
      const safePage = Math.min(Math.max(pageNumber, 1), pdf.numPages)
      const page = await pdf.getPage(safePage)
      const base = page.getViewport({ scale: 1 })
      const scale = Math.min(1.5, 1400 / base.width)
      const viewport = page.getViewport({ scale })
      const context = canvas.getContext('2d')
      canvas.width = viewport.width
      canvas.height = viewport.height
      await page.render({ canvasContext: context, viewport }).promise
      if (!cancelled) callbacks.current.onRendered?.({ width: viewport.width, height: viewport.height })
    }

    load().catch((reason) => {
      if (!cancelled) callbacks.current.onError?.(reason?.message || 'Lecture PDF impossible.')
    })
    return () => {
      cancelled = true
    }
  }, [url, canvas, pageNumber])

  return <canvas ref={setCanvas} className="block max-w-none bg-white" />
}
