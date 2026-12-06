import { forwardRef, useCallback, useEffect, useImperativeHandle, useRef, useState } from 'react'
import AdaptiveImage from '@/components/implantation/AdaptiveImage'
import PdfPageView from '@/components/implantation/PdfPageView'
import { clampCrop, effectiveCrop, screenToLocal } from '@/lib/implantation/assemblyModel'
import { centerTranslation, fitScale, layerConsumesPointer, nextZoom, scaleBarLength, zoomAtPoint, zoomPercent } from '@/lib/implantation/graphicView'
import { placeOnPublishedPlan } from '@/lib/implantation/publishedView'
import { angleArc, formatWorkingDistance, measureFigure, screenConstant } from '@/lib/implantation/measureDisplay'
import ImplantationMark from '@/components/implantation/ImplantationMark'
import { markPropsFromPoint } from '@/lib/implantation/graphicStyle'

function layerFrame(layer, viewScale) {
  const width = (layer.selected ? 3 : 2) / ((viewScale || 1) * (layer.geometryScale || 1))
  if (layer.frame === 'reference') return `${width}px solid #1f8a4c`
  if (layer.frame === 'mobile') return `${width}px solid #d4a000`
  if (layer.selected || layer.showFrame) return `${width}px solid ${layer.selected ? '#ffcc00' : '#003170'}`
  return '1px solid transparent'
}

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
  calibrationFigure = null,
  showNames = true,
  instruction = '',
  notice = '',
  autoFit = false,
  labelAllowance = 0,
  implantations = [],
  selectedImplantationId = '',
  onSelectImplantation,
  onPlaceImplantation,
  onMoveImplantation,
  presentation = false,
  coverLabel = '',
  onRetry = null,
  onResourceError = null,
  wheelMode = 'consultation',
  onCompositionWheel = null,
  onPlanDrag = null,
  overlay = null,
}, ref) {
  const containerRef = useRef(null)
  const viewRef = useRef({ scale: 1, x: 0, y: 0 })
  const naturalRef = useRef({ width: 0, height: 0 })
  const boundsRef = useRef(contentBounds)
  const assemblyMode = Array.isArray(layers)
  const assemblyActiveRef = useRef(false)
  const autoFitDone = useRef(false)
  const [hoverPoint, setHoverPoint] = useState(null)
  const [view, setView] = useState(viewRef.current)
  const [natural, setNatural] = useState(naturalRef.current)
  const [ready, setReady] = useState(false)
  const [error, setError] = useState('')
  const [overview, setOverview] = useState(false)
  const [fullscreen, setFullscreen] = useState(false)
  const onStateRef = useRef(onState)
  const onResourceErrorRef = useRef(onResourceError)
  const onCompositionWheelRef = useRef(onCompositionWheel)
  const onPlanDragRef = useRef(onPlanDrag)
  onStateRef.current = onState
  onResourceErrorRef.current = onResourceError
  onCompositionWheelRef.current = onCompositionWheel
  onPlanDragRef.current = onPlanDrag
  boundsRef.current = contentBounds
  const labelAllowanceRef = useRef(labelAllowance)
  labelAllowanceRef.current = labelAllowance
  assemblyActiveRef.current = assemblyMode && layers.length > 0

  const applyView = useCallback((next) => {
    viewRef.current = next
    setView(next)
  }, [])

  const reportResourceError = useCallback((message) => {
    const text = typeof message === 'string' ? message : ''
    setError(text)
    if (text) onResourceErrorRef.current?.(text)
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
    let target = bounds
    const contentWidth = bounds.maxX - bounds.minX
    const contentHeight = bounds.maxY - bounds.minY
    if (contentWidth <= 0 || contentHeight <= 0) return
    const allowance = Number(labelAllowanceRef.current) || 0
    if (allowance > 0) {
      const base = fitScale({
        containerWidth: container.clientWidth,
        containerHeight: container.clientHeight,
        contentWidth,
        contentHeight,
      })
      const reserve = Math.min(
        allowance / (base || 1),
        Math.max(contentWidth, contentHeight) * 0.18,
      )
      target = {
        minX: bounds.minX - reserve * 0.2,
        minY: bounds.minY - reserve * 0.2,
        maxX: bounds.maxX + reserve,
        maxY: bounds.maxY + reserve * 0.2,
      }
    }
    const fittedWidth = target.maxX - target.minX
    const fittedHeight = target.maxY - target.minY
    const scale = fitScale({
      containerWidth: container.clientWidth,
      containerHeight: container.clientHeight,
      contentWidth: fittedWidth,
      contentHeight: fittedHeight,
    })
    const centered = centerTranslation({
      containerWidth: container.clientWidth,
      containerHeight: container.clientHeight,
      contentWidth: fittedWidth,
      contentHeight: fittedHeight,
      scale,
    })
    applyView({
      scale,
      x: centered.x - target.minX * scale,
      y: centered.y - target.minY * scale,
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
    if (!autoFit || autoFitDone.current) return undefined
    const container = containerRef.current
    if (!container) return undefined
    function attempt() {
      if (autoFitDone.current || !boundsRef.current) return
      if (container.clientWidth <= 0 || container.clientHeight <= 0) return
      autoFitDone.current = true
      fitBounds(boundsRef.current)
    }
    attempt()
    const observer = new ResizeObserver(attempt)
    observer.observe(container)
    return () => observer.disconnect()
  }, [autoFit, contentBounds, fitBounds])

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
      x: view.x,
      y: view.y,
      overview,
      fullscreen,
    })
  }, [view.scale, view.x, view.y, overview, fullscreen])

  useEffect(() => {
    const node = containerRef.current
    if (!node) return undefined
    function onWheel(event) {
      if (!assemblyActiveRef.current && !naturalRef.current.width) return
      event.preventDefault()
      if (wheelMode === 'composition') {
        onCompositionWheelRef.current?.(event.deltaY < 0 ? 1 : -1)
        return
      }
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
  }, [applyView, wheelMode])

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
    restore(next) {
      if (!next || !Number.isFinite(next.scale) || next.scale <= 0) return
      applyView({ scale: next.scale, x: Number(next.x) || 0, y: Number(next.y) || 0 })
      setReady(true)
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

  function worldPoint(event) {
    const node = containerRef.current
    if (!node) return null
    const rect = node.getBoundingClientRect()
    const current = viewRef.current
    const scale = current.scale || 1
    return {
      x: (event.clientX - rect.left - current.x) / scale,
      y: (event.clientY - rect.top - current.y) / scale,
    }
  }

  function onPointerDown(event) {
    const middle = event.button === 1
    if (middle) event.preventDefault()
    const node = containerRef.current
    const rect = node?.getBoundingClientRect()
    const placed = rect ? placeOnPublishedPlan({
      tool,
      button: event.button,
      onImplantation: Boolean(event.target.closest?.('[data-implantation]')),
      clientX: event.clientX,
      clientY: event.clientY,
      left: rect.left,
      top: rect.top,
      view: viewRef.current,
    }) : null
    if (placed) {
      onPlaceImplantation?.(placed)
      return
    }
    if (tool === 'cadrage' && event.button === 0 && !event.target.closest?.('[data-implantation]')) {
      const origin = worldPoint(event)
      if (!origin) return
      let last = origin
      event.currentTarget.setPointerCapture(event.pointerId)
      function movePlan(nextEvent) {
        const current = worldPoint(nextEvent)
        if (!current) return
        onPlanDragRef.current?.({ x: current.x - last.x, y: current.y - last.y })
        last = current
      }
      function upPlan() {
        window.removeEventListener('pointermove', movePlan)
        window.removeEventListener('pointerup', upPlan)
      }
      window.addEventListener('pointermove', movePlan)
      window.addEventListener('pointerup', upPlan)
      return
    }
    if (!(middle || (tool === 'pan' && event.button === 0))) return
    if (event.target.closest('[data-marker]') || event.target.closest('[data-implantation]')) return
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
  const cursor = tool === 'pan' ? 'cursor-grab' : tool === 'point' ? 'cursor-crosshair' : tool === 'move' ? 'cursor-move' : 'cursor-default'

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
      onPointerMove={(event) => {
        if (tool !== 'mesure' || !measures.length || measures.length >= 3) {
          if (hoverPoint) setHoverPoint(null)
          return
        }
        const node = containerRef.current
        if (!node) return
        const rect = node.getBoundingClientRect()
        const current = viewRef.current
        setHoverPoint({
          x: (event.clientX - rect.left - current.x) / (current.scale || 1),
          y: (event.clientY - rect.top - current.y) / (current.scale || 1),
        })
      }}
      onPointerLeave={() => setHoverPoint(null)}
      onMouseDown={(event) => { if (event.button === 1) event.preventDefault() }}
      onAuxClick={(event) => event.preventDefault()}
    >
      {!showSingle && !showAssembly && !coverLabel ? (
        <p className="absolute inset-0 grid place-items-center px-6 text-center text-sm text-text-muted">
          {label || 'Aucun document à afficher.'}
        </p>
      ) : null}
      {coverLabel ? (
        <div className="absolute inset-0 z-30 grid place-items-center bg-[#e7edf5] px-6 text-center">
          <div>
            <p className="text-sm text-text-muted">{coverLabel}</p>
            {onRetry ? (
              <button type="button" className="mt-3 rounded border border-border bg-white px-3 py-1 text-[13px] text-[#003170]" onClick={onRetry}>
                Réessayer
              </button>
            ) : null}
          </div>
        </div>
      ) : null}
      {error && !coverLabel ? <p className="absolute left-3 top-3 z-10 rounded bg-white px-2 py-1 text-sm text-red-700">{error}</p> : null}
      {notice ? <p className="absolute left-3 top-3 z-20 max-w-[36rem] rounded bg-white px-3 py-2 text-[13px] font-semibold text-red-800 shadow">{notice}</p> : null}
      {instruction ? <p className={`absolute left-1/2 z-20 -translate-x-1/2 rounded bg-[#003170] px-3 py-1.5 text-[13px] font-semibold text-white shadow ${notice ? 'top-16' : 'top-3'}`}>{instruction}</p> : null}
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
              onError={() => reportResourceError('L’image n’a pas pu être affichée.')}
            />
          ) : null}
          {showSingle && kind === 'pdf' && src ? (
            <PdfPageView
              url={src}
              pageNumber={pageNumber}
              onPageCount={onPageCount}
              onError={reportResourceError}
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
            const draftCrop = layer.id === cropLayerId && cropRect ? activeCropRect(cropRect, layer) : null
            const activeCrop = draftCrop || (layer.crop ? effectiveCrop(layer) : null)
            const cropVisible = activeCrop && layer.contentWidth && layer.contentHeight
              && (activeCrop.x > 0 || activeCrop.y > 0 || activeCrop.width < layer.contentWidth || activeCrop.height < layer.contentHeight)
            const cropping = tool === 'crop' && layer.id === cropLayerId
            const frame = cropVisible ? activeCrop : null
            const selectLayer = (event) => {
              if (!layerConsumesPointer(tool, event.button)) return
              event.stopPropagation()
              if (cropping && layer.matrix) {
                beginCrop(event, layer)
                return
              }
              onLayerPointerDown?.(layer.id, event, layer.matrix ? localPoint(event, layer.matrix) : null)
            }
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
                outline: frame || presentation ? 'none' : layerFrame(layer, view.scale),
                pointerEvents: frame && !cropping ? 'none' : undefined,
              }}
              onPointerDown={frame && !cropping ? undefined : selectLayer}
            >
              <div
                style={cropVisible ? {
                  clipPath: `inset(${activeCrop.y}px ${layer.contentWidth - activeCrop.x - activeCrop.width}px ${layer.contentHeight - activeCrop.y - activeCrop.height}px ${activeCrop.x}px)`,
                  pointerEvents: 'none',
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
                    onError={reportResourceError}
                    onRendered={({ width, height }) => onLayerContentSize?.(layer.id, width, height)}
                  />
                ) : (
                  <AdaptiveImage
                    src={layer.src}
                    viewScale={view.scale}
                    geometryScale={layer.geometryScale || 1}
                    onNaturalSize={(width, height) => onLayerContentSize?.(layer.id, width, height)}
                    onError={() => reportResourceError('L’image n’a pas pu être affichée.')}
                  />
                )}
              </div>
              {frame ? (
                <div
                  data-layer-frame={layer.id}
                  className="absolute"
                  style={{
                    left: frame.x,
                    top: frame.y,
                    width: frame.width,
                    height: frame.height,
                    outline: presentation ? 'none' : layerFrame(layer, view.scale),
                    pointerEvents: cropping ? 'none' : 'auto',
                  }}
                  onPointerDown={cropping ? undefined : selectLayer}
                />
              ) : null}
              {tool === 'crop' && layer.id === cropLayerId && activeCrop ? (
                <CropFrame rect={activeCrop} viewScale={view.scale} geometryScale={layer.geometryScale || 1} />
              ) : null}
              {showNames && !presentation && layer.shortName ? (
                <span
                  className="pointer-events-none absolute z-10 whitespace-nowrap rounded px-1.5 py-0.5 text-[12px] font-semibold shadow"
                  style={{
                    left: (frame?.x || 0) + 4,
                    top: (frame?.y || 0) + 4,
                    transform: `scale(${1 / ((view.scale || 1) * (layer.geometryScale || 1))})`,
                    transformOrigin: '0 0',
                    background: layer.frame === 'reference' ? '#1f8a4c' : layer.frame === 'mobile' ? '#ffcc00' : '#003170',
                    color: layer.frame === 'mobile' ? '#003170' : '#fff',
                  }}
                >
                  {layer.shortName}{layer.roleLabel ? ` · ${layer.roleLabel}` : ''}
                </span>
              ) : null}
              {(presentation ? [] : (layer.guides || [])).map((guide) => (
                <span
                  key={`${guide.id}-${guide.tone}`}
                  className="pointer-events-none absolute grid h-6 w-6 place-items-center rounded-full border-2 text-[11px] font-bold"
                  style={{
                    left: guide.x,
                    top: guide.y,
                    marginLeft: -12,
                    marginTop: -12,
                    borderColor: guide.tone === 'target' ? '#1f8a4c' : '#003170',
                    borderStyle: guide.category === 'controle' ? 'dashed' : 'solid',
                    borderRadius: guide.category === 'controle' ? 2 : 999,
                    background: guide.tone === 'target' ? '#1f8a4c' : guide.tone === 'pending' ? '#fff' : guide.category === 'controle' ? '#fff' : '#ffcc00',
                    color: guide.tone === 'target' ? '#fff' : '#003170',
                    transform: `scale(${1 / ((view.scale || 1) * (layer.geometryScale || 1))})`,
                  }}
                  title={guide.label}
                >
                  {guide.number || ''}
                </span>
              ))}
            </div>
            )
          }) : null}
          {implantations.map((point) => (
            <button
              key={point.id}
              type="button"
              data-implantation={point.id}
              title={point.identification_metier || point.identification || 'Point'}
              className="absolute"
              style={{ left: point.x, top: point.y, zIndex: 2000, transform: `translate(-50%, -50%) scale(${markerScale})` }}
              onPointerDown={(event) => {
                if (event.button !== 0 || presentation) return
                event.stopPropagation()
                onSelectImplantation?.(point.id)
                if (tool !== 'move' && tool !== 'point') return
                const origin = worldPoint(event)
                const start = { x: point.x, y: point.y }
                let last = start
                function move(nextEvent) {
                  const current = worldPoint(nextEvent)
                  if (!origin || !current) return
                  last = { x: start.x + current.x - origin.x, y: start.y + current.y - origin.y }
                  onMoveImplantation?.(point.id, last, false)
                }
                function up() {
                  window.removeEventListener('pointermove', move)
                  window.removeEventListener('pointerup', up)
                  onMoveImplantation?.(point.id, last, true)
                }
                window.addEventListener('pointermove', move)
                window.addEventListener('pointerup', up)
              }}
            >
              <ImplantationMark
                {...markPropsFromPoint(point, { presentation })}
                realized={point.etat === 'realise'}
                selected={String(selectedImplantationId) === String(point.id)}
              />
            </button>
          ))}
          {overlay}
          <MeasureOverlay
            measures={measures}
            hoverPoint={tool === 'mesure' ? hoverPoint : null}
            viewScale={view.scale}
            metricFactor={metricFactor}
            calibration={calibrationFigure}
          />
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
      {(showSingle || showAssembly) && (!presentation || Number(metricFactor) > 0) ? <ScaleBar viewScale={view.scale} metricFactor={metricFactor} /> : null}
    </div>
  )
})

