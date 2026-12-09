import { useMemo } from 'react'

/**
 * Effets saisonniers discrets (CSS). Respecte prefers-reduced-motion via CSS.
 * Ne bloque pas l’accès — purement décoratif.
 */
export default function AccueilEditionEffects({ edition }) {
  const effects = edition?.effects || {}
  const flakes = useMemo(() => {
    if (!effects.snow) return []
    return Array.from({ length: 28 }, (_, index) => ({
      id: index,
      left: `${(index * 17) % 100}%`,
      delay: `${(index % 9) * 0.35}s`,
      duration: `${7 + (index % 6)}s`,
      size: 3 + (index % 5),
      opacity: 0.35 + (index % 5) * 0.1,
    }))
  }, [effects.snow])

  const sparks = useMemo(() => {
    if (!effects.fireworks) return []
    return Array.from({ length: 10 }, (_, index) => ({
      id: index,
      left: `${10 + (index * 9) % 80}%`,
      top: `${12 + (index * 13) % 45}%`,
      delay: `${(index % 5) * 0.55}s`,
    }))
  }, [effects.fireworks])

  if (!effects.snow && !effects.fireworks) return null

  return (
    <div className="accueil-effects" aria-hidden="true">
      {flakes.map((flake) => (
        <span
          key={flake.id}
          className="accueil-snowflake"
          style={{
            left: flake.left,
            width: flake.size,
            height: flake.size,
            opacity: flake.opacity,
            animationDelay: flake.delay,
            animationDuration: flake.duration,
          }}
        />
      ))}
      {sparks.map((spark) => (
        <span
          key={spark.id}
          className="accueil-firework"
          style={{
            left: spark.left,
            top: spark.top,
            animationDelay: spark.delay,
          }}
        />
      ))}
    </div>
  )
}
