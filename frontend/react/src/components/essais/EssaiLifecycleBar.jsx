import { useEffect, useState } from 'react'
import { isFeuilleRapportLocked } from '@/lib/essaiValidation'
import { formatAuditInstant } from '@/lib/auditTime'
import { authApi, rapportsValidationApi } from '@/services/api'
import SignatureDialog from '@/components/rapports/SignatureDialog'
import { REALISATION_DATE_REQUIRED, realisationDateMissing } from '@/lib/realisationDate'

function trialStatusLabel(lifecycle, validation, locked) {
  const operational = String(lifecycle?.operational_status || '').trim()
  const documentary = String(lifecycle?.lifecycle_status || validation?.status || '').trim()
  const parts = []
  if (operational) parts.push(`Essai ${operational}`)
  if (documentary && documentary !== operational) parts.push(documentary)
  if (!parts.length) parts.push(documentary || 'Brouillon')
  if (locked) parts.push('verrouillé')
  return parts.join(' — ')
}

function sessionUser() {
  try {
    return JSON.parse(window.localStorage.getItem('ralab_user') || 'null') || {}
  } catch {
    return {}
  }
}

export default function EssaiLifecycleBar({ validation, lifecycle, reportId, onReload, placement = 'card', beforeSubmit, prepareSignature, enableDocumentSignatures = false, dirty = false, designatedRedacteur = '', signedRealisation = '', realDate }) {
  const locked = Boolean(lifecycle?.lifecycle_locked) || isFeuilleRapportLocked(validation)
  const status = String(lifecycle?.lifecycle_status || validation?.status || 'Brouillon').trim() || 'Brouillon'
  const revision = Number(lifecycle?.working_revision || 0) || 1
  const validatedBy = String(lifecycle?.validated_by || '').trim()
  const validatedAt = formatAuditInstant(lifecycle?.validated_at)
  const href = reportId
    ? `/rapports/validation?report=${encodeURIComponent(String(reportId))}`
    : '/rapports/validation'
  const canSubmit = !locked && ['Brouillon', 'En cours', 'Programmé', 'Terminé'].includes(status)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [signers, setSigners] = useState([])
  const [redacteur, setRedacteur] = useState('')
  const [pendingAct, setPendingAct] = useState('')
  const [visa, setVisa] = useState(null)
  const actor = sessionUser()

  useEffect(() => {
    if (!enableDocumentSignatures || !reportId) return undefined
    let cancelled = false
    rapportsValidationApi.signataires(reportId)
      .then((response) => { if (!cancelled) setSigners(response?.signataires || []) })
      .catch(() => { if (!cancelled) setSigners([]) })
    authApi.signaturePin()
      .then((response) => { if (!cancelled) setVisa(response || null) })
      .catch(() => { if (!cancelled) setVisa(null) })
    return () => { cancelled = true }
  }, [enableDocumentSignatures, reportId])

  useEffect(() => {
    if (designatedRedacteur) setRedacteur(designatedRedacteur)
  }, [designatedRedacteur])

  async function designate(email) {
    setRedacteur(email)
    if (!email || !reportId) return
    try {
      await rapportsValidationApi.designateRedacteur(reportId, { email })
    } catch (err) {
      setError(err?.message || 'Désignation du rédacteur refusée.')
    }
  }

  function assertRealDate() {
    if (realDate === undefined) return true
    if (!realisationDateMissing(realDate)) return true
    setError(REALISATION_DATE_REQUIRED)
    return false
  }

  async function readyToSign() {
    if (!assertRealDate()) return false
    if (typeof prepareSignature === 'function') {
      const prepared = await prepareSignature()
      if (prepared === false) {
        setError("L'instantané métrologique de la date d'essai n'a pas pu être enregistré.")
        return false
      }
      if (prepared === 'clean') return true
    }
    if (dirty) {
      setError('Enregistrez les modifications avant de signer.')
      return false
    }
    return true
  }

  async function confirmSignature(pin) {
    if (!reportId || !pendingAct) return
    if (!(await readyToSign())) return
    setBusy(true)
    setError('')
    try {
      const response = await rapportsValidationApi.sign(reportId, {
        responsibility: pendingAct,
        pin,
        identity_email: actor.email || '',
      })
      setPendingAct('')
      if (response?.preview) setNotice(response.message || 'Acte de test enregistré. Il ne devient pas une signature officielle.')
      if (typeof onReload === 'function') await onReload()
    } catch (err) {
      setError(err?.message || 'Signature refusée.')
    } finally {
      setBusy(false)
    }
  }

  async function submitToValidation() {
    if (!reportId || busy) return
    if (!assertRealDate()) return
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
      if (response?.preview) {
        setNotice(response.message || 'Acte de test enregistré. Le circuit officiel n’est pas modifié.')
        return
      }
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

  const stateLabel = trialStatusLabel(lifecycle, validation, locked)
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
        </span>
        <span className="text-[11px] text-text-muted">
          Révision de travail {revision}
          {validatedBy ? ` · Validé par ${validatedBy}` : ''}
          {validatedAt ? ` · ${validatedAt}` : ''}
        </span>
        {enableDocumentSignatures && !locked ? (
          <>
            <button type="button" disabled={busy} onClick={() => { void (async () => { if (!(await readyToSign())) return; setError(''); setPendingAct('realisation') })() }} className="rounded-lg border border-border bg-white px-3 py-1.5 text-[12px] font-medium text-nge" title={signedRealisation ? `Déjà signé : ${signedRealisation}` : 'Chaque opérateur signe pour lui-même'}>Terminer et signer</button>
            <select value={redacteur} onChange={(event) => { void designate(event.target.value) }} className="rounded-lg border border-border bg-white px-2 py-1 text-[12px]">
              <option value="">Rédacteur</option>
              {signers.map((person) => <option key={person.email} value={person.email}>{person.display_name || person.email}</option>)}
            </select>
            <button type="button" disabled={busy || !redacteur} onClick={() => { void (async () => { if (!(await readyToSign())) return; setError(''); setPendingAct('redaction') })() }} className="rounded-lg border border-border bg-white px-3 py-1.5 text-[12px] font-medium text-nge">Signer la rédaction</button>
          </>
        ) : null}
        {submitButton}
        {historyLink}
        <SignatureDialog
          open={Boolean(pendingAct)}
          reference={reportId}
          signerName={actor.display_name || actor.email || ''}
          responsibility={pendingAct === 'realisation' ? 'Réalisation' : 'Rédaction'}
          declaration={pendingAct === 'realisation'
            ? 'Je confirme avoir réalisé les mesures et observations enregistrées.'
            : 'Je confirme la rédaction du rapport finalisé.'}
          image={visa?.signature_image_data || ''}
          busy={busy}
          error={error}
          onCancel={() => setPendingAct('')}
          onConfirm={confirmSignature}
        />
        {notice ? <span className="text-[12px] text-[#1d4e89]">{notice}</span> : null}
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
      {notice ? <p className="mt-2 text-[12px] text-[#1d4e89]">{notice}</p> : null}
      {error ? <p className="mt-2 text-[12px] text-[#a32d2d]">{error}</p> : null}
    </div>
  )
}
