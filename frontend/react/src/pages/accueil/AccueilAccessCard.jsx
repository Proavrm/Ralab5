import { ArrowRight, Building2, UserRound } from 'lucide-react'
import { ACCUEIL_IDENTITY } from './editionConfig'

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
      <UserRound size={16} className="mt-0.5 shrink-0 text-[#F6BE00]" />
      <span className="min-w-0">
        <strong className="truncate">{user.display_name}</strong>
        <span className="truncate">{user.email}</span>
      </span>
    </button>
  )
}

/**
 * Carte d’accès — largeur max propre (ne contraint pas le reste de la composition).
 * Auth inchangée. Mode proxy : Bienvenue + identité + Accéder à RaLab.
 */
export default function AccueilAccessCard({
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

  const recognizedName = hint?.matched_name
    || hint?.proxy_identity
    || selectedUser?.display_name
    || null

  return (
    <div className="accueil-access-card-wrap">
      <div className="accueil-access-card">
        <div className="accueil-access-card-logo">
          <img
            src={ACCUEIL_IDENTITY.logoReserve}
            alt=""
            width={160}
            height={40}
            draggable={false}
          />
        </div>

        <h2>{ACCUEIL_IDENTITY.welcomeTitle}</h2>
        <p className="accueil-access-sub">{ACCUEIL_IDENTITY.welcomeSub}</p>

        {isProxyMode ? (
          <div className="accueil-identity-box accueil-identity-box--proxy">
            <p className="label">Identité utilisateur</p>
            <p className="accueil-identity-name">
              {recognizedName || (hint?.can_auto_login ? 'Utilisateur reconnu' : 'Non transmise')}
            </p>
            {!hint?.can_auto_login ? (
              <p className="accueil-identity-warn">Aucun utilisateur RaLab associé à cette identité.</p>
            ) : null}
          </div>
        ) : null}

        {!isProxyMode && isAccessKeyMode ? (
          <div className="accueil-mode-box">
            <p className="label">Mode test externe</p>
            <p className="mt-1 text-xs text-[#7a879c]">
              {accessKeyAllowsAllUsers
                ? 'Test hors VPN — tous les utilisateurs actifs acceptés.'
                : 'Test hors VPN — emails autorisés uniquement.'}
            </p>
          </div>
        ) : null}

        {!isProxyMode && !isAccessKeyMode && hint?.windows_username ? (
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
          {isProxyMode ? null : isAccessKeyMode ? (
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

      {!isProxyMode && !isAccessKeyMode ? (
        <div className="accueil-users-card">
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
      ) : null}
    </div>
  )
}
