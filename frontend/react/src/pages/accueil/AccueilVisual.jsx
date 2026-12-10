/**
 * Scène intérieure gauche (indépendante du paysage-bas institutionnel).
 * Masque soft en bord droit uniquement — pas de voile bleu sur la cheminée.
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

  const objectPosition = edition?.heroObjectPosition || '46% 48%'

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
        </div>
      )}

      <AccueilEditionEffects edition={{ ...edition, effects }} />
    </aside>
  )
}
