import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import RuntimeIdentity from '@/components/layout/RuntimeIdentity'
import { useAuth } from '@/hooks/useAuth'
import {
  resolveSeasonalEdition,
  writeForcedSeasonalEdition,
  SEASONAL_EDITION_IDS,
} from '@/lib/seasonalEdition'
import { authApi, clearAuthSessionLocal } from '@/services/api'
import AccueilContent from './AccueilContent'
import AccueilVisual from './AccueilVisual'
import { getAccueilEditionConfig } from './editionConfig'
import './accueil.css'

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

function normalizeValue(value) {
  return String(value || '')
    .trim()
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
}

function matchesIdentifier(user, identifier) {
  const normalizedIdentifier = normalizeValue(identifier)
  if (!normalizedIdentifier) return true

  const email = normalizeValue(user?.email)
  const emailPrefix = normalizeValue((user?.email || '').split('@')[0])
  const displayName = normalizeValue(user?.display_name)
  const nameParts = displayName.split(/[ ._-]+/).filter(Boolean)

  return (
    email.includes(normalizedIdentifier)
    || emailPrefix === normalizedIdentifier
    || displayName.includes(normalizedIdentifier)
    || nameParts.includes(normalizedIdentifier)
  )
}

function resolveAutoIdentifier(hint) {
  if (!hint || hint.auth_mode !== 'passwordless') return ''
  return String(hint.matched_email || hint.windows_username || '').trim()
}

let loginBootstrapCache = null

async function fetchLoginBootstrap() {
  if (loginBootstrapCache) return loginBootstrapCache

  loginBootstrapCache = (async () => {
    const data = await authApi.hint().catch(() => null)

    if (!data || data.auth_mode !== 'passwordless') {
      return { hint: data, users: [] }
    }

    const directory = await authApi.users().catch(() => [])
    const users = [...(Array.isArray(directory) ? directory : [])].sort((left, right) =>
      String(left.display_name || '').localeCompare(String(right.display_name || ''), 'fr-FR'),
    )
    return { hint: data || null, users }
  })()

  try {
    return await loginBootstrapCache
  } catch (error) {
    loginBootstrapCache = null
    throw error
  }
}

/**
 * Page d’accueil / connexion RaLab — composition référence V02.
 * Auth inchangée (proxy / access_key / passwordless).
 */
