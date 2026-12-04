import { useEffect, useState } from 'react'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import { useFtpAccess } from '@/lib/ftp/access'
import { describeDeposit, revisionLabel } from '@/lib/ftp/documentDeposit'
import { DEPOSIT_KINDS, depositFields, depositKind, kindFromContext } from '@/lib/ftp/documentNature'
import { ftpDocumentApi } from '@/services/api'

const ORIGINS = [
  ['inconnue', 'Origine inconnue'],
  ['interne', 'Origine interne NGE'],
  ['externe', 'Origine externe'],
  ['collaboration', 'Collaboration'],
]

export default function FtpDepotPanel({
  documentId = '',
  context = null,
  lockedKind = '',
  defaultKind = '',
  onDeposited,
}) {
  const access = useFtpAccess()
  const contextual = lockedKind || kindFromContext(context) || defaultKind || 'ftp'
  const locked = Boolean(lockedKind || kindFromContext(context))
  const [file, setFile] = useState(null)
  const [targetId, setTargetId] = useState(documentId)
  const [kind, setKind] = useState(contextual)
  const [origine, setOrigine] = useState('inconnue')
  const [confidentialite, setConfidentialite] = useState('interne')
  const [diffusion, setDiffusion] = useState('')
  const [indice, setIndice] = useState('')
  const [dateEmission, setDateEmission] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)

  useEffect(() => {
    setTargetId(documentId)
  }, [documentId])

  useEffect(() => {
    setKind(contextual)
  }, [contextual])

  async function submit(event) {
    event.preventDefault()
    if (!file || !access.canCreate) return
    setBusy(true)
    setError('')
    setNotice('Dépôt en cours.')
    try {
      const chosen = depositKind(kind)
      const response = await ftpDocumentApi.deposit(file, depositFields(kind, {
        document_id: targetId,
        origine,
        confidentialite,
        diffusion,
        indice,
        date_emission: dateEmission,
      }))
      setResult(response)
      setNotice(describeDeposit(response))
      onDeposited?.(response, chosen)
    } catch (reason) {
      setResult(null)
      setNotice('')
      setError(reason?.message || 'Le dépôt a échoué.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="flex flex-col gap-3 rounded border border-border bg-surface p-3" onSubmit={submit}>
      <h2 className="text-sm font-medium">Dépôt documentaire</h2>
      <p className="text-xs text-text-muted">Le PDF original est conservé. Le traitement dépend de la nature choisie. Aucun numéro de FTP n’est attribué ici.</p>
      <Select
        aria-label="Nature du document"
        value={kind}
        disabled={locked || busy}
        onChange={(event) => setKind(event.target.value)}
      >
        {DEPOSIT_KINDS.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
      </Select>
      {locked ? <p className="text-xs text-text-muted">Nature imposée par le contexte d’appel.</p> : null}
      <input
        type="file"
        accept="application/pdf,.pdf"
        aria-label="Fichier PDF"
        disabled={!access.canCreate || busy}
        onChange={(event) => setFile(event.target.files?.[0] || null)}
      />
      <div className="grid gap-2 md:grid-cols-2">
        <Select value={origine} onChange={(event) => setOrigine(event.target.value)} aria-label="Origine">
          {ORIGINS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </Select>
        <Select value={confidentialite} onChange={(event) => setConfidentialite(event.target.value)} aria-label="Confidentialité">
          <option value="interne">Interne</option>
          <option value="restreint">Restreint</option>
          <option value="confidentiel">Confidentiel</option>
        </Select>
        <Input value={diffusion} onChange={(event) => setDiffusion(event.target.value)} placeholder="Conditions de diffusion, si connues" aria-label="Conditions de diffusion" />
        <Input value={indice} onChange={(event) => setIndice(event.target.value)} placeholder="Indice de révision, si connu" aria-label="Indice de révision" />
        <Input type="date" value={dateEmission} onChange={(event) => setDateEmission(event.target.value)} aria-label="Date d'émission" />
      </div>
      {targetId.trim() ? <p className="text-xs text-text-muted">Nouvelle révision du document déjà déposé. L’identifiant n’est pas à ressaisir.</p> : null}
      <Button type="submit" variant="primary" disabled={!access.canCreate || !file || busy}>
        {targetId.trim() ? 'Ajouter une révision' : 'Enregistrer le document'}
      </Button>
      {busy ? <p className="text-sm">Dépôt en cours.</p> : null}
      {notice ? <p className="text-sm">{notice}</p> : null}
      {error ? <p className="text-sm text-red-700">{error}</p> : null}
      {result ? (
        <div className="text-xs text-text-muted">
          <p>Statut de traitement : {result.statut}</p>
          <p>Révisions : {result.revisions.map((item) => revisionLabel(item)).join(' · ')}</p>
        </div>
      ) : null}
    </form>
  )
}