export function PointGlyph({ symbol = 'cercle', color = '#003170', realized = false, selected = false }) {
  return (
    <ImplantationMark
      symbol={symbol}
      color={color}
      realized={realized}
      selected={selected}
      size={16}
      textSize={11}
      strokeWidth={2}
      rotation={0}
      labelVisible={false}
    />
  )
}

function MeasureOverlay({ measures, hoverPoint, viewScale, metricFactor, calibration }) {
  const figure = measureFigure(measures, { cursor: hoverPoint })
  const scale = viewScale || 1
  const arc = figure.angle
    ? angleArc(figure.angle.vertex, figure.angle.from, figure.angle.to, screenConstant(scale, 18))
    : null
  if (!figure.points.length && !(calibration?.factor > 0)) return null
  return (
    <svg className="pointer-events-none absolute left-0 top-0 overflow-visible" width="1" height="1" style={{ zIndex: 1000 }} aria-hidden="true">
      {figure.segments.map((segment) => (
        <g key={`${segment.from.id}-${segment.to.id}`}>
          <line x1={segment.from.x} y1={segment.from.y} x2={segment.to.x} y2={segment.to.y} stroke="#003170" strokeWidth={2 / scale} />
          {segment.distance ? (
            <MeasureLabel
              x={(segment.from.x + segment.to.x) / 2}
              y={(segment.from.y + segment.to.y) / 2}
              scale={scale}
              text={formatWorkingDistance(figure.distance, metricFactor)}
            />
          ) : null}
        </g>
      ))}
      {figure.preview ? (
        <g>
          <line
            x1={figure.preview.from.x}
            y1={figure.preview.from.y}
            x2={figure.preview.to.x}
            y2={figure.preview.to.y}
            stroke="#003170"
            strokeDasharray={`${6 / scale} ${4 / scale}`}
            strokeWidth={2 / scale}
          />
          <MeasureLabel
            x={(figure.preview.from.x + figure.preview.to.x) / 2}
            y={(figure.preview.from.y + figure.preview.to.y) / 2}
            scale={scale}
            text={formatWorkingDistance(figure.preview.distance, metricFactor)}
          />
        </g>
      ) : null}
      {arc ? (
        <g>
          <path d={arc.d} fill="none" stroke="#003170" strokeWidth={1.5 / scale} />
          <MeasureLabel x={arc.label.x} y={arc.label.y} scale={scale} text={`${Math.round(figure.angle.degrees * 10) / 10} °`} />
        </g>
      ) : null}
      {figure.points.map((point) => (
        <g key={point.id} transform={`translate(${point.x} ${point.y}) scale(${1 / scale})`}>
          <line x1="-8" y1="0" x2="8" y2="0" stroke="#fff" strokeWidth="4" />
          <line x1="0" y1="-8" x2="0" y2="8" stroke="#fff" strokeWidth="4" />
          <line x1="-8" y1="0" x2="8" y2="0" stroke="#003170" strokeWidth="2" />
          <line x1="0" y1="-8" x2="0" y2="8" stroke="#003170" strokeWidth="2" />
          <text x="10" y="-8" fill="#003170" fontSize="12" fontWeight="700" fontFamily="Segoe UI, sans-serif">{point.id}</text>
        </g>
      ))}
      {calibration?.factor > 0 ? <CalibrationMarks calibration={calibration} scale={scale} /> : null}
    </svg>
  )
}

