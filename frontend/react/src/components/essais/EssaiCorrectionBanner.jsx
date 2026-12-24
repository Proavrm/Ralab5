import { useState } from 'react'
import { feuillesTerrainApi, rapportsValidationApi } from '@/services/api'
import { correctionCircuitIsOpen } from '@/lib/essaiValidation'
import { formatAuditInstant } from '@/lib/auditTime'
import SignatureDialog from '@/components/rapports/SignatureDialog'

function sessionUser() {
    try {
        return JSON.parse(window.localStorage.getItem('ralab_user') || 'null') || {}
    } catch {
        return {}
    }
}

export default function EssaiCorrectionBanner({
    validation,
    essaiLabel = 'essai',
    reportId = '',
    onReload,
    documentIdentity = null,
    dirty = false,
}) {
    const [reply, setReply] = useState('')
    const [busy, setBusy] = useState(false)
    const [error, setError] = useState('')
    const [doneMessage, setDoneMessage] = useState('')
    const [signing, setSigning] = useState(false)
    const actor = sessionUser()

    const isCorrection = Boolean(validation?.isCorrection)
    if (!correctionCircuitIsOpen(validation)) {
        return null
    }
    const reasons = Array.isArray(validation?.reasons) ? validation.reasons : []
    const requestedBy = String(validation.requestedBy || '').trim()
    const requestedAt = formatAuditInstant(validation.requestedAt) || String(validation.requestedAt || '').trim()
    const technicianReply = String(validation.technicianReply || '').trim()
    const technicianRepliedBy = String(validation.technicianRepliedBy || '').trim()
    const technicianRepliedAt = formatAuditInstant(validation.technicianRepliedAt) || String(validation.technicianRepliedAt || '').trim()
    const targetId = String(reportId || validation.reportId || '').trim()
    const identity = documentIdentity || {}
    const chrono = identity.chrono || targetId

    async function saveReply() {
        if (!targetId || busy) return
        setBusy(true)
        setError('')
        try {
            await rapportsValidationApi.updateStatus(targetId, {
                action: 'correction_reply',
                comment: String(reply || '').trim(),
            })
            setDoneMessage('Réponse du rédacteur enregistrée.')
            if (typeof onReload === 'function') await onReload()
        } catch (err) {
            setError(err?.message || 'Réponse refusée.')
        } finally {
            setBusy(false)
        }
    }

    async function confirmCorrection(pin) {
        if (!targetId || busy) return
        if (dirty) {
            setError('Enregistrez les corrections avant de signer.')
            return
        }
        setBusy(true)
        setError('')
        setDoneMessage('')
        try {
            if (String(reply || '').trim()) {
                await rapportsValidationApi.updateStatus(targetId, {
                    action: 'correction_reply',
                    comment: String(reply || '').trim(),
                })
            }
            if (typeof onReload === 'function') {
                await onReload()
            }
            let generation = Number(validation?.writeGeneration || validation?.write_generation || 0) || undefined
            const feuilleUid = String(targetId).includes(':') ? String(targetId).split(':')[1] : String(targetId)
            if (feuilleUid) {
                const current = await feuillesTerrainApi.get(feuilleUid)
                generation = Number(current?.write_generation || generation || 0) || undefined
            }
            const response = await rapportsValidationApi.sign(targetId, {
                responsibility: 'redaction',
                pin,
                identity_email: actor.email || '',
                write_generation: generation,
            })
            if (response?.persisted === false) {
                setError("Impossible d'enregistrer la signature et la soumission.")
                return
            }
            setSigning(false)
            setDoneMessage(`Corrections enregistrées et rapport ${chrono} transmis pour validation.`)
            if (typeof onReload === 'function') {
                await onReload()
            }
        } catch (err) {
            setError(err?.message || 'Action refusée.')
        } finally {
            setBusy(false)
        }
    }

    return (
        <div
            className={`rounded-xl border px-4 py-3 text-sm ${
                isCorrection
                    ? 'border-amber-300 bg-amber-50 text-amber-950'
                    : 'border-slate-300 bg-slate-50 text-slate-900'
            }`}
            role={isCorrection ? 'alert' : 'status'}
        >
            <p className="font-semibold">
                {isCorrection
                    ? `Correction demandée sur cet ${essaiLabel}`
                    : `Dernier circuit de correction — ${essaiLabel}`}
            </p>
            {requestedBy || requestedAt ? (
                <p className="mt-1 text-[12px] text-amber-900/80">
                    Demandé{requestedBy ? ` par ${requestedBy}` : ''}{requestedAt ? ` · ${requestedAt}` : ''}
                </p>
            ) : null}
            {isCorrection ? (
                <p className="mt-1 text-amber-900/90">
                    Corrigez les données, enregistrez, puis signez les corrections pour les soumettre à validation.
                    L&apos;indice est conservé. Aucune nouvelle signature du technicien n&apos;est demandée.
                </p>
            ) : null}
            {reasons.length ? (
                <ul className="mt-2 list-disc pl-5 text-[13px] text-amber-900/90">
                    {reasons.map((reason) => (
                        <li key={reason}>{reason}</li>
                    ))}
                </ul>
            ) : null}
            {validation.comment ? (
                <div className="mt-2">
                    <div className="text-[10px] font-bold uppercase tracking-[0.08em] text-amber-800/80">
                        Observations du validateur
                    </div>
                    <p className="mt-1 whitespace-pre-wrap rounded-lg border border-amber-200/80 bg-white/70 px-3 py-2 text-[13px] text-amber-950">
                        {validation.comment}
                    </p>
                </div>
            ) : null}
            {technicianReply ? (
                <div className="mt-2">
                    <div className="text-[10px] font-bold uppercase tracking-[0.08em] text-amber-800/80">
                        Réponse du rédacteur
                    </div>
                    <p className="mt-1 whitespace-pre-wrap rounded-lg border border-amber-200/80 bg-white/70 px-3 py-2 text-[13px] text-amber-950">
                        {technicianReply}
                    </p>
                    {technicianRepliedBy || technicianRepliedAt ? (
                        <p className="mt-1 text-[12px] text-amber-900/80">
                            {technicianRepliedBy}{technicianRepliedAt ? ` · ${technicianRepliedAt}` : ''}
                        </p>
                    ) : null}
                </div>
            ) : null}
            {isCorrection && targetId ? (
                <div className="mt-3 space-y-2">
                    <label className="block text-[12px] font-medium text-amber-950">
                        Réponse du rédacteur (facultatif)
                        <textarea
                            value={reply}
                            onChange={(event) => setReply(event.target.value)}
                            rows={3}
                            className="mt-1 w-full rounded-lg border border-amber-200 bg-white px-3 py-2 text-[13px] text-amber-950"
                            placeholder="Préciser les corrections réalisées…"
                        />
                    </label>
                    <div className="flex flex-wrap gap-2">
                    <button
                        type="button"
                        disabled={busy}
                        onClick={() => { void saveReply() }}
                        className="rounded-lg border border-amber-300 bg-white px-3 py-1.5 text-[12px] font-medium text-amber-950 hover:bg-amber-100 disabled:opacity-60"
                    >
                        Enregistrer la réponse
                    </button>
                    <button
                        type="button"
                        disabled={busy}
                        onClick={() => { setError(''); setSigning(true) }}
                        className="rounded-lg border border-amber-400 bg-white px-3 py-1.5 text-[12px] font-semibold text-amber-950 hover:bg-amber-100 disabled:opacity-60"
                    >
                        {busy ? 'Envoi…' : 'Signer les corrections et soumettre à validation'}
                    </button>
                    </div>
                </div>
            ) : null}
            {error ? <p className="mt-2 text-[12px] text-[#a32d2d]">{error}</p> : null}
            {doneMessage ? <p className="mt-2 text-[12px] text-[#3b6d11]">{doneMessage}</p> : null}
            <SignatureDialog
                open={signing}
                reference={chrono}
                indice={identity.indice || ''}
                affaireRalab={identity.affaireRalab || ''}
                affaireNge={identity.affaireNge || ''}
                chantier={identity.chantier || ''}
                signerName={actor.display_name || actor.email || ''}
                responsibility="Rédigé par"
                declaration="Je confirme avoir effectué les corrections demandées et vérifié l'ensemble des informations et résultats présentés dans le rapport. Cette opération engage ma responsabilité en qualité de rédacteur."
                busy={busy}
                error={error}
                onCancel={() => setSigning(false)}
                onConfirm={confirmCorrection}
            />
        </div>
    )
}
