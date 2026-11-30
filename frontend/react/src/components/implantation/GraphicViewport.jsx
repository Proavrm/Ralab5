import { forwardRef, useCallback, useEffect, useImperativeHandle, useRef, useState } from 'react'
import AdaptiveImage from '@/components/implantation/AdaptiveImage'
import PdfPageView from '@/components/implantation/PdfPageView'
import { clampCrop, screenToLocal } from '@/lib/implantation/assemblyModel'
import { centerTranslation, fitScale, nextZoom, scaleBarLength, zoomAtPoint, zoomPercent } from '@/lib/implantation/graphicView'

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
  cropLayerId = '',
  cropRect = null,
  onCropRect,
  measures = [],
  metricFactor = null,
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

  function localPoint(event, matrix) {
    const node = containerRef.current
    if (!node || !matrix) return null
    const rect = node.getBoundingClientRect()
    return screenToLocal({
      clientX: event.clientX,
      clientY: event.clientY,
      containerLeft: rect.left,
      containerTop: rect.top,
      view: viewRef.current,
      matrix,
    })
  }

  function beginCrop(event, layer) {
    const local = localPoint(event, layer.matrix)
    if (!local || !layer.contentWidth || !layer.contentHeight) return
    const current = cropRect || { x: 0, y: 0, width: layer.contentWidth, height: layer.contentHeight }
    const handle = event.target?.dataset?.handle || (pointInRect(current, local) ? 'move' : 'new')
    const origin = { x: local.x, y: local.y }
    const start = { ...current }
    function move(nextEvent) {
      const point = localPoint(nextEvent, layer.matrix)
      if (!point) return
      let next = start
      if (handle === 'new') next = rectFromPoints(origin, point)
      else if (handle === 'move') {
        next = { ...start, x: start.x + point.x - origin.x, y: start.y + point.y - origin.y }
      } else next = resizeRect(start, handle, point)
      onCropRect?.(clampCrop(next, layer.contentWidth, layer.contentHeight))
    }
    function up() {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
  }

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
          {showAssembly ? layers.map((layer) => {
            const activeCrop = layer.id === cropLayerId && cropRect ? cropRect : layer.crop
            const cropVisible = activeCrop && layer.contentWidth && layer.contentHeight
              && (activeCrop.x > 0 || activeCrop.y > 0 || activeCrop.width < layer.contentWidth || activeCrop.height < layer.contentHeight)
            return (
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
                if (tool === 'crop' && layer.id === cropLayerId && layer.matrix) {
                  beginCrop(event, layer)
                  return
                }
                onLayerPointerDown?.(layer.id, event, layer.matrix ? localPoint(event, layer.matrix) : null)
              }}
            >
              <div
                style={cropVisible ? {
                  clipPath: `inset(${activeCrop.y}px ${layer.contentWidth - activeCrop.x - activeCrop.width}px ${layer.contentHeight - activeCrop.y - activeCrop.height}px ${activeCrop.x}px)`,
                } : undefined}
              >
                {layer.sourceUnavailable ? (
                  <div className="flex h-24 w-64 items-center bg-white/90 px-3 text-[12px] text-red-800">
                    Document source indisponible. Le calque est conservé.
                  </div>
                ) : layer.kind === 'pdf' ? (
                  <PdfPageView
                    url={layer.src}
                    pageNumber={layer.pageNumber || 1}
                    onError={setError}
                    onRendered={({ width, height }) => onLayerContentSize?.(layer.id, width, height)}
                  />
                ) : (
                  <AdaptiveImage
                    src={layer.src}
                    viewScale={view.scale}
                    geometryScale={layer.geometryScale || 1}
                    onNaturalSize={(width, height) => onLayerContentSize?.(layer.id, width, height)}
                    onError={() => setError('L’image n’a pas pu être affichée.')}
                  />
                )}
              </div>
              {tool === 'crop' && layer.id === cropLayerId && activeCrop ? (
                <CropFrame rect={activeCrop} viewScale={view.scale} geometryScale={layer.geometryScale || 1} />
              ) : null}
              {(layer.guides || []).map((guide) => (
                <span
                  key={`${guide.id}-${guide.tone}`}
                  className="pointer-events-none absolute rounded-full border-2"
                  style={{
                    left: guide.x,
                    top: guide.y,
                    width: 10,
                    height: 10,
                    marginLeft: -5,
                    marginTop: -5,
                    borderColor: '#003170',
                    background: guide.tone === 'target' ? '#003170' : '#ffcc00',
                    transform: `scale(${1 / ((view.scale || 1) * (layer.geometryScale || 1))})`,
                  }}
                  title={guide.label}
                />
              ))}
            </div>
            )
          }) : null}
          {measures.length ? (
            <svg className="pointer-events-none absolute left-0 top-0 overflow-visible" width="1" height="1" aria-hidden="true">
              <polyline
                fill="none"
                stroke="#003170"
                strokeWidth={2 / (view.scale || 1)}
                points={measures.map((point) => `${point.x},${point.y}`).join(' ')}
              />
            </svg>
          ) : null}
          {measures.map((point, index) => (
            <span
              key={`mesure-${index}`}
              className="pointer-events-none absolute rounded-full border-2"
              style={{
                left: point.x,
                top: point.y,
                width: 10,
                height: 10,
                marginLeft: -5,
                marginTop: -5,
                borderColor: '#003170',
                background: '#ffcc00',
                transform: `scale(${1 / (view.scale || 1)})`,
              }}
            />
          ))}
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
      {showSingle || showAssembly ? <ScaleBar viewScale={view.scale} metricFactor={metricFactor} /> : null}
    </div>
  )
})