function CalibrationMarks({ calibration, scale }) {
  const a = { x: Number(calibration.ax) || 0, y: Number(calibration.ay) || 0 }
  const b = { x: Number(calibration.bx) || 0, y: Number(calibration.by) || 0 }
  return (
    <g>
      <line x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke="#ffcc00" strokeWidth={3 / scale} />
      <Diamond x={a.x} y={a.y} scale={scale} label="A" />
      <Diamond x={b.x} y={b.y} scale={scale} label="B" />
      <MeasureLabel
        x={(a.x + b.x) / 2}
        y={(a.y + b.y) / 2}
        scale={scale}
        text={`${Math.round(Number(calibration.realDistance) * 100) / 100} m`}
      />
    </g>
  )
}

function Diamond({ x, y, scale, label }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${1 / scale})`}>
      <polygon points="0,-9 9,0 0,9 -9,0" fill="#ffcc00" stroke="#003170" strokeWidth="2" />
      <text x="12" y="-6" fill="#003170" fontSize="12" fontWeight="700" fontFamily="Segoe UI, sans-serif">{label}</text>
    </g>
  )
}

function MeasureLabel({ x, y, scale, text }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${1 / scale})`}>
      <rect x="6" y="-16" width={Math.max(42, String(text).length * 7)} height="16" rx="2" fill="#ffffff" stroke="#003170" />
      <text x="10" y="-4" fill="#003170" fontSize="11" fontWeight="700" fontFamily="Segoe UI, sans-serif">{text}</text>
    </g>
  )
}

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

function activeCropRect(crop, layer) {
  if (!layer.contentWidth || !layer.contentHeight) return crop
  return clampCrop(crop, layer.contentWidth, layer.contentHeight)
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
