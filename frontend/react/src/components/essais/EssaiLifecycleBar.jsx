import { useState } from 'react'
import { isFeuilleRapportLocked } from '@/lib/essaiValidation'
import { rapportsValidationApi } from '@/services/api'

export default function EssaiLifecycleBar({ validation, lifecycle, reportId, onReload, placement = 'card', beforeSubmit }) {
  const locked = Boolean(lifecycle?.lifecycle_locked) || isFeuilleRapportLocked(validation)
  const status = String(lifecycle?.lifecycle_status || validation?.status || 'Brouillon').trim() || 'Brouillon'
  const revision = Number(lifecycle?.working_revision || 0) || 1
  const validatedBy = String(lifecycle?.validated_by || '').trim()
  const validatedAt = String(lifecycle?.validated_at || '').trim()
  const href = reportId
    ? `/rapports/validation?report=${encodeURIComponent(String(reportId))}`
    : '/rapports/validation'
  const canSubmit = !locked && ['Brouillon', 'En cours', 'Programmé', 'Terminé'].includes(status)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submitToValidation() {
    if (!reportId || busy) return
    if (typeof beforeSubmit === 'function') {
      const allowed = await beforeSubmit()
      if (allowed === false) return
    }
    setBusy(true)
    setError('')
    try {
      const response = await rapportsValidationApi.updateStatus(reportId, {
        action: 'submit',
        status: 'À valider',
      })
      if (response?.persisted === false) {
        setError("Impossible de soumettre à la validation.")
        return
      }
      if (typeof onReload === 'function') {
        await onReload()
      }
    } catch (err) {
      setError(err?.message || 'Soumission refusée.')
    } finally {
      setBusy(false)
    }
  }

  const stateLabel = locked ? 'Essai verrouillé' : status === 'Correction demandée' ? 'Correction en cours' : 'Essai en préparation'
  const submitButton = canSubmit && reportId ? (
    <button
      type="button"
      disabled={busy}
      onClick={submitToValidation}
      className="rounded-lg border border-nge bg-nge px-3 py-1.5 text-[12px] font-medium text-white hover:opacity-90 disabled:opacity-60"
    >
      {busy ? 'Envoi…' : 'Soumettre à validation'}
    </button>
  ) : null
  const historyLink = (
    <a href={href} className="rounded-lg border border-border bg-white px-3 py-1.5 text-[12px] font-medium text-nge hover:bg-slate-50">
      Validation / historique
    </a>
  )

  if (placement === 'bar') {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[12px] font-semibold text-text" title={locked ? 'Consultation et impression disponibles. Toute modification exige un déverrouillage justifié.' : undefined}>
          {stateLabel}
          <span className="ml-2 font-normal text-text-muted">— {status}</span>
        </span>
        <span className="text-[11px] text-text-muted">
          Révision de travail {revision}
          {validatedBy ? ` · Validé par ${validatedBy}` : ''}
          {validatedAt ? ` · ${validatedAt}` : ''}
        </span>
        {submitButton}
        {historyLink}
        {error ? <span className="text-[12px] text-[#a32d2d]">{error}</span> : null}
      </div>
    )
  }

  return (
    <div className={`rounded-xl border px-4 py-3 text-sm ${locked ? 'border-slate-300 bg-slate-50 text-slate-900' : 'border-border bg-surface text-text'}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="font-semibold">
            {stateLabel}
            <span className="ml-2 font-normal text-text-muted">— {status}</span>
          </p>
          <p className="mt-1 text-[12px] text-text-muted">
            Révision de travail {revision}
            {validatedBy ? ` · Validé par ${validatedBy}` : ''}
            {validatedAt ? ` · ${validatedAt}` : ''}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {submitButton}
          {historyLink}
        </div>
      </div>
      {locked ? (
        <p className="mt-2 text-[12px] text-text-muted">
          Consultation et impression disponibles. Toute modification exige un déverrouillage justifié.
        </p>
      ) : null}
      {error ? <p className="mt-2 text-[12px] text-[#a32d2d]">{error}</p> : null}
    </div>
  )
}
