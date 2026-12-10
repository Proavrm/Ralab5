import { useEffect, useState } from 'react'
import {
  RALAB_DST_EXPANSION,
  RALAB_DST_MOTTO,
  RALAB_LOGO_RESERVE_SRC,
  RALAB_LOGO_SRC,
} from '@/branding/ralabBrand'
import '@/branding/ralabBrand.css'
import './ralabFeedback.css'

/**
 * Loader commun RaLab NGE.
 * - variant="panel" (défaut) : carte claire Atelier / FTP — comportement historique.
 * - variant="brand" : identité nuit (SPA Suspense / bootstrap) — pas de faux %.
 */
export default function RaLabLoader({
  open = false,
  progress = null,
  message = '',
  summary = null,
  blocking = false,
  onSummaryDone,
  logoSrc,
  variant = 'panel',
}) {
  const isBrand = variant === 'brand'
  const resolvedLogo = logoSrc || (isBrand ? RALAB_LOGO_RESERVE_SRC : RALAB_LOGO_SRC)
  const [logoReady, setLogoReady] = useState(false)
  const [logoMissing, setLogoMissing] = useState(false)
  const measurable = typeof progress === 'number' && Number.isFinite(progress)
  const pct = measurable ? Math.max(0, Math.min(100, Math.round(progress))) : null
  const fill = summary ? 100 : (pct == null ? null : pct)
  const showSummary = Boolean(summary)
  const statusMessage = message || (isBrand ? 'Chargement de RaLab…' : 'Chargement…')

  useEffect(() => {
    if (!showSummary || !onSummaryDone) return undefined
    const timer = window.setTimeout(() => onSummaryDone(), 2200)
    return () => window.clearTimeout(timer)
  }, [showSummary, onSummaryDone, summary])

  useEffect(() => {
    setLogoReady(false)
    setLogoMissing(false)
  }, [resolvedLogo])

  if (!open && !showSummary) return null

  if (isBrand) {
    return (
      <div
        className={`ralab-loader ralab-loader-brand${blocking ? ' ralab-loader-blocking' : ' ralab-loader-inline'}${showSummary ? ' ralab-loader-done' : ''}`}
        role="status"
        aria-live="polite"
        aria-busy={!showSummary}
      >
        <div className="ralab-loader-brand-inner">
          <div className="ralab-loader-brand-logo" aria-hidden="true">
            {!logoMissing ? (
              <img
                src={resolvedLogo}
                alt=""
                className="ralab-loader-brand-logo-img"
                onLoad={() => setLogoReady(true)}
                onError={() => setLogoMissing(true)}
              />
            ) : (
              <div className="ralab-loader-fallback ralab-loader-fallback-brand">RaLab NGE</div>
            )}
          </div>
          <p className="ralab-loader-brand-dst">{RALAB_DST_EXPANSION}</p>
          <p className="ralab-loader-brand-motto">{RALAB_DST_MOTTO}</p>
          {!showSummary ? (
            <>
              <div
                className={`ralab-loader-brand-bar${logoReady ? '' : ' is-pending'}`}
                aria-hidden="true"
              >
                <span className="ralab-loader-brand-bar-glow" />
              </div>
              <p className="ralab-loader-brand-message">{statusMessage}</p>
            </>
          ) : (
            <div className="ralab-loader-summary ralab-loader-summary-brand">
              <strong>{summary.title || 'Chargement terminé'}</strong>
              <ul>
                {(summary.items || []).map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>
    )
  }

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
                src={resolvedLogo}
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
                  <img src={resolvedLogo} alt="" className="ralab-loader-logo" />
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
            <span>{statusMessage}</span>
            {pct != null ? <span className="ralab-loader-pct">{pct} %</span> : null}
          </div>
        )}
      </div>
    </div>
  )
}
