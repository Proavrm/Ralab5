import { useEffect, useState } from 'react'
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

export default function SignaturePinForm({ email }) {
  const [currentPin, setCurrentPin] = useState('')
  const [pin, setPin] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [identity, setIdentity] = useState('')
  const [reset, setReset] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [configured, setConfigured] = useState(false)
  const [preview, setPreview] = useState(false)
  const own = sessionEmail() && sessionEmail() === String(email || '').toLowerCase()

  useEffect(() => {
    if (!own) return undefined
    let cancelled = false
    authApi.signaturePin()
      .then((response) => {
        if (cancelled) return
        setConfigured(Boolean(response?.configured))
        setPreview(Boolean(response?.preview))
      })
      .catch(() => {})
    return () => { cancelled = true }
  }, [own])

  if (!own) {
    return <p className="mt-4 text-xs text-text-muted">Seul le titulaire du compte peut définir son code PIN. Un administrateur ne signe pas à sa place.</p>
  }

  async function savePin() {
    setMessage('')
    setError('')
    try {
      const response = await authApi.saveSignaturePin({
        identity_email: identity,
        pin,
        pin_confirmation: confirmation,
        current_pin: currentPin,
        reset,
      })
      setConfigured(true)
      setPreview(Boolean(response?.preview))
      setPin('')
      setConfirmation('')
      setCurrentPin('')
      setReset(false)
      setMessage(response?.preview ? 'PIN d’essai enregistré. Le PIN du titulaire n’est pas modifié.' : 'Code PIN enregistré.')
    } catch (err) {
      setError(err?.message || 'Enregistrement du PIN refusé.')
    }
  }

  return (
    <div className="mt-4 rounded-2xl border border-[#d9ddd7] p-3">
      <p className="text-sm font-semibold text-text">Code PIN de signature</p>
      <p className="mt-1 text-xs text-text-muted">
        {preview
          ? 'Prévisualisation : ce PIN d’essai est distinct du PIN personnel du titulaire.'
          : configured
            ? 'Un PIN est déjà défini. La modification demande le PIN actuel. L’oubli se réinitialise avec l’adresse officielle.'
            : 'Aucun PIN n’est encore défini.'}
      </p>
      <div className="mt-3 grid gap-2">
        <Input value={identity} onChange={(event) => setIdentity(event.target.value)} placeholder="Confirmez votre adresse officielle" />
        {configured && !reset ? <Input type="password" value={currentPin} onChange={(event) => setCurrentPin(event.target.value)} placeholder="PIN actuel" autoComplete="off" /> : null}
        <Input type="password" value={pin} onChange={(event) => setPin(event.target.value)} placeholder="Nouveau PIN" autoComplete="off" />
        <Input type="password" value={confirmation} onChange={(event) => setConfirmation(event.target.value)} placeholder="Confirmation du PIN" autoComplete="off" />
        <label className="flex items-center gap-2 text-xs text-text-muted">
          <input type="checkbox" checked={reset} onChange={(event) => setReset(event.target.checked)} />
          Réinitialiser un PIN oublié
        </label>
        {message ? <p className="text-xs text-[#1d6b3a]">{message}</p> : null}
        {error ? <p className="text-xs text-danger">{error}</p> : null}
        <Button type="button" onClick={() => { void savePin() }}>Enregistrer le PIN</Button>
      </div>
    </div>
  )
}
