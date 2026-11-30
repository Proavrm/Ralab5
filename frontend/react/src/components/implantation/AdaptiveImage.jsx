import { useEffect, useRef, useState } from 'react'
import { getTokenFromStorage } from '@/services/api'
import { jpegSize, pngSize, previewCacheKey, previewPixelSize, sharedBitmap, sharedBlob } from '@/lib/implantation/rasterPreview'

export default function AdaptiveImage({
  src,
  viewScale = 1,
  geometryScale = 1,
  onNaturalSize,
  onError,
}) {
  const canvasRef = useRef(null)
  const blobRef = useRef(null)
  const naturalRef = useRef({ width: 0, height: 0 })
  const drawnWidth = useRef(0)
  const callbacks = useRef({})
  callbacks.current = { onNaturalSize, onError }
  const [natural, setNatural] = useState({ width: 0, height: 0 })

  useEffect(() => {
    let cancelled = false
    blobRef.current = null
    drawnWidth.current = 0
    naturalRef.current = { width: 0, height: 0 }
    setNatural({ width: 0, height: 0 })

    async function load() {
      const blob = await sharedBlob(src, async () => {
        const headers = {}
        const token = getTokenFromStorage()
        if (token) headers.Authorization = `Bearer ${token}`
        const response = await fetch(src, { headers, credentials: 'same-origin' })
        if (!response.ok) throw new Error('L’image n’a pas pu être affichée.')
        return response.blob()
      })
      if (cancelled) return
      const header = new Uint8Array(await blob.slice(0, 65536).arrayBuffer())
      const size = pngSize(header) || jpegSize(header)
      blobRef.current = blob
      if (size?.width && size?.height) {
        naturalRef.current = size
        setNatural(size)
        callbacks.current.onNaturalSize?.(size.width, size.height)
      }
      await paint(blob, src, viewScale, geometryScale)
    }

    load().catch((reason) => {
      if (!cancelled) callbacks.current.onError?.(reason?.message || 'L’image n’a pas pu être affichée.')
    })
    return () => {
      cancelled = true
    }
  }, [src])

  useEffect(() => {
    const blob = blobRef.current
    if (!blob || !naturalRef.current.width) return undefined
    const timer = setTimeout(() => {
      paint(blob, src, viewScale, geometryScale).catch(() => {})
    }, 160)
    return () => clearTimeout(timer)
  }, [viewScale, geometryScale, natural.width])

  async function paint(blob, source, scale, geometry) {
    const size = naturalRef.current
    const preview = size.width ? previewPixelSize(size.width, size.height, scale * geometry) : null
    if (preview && drawnWidth.current === preview.width) return
    const key = previewCacheKey(source, preview?.width || size.width)
    const bitmap = await sharedBitmap(key, () => createPreviewBitmap(blob, preview))
    if (!size.width && bitmap.width && bitmap.height) {
      const measured = { width: bitmap.width, height: bitmap.height }
      naturalRef.current = measured
      setNatural(measured)
      callbacks.current.onNaturalSize?.(measured.width, measured.height)
    }
    const canvas = canvasRef.current
    if (!canvas) return
    canvas.width = bitmap.width
    canvas.height = bitmap.height
    canvas.getContext('2d')?.drawImage(bitmap, 0, 0)
    drawnWidth.current = bitmap.width
  }

  return (
    <canvas
      ref={canvasRef}
      className="block max-w-none select-none"
      style={natural.width ? { width: natural.width, height: natural.height } : undefined}
    />
  )
}

async function createPreviewBitmap(blob, preview) {
  try {
    return await createImageBitmap(blob, preview?.width ? {
      resizeWidth: preview.width,
      resizeHeight: preview.height,
      resizeQuality: 'high',
    } : undefined)
  } catch {
    return createImageBitmap(blob)
  }
}