export default function AccueilPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const [identifier, setIdentifier] = useState('')
  const [accessKey, setAccessKey] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [hint, setHint] = useState(null)
  const [users, setUsers] = useState([])
  const [usersLoading, setUsersLoading] = useState(true)
  const [now] = useState(() => new Date())

  const { editionId, source: editionSource } = useMemo(
    () => resolveSeasonalEdition({ searchParams, now }),
    [searchParams, now],
  )
  const edition = useMemo(() => getAccueilEditionConfig(editionId, now), [editionId, now])

  useEffect(() => {
    let active = true
    clearAuthSessionLocal()

    async function loadLoginContext() {
      try {
        const { hint: data, users: sorted } = await fetchLoginBootstrap()
        if (!active) return
        setHint(data)
        setUsers(sorted)
        const autoIdentifier = resolveAutoIdentifier(data)
        if (autoIdentifier) setIdentifier(autoIdentifier)
      } finally {
        if (!active) return
        setUsersLoading(false)
      }
    }

    loadLoginContext()
    return () => { active = false }
  }, [])

  const authMode = hint?.auth_mode
  const isProxyMode = authMode === 'proxy'
  const isAccessKeyMode = authMode === 'access_key'

  const selectedUser = useMemo(() => {
    const normalizedIdentifier = normalizeValue(identifier)
    if (!normalizedIdentifier) return null
    const fromList = users.find((user) => matchesIdentifier(user, normalizedIdentifier))
    if (fromList) return fromList
    if (hint?.matched_email && normalizeValue(hint.matched_email) === normalizedIdentifier) {
      return {
        email: hint.matched_email,
        display_name: hint.matched_name || hint.matched_email,
        role_code: '',
        service_code: '',
      }
    }
    return null
  }, [hint, identifier, users])

  const suggestedUsers = useMemo(() => {
    if (isProxyMode || isAccessKeyMode || !users.length) return []
    const normalizedIdentifier = normalizeValue(identifier)
    const filtered = normalizedIdentifier
      ? users.filter((user) => matchesIdentifier(user, identifier))
      : users
    return filtered.slice(0, 6)
  }, [identifier, isAccessKeyMode, isProxyMode, users])

  function applyIdentifier(value) {
    setIdentifier(value)
    setError('')
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setLoading(true)
    try {
      clearAuthSessionLocal()
      await login(
        isProxyMode ? undefined : identifier,
        isAccessKeyMode ? accessKey : undefined,
      )
      loginBootstrapCache = null
      navigate('/', { replace: true })
    } catch (err) {
      setError(err.message || 'Utilisateur introuvable')
    } finally {
      setLoading(false)
    }
  }

  function forceEdition(nextId) {
    writeForcedSeasonalEdition(nextId)
    const next = new URLSearchParams(searchParams)
    if (!nextId || nextId === 'default') next.delete('edition')
    else next.set('edition', nextId)
    setSearchParams(next, { replace: true })
  }

  const showDevEditionBar = import.meta.env.DEV || searchParams.get('editionPreview') === '1'
  const [paysageReady, setPaysageReady] = useState(false)

  useEffect(() => {
    let active = true
    setPaysageReady(false)
    probeAsset(edition?.assets?.paysageBas).then((ok) => {
      if (active) setPaysageReady(Boolean(ok))
    })
    return () => { active = false }
  }, [edition?.assets?.paysageBas])

  const stageStyle = {
    ...(paysageReady
      ? {
          ['--accueil-paysage-url']: `url("${edition.assets.paysageBas}")`,
          ['--accueil-paysage-focal']: edition.paysageObjectPosition || '50% 78%',
        }
      : {}),
  }

  return (
    <div className="accueil-root" data-edition={edition.id}>
      <RuntimeIdentity placement="corner" />
      <div
        className={`accueil-stage${paysageReady ? ' has-paysage' : ''}`}
        style={stageStyle}
      >
        {/* Couches indépendantes : scène intérieure ≠ paysage institutionnel (continuité graphique). */}
        <div className="accueil-immersive-stack" aria-hidden="true">
          <div className="accueil-paysage-layer" />
          <AccueilVisual edition={edition} />
          <div className="accueil-depth-wash" />
          <div className="accueil-atmosphere" />
        </div>

        <section className="accueil-access-column" aria-label="Accueil RaLab">
          <AccueilContent
            edition={edition}
            authMode={authMode}
            hint={hint}
            identifier={identifier}
            accessKey={accessKey}
            selectedUser={selectedUser}
            suggestedUsers={suggestedUsers}
            usersLoading={usersLoading}
            loading={loading}
            error={error}
            onIdentifierChange={applyIdentifier}
            onAccessKeyChange={(value) => {
              setAccessKey(value)
              setError('')
            }}
            onSubmit={handleSubmit}
            onApplyIdentifier={applyIdentifier}
          />

          {showDevEditionBar ? (
            <div className="accueil-dev-bar" role="group" aria-label="Prévisualisation des éditions">
              <span className="text-[10px] font-semibold uppercase tracking-wide text-white/70">
                Édition ({editionSource})
              </span>
              {SEASONAL_EDITION_IDS.map((id) => (
                <button
                  key={id}
                  type="button"
                  aria-pressed={editionId === id}
                  onClick={() => forceEdition(id)}
                >
                  {id}
                </button>
              ))}
            </div>
          ) : null}
        </section>
      </div>
    </div>
  )
}
