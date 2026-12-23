import { useEffect, useState } from 'react'
import Modal from '@/components/ui/Modal'
import Button from '@/components/ui/Button'
import SignaturePinForm from '@/components/admin/SignaturePinForm'
import { authApi } from '@/services/api'
import { readProgrammingReturn } from '@/lib/sessionPreview'

function sessionEmail() {
  try {
    return String(JSON.parse(window.localStorage.getItem('ralab_user') || 'null')?.email || '')
  } catch {
    return ''
  }
}

export default function SignatureDialog({
  open,
  reference = '',
  indice = '',
  affaireRalab = '',
  affaireNge = '',
  chantier = '',
  signerName = '',
  signerRole = '',
  responsibility = '',
  declaration = '',
  image = '',
  busy = false,
  error = '',
  onCancel,
  onConfirm,
}) {
  const [pin, setPin] = useState('')
  const [pinState, setPinState] = useState(null)

  useEffect(() => {
    setPin('')
    if (!open) return undefined
    let cancelled = false
    authApi.signaturePin()
      .then((response) => { if (!cancelled) setPinState(response || null) })
      .catch(() => { if (!cancelled) setPinState(null) })
    return () => { cancelled = true }
  }, [open])

  function close() {
    if (busy) return
    setPin('')
    onCancel?.()
  }

  function confirm() {
    if (busy || !pin.trim()) return
    const entered = pin.trim()
    setPin('')
    onConfirm?.(entered)
  }

  return (
    <Modal open={open} onClose={close} title="Confirmer et signer" size="md">
      <div className="space-y-3 text-sm">
        <p><strong>Chrono :</strong> {reference || '—'}</p>
        <p><strong>Indice :</strong> {indice ? String(indice).padStart(2, '0') : '—'}</p>
        <p><strong>Affaire RaLab :</strong> {affaireRalab || '—'}</p>
        <p><strong>Affaire NGE :</strong> {affaireNge || '—'}</p>
        <p><strong>Chantier :</strong> {chantier || '—'}</p>
        <p><strong>Signataire :</strong> {signerName || '—'}</p>
        <p><strong>Fonction :</strong> {signerRole || '—'}</p>
        <p><strong>Responsabilité :</strong> {responsibility || '—'}</p>
        {image ? <img alt="" src={image} className="max-h-16 max-w-[220px] object-contain" /> : <p className="text-text-muted">Aucune signature graphique enregistrée.</p>}
        <p>{declaration}</p>
        <p className="text-text-muted">La signature porte sur le contenu déjà enregistré. Ce visa graphique n’est pas une signature électronique qualifiée.</p>
        {readProgrammingReturn()?.user?.email ? (
          <p className="text-text-muted">Prévisualisation : cet acte reste un essai et ne devient pas une signature officielle.</p>
        ) : null}
        <label className="block">
          Code PIN
          <input
            type="text"
            inputMode="numeric"
            autoComplete="one-time-code"
            autoCorrect="off"
            autoCapitalize="off"
            spellCheck={false}
            name="ralab-signature-pin"
            readOnly
            value={pin}
            onFocus={(event) => event.currentTarget.removeAttribute('readonly')}
            onChange={(event) => setPin(event.target.value.replace(/\D/g, '').slice(0, 8))}
            className="mt-1 w-full rounded border border-border px-2 py-1"
            style={{ WebkitTextSecurity: 'disc' }}
          />
        </label>
        {pinState && !pinState.configured ? <p className="text-text-muted">Aucun PIN n’est défini. Créez-le dans votre fiche avant de signer.</p> : null}
        {pinState?.locked ? <p className="text-danger">PIN temporairement bloqué.</p> : null}
        {pinState?.reset_pending ? <p>Une réinitialisation est en attente. Définissez d’abord votre nouveau PIN.</p> : null}
        <SignaturePinForm email={sessionEmail()} compact />
        {error ? (
          <p role="alert" className="rounded border border-[#e7b4b4] bg-[#fff5f5] px-3 py-2 text-[13px] text-[#a32d2d]">
            {error}
          </p>
        ) : null}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={close} disabled={busy}>Annuler</Button>
          <Button type="button" onClick={confirm} disabled={busy || !pin.trim()}>{busy ? 'Signature…' : 'Confirmer et signer'}</Button>
        </div>
      </div>
    </Modal>
  )
}
