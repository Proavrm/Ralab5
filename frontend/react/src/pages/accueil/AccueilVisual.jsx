/**
 * Panneau immersif gauche (~38 %) — hero.webp uniquement.
 * object-fit: cover + object-position édition (chantier / fenêtre / cheminée).
 * Ne pas étirer full-page. Soft edge vers la surface bleue.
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
    fireplace: Boolean(edition.effects?.fireplace) && !heroReady,
  }

  const objectPosition = edition?.heroObjectPosition || '38% 52%'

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
          style={{ objectPosition }}
        />
      ) : (
        <div className="accueil-fallback-layers" aria-hidden="true">
          <div className="accueil-fallback-sky" />
          <div className="accueil-fallback-site" />
          <div className="accueil-fallback-interior" />
          <div className="accueil-fallback-glow" />
        </div>
      )}

      {/* Transition douce vers le panneau contenu — pas de voile opaque sur le hero. */}
      <div className="accueil-visual-edge" />

      {!heroReady ? <div className="accueil-visual-veil" /> : null}

      <AccueilEditionEffects edition={{ ...edition, effects }} />
    </aside>
  )
}
