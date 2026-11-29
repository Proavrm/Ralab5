import { useState } from 'react'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import { useFtpAccess } from '@/lib/ftp/access'
import { describeDeposit, revisionLabel } from '@/lib/ftp/documentDeposit'
import { ftpDocumentApi } from '@/services/api'

const ORIGINS = [
  ['inconnue', 'Origine inconnue'],
  ['interne', 'Origine interne NGE'],
  ['externe', 'Origine externe'],
  ['collaboration', 'Collaboration'],
]

export default function FtpDepotPanel({ documentId = '', onDeposited }) {
  const access = useFtpAccess()
  const [file, setFile] = useState(null)
  const [targetId, setTargetId] = useState(documentId)
  const [origine, setOrigine] = useState('inconnue')
  const [confidentialite, setConfidentialite] = useState('interne')
  const [diffusion, setDiffusion] = useState('')
  const [indice, setIndice] = useState('')
  const [dateEmission, setDateEmission] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)

  async function submit(event) {
    event.preventDefault()
    if (!file || !access.canCreate) return
    setBusy(true)
    setError('')
    setNotice('Dépôt en cours.')
    try {
      const response = await ftpDocumentApi.deposit(file, {
        document_id: targetId,
        origine,
        confidentialite,
        diffusion,
        indice,
        date_emission: dateEmission,
      })
      setResult(response)
      setNotice(describeDeposit(response))
      onDeposited?.(response)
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
      <p className="text-xs text-text-muted">PDF enregistré dans PostgreSQL. Les produits affichés à côté restent des illustrations et ne sont pas écrits en base.</p>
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
        <Input value={targetId} onChange={(event) => setTargetId(event.target.value)} placeholder="Document existant, vide pour en créer un" aria-label="Document à réviser" />
      </div>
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
