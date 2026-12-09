import { ArrowRight, Building2, ShieldCheck, UserRound } from 'lucide-react'
import { ACCUEIL_CAROUSEL_ITEMS, ACCUEIL_IDENTITY } from './editionConfig'

const ROLE_LABELS = {
  admin: 'Administrateur',
  labo: 'Laboratoire',
  etudes: 'Études',
  consult: 'Consultation',
}

const ROLE_SUMMARIES = {
  admin: 'Pilotage global, navigation complète et supervision des modules.',
  labo: 'Échantillons, essais, résultats et suivi opérationnel du laboratoire.',
  etudes: "Demandes, affaires, planning et préparation des dossiers d'études.",
  consult: 'Lecture, suivi synthétique et consultation contrôlée des données.',
}

function roleLabel(roleCode) {
  return ROLE_LABELS[roleCode] || roleCode || 'Utilisateur'
}

function roleSummary(roleCode) {
  return ROLE_SUMMARIES[roleCode] || 'Connexion vers un espace de travail personnalisé.'
}

function IdentityButton({ user, onSelect }) {
  return (
    <button type="button" className="accueil-user-btn" onClick={() => onSelect(user.email)}>
      <UserRound size={16} className="mt-0.5 shrink-0 text-[#002C77]" />
      <span className="min-w-0">
        <strong className="truncate">{user.display_name}</strong>
        <span className="truncate">{user.email}</span>
      </span>
    </button>
  )
}

/**
 * Colonne droite HTML/CSS (référence ~62 %).
 * Logo institutionnel ici — pas sur le hero (marquages déjà dans les pixels).
 * Auth inchangée (proxy / access_key / passwordless).
 */
