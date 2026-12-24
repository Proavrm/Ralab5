import { useEffect, useState } from 'react'
import { isFeuilleRapportLocked } from '@/lib/essaiValidation'
import { formatAuditInstant } from '@/lib/auditTime'
import { authApi, feuillesTerrainApi, rapportsValidationApi } from '@/services/api'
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

export default function EssaiLifecycleBar({
  validation,
  lifecycle,
  reportId,
  onReload,
  placement = 'card',
  beforeSubmit,
  prepareSignature,
  enableDocumentSignatures = false,
  dirty = false,
  designatedRedacteur = '',
  signedRealisation = '',
  realDate,
  documentIdentity = null,
}) {
  const locked = Boolean(lifecycle?.lifecycle_locked) || isFeuilleRapportLocked(validation)
  const status = String(lifecycle?.lifecycle_status || validation?.status || 'Brouillon').trim() || 'Brouillon'
  const revision = Number(lifecycle?.working_revision || 0) || 1
  const validatedBy = String(lifecycle?.validated_by || '').trim()
  const validatedAt = formatAuditInstant(lifecycle?.validated_at)
  const href = reportId
    ? `/rapports/validation?report=${encodeURIComponent(String(reportId))}`
    : '/rapports/validation'
  const actor = sessionUser()
  const actorEmail = String(actor.email || '').trim().toLowerCase()
  const realisationAlreadySigned = Boolean(String(signedRealisation || '').trim())
  const operationalDone = ['terminé', 'termine', 'terminée', 'terminee'].includes(String(lifecycle?.operational_status || lifecycle?.statut || '').trim().toLowerCase())
  const canSignRealisation = enableDocumentSignatures && !locked && status === 'Brouillon' && revision <= 1 && !realisationAlreadySigned && !operationalDone
  const [competenceAck, setCompetenceAck] = useState('')
  const canSignSubmit = enableDocumentSignatures && !locked && status === 'Brouillon'
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [signers, setSigners] = useState([])
  const [redacteur, setRedacteur] = useState('')
  const [pendingAct, setPendingAct] = useState('')
  const [visa, setVisa] = useState(null)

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
    let ack = competenceAck
    if (pendingAct === 'redaction' && typeof beforeSubmit === 'function') {
      const allowed = await beforeSubmit()
      if (allowed === false) return
      if (typeof allowed === 'string' && allowed.trim()) {
        ack = allowed.trim()
        setCompetenceAck(ack)
      }
    }
    setBusy(true)
    setError('')
    try {
      if (typeof onReload === 'function') await onReload()
      let generation = Number(lifecycle?.write_generation || 0) || undefined
      const feuilleUid = String(reportId || '').includes(':') ? String(reportId).split(':')[1] : ''
      if (feuilleUid) {
        const current = await feuillesTerrainApi.get(feuilleUid)
        generation = Number(current?.write_generation || generation || 0) || undefined
      }
      const response = await rapportsValidationApi.sign(reportId, {
        responsibility: pendingAct,
        pin,
        identity_email: actor.email || '',
        competence_ack: pendingAct === 'redaction' ? ack : '',
        write_generation: generation,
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

  const stateLabel = trialStatusLabel(lifecycle, validation, locked)
  const historyLink = (
    <a href={href} className="rounded-lg border border-border bg-white px-3 py-1.5 text-[12px] font-medium text-nge hover:bg-slate-50">
      Validation / historique
    </a>
  )
  const identity = documentIdentity || {}
  const redactionLabel = revision > 1 ? 'Signer et soumettre à validation' : 'Signer et soumettre à validation'

  const signatureActions = enableDocumentSignatures && !locked && status === 'Brouillon' ? (
    <>
      {canSignRealisation ? (
        <button type="button" disabled={busy} onClick={() => { void (async () => { if (!(await readyToSign())) return; setError(''); setPendingAct('realisation') })() }} className="rounded-lg border border-border bg-white px-3 py-1.5 text-[12px] font-medium text-nge">Terminer et signer</button>
      ) : null}
      <select value={redacteur} onChange={(event) => { void designate(event.target.value) }} className="rounded-lg border border-border bg-white px-2 py-1 text-[12px]">
        <option value="">{revision > 1 ? 'Réviseur' : 'Rédacteur'}</option>
        {signers.map((person) => <option key={person.email} value={person.email}>{person.display_name || person.email}</option>)}
      </select>
      {canSignSubmit ? (
        <button type="button" disabled={busy || !redacteur || (redacteur && actorEmail && redacteur !== actorEmail)} onClick={() => { void (async () => { if (!(await readyToSign())) return; setError(''); setPendingAct('redaction') })() }} className="rounded-lg border border-nge bg-nge px-3 py-1.5 text-[12px] font-medium text-white">{redactionLabel}</button>
      ) : null}
    </>
  ) : null

  const dialog = (
    <SignatureDialog
      open={Boolean(pendingAct)}
      reference={identity.chrono || reportId}
      indice={identity.indice || revision}
      affaireRalab={identity.affaireRalab || ''}
      affaireNge={identity.affaireNge || ''}
      chantier={identity.chantier || ''}
      signerName={actor.display_name || actor.email || ''}
      signerRole={visa?.signature_role_title || ''}
      responsibility={pendingAct === 'realisation' ? 'Réalisé par' : (revision > 1 ? 'Révisé par' : 'Rédigé par')}
      declaration={pendingAct === 'realisation'
        ? 'Je confirme avoir réalisé les mesures et observations enregistrées.'
        : (revision > 1
          ? 'Je confirme avoir révisé les données, les résultats et les conclusions du présent rapport et en assume la responsabilité en qualité de réviseur.'
          : 'Je confirme avoir vérifié les données, les résultats et les conclusions du présent rapport et en assume la responsabilité en qualité de rédacteur.')}
      image={visa?.signature_image_data || ''}
      busy={busy}
      error={error}
      onCancel={() => setPendingAct('')}
      onConfirm={confirmSignature}
    />
  )

  if (placement === 'bar') {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[12px] font-semibold text-text" title={locked ? 'Consultation disponible. Le contenu soumis est en lecture seule.' : undefined}>
          {stateLabel}
        </span>
        <span className="text-[11px] text-text-muted">
          Indice {String(revision).padStart(2, '0')}
          {validatedBy ? ` · Validé par ${validatedBy}` : ''}
          {validatedAt ? ` · ${validatedAt}` : ''}
        </span>
        {signatureActions}
        {historyLink}
        {dialog}
        {notice ? <span className="text-[12px] text-[#1d4e89]">{notice}</span> : null}
        {error ? <span className="text-[12px] text-[#a32d2d]">{error}</span> : null}
      </div>
    )
  }

  return (
    <div className={`rounded-xl border px-4 py-3 text-sm ${locked ? 'border-slate-300 bg-slate-50 text-slate-900' : 'border-border bg-surface text-text'}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="font-semibold">{stateLabel}</p>
          <p className="mt-1 text-[12px] text-text-muted">
            Indice {String(revision).padStart(2, '0')}
            {validatedBy ? ` · Validé par ${validatedBy}` : ''}
            {validatedAt ? ` · ${validatedAt}` : ''}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {historyLink}
        </div>
      </div>
      {locked ? (
        <p className="mt-2 text-[12px] text-text-muted">
          Consultation disponible. Toute modification du contenu soumis est refusée.
        </p>
      ) : null}
      {notice ? <p className="mt-2 text-[12px] text-[#1d4e89]">{notice}</p> : null}
      {error ? <p className="mt-2 text-[12px] text-[#a32d2d]">{error}</p> : null}
    </div>
  )
}