function ScaleBar({ viewScale, metricFactor }) {
  const bar = scaleBarLength(viewScale, { metersPerPixel: metricFactor })
  return (
    <div className="absolute bottom-3 left-3 z-10 rounded bg-white/95 px-2 py-1 text-[11px] text-text shadow" aria-label={`Barre d’échelle ${bar.label}`}>
      <span className="block border-x-2 border-b-2 border-[#003170]" style={{ width: Math.max(24, bar.screenPx), height: 8 }} />
      <span className="mt-0.5 block font-medium">{bar.label}</span>
    </div>
  )
}

function pointInRect(rect, point) {
  return point.x >= rect.x && point.y >= rect.y && point.x <= rect.x + rect.width && point.y <= rect.y + rect.height
}

function rectFromPoints(start, end) {
  return {
    x: Math.min(start.x, end.x),
    y: Math.min(start.y, end.y),
    width: Math.abs(end.x - start.x),
    height: Math.abs(end.y - start.y),
  }
}

function resizeRect(rect, handle, point) {
  let { x, y, width, height } = rect
  const right = x + width
  const bottom = y + height
  if (handle.includes('e')) width = point.x - x
  if (handle.includes('s')) height = point.y - y
  if (handle.includes('w')) {
    x = point.x
    width = right - point.x
  }
  if (handle.includes('n')) {
    y = point.y
    height = bottom - point.y
  }
  if (width < 0) {
    x += width
    width = -width
  }
  if (height < 0) {
    y += height
    height = -height
  }
  return { x, y, width: Math.max(1, width), height: Math.max(1, height) }
}

function CropFrame({ rect, viewScale, geometryScale }) {
  const size = Math.max(6, 12 / Math.max(viewScale * geometryScale, 0.05))
  const handles = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w']
  return (
    <div
      data-handle="move"
      className="absolute border-2 border-nge-yellow bg-nge-yellow/10"
      style={{ left: rect.x, top: rect.y, width: rect.width, height: rect.height }}
    >
      {handles.map((name) => (
        <span
          key={name}
          data-handle={name}
          className="absolute border border-nge bg-white"
          style={cropHandleStyle(name, size)}
        />
      ))}
    </div>
  )
}

function cropHandleStyle(name, size) {
  const horizontal = name.includes('w') ? 0 : name.includes('e') ? 100 : 50
  const vertical = name.includes('n') ? 0 : name.includes('s') ? 100 : 50
  return {
    width: size,
    height: size,
    left: `${horizontal}%`,
    top: `${vertical}%`,
    transform: 'translate(-50%, -50%)',
  }
}

export default GraphicViewport
