import { useState } from 'react'
import { rapportsValidationApi } from '@/services/api'

function formatWhen(value) {
    const text = String(value || '').trim()
    if (!text) return ''
    const parsed = new Date(text)
    if (Number.isNaN(parsed.getTime())) return text
    return parsed.toLocaleString('fr-FR')
}

export default function EssaiCorrectionBanner({
    validation,
    essaiLabel = 'essai',
    reportId = '',
    onReload,
}) {
    const [reply, setReply] = useState('')
    const [busy, setBusy] = useState(false)
    const [error, setError] = useState('')
    const [doneMessage, setDoneMessage] = useState('')

    const isCorrection = Boolean(validation?.isCorrection)
    const isCompletedCorrection = Boolean(validation?.isCompletedCorrection)
    if (!isCorrection && !isCompletedCorrection && !validation?.hasNote) {
        return null
    }
    const reasons = Array.isArray(validation?.reasons) ? validation.reasons : []
    const requestedBy = String(validation.requestedBy || '').trim()
    const requestedAt = formatWhen(validation.requestedAt)
    const technicianReply = String(validation.technicianReply || '').trim()
    const technicianRepliedBy = String(validation.technicianRepliedBy || '').trim()
    const technicianRepliedAt = formatWhen(validation.technicianRepliedAt)
    const targetId = String(reportId || validation.reportId || '').trim()

    async function completeCorrections() {
        if (!targetId || busy) return
        setBusy(true)
        setError('')
        setDoneMessage('')
        try {
            const response = await rapportsValidationApi.updateStatus(targetId, {
                action: 'corrections_done',
                comment: String(reply || '').trim(),
            })
            if (response?.persisted === false) {
                setError("Impossible d'enregistrer le retour en validation.")
                return
            }
            setDoneMessage("Corrections signalées. L'essai est de retour dans la file de validation.")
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
                    Consultez les observations, corrigez les données, enregistrez, puis signalez « Corrections effectuées ».
                    Cette action ne valide pas l&apos;essai : elle le renvoie à la file de validation.
                </p>
            ) : (
                <p className="mt-1 text-slate-700">
                    Ce n&apos;est plus une demande en attente. Les observations et la réponse restent consultables dans l&apos;historique.
                </p>
            )}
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
                        Observations du responsable
                    </div>
                    <p className="mt-1 whitespace-pre-wrap rounded-lg border border-amber-200/80 bg-white/70 px-3 py-2 text-[13px] text-amber-950">
                        {validation.comment}
                    </p>
                </div>
            ) : null}
            {technicianReply ? (
                <div className="mt-2">
                    <div className="text-[10px] font-bold uppercase tracking-[0.08em] text-amber-800/80">
                        Réponse du technicien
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
                        Réponse au responsable (facultatif)
                        <textarea
                            value={reply}
                            onChange={(event) => setReply(event.target.value)}
                            rows={3}
                            className="mt-1 w-full rounded-lg border border-amber-200 bg-white px-3 py-2 text-[13px] text-amber-950"
                            placeholder="Préciser les corrections réalisées…"
                        />
                    </label>
                    <button
                        type="button"
                        disabled={busy}
                        onClick={completeCorrections}
                        className="rounded-lg border border-amber-400 bg-white px-3 py-1.5 text-[12px] font-semibold text-amber-950 hover:bg-amber-100 disabled:opacity-60"
                    >
                        {busy ? 'Envoi…' : 'Corrections effectuées'}
                    </button>
                    <p className="text-[11px] text-amber-900/80">
                        N&apos;enregistre pas une validation technique. Enregistrez d&apos;abord les données corrigées.
                    </p>
                </div>
            ) : null}
            {error ? <p className="mt-2 text-[12px] text-[#a32d2d]">{error}</p> : null}
            {doneMessage ? <p className="mt-2 text-[12px] text-[#3b6d11]">{doneMessage}</p> : null}
        </div>
    )
}
