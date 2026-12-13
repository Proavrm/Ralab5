import { useEffect, useRef, useState } from 'react'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import { useFtpAccess } from '@/lib/ftp/access'
import { describeDeposit, revisionLabel } from '@/lib/ftp/documentDeposit'
import { DEPOSIT_KINDS, depositFields, depositKind, depositOpening } from '@/lib/ftp/documentNature'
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
  initialFile = null,
  onDeposited,
}) {
  const access = useFtpAccess()
  const opening = depositOpening({ context, lockedKind, defaultKind })
  const contextual = opening.kind
  const locked = opening.locked
  const [file, setFile] = useState(initialFile || null)
  const fileInput = useRef(null)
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

  function assignFile(next) {
    setFile(next || null)
    const input = fileInput.current
    if (!input) return
    if (!next || typeof DataTransfer === 'undefined') {
      input.value = ''
      return
    }
    const transfer = new DataTransfer()
    transfer.items.add(next)
    input.files = transfer.files
  }

  useEffect(() => {
    if (initialFile) assignFile(initialFile)
  }, [initialFile])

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
      {context?.code || context?.organisation || context?.site ? (
        <dl className="grid grid-cols-[9rem_minmax(0,1fr)] gap-x-3 gap-y-1 text-sm">
          <dt className="text-text-muted">Référence</dt><dd>{context.code || 'Non indiquée'}</dd>
          <dt className="text-text-muted">Organisation</dt><dd>{context.organisation || 'Non indiquée'}</dd>
          <dt className="text-text-muted">Site</dt><dd>{context.site || 'Non indiqué'}</dd>
        </dl>
      ) : null}
      <label className="grid gap-1 text-sm">
        Nature du document
        <Select
          aria-label="Nature du document"
          value={kind}
          disabled={locked || busy}
          onChange={(event) => setKind(event.target.value)}
        >
          {DEPOSIT_KINDS.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
        </Select>
      </label>
      {locked ? <p className="text-xs text-text-muted">Nature imposée parce que cette action dépose la FTP originale.</p> : <p className="text-xs text-text-muted">Choisissez la nature du document associé.</p>}
      <label className="grid gap-1 text-sm">
        Fichier PDF
        <input
          type="file"
          accept="application/pdf,.pdf"
          aria-label="Fichier PDF"
          onDragOver={(event) => event.preventDefault()}
          ref={fileInput}
          onDrop={(event) => {
            event.preventDefault()
            const dropped = event.dataTransfer?.files?.[0]
            if (dropped) assignFile(dropped)
          }}
          disabled={!access.canCreate || busy}
          onChange={(event) => assignFile(event.target.files?.[0] || null)}
        />
        <span className="text-xs text-text-muted">{file ? file.name : 'Aucun fichier choisi'}</span>
      </label>
      <div className="grid gap-2 md:grid-cols-2">
        <label className="grid gap-1 text-sm">
          Origine du document
          <Select value={origine} onChange={(event) => setOrigine(event.target.value)} aria-label="Origine du document">
            {ORIGINS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </Select>
          <span className="text-xs text-text-muted">Externe : émis par un producteur ou un tiers. Interne NGE : établi par NGE.</span>
        </label>
        <label className="grid gap-1 text-sm">
          Niveau de confidentialité
          <Select value={confidentialite} onChange={(event) => setConfidentialite(event.target.value)} aria-label="Niveau de confidentialité">
            <option value="interne">Visible dans l’organisation</option>
            <option value="restreint">Restreint</option>
            <option value="confidentiel">Confidentiel</option>
          </Select>
          <span className="text-xs text-text-muted">Ce niveau ne décrit pas l’émetteur du document.</span>
        </label>
        <label className="grid gap-1 text-sm">
          Conditions de diffusion
          <Input value={diffusion} onChange={(event) => setDiffusion(event.target.value)} placeholder="Si elles sont connues" aria-label="Conditions de diffusion" />
        </label>
        <label className="grid gap-1 text-sm">
          Indice de révision documentaire
          <Input value={indice} onChange={(event) => setIndice(event.target.value)} placeholder="Si l’indice est indiqué sur le document" aria-label="Indice de révision documentaire" />
        </label>
        <label className="grid gap-1 text-sm">
          Date d’émission
          <Input type="date" value={dateEmission} onChange={(event) => setDateEmission(event.target.value)} aria-label="Date d'émission" />
        </label>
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
