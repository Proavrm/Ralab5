import { forwardRef, useCallback, useEffect, useImperativeHandle, useRef, useState } from 'react'
import PdfPageView from '@/components/implantation/PdfPageView'
import { centerTranslation, fitScale, nextZoom, zoomAtPoint, zoomPercent } from '@/lib/implantation/graphicView'

const GraphicViewport = forwardRef(function GraphicViewport({
  kind = 'empty',
  src = '',
  label = '',
  pageNumber = 1,
  onPageCount,
  markers = [],
  selectedMarkerId = '',
  onSelectMarker,
  tool = 'pan',
  fullscreenTarget = null,
  onState,
  layers = null,
  contentBounds = null,
  onLayerPointerDown,
  onLayerContentSize,
}, ref) {
  const containerRef = useRef(null)
  const viewRef = useRef({ scale: 1, x: 0, y: 0 })
  const naturalRef = useRef({ width: 0, height: 0 })
  const boundsRef = useRef(contentBounds)
  const assemblyMode = Array.isArray(layers)
  const assemblyActiveRef = useRef(false)
  const [view, setView] = useState(viewRef.current)
  const [natural, setNatural] = useState(naturalRef.current)
  const [ready, setReady] = useState(false)
  const [error, setError] = useState('')
  const [overview, setOverview] = useState(false)
  const [fullscreen, setFullscreen] = useState(false)
  const onStateRef = useRef(onState)
  onStateRef.current = onState
  boundsRef.current = contentBounds
  assemblyActiveRef.current = assemblyMode && layers.length > 0

  const applyView = useCallback((next) => {
    viewRef.current = next
    setView(next)
  }, [])

  const rememberNatural = useCallback((width, height) => {
    if (!width || !height) return
    naturalRef.current = { width, height }
    setNatural({ width, height })
    setReady(false)
  }, [])

  const fitBounds = useCallback((bounds) => {
    const container = containerRef.current
    if (!container || !bounds) return
    const contentWidth = bounds.maxX - bounds.minX
    const contentHeight = bounds.maxY - bounds.minY
    if (contentWidth <= 0 || contentHeight <= 0) return
    const scale = fitScale({
      containerWidth: container.clientWidth,
      containerHeight: container.clientHeight,
      contentWidth,
      contentHeight,
    })
    const centered = centerTranslation({
      containerWidth: container.clientWidth,
      containerHeight: container.clientHeight,
      contentWidth,
      contentHeight,
      scale,
    })
    applyView({
      scale,
      x: centered.x - bounds.minX * scale,
      y: centered.y - bounds.minY * scale,
    })
    setReady(true)
  }, [applyView])

  const fit = useCallback(() => {
    if (assemblyActiveRef.current) {
      fitBounds(boundsRef.current)
      return
    }
    const container = containerRef.current
    const content = naturalRef.current
    if (!container || !content.width || !content.height) return
    const scale = fitScale({
      containerWidth: container.clientWidth,
      containerHeight: container.clientHeight,
      contentWidth: content.width,
      contentHeight: content.height,
    })
    const centered = centerTranslation({
      containerWidth: container.clientWidth,
      containerHeight: container.clientHeight,
      contentWidth: content.width,
      contentHeight: content.height,
      scale,
    })
    applyView({ scale, ...centered })
    setReady(true)
  }, [applyView, fitBounds])

  useEffect(() => {
    if (assemblyMode) return undefined
    setError('')
    setReady(false)
    naturalRef.current = { width: 0, height: 0 }
    setNatural({ width: 0, height: 0 })
    return undefined
  }, [src, pageNumber, kind, assemblyMode])

  useEffect(() => {
    if (assemblyMode || !natural.width || !natural.height) return undefined
    fit()
    return undefined
  }, [natural.width, natural.height, src, pageNumber, fit, assemblyMode])

  useEffect(() => {
    onStateRef.current?.({
      zoomPercent: zoomPercent(view.scale),
      scale: view.scale,
      overview,
      fullscreen,
    })
  }, [view.scale, overview, fullscreen])

  useEffect(() => {
    const node = containerRef.current
    if (!node) return undefined
    function onWheel(event) {
      if (!assemblyActiveRef.current && !naturalRef.current.width) return
      event.preventDefault()
      const rect = node.getBoundingClientRect()
      const current = viewRef.current
      const next = zoomAtPoint({
        ...current,
        pointerX: event.clientX - rect.left,
        pointerY: event.clientY - rect.top,
        nextScale: nextZoom(current.scale, event.deltaY < 0 ? 1 : -1),
      })
      applyView(next)
    }
    node.addEventListener('wheel', onWheel, { passive: false })
    return () => node.removeEventListener('wheel', onWheel)
  }, [applyView])

  useEffect(() => {
    function onChange() {
      setFullscreen(document.fullscreenElement != null)
    }
    document.addEventListener('fullscreenchange', onChange)
    return () => document.removeEventListener('fullscreenchange', onChange)
  }, [])

  useImperativeHandle(ref, () => ({
    zoomIn() {
      const node = containerRef.current
      if (!node) return
      const current = viewRef.current
      applyView(zoomAtPoint({
        ...current,
        pointerX: node.clientWidth / 2,
        pointerY: node.clientHeight / 2,
        nextScale: nextZoom(current.scale, 1),
      }))
    },
    zoomOut() {
      const node = containerRef.current
      if (!node) return
      const current = viewRef.current
      applyView(zoomAtPoint({
        ...current,
        pointerX: node.clientWidth / 2,
        pointerY: node.clientHeight / 2,
        nextScale: nextZoom(current.scale, -1),
      }))
    },
    fit,
    fitBounds,
    showOverview() {
      setOverview(true)
    },
    toggleOverview() {
      setOverview((value) => !value)
    },
    async toggleFullscreen() {
      const target = fullscreenTarget?.current || containerRef.current
      if (!target) return
      if (document.fullscreenElement) {
        await document.exitFullscreen()
        return
      }
      await target.requestFullscreen()
    },
  }), [applyView, fit, fitBounds, fullscreenTarget])

  function onPointerDown(event) {
    if (tool !== 'pan' || event.button !== 0) return
    if (event.target.closest('[data-marker]')) return
    const start = { x: event.clientX, y: event.clientY, ox: viewRef.current.x, oy: viewRef.current.y }
    event.currentTarget.setPointerCapture(event.pointerId)
    function move(nextEvent) {
      applyView({
        ...viewRef.current,
        x: start.ox + (nextEvent.clientX - start.x),
        y: start.oy + (nextEvent.clientY - start.y),
      })
    }
    function up() {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
  }

  const markerScale = view.scale > 0 ? 1 / view.scale : 1
  const visible = natural.width
    ? {
      left: (-view.x / view.scale) / natural.width,
      top: (-view.y / view.scale) / natural.height,
      width: (containerRef.current?.clientWidth || 0) / view.scale / natural.width,
      height: (containerRef.current?.clientHeight || 0) / view.scale / natural.height,
    }
    : null
  const bounds = contentBounds
  const assemblyWindow = bounds && containerRef.current
    ? {
      left: ((-view.x / view.scale) - bounds.minX) / (bounds.maxX - bounds.minX),
      top: ((-view.y / view.scale) - bounds.minY) / (bounds.maxY - bounds.minY),
      width: ((containerRef.current.clientWidth || 0) / view.scale) / (bounds.maxX - bounds.minX),
      height: ((containerRef.current.clientHeight || 0) / view.scale) / (bounds.maxY - bounds.minY),
    }
    : null
  const showSingle = !assemblyMode && kind !== 'empty'
  const showAssembly = assemblyMode && layers.length > 0
  const cursor = tool === 'pan' ? 'cursor-grab' : tool === 'move' ? 'cursor-move' : 'cursor-default'

  return (
    <div
      ref={containerRef}
      className={`relative h-full min-h-0 overflow-hidden bg-[#e7edf5] ${cursor}`}
      onPointerDown={onPointerDown}
    >
      {!showSingle && !showAssembly ? (
        <p className="absolute inset-0 grid place-items-center px-6 text-center text-sm text-text-muted">
          {label || 'Aucun document à afficher.'}
        </p>
      ) : null}
      {error ? <p className="absolute left-3 top-3 z-10 rounded bg-white px-2 py-1 text-sm text-red-700">{error}</p> : null}
      {showSingle || showAssembly ? (
        <div
          className="absolute left-0 top-0"
          style={{
            transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale})`,
            transformOrigin: '0 0',
            opacity: ready ? 1 : 0,
          }}
        >
          {showSingle && kind === 'image' && src ? (
            <img
              src={src}
              alt=""
              draggable={false}
              className="block max-w-none select-none"
              onLoad={(event) => rememberNatural(event.currentTarget.naturalWidth, event.currentTarget.naturalHeight)}
              onError={() => setError('L’image n’a pas pu être affichée.')}
            />
          ) : null}
          {showSingle && kind === 'pdf' && src ? (
            <PdfPageView
              url={src}
              pageNumber={pageNumber}
              onPageCount={onPageCount}
              onError={setError}
              onRendered={({ width, height }) => rememberNatural(width, height)}
            />
          ) : null}
          {showSingle && kind === 'image' && markers.map((marker) => (
            <button
              key={marker.id}
              type="button"
              data-marker="true"
              title={marker.label}
              onClick={(event) => {
                event.stopPropagation()
                onSelectMarker?.(marker.id)
              }}
              className="absolute"
              style={{
                left: `${marker.x}%`,
                top: `${marker.y}%`,
                transform: `translate(-50%, -50%) scale(${markerScale})`,
              }}
            >
              <span className={`block h-3.5 w-3.5 rounded-full border-2 ${selectedMarkerId === marker.id ? 'border-nge-yellow bg-white' : 'border-white bg-nge'}`} />
              <span className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 whitespace-nowrap rounded bg-white/95 px-1 text-[11px] font-semibold text-nge shadow-sm">
                {marker.label}
              </span>
            </button>
          ))}
          {showAssembly ? layers.map((layer) => (
            <div
              key={layer.id}
              data-layer={layer.id}
              className="absolute left-0 top-0"
              style={{
                transform: layer.cssTransform,
                transformOrigin: '0 0',
                opacity: layer.opacity,
                zIndex: layer.order,
                outline: layer.selected ? '2px solid #ffcc00' : '1px solid transparent',
              }}
              onPointerDown={(event) => {
                if (tool === 'pan') return
                event.stopPropagation()
                onLayerPointerDown?.(layer.id, event)
              }}
            >
              {layer.kind === 'pdf' ? (
                <PdfPageView
                  url={layer.src}
                  pageNumber={layer.pageNumber || 1}
                  onError={setError}
                  onRendered={({ width, height }) => onLayerContentSize?.(layer.id, width, height)}
                />
              ) : (
                <img
                  src={layer.src}
                  alt=""
                  draggable={false}
                  className="block max-w-none select-none"
                  onLoad={(event) => onLayerContentSize?.(layer.id, event.currentTarget.naturalWidth, event.currentTarget.naturalHeight)}
                  onError={() => setError('L’image n’a pas pu être affichée.')}
                />
              )}
            </div>
          )) : null}
        </div>
      ) : null}
      {overview && !assemblyMode && kind === 'image' && src && visible ? (
        <button
          type="button"
          className="absolute bottom-3 right-3 z-10 h-24 w-40 overflow-hidden rounded border border-white bg-white shadow"
          onPointerDown={(event) => event.stopPropagation()}
          onClick={(event) => {
            const rect = event.currentTarget.getBoundingClientRect()
            const ratioX = (event.clientX - rect.left) / rect.width
            const ratioY = (event.clientY - rect.top) / rect.height
            const node = containerRef.current
            if (!node || !natural.width) return
            applyView({
              ...viewRef.current,
              x: node.clientWidth / 2 - ratioX * natural.width * viewRef.current.scale,
              y: node.clientHeight / 2 - ratioY * natural.height * viewRef.current.scale,
            })
          }}
          aria-label="Vue d’ensemble"
        >
          <img src={src} alt="" className="h-full w-full object-contain" />
          <span
            className="absolute border border-nge-yellow bg-nge-yellow/20"
            style={{
              left: `${Math.max(0, visible.left) * 100}%`,
              top: `${Math.max(0, visible.top) * 100}%`,
              width: `${Math.min(1, visible.width) * 100}%`,
              height: `${Math.min(1, visible.height) * 100}%`,
            }}
          />
        </button>
      ) : null}
      {overview && assemblyMode && bounds && assemblyWindow ? (
        <button
          type="button"
          className="absolute bottom-3 right-3 z-10 h-24 w-40 overflow-hidden rounded border border-white bg-white shadow"
          onPointerDown={(event) => event.stopPropagation()}
          onClick={(event) => {
            const rect = event.currentTarget.getBoundingClientRect()
            const ratioX = (event.clientX - rect.left) / rect.width
            const ratioY = (event.clientY - rect.top) / rect.height
            const node = containerRef.current
            if (!node) return
            const worldX = bounds.minX + ratioX * (bounds.maxX - bounds.minX)
            const worldY = bounds.minY + ratioY * (bounds.maxY - bounds.minY)
            applyView({
              ...viewRef.current,
              x: node.clientWidth / 2 - worldX * viewRef.current.scale,
              y: node.clientHeight / 2 - worldY * viewRef.current.scale,
            })
          }}
          aria-label="Vue d’ensemble de l’assemblage"
        >
          <span className="absolute inset-1 rounded-sm bg-[#e7edf5]" />
          <span
            className="absolute border border-nge-yellow bg-nge-yellow/20"
            style={{
              left: `${Math.max(0, assemblyWindow.left) * 100}%`,
              top: `${Math.max(0, assemblyWindow.top) * 100}%`,
              width: `${Math.min(1, assemblyWindow.width) * 100}%`,
              height: `${Math.min(1, assemblyWindow.height) * 100}%`,
            }}
          />
        </button>
      ) : null}
    </div>
  )
})

export default GraphicViewport
