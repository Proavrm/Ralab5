import { useEffect, useId, useRef, useState } from 'react'

const PREF_KEY = 'ralab.ui.tooltips'

export function tooltipsEnabled() {
  try {
    return localStorage.getItem(PREF_KEY) !== '0'
  } catch {
    return true
  }
}

/** Préférence future (page paramètres) — exposée pour branchement ultérieur. */
export function setTooltipsEnabled(enabled) {
  try {
    localStorage.setItem(PREF_KEY, enabled ? '1' : '0')
  } catch {
    /* Préférence facultative. */
  }
}

/**
 * Infobulle discrète et homogène pour l'atelier / RaLab.
 * Architecture prête pour désactivation via préférences personnelles.
 */
export default function RaLabTooltip({
  content,
  children,
  side = 'bottom',
  disabled = false,
  className = '',
  as: Tag = 'span',
}) {
  const id = useId()
  const rootRef = useRef(null)
  const [open, setOpen] = useState(false)
  const enabled = tooltipsEnabled()
  const text = String(content || '').trim()
  const show = enabled && !disabled && Boolean(text) && open

  useEffect(() => {
    if (!show) return undefined
    function onKey(event) {
      if (event.key === 'Escape') setOpen(false)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [show])

  return (
    <Tag
      ref={rootRef}
      className={`ralab-tooltip-anchor ${className}`.trim()}
      aria-describedby={show ? id : undefined}
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)}
      onBlur={() => setOpen(false)}
    >
      {children}
      {show ? (
        <span
          id={id}
          role="tooltip"
          className={`ralab-tooltip ralab-tooltip-${side}`}
        >
          {text}
        </span>
      ) : null}
    </Tag>
  )
}
