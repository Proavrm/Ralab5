import { useEffect, useRef, useState } from 'react'
import {
  ChevronLeft,
  ChevronRight,
  HardHat,
  Home,
  Info,
  Layers,
  Leaf,
  Lightbulb,
  RefreshCw,
  ShieldCheck,
  Users,
  BarChart3,
  FlaskConical,
  Map,
  Building2,
  Microscope,
} from 'lucide-react'
import AccueilAccessCard from './AccueilAccessCard'
import {
  ACCUEIL_CAROUSEL_ITEMS,
  ACCUEIL_EXPERTISE_BAND,
  ACCUEIL_IDENTITY,
  ACCUEIL_NAV_ITEMS,
} from './editionConfig'

const NAV_ICONS = {
  ralab: Home,
  projets: Layers,
  expertises: Microscope,
  equipes: Users,
  apropos: Info,
}

const BAND_ICONS = {
  amenagements: Leaf,
  economie: RefreshCw,
  innovation: Lightbulb,
  materiaux: BarChart3,
  securite: ShieldCheck,
}

const CARD_ICONS = {
  'infrastructures-routieres': HardHat,
  'genie-civil': Building2,
  'laboratoire-essais': FlaskConical,
  'expertises-terrain': Map,
  'etudes-techniques': Microscope,
  'equipes-en-action': Users,
}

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

function CarouselCard({ item }) {
  const [ready, setReady] = useState(false)
  useEffect(() => {
    let cancelled = false
    setReady(false)
    probeAsset(item.src).then((ok) => {
      if (!cancelled) setReady(Boolean(ok))
    })
    return () => {
      cancelled = true
    }
  }, [item.src])

  const Icon = CARD_ICONS[item.id] || HardHat

  return (
    <article
      className={`accueil-carousel-card${ready ? ' has-photo' : ' is-placeholder'}`}
      data-asset={item.file}
    >
      <div className="accueil-carousel-card-media">
        {ready ? (
          <img
            src={item.src}
            alt=""
            width={item.width}
            height={item.height}
            style={{ objectPosition: item.focal }}
            decoding="async"
            draggable={false}
          />
        ) : (
          <div className="accueil-carousel-ph" aria-hidden="true">
            <Icon size={36} strokeWidth={1.5} />
          </div>
        )}
      </div>
      {/* Footer hors clip-path média — titres / icônes jamais tronqués par la géométrie */}
      <div className="accueil-carousel-card-footer">
        <Icon size={22} strokeWidth={2} aria-hidden="true" />
        <span>{item.title}</span>
      </div>
    </article>
  )
}

/**
 * Surface contenu — carrousel navigable (overflow réel + commandes d’état).
 * Les items viennent de ACCUEIL_CAROUSEL_ITEMS (extensible sans changer la structure).
 */
