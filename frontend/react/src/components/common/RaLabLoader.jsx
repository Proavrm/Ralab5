import { useEffect, useState } from 'react'
import { RALAB_LOGO_SRC } from '@/branding/ralabBrand'
import '@/branding/ralabBrand.css'

/**
 * Loader commun RaLab NGE.
 * Utilise exclusivement le logo centralisé (ne pas redessiner, ne pas recopier le fichier).
 */
export default function RaLabLoader({
  open = false,
  progress = null,
  message = '',
  summary = null,
  blocking = false,
  onSummaryDone,
  logoSrc = RALAB_LOGO_SRC,
}) {
  const [logoReady, setLogoReady] = useState(false)
  const [logoMissing, setLogoMissing] = useState(false)
  const measurable = typeof progress === 'number' && Number.isFinite(progress)
  const pct = measurable ? Math.max(0, Math.min(100, Math.round(progress))) : null
  const fill = summary ? 100 : (pct == null ? null : pct)
  const showSummary = Boolean(summary)

  useEffect(() => {
    if (!showSummary || !onSummaryDone) return undefined
    const timer = window.setTimeout(() => onSummaryDone(), 2200)
    return () => window.clearTimeout(timer)
  }, [showSummary, onSummaryDone, summary])

  if (!open && !showSummary) return null

  return (
    <div
      className={`ralab-loader${blocking ? ' ralab-loader-blocking' : ' ralab-loader-inline'}${showSummary ? ' ralab-loader-done' : ''}`}
      role="status"
      aria-live="polite"
      aria-busy={!showSummary}
    >
      <div className="ralab-loader-card">
        <div className="ralab-loader-logo-wrap" aria-hidden="true">
          {!logoMissing ? (
            <>
              <img
                src={logoSrc}
                alt=""
                className="ralab-loader-logo ralab-loader-logo-gray"
                onLoad={() => setLogoReady(true)}
                onError={() => setLogoMissing(true)}
              />
              {logoReady ? (
                <div
                  className={`ralab-loader-logo-color${fill == null ? ' ralab-loader-indeterminate' : ''}`}
                  style={fill == null ? undefined : { width: `${fill}%` }}
                >
                  <img src={logoSrc} alt="" className="ralab-loader-logo" />
                </div>
              ) : null}
            </>
          ) : (
            <div className="ralab-loader-fallback">RaLab NGE</div>
          )}
        </div>
        {showSummary ? (
          <div className="ralab-loader-summary">
            <strong>{summary.title || 'Chargement terminé'}</strong>
            <ul>
              {(summary.items || []).map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="ralab-loader-message">
            <span>{message || 'Chargement…'}</span>
            {pct != null ? <span className="ralab-loader-pct">{pct} %</span> : null}
          </div>
        )}
      </div>
    </div>
  )
}
