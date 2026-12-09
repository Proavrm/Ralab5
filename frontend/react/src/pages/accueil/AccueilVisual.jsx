/**
 * Panneau visuel gauche (~38 %) — hero.webp uniquement.
 * Les compositions complètes (references/) ne sont PAS des surfaces interactives.
 * Ne pas étirer le hero sur toute la page ; object-fit: cover + focal point.
 * Les marquages NGE / RaLab déjà dans les pixels ne doivent pas être doublés.
 */

import { useEffect, useState } from 'react'
import AccueilEditionEffects from './AccueilEditionEffects'

function probeAsset(src) {
  return new Promise((resolve) => {
    if (!src) {
      resolve(false)
      return
    }
    const img = new Image()
    img.onload = () => resolve(true)
    img.onerror = () => resolve(false)
    img.src = src
  })
}

export default function AccueilVisual({ edition }) {
  const [heroReady, setHeroReady] = useState(false)

  useEffect(() => {
    let cancelled = false
    setHeroReady(false)
    probeAsset(edition?.assets?.hero).then((ok) => {
      if (!cancelled) setHeroReady(Boolean(ok))
    })
    return () => {
      cancelled = true
    }
  }, [edition?.assets?.hero])

  const effects = {
    ...edition.effects,
    // Cheminée CSS uniquement en secours sans hero (scène déjà peinte dans les assets retenus).
    fireplace: Boolean(edition.effects?.fireplace) && !heroReady,
  }

  return (
    <aside
      className={`accueil-visual edition-${edition.id}${heroReady ? ' has-hero' : ' fallback-scene'}`}
      aria-hidden="true"
      data-edition={edition.id}
    >
      {heroReady ? (
        <img
          className="accueil-hero-img"
          src={edition.assets.hero}
          alt=""
          width={630}
          height={941}
          decoding="async"
          fetchPriority="high"
        />
      ) : (
        <div className="accueil-fallback-layers" aria-hidden="true">
          <div className="accueil-fallback-sky" />
          <div className="accueil-fallback-site" />
          <div className="accueil-fallback-interior" />
          <div className="accueil-fallback-glow" />
        </div>
      )}

      {/* Voile très léger uniquement hors hero — ne pas obscurcir les compositions approuvées. */}
      {!heroReady ? <div className="accueil-visual-veil" /> : null}

      <AccueilEditionEffects edition={{ ...edition, effects }} />
    </aside>
  )
}