export default function AccueilAccessPanel({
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
  const isProxyMode = authMode === 'proxy'
  const isAccessKeyMode = authMode === 'access_key'
  const accessKeyAllowsAllUsers = isAccessKeyMode && hint?.access_key_allows_all_users

  const submitLabel = loading
    ? ACCUEIL_IDENTITY.accessLoadingLabel
    : ACCUEIL_IDENTITY.accessLabel

  return (
    <div className="accueil-access-stack">
      <header className="accueil-institution accueil-reveal">
        <div className="accueil-logo-plate">
          <img
            src="/assets/logos/ralab-nge.png"
            alt="RaLab — NGE"
            width={220}
            height={56}
            draggable={false}
          />
        </div>
        <p className="accueil-eyebrow-right">{ACCUEIL_IDENTITY.dst.expansion}</p>
        <p className="accueil-motto-right accueil-motto-animated">{ACCUEIL_IDENTITY.dst.motto}</p>
        {edition?.seasonalMessage ? (
          <p className="accueil-seasonal-banner-right">{edition.seasonalMessage}</p>
        ) : null}
      </header>

      <div className="accueil-access-card accueil-reveal accueil-reveal-delay-1">
        <h1>{ACCUEIL_IDENTITY.productName}</h1>
        <p className="accueil-access-sub">
          {isProxyMode
            ? 'Votre identité a été vérifiée en amont. Ouvrez votre espace de travail.'
            : isAccessKeyMode
              ? 'Email professionnel et clé de test pour accéder à RaLab.'
              : 'Identifiez-vous pour entrer dans votre espace.'}
        </p>

        {selectedUser && !isProxyMode ? (
          <p className="mt-2 text-sm font-semibold text-[#0f1c33]">{selectedUser.display_name}</p>
        ) : null}

        {isProxyMode ? (
          <div className="accueil-identity-box">
            <p className="label">Identité serveur</p>
            <p className="mt-1 text-sm font-medium">{hint?.proxy_identity || 'Non transmise'}</p>
            <p className="mt-1 text-xs text-[#7a879c]">
              {hint?.can_auto_login
                ? `Accès validé${hint?.matched_name ? ` pour ${hint.matched_name}` : ''}.`
                : 'Aucun utilisateur RaLab associé à cette identité.'}
            </p>
          </div>
        ) : isAccessKeyMode ? (
          <div className="accueil-mode-box">
            <p className="label">Mode test externe</p>
            <p className="mt-1 text-xs text-[#7a879c]">
              {accessKeyAllowsAllUsers
                ? 'Test hors VPN — tous les utilisateurs actifs acceptés.'
                : 'Test hors VPN — emails autorisés uniquement.'}
            </p>
          </div>
        ) : hint?.windows_username ? (
          <div className="accueil-identity-box flex items-start justify-between gap-3">
            <div>
              <p className="label">Poste détecté</p>
              <p className="mt-1 text-sm font-medium">{hint.windows_username}</p>
            </div>
            <button
              type="button"
              className="shrink-0 rounded-full border border-[#002C77]/25 bg-[#eef3fa] px-3 py-1 text-xs font-medium text-[#002C77]"
              onClick={() => onApplyIdentifier(hint.matched_email || hint.windows_username)}
            >
              Utiliser
            </button>
          </div>
        ) : null}

        <form className="accueil-form" onSubmit={onSubmit}>
          {isProxyMode ? (
            <p className="accueil-hint rounded-xl border border-[#dde3ee] bg-[#f5f7fb] px-3.5 py-3">
              Accès piloté par le serveur — aucun annuaire public exposé.
            </p>
          ) : isAccessKeyMode ? (
            <>
              <label>
                Email professionnel
                <input
                  type="email"
                  name="ralab_email"
                  value={identifier}
                  onChange={(event) => onIdentifierChange(event.target.value)}
                  placeholder="prenom.nom@nge.fr"
                  required
                  autoComplete="off"
                />
              </label>
              <label>
                Clé d&apos;accès
                <input
                  type="password"
                  value={accessKey}
                  onChange={(event) => onAccessKeyChange(event.target.value)}
                  placeholder="clé de test"
                  required
                />
              </label>
            </>
          ) : (
            <label>
              Identifiant
              <input
                type="text"
                name="ralab_identifier"
                value={identifier}
                onChange={(event) => onIdentifierChange(event.target.value)}
                placeholder="marco ou marco@nge.fr"
                required
                autoComplete="off"
                autoCorrect="off"
                autoCapitalize="none"
                spellCheck={false}
              />
              <span className="accueil-hint">Email professionnel ou identifiant Windows (local)</span>
            </label>
          )}

          {selectedUser && !isAccessKeyMode && !isProxyMode ? (
            <div className="accueil-user-box">
              <div className="flex items-start gap-3">
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#eef3fa] text-[#002C77]">
                  <Building2 size={16} />
                </div>
                <div className="min-w-0">
                  <p className="text-sm font-semibold">{selectedUser.display_name}</p>
                  <div className="accueil-pill-row">
                    {selectedUser.role_code ? (
                      <span className="accueil-pill">{roleLabel(selectedUser.role_code)}</span>
                    ) : null}
                    {selectedUser.service_code ? (
                      <span className="accueil-pill">{selectedUser.service_code}</span>
                    ) : null}
                  </div>
                  <p className="mt-2 text-xs text-[#7a879c]">{roleSummary(selectedUser.role_code)}</p>
                </div>
              </div>
            </div>
          ) : null}

          {error ? <p className="accueil-error">{error}</p> : null}

          <button
            type="submit"
            className="accueil-submit"
            disabled={
              loading
              || (isProxyMode ? !hint?.can_auto_login : false)
              || (!isProxyMode && !identifier)
              || (isAccessKeyMode && !accessKey)
            }
          >
            {submitLabel}
            {!loading ? <ArrowRight size={15} /> : null}
          </button>
        </form>
      </div>

      {isProxyMode || isAccessKeyMode ? (
        <div className="accueil-secure-card accueil-reveal accueil-reveal-delay-2 text-xs text-[#5d6b82]">
          <div className="flex items-start gap-3">
            <ShieldCheck size={16} className="mt-0.5 shrink-0 text-[#002C77]" />
            <p>
              {isProxyMode
                ? 'Instance internet sécurisée — accès filtré par le serveur.'
                : 'Test externe temporaire — clé partagée, usage limité.'}
            </p>
          </div>
        </div>
      ) : (
        <div className="accueil-users-card accueil-reveal accueil-reveal-delay-2">
          <p className="text-sm font-semibold text-[#0f1c33]">Utilisateurs actifs</p>
          <p className="mt-1 text-xs text-[#7a879c]">Sélection rapide</p>
          <div className="accueil-users-grid">
            {usersLoading ? (
              <p className="text-xs text-[#7a879c]">Chargement…</p>
            ) : suggestedUsers.length === 0 ? (
              <p className="rounded-xl border border-dashed border-[#d7deea] px-4 py-4 text-xs text-[#7a879c] sm:col-span-2">
                Aucun profil pour cette recherche.
              </p>
            ) : (
              suggestedUsers.map((user) => (
                <IdentityButton key={user.email} user={user} onSelect={onApplyIdentifier} />
              ))
            )}
          </div>
        </div>
      )}

      {/* Carrousel — slots réservés ; assets complémentaires non fournis dans le ZIP. */}
      <section
        className="accueil-carousel accueil-reveal accueil-reveal-delay-3"
        aria-label="Nos ouvrages et expertises"
      >
        <p className="accueil-carousel-title">Nos ouvrages &amp; expertises</p>
        <div className="accueil-carousel-track">
          {ACCUEIL_CAROUSEL_ITEMS.map((item) => (
            <div key={item.id} className="accueil-carousel-tile" data-asset-hint={item.assetHint}>
              <span className="accueil-carousel-tile-label">{item.title}</span>
              <span className="accueil-carousel-tile-miss">Asset à fournir</span>
            </div>
          ))}
        </div>
      </section>

      <footer className="accueil-column-footer accueil-reveal accueil-reveal-delay-4">
        <p className="accueil-teams-line">{ACCUEIL_IDENTITY.teamsHeadline}</p>
        <p className="accueil-signature-right">{ACCUEIL_IDENTITY.creatorSignature}</p>
      </footer>
    </div>
  )
}
