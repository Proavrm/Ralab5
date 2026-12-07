import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import Modal from '@/components/ui/Modal'
import Button from '@/components/ui/Button'
import { adminApi } from '@/services/api'

function formatWhen(value) {
  const text = String(value || '').trim()
  if (!text) return '—'
  return text
}

export function PinRecoveryModeControl() {
  const queryClient = useQueryClient()
  const query = useQuery({
    queryKey: ['pin-security-settings'],
    queryFn: () => adminApi.pinSecurity.settings(),
  })
  const save = useMutation({
    mutationFn: (mode) => adminApi.pinSecurity.updateSettings(mode),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['pin-security-settings'] }),
  })
  const mode = query.data?.recovery_mode || 'admin'
  return (
    <label className="mt-2 flex flex-wrap items-center gap-2 text-xs text-text-muted">
      Récupération du PIN
      <select
        value={mode}
        onChange={(event) => save.mutate(event.target.value)}
        className="rounded border border-border bg-surface px-2 py-1 text-text"
      >
        <option value="admin">Réinitialisation administrative uniquement</option>
        <option value="email" disabled>Récupération par email uniquement — envoi non opérationnel</option>
        <option value="both" disabled>Les deux modes — envoi non opérationnel</option>
      </select>
      {save.error ? <span className="text-danger">{save.error.message}</span> : null}
    </label>
  )
}

export default function PinSecurityModal({ email, open, onClose }) {
  const queryClient = useQueryClient()
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [handedCode, setHandedCode] = useState('')
  const [handedPurpose, setHandedPurpose] = useState('')

  const query = useQuery({
    queryKey: ['pin-security', email],
    queryFn: () => adminApi.users.pinSecurity(email),
    enabled: open && !!email,
  })

  const refresh = () => queryClient.invalidateQueries({ queryKey: ['pin-security', email] })

  const authorize = useMutation({
    mutationFn: () => adminApi.users.authorizePinReset(email, reason.trim()),
    onSuccess: (response) => {
      setReason('')
      setError('')
      setHandedCode(String(response?.activation_code || ''))
      setHandedPurpose(response?.purpose === 'creation' ? 'créer' : 'remplacer')
      refresh()
    },
    onError: (err) => setError(err?.message || 'Autorisation refusée.'),
  })

  const revoke = useMutation({
    mutationFn: () => adminApi.users.revokePinReset(email, reason.trim()),
    onSuccess: () => { setReason(''); setError(''); refresh() },
    onError: (err) => setError(err?.message || 'Révocation refusée.'),
  })

  const sessions = useMutation({
    mutationFn: () => adminApi.users.revokeSessions(email),
    onSuccess: () => { setError(''); refresh() },
    onError: (err) => setError(err?.message || 'Révocation des sessions refusée.'),
  })

  const data = query.data

  return (
    <Modal open={open} onClose={onClose} title="Sécurité du PIN" size="lg">
      {query.isLoading ? <p className="text-xs text-text-muted">Chargement…</p> : null}
      {query.error ? <p className="text-xs text-danger">{query.error.message}</p> : null}
      {data ? (
        <div className="grid gap-3 text-sm">
          <p>Compte : {email}</p>
          <p>PIN : {data.configured ? 'défini' : 'non défini'}{data.set_at ? ` — dernière définition ${formatWhen(data.set_at)}` : ''}</p>
          <p>Blocage : {data.locked ? `jusqu’à ${formatWhen(data.locked_until)}` : 'aucun'}</p>
          <p>Autorisation : {data.reset_pending ? `en attente jusqu’au ${formatWhen(data.reset_expires_at)}` : 'aucune en attente'}</p>
          {!data.schema_ready ? <p className="text-text-muted">L’historique et l’autorisation seront disponibles après la mise à jour de la base, qui n’est pas encore appliquée.</p> : null}
          <label className="grid gap-1 text-xs">
            Motif obligatoire
            <textarea value={reason} onChange={(event) => setReason(event.target.value)} rows={3} className="rounded border border-border px-2 py-1 text-sm" />
          </label>
          {handedCode ? (
            <p className="rounded border border-border bg-surface px-2 py-2 text-sm">
              Code à remettre en main propre pour {handedPurpose || 'définir'} le PIN : <strong>{handedCode}</strong>. Il expire dans quinze minutes, ne sert qu’une fois et n’est pas le PIN. Il ne sera plus affiché.
            </p>
          ) : null}
          {error ? <p className="text-xs text-danger">{error}</p> : null}
          <div className="flex flex-wrap gap-2">
            {!data.reset_pending ? (
              <Button type="button" onClick={() => authorize.mutate()} disabled={!reason.trim() || authorize.isPending}>
                {data.configured ? 'Autoriser la réinitialisation du PIN' : 'Autoriser la création du PIN'}
              </Button>
            ) : (
              <Button type="button" variant="secondary" onClick={() => revoke.mutate()} disabled={!reason.trim() || revoke.isPending}>Révoquer l’autorisation</Button>
            )}
            <Button type="button" variant="secondary" onClick={() => sessions.mutate()} disabled={sessions.isPending}>Révoquer les sessions</Button>
          </div>
          <div>
            <p className="font-semibold">Historique</p>
            <ul className="mt-1 max-h-48 overflow-auto text-xs text-text-muted">
              {(data.events || []).length ? data.events.map((event, index) => (
                <li key={`${event.occurred_at}-${index}`}>{event.occurred_at} — {event.event_type} — {event.result} — {event.actor_email}{event.reason ? ` — ${event.reason}` : ''}</li>
              )) : <li>Aucun événement enregistré.</li>}
            </ul>
          </div>
        </div>
      ) : null}
    </Modal>
  )
}
