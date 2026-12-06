import { useState } from 'react'
import Modal from '@/components/ui/Modal'
import Button from '@/components/ui/Button'
import SignaturePinForm from '@/components/admin/SignaturePinForm'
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
  signerName = '',
  responsibility = '',
  declaration = '',
  image = '',
  busy = false,
  error = '',
  onCancel,
  onConfirm,
}) {
  const [pin, setPin] = useState('')

  function close() {
    if (busy) return
    setPin('')
    onCancel?.()
  }

  function confirm() {
    if (busy || !pin.trim()) return
    onConfirm?.(pin.trim())
  }

  return (
    <Modal open={open} onClose={close} title="Confirmer et signer" size="md">
      <div className="space-y-3 text-sm">
        <p><strong>Document :</strong> {reference || '—'}</p>
        <p><strong>Signataire :</strong> {signerName || '—'}</p>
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
            type="password"
            inputMode="numeric"
            autoComplete="off"
            value={pin}
            onChange={(event) => setPin(event.target.value)}
            className="mt-1 w-full rounded border border-border px-2 py-1"
          />
        </label>
        <SignaturePinForm email={sessionEmail()} />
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
