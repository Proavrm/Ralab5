import { useEffect, useState } from 'react'
import {
  RALAB_DST_EXPANSION,
  RALAB_DST_MOTTO,
  RALAB_LOGO_RESERVE_SRC,
} from '@/branding/ralabBrand'
import '@/branding/ralabBrand.css'
import './ralabFeedback.css'

function ProgressBar({ fill, pending }) {
  const determinate = typeof fill === 'number' && Number.isFinite(fill)
  return (
    <div
      className={`ralab-loader-bar${determinate ? ' is-determinate' : ' is-indeterminate'}${pending ? ' is-pending' : ''}`}
      aria-hidden="true"
    >
      <span
        className="ralab-loader-bar-fill"
        style={determinate ? { width: `${fill}%` } : undefined}
      />
    </div>
  )
}

/**
 * Loader commun RaLab NGE — trois présentations, un seul composant.
 * - variant="brand" : init / Suspense (identité DST complète).
 * - variant="panel" : opérations internes (import, analyse, vérif) — défaut.
 * - variant="inline" : indicateurs locaux (pas de grand logo).
 *
 * Props historiques conservées : open, progress, message, summary, blocking, onSummaryDone, logoSrc.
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
  const isInline = variant === 'inline'
  const resolvedLogo = logoSrc || RALAB_LOGO_RESERVE_SRC
  const [logoReady, setLogoReady] = useState(false)
  const [logoMissing, setLogoMissing] = useState(false)
  const measurable = typeof progress === 'number' && Number.isFinite(progress)
  const pct = measurable ? Math.max(0, Math.min(100, Math.round(progress))) : null
  const fill = summary ? 100 : pct
  const showSummary = Boolean(summary)
  const statusMessage = message
    || (isBrand ? 'Chargement de RaLab…' : 'Chargement…')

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

  const toneClass = isBrand
    ? ' ralab-loader-brand'
    : isInline
      ? ' ralab-loader-inline-tone'
      : ' ralab-loader-panel'
  const placeClass = blocking ? ' ralab-loader-blocking' : ' ralab-loader-inline'
  const doneClass = showSummary ? ' ralab-loader-done' : ''

  if (isInline) {
    return (
      <div
        className={`ralab-loader${toneClass}${placeClass}${doneClass}`}
        role="status"
        aria-live="polite"
        aria-busy={!showSummary}
      >
        <div className="ralab-loader-inline-inner">
          {!showSummary ? <ProgressBar fill={fill} pending={!logoReady && !measurable} /> : null}
          <p className="ralab-loader-inline-message">
            {showSummary ? (summary.title || 'Chargement terminé') : statusMessage}
            {pct != null && !showSummary ? <span className="ralab-loader-pct"> {pct} %</span> : null}
          </p>
        </div>
      </div>
    )
  }

  if (isBrand) {
    return (
      <div
        className={`ralab-loader${toneClass}${placeClass}${doneClass}`}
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
              <ProgressBar fill={fill} pending={!logoReady && !measurable} />
              <p className="ralab-loader-brand-message">{statusMessage}</p>
            </>
          ) : (
            <div className="ralab-loader-summary ralab-loader-summary-on-navy">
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
      className={`ralab-loader${toneClass}${placeClass}${doneClass}`}
      role="status"
      aria-live="polite"
      aria-busy={!showSummary}
    >
      <div className="ralab-loader-card">
        <div className="ralab-loader-logo-wrap" aria-hidden="true">
          {!logoMissing ? (
            <img
              src={resolvedLogo}
              alt=""
              className="ralab-loader-logo"
              onLoad={() => setLogoReady(true)}
              onError={() => setLogoMissing(true)}
            />
          ) : (
            <div className="ralab-loader-fallback">RaLab NGE</div>
          )}
        </div>
        {showSummary ? (
          <div className="ralab-loader-summary ralab-loader-summary-on-navy">
            <strong>{summary.title || 'Chargement terminé'}</strong>
            <ul>
              {(summary.items || []).map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        ) : (
          <>
            <ProgressBar fill={fill} pending={!logoReady && !measurable} />
            <div className="ralab-loader-message">
              <span>{statusMessage}</span>
              {pct != null ? <span className="ralab-loader-pct">{pct} %</span> : null}
            </div>
          </>
        )}
      </div>
    </div>
  )
}
