import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import Button from '@/components/ui/Button'
import Input from '@/components/ui/Input'
import { authApi } from '@/services/api'

function sessionEmail() {
  try {
    return String(JSON.parse(window.localStorage.getItem('ralab_user') || 'null')?.email || '').toLowerCase()
  } catch {
    return ''
  }
}

function formatWhen(value) {
  const text = String(value || '').trim()
  if (!text) return ''
  const [date, time] = text.split(' ')
  if (!date) return text
  const [year, month, day] = date.split('-')
  if (!day) return text
  return time ? `${day}/${month}/${year} ${time} UTC` : `${day}/${month}/${year}`
}

export default function SignaturePinForm({ email, compact = false }) {
  const [currentPin, setCurrentPin] = useState('')
  const [pin, setPin] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [activationCode, setActivationCode] = useState('')
  const [identity, setIdentity] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [status, setStatus] = useState(null)
  const own = sessionEmail() && sessionEmail() === String(email || '').toLowerCase()

  function reload() {
    return authApi.signaturePin().then((response) => setStatus(response || null))
  }

  useEffect(() => {
    if (!own) return undefined
    let cancelled = false
    authApi.signaturePin()
      .then((response) => { if (!cancelled) setStatus(response || null) })
      .catch(() => {})
    return () => { cancelled = true }
  }, [own])

  if (!own) {
    return <p className="mt-4 text-xs text-text-muted">Seul le titulaire du compte peut définir son code PIN. Un administrateur ne le choisit pas et ne le voit pas.</p>
  }

  const configured = Boolean(status?.configured)
  const pending = Boolean(status?.reset_pending)
  const locked = Boolean(status?.locked)
  const showEditor = !compact && (configured || pending)

  async function savePin() {
    setMessage('')
    setError('')
    try {
      const response = await authApi.saveSignaturePin({
        identity_email: identity,
        pin,
        pin_confirmation: confirmation,
        current_pin: currentPin,
        activation_code: activationCode,
      })
      setPin('')
      setConfirmation('')
      setCurrentPin('')
      setActivationCode('')
      await reload()
      setMessage(response?.preview ? 'PIN d’essai enregistré. Le PIN du titulaire n’est pas modifié.' : 'Code PIN enregistré.')
    } catch (err) {
      setError(err?.message || 'Enregistrement du PIN refusé.')
    }
  }

  return (
    <div className="mt-4 rounded-2xl border border-[#d9ddd7] p-3">
      <p className="text-sm font-semibold text-text">Code PIN personnel</p>
      <p className="mt-1 text-xs text-text-muted">
        {status?.preview
          ? 'Prévisualisation : ce PIN d’essai est distinct du PIN personnel du titulaire.'
          : configured
            ? `PIN défini${status?.set_at ? ` le ${formatWhen(status.set_at)}` : ''}.`
            : 'PIN non défini.'}
      </p>
      {locked ? <p className="mt-1 text-xs text-danger">Blocage temporaire jusqu’à {formatWhen(status?.locked_until)}.</p> : null}
      {pending ? <p className="mt-1 text-xs text-text">Une autorisation est ouverte jusqu’au {formatWhen(status?.reset_expires_at)}. Saisissez le code remis par l’administrateur, puis choisissez vous-même le PIN. Ce code n’est pas le PIN.</p> : null}
      {!pending && configured ? <p className="mt-1 text-xs text-text-muted">PIN oublié : contactez un administrateur d’autorisations. La session ouverte ne permet pas de le remplacer.</p> : null}
      {!pending && !configured ? <p className="mt-1 text-xs text-text-muted">La création du premier PIN est autorisée par un administrateur d’autorisations. La session ouverte ne suffit pas.</p> : null}
      {compact ? (
        <p className="mt-2 text-xs">
          <Link to="/compte/signature" className="text-nge underline">Gérer mon code PIN</Link>
        </p>
      ) : null}
      {!compact && (configured || pending) ? (
        <div className="mt-3 grid gap-2">
          <Input value={identity} onChange={(event) => setIdentity(event.target.value)} placeholder="Confirmez votre adresse officielle" autoComplete="username" />
          {configured && !pending ? <Input type="password" value={currentPin} onChange={(event) => setCurrentPin(event.target.value)} placeholder="PIN actuel" autoComplete="off" /> : null}
          {pending && status?.reset_channel === 'admin' ? <Input value={activationCode} onChange={(event) => setActivationCode(event.target.value.toUpperCase())} placeholder="Code remis par l’administrateur" autoComplete="off" maxLength={8} /> : null}
          {showEditor || configured ? (
            <>
              <Input type="password" inputMode="numeric" maxLength={6} value={pin} onChange={(event) => setPin(event.target.value)} placeholder={configured && !pending ? 'Nouveau PIN à six chiffres' : 'PIN à six chiffres'} autoComplete="off" />
              <Input type="password" inputMode="numeric" maxLength={6} value={confirmation} onChange={(event) => setConfirmation(event.target.value)} placeholder="Confirmation du PIN" autoComplete="off" />
            </>
          ) : null}
          {message ? <p className="text-xs text-[#1d6b3a]">{message}</p> : null}
          {error ? <p className="text-xs text-danger">{error}</p> : null}
          <Button type="button" onClick={() => { void savePin() }}>{pending ? 'Définir mon PIN' : 'Modifier mon PIN'}</Button>
        </div>
      ) : null}
    </div>
  )
}
