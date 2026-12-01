import { useRef } from 'react'

function ResizeHandle({ label, onPointerDown }) {
  return (
    <div
      role="separator"
      aria-orientation="vertical"
      aria-label={label}
      className="w-1.5 shrink-0 cursor-col-resize bg-border/80 hover:bg-nge-yellow"
      onPointerDown={onPointerDown}
    />
  )
}

function startResize(event, width, setWidth, direction, min, max) {
  const startX = event.clientX
  const startWidth = width
  function move(nextEvent) {
    const delta = (nextEvent.clientX - startX) * direction
    setWidth(Math.min(max, Math.max(min, startWidth + delta)))
  }
  function up() {
    window.removeEventListener('pointermove', move)
    window.removeEventListener('pointerup', up)
  }
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', up)
}

export default function ImplantationWorkspace({
  title,
  commands,
  affaire,
  toolbar,
  left,
  center,
  right,
  status,
  leftWidth,
  rightWidth,
  setLeftWidth,
  setRightWidth,
  leftOpen,
  rightOpen,
  setLeftOpen,
  setRightOpen,
  workspaceRef,
  leftLabel = 'Documents',
  rightLabel = 'Propriétés',
}) {
  const localRef = useRef(null)
  const rootRef = workspaceRef || localRef

  return (
    <div
      ref={rootRef}
      className="-mx-[var(--app-main-px)] -mt-[var(--app-main-pt)] flex h-[calc(100dvh-3.25rem)] min-h-[560px] flex-col bg-[#f3f6fb] text-text"
    >
      <header className="flex shrink-0 flex-wrap items-center gap-3 bg-nge px-3 py-2 text-white">
        <div className="min-w-[140px]">
          <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-nge-yellow">Implantation</p>
          <h1 className="text-base font-semibold leading-tight">{title}</h1>
          {commands}
        </div>
        <div className="min-w-0 flex-1">{affaire}</div>
      </header>
      <div className="flex shrink-0 flex-wrap items-center gap-1 border-b border-border bg-white px-2 py-1.5">
        {toolbar}
      </div>
      <div className="flex min-h-0 flex-1">
        {leftOpen ? (
          <aside className="flex min-h-0 shrink-0 flex-col overflow-hidden bg-white" style={{ width: leftWidth }}>
            {left}
          </aside>
        ) : (
          <button type="button" className="w-7 shrink-0 border-r border-border bg-white text-[11px] font-semibold text-nge [writing-mode:vertical-rl]" onClick={() => setLeftOpen(true)}>
            {leftLabel}
          </button>
        )}
        {leftOpen ? (
          <ResizeHandle
            label="Largeur des documents"
            onPointerDown={(event) => startResize(event, leftWidth, setLeftWidth, 1, 220, 460)}
          />
        ) : null}
        <div className="min-w-0 flex-1">{center}</div>
        {rightOpen ? (
          <ResizeHandle
            label="Largeur des propriétés"
            onPointerDown={(event) => startResize(event, rightWidth, setRightWidth, -1, 240, 460)}
          />
        ) : null}
        {rightOpen ? (
          <aside className="flex min-h-0 shrink-0 flex-col overflow-hidden bg-white" style={{ width: rightWidth }}>
            {right}
          </aside>
        ) : (
          <button type="button" className="w-7 shrink-0 border-l border-border bg-white text-[11px] font-semibold text-nge [writing-mode:vertical-rl]" onClick={() => setRightOpen(true)}>
            {rightLabel}
          </button>
        )}
      </div>
      <footer className="flex shrink-0 items-center justify-between gap-3 border-t border-border bg-white px-3 py-1 text-[11px] text-text-muted">
        {status}
      </footer>
    </div>
  )
}