export default function AccueilContent({
  edition,
  authMode,
  hint,
  identifier,
  accessKey,
  selectedUser,
  suggestedUsers,
  usersLoading,
  loading,
  error,
  onIdentifierChange,
  onAccessKeyChange,
  onSubmit,
  onApplyIdentifier,
}) {
  const trackRef = useRef(null)
  const [canPrev, setCanPrev] = useState(false)
  const [canNext, setCanNext] = useState(false)

  function syncCarouselControls() {
    const node = trackRef.current
    if (!node) {
      setCanPrev(false)
      setCanNext(false)
      return
    }
    const maxScroll = node.scrollWidth - node.clientWidth
    const hasOverflow = maxScroll > 4
    setCanPrev(hasOverflow && node.scrollLeft > 2)
    setCanNext(hasOverflow && node.scrollLeft < maxScroll - 2)
  }

  useEffect(() => {
    const node = trackRef.current
    if (!node) return undefined

    syncCarouselControls()
    const onScroll = () => syncCarouselControls()
    node.addEventListener('scroll', onScroll, { passive: true })

    const resizeObserver = typeof ResizeObserver !== 'undefined'
      ? new ResizeObserver(() => syncCarouselControls())
      : null
    resizeObserver?.observe(node)

    const onWindowResize = () => syncCarouselControls()
    window.addEventListener('resize', onWindowResize)

    const onKeyDown = (event) => {
      if (event.key === 'ArrowLeft') {
        event.preventDefault()
        scrollCarousel(-1)
      } else if (event.key === 'ArrowRight') {
        event.preventDefault()
        scrollCarousel(1)
      }
    }
    node.addEventListener('keydown', onKeyDown)

    // Images async : recalculer après chargement des cartes.
    const frame = window.requestAnimationFrame(() => syncCarouselControls())
    const timer = window.setTimeout(() => syncCarouselControls(), 400)

    return () => {
      node.removeEventListener('scroll', onScroll)
      node.removeEventListener('keydown', onKeyDown)
      resizeObserver?.disconnect()
      window.removeEventListener('resize', onWindowResize)
      window.cancelAnimationFrame(frame)
      window.clearTimeout(timer)
    }
  }, [ACCUEIL_CAROUSEL_ITEMS.length])

  function scrollCarousel(direction) {
    const node = trackRef.current
    if (!node) return
    const maxScroll = node.scrollWidth - node.clientWidth
    if (maxScroll <= 4) return
    const card = node.querySelector('.accueil-carousel-card')
    const step = card
      ? Math.max(card.getBoundingClientRect().width * 0.92, 120)
      : Math.round(node.clientWidth * 0.4)
    const reduceMotion = typeof window.matchMedia === 'function'
      && window.matchMedia('(prefers-reduced-motion: reduce)').matches
    node.scrollBy({ left: step * direction, behavior: reduceMotion ? 'auto' : 'smooth' })
    window.setTimeout(() => syncCarouselControls(), reduceMotion ? 40 : 280)
  }

  return (
    <div className="accueil-content">
      <nav className="accueil-topnav" aria-label="Sections RaLab">
        <ul>
          {ACCUEIL_NAV_ITEMS.map((item, index) => {
            const Icon = NAV_ICONS[item.id] || Home
            return (
              <li key={item.id}>
                <a href={item.href} aria-current={index === 0 ? 'true' : undefined}>
                  <Icon size={16} strokeWidth={2} />
                  <span>{item.label}</span>
                </a>
              </li>
            )
          })}
        </ul>
      </nav>

      <div className="accueil-hero-row">
        <header className="accueil-identity accueil-reveal" id="accueil-identite">
          <div className="accueil-brand-mark accueil-brand-mark--reserve">
            <img
              src={ACCUEIL_IDENTITY.logoReserve}
              alt="RaLab / NGE"
              width={640}
              height={160}
              draggable={false}
            />
            {edition?.id === 'noel' ? (
              <span className="accueil-logo-hat-slot" aria-hidden="true">
                {edition?.assets?.logoHat ? (
                  <img
                    src={edition.assets.logoHat}
                    alt=""
                    draggable={false}
                    onError={(event) => {
                      event.currentTarget.style.display = 'none'
                    }}
                  />
                ) : null}
              </span>
            ) : null}
          </div>
          <p className="accueil-nge-line">{ACCUEIL_IDENTITY.nge.expansion}</p>
          <div className="accueil-dst-rule">
            <span>{ACCUEIL_IDENTITY.dst.expansion}</span>
          </div>
          <p className="accueil-motto-script accueil-motto-animated">{ACCUEIL_IDENTITY.dst.motto}</p>

          {edition?.seasonalMessage ? (
            <div className="accueil-seasonal-hero" data-edition={edition.id}>
              <p className="accueil-seasonal-hero-title">{edition.seasonalMessage}</p>
              {edition.seasonalSub ? (
                <p className="accueil-seasonal-hero-sub">{edition.seasonalSub}</p>
              ) : null}
            </div>
          ) : null}
        </header>

        <div className="accueil-access-slot accueil-reveal accueil-reveal-delay-1">
          <AccueilAccessCard
            authMode={authMode}
            hint={hint}
            identifier={identifier}
            accessKey={accessKey}
            selectedUser={selectedUser}
            suggestedUsers={suggestedUsers}
            usersLoading={usersLoading}
            loading={loading}
            error={error}
            onIdentifierChange={onIdentifierChange}
            onAccessKeyChange={onAccessKeyChange}
            onSubmit={onSubmit}
            onApplyIdentifier={onApplyIdentifier}
          />
        </div>
      </div>

      <section
        className="accueil-carousel-panel accueil-reveal accueil-reveal-delay-2"
        id="accueil-carousel"
        aria-label="Nos ouvrages et nos expertises"
      >
        <div className="accueil-carousel-head">
          <h2>
            <HardHat size={24} className="accueil-carousel-icon" aria-hidden="true" />
            Nos ouvrages et nos expertises
          </h2>
          <div className="accueil-carousel-controls">
            <button
              type="button"
              aria-label="Précédent"
              disabled={!canPrev}
              aria-disabled={!canPrev}
              onClick={() => scrollCarousel(-1)}
            >
              <ChevronLeft size={20} />
            </button>
            <button
              type="button"
              aria-label="Suivant"
              disabled={!canNext}
              aria-disabled={!canNext}
              onClick={() => scrollCarousel(1)}
            >
              <ChevronRight size={20} />
            </button>
          </div>
        </div>
        {/* Clip cadre incliné sur le track seulement — titre / commandes hors clipping */}
        <div className="accueil-carousel-track-frame">
          <div
            className="accueil-carousel-track"
            ref={trackRef}
            tabIndex={0}
            role="region"
            aria-label="Galerie ouvrages et expertises"
          >
            {ACCUEIL_CAROUSEL_ITEMS.map((item) => (
              <CarouselCard key={item.id} item={item} />
            ))}
          </div>
        </div>
        <p className="accueil-carousel-note">
          Illustrations générées provisoires — remplacement progressif par photographies autorisées.
        </p>
      </section>

      <section
        className="accueil-expertise-band accueil-reveal accueil-reveal-delay-3"
        id="accueil-expertises"
        aria-label="Expertises transversales"
      >
        {ACCUEIL_EXPERTISE_BAND.map((item) => {
          const Icon = BAND_ICONS[item.id] || Leaf
          return (
            <div key={item.id} className="accueil-expertise-item">
              <Icon size={22} strokeWidth={1.75} />
              <span>{item.title}</span>
            </div>
          )
        })}
      </section>

      <footer className="accueil-content-footer accueil-reveal accueil-reveal-delay-4" id="accueil-equipes">
        <p className="accueil-teams-line" id="accueil-apropos">{ACCUEIL_IDENTITY.teamsHeadline}</p>
        <p className="accueil-signature-pill">{ACCUEIL_IDENTITY.creatorSignature}</p>
      </footer>
    </div>
  )
}
