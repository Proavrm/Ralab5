import { useEffect, useState } from 'react'
import Button from '@/components/ui/Button'
import { Select } from '@/components/ui/Input'
import Table from '@/components/ui/Table'
import { dossierSummary, frenchDate, SUIVI_ETATS, suiviLabel } from '@/lib/ftp/sheetChrome'
import { ftpDocumentApi } from '@/services/api'

const ETATS = SUIVI_ETATS

export default function ReferenceDossier({ referenceId, report, onSummary }) {
  const [dossier, setDossier] = useState(null)
  const [nature, setNature] = useState('rapport_essai')
  const [etat, setEtat] = useState('a_demander')
  const [detail, setDetail] = useState('')
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let cancelled = false
    ftpDocumentApi.referenceDossier(referenceId)
      .then((loaded) => { if (!cancelled) setDossier(loaded) })
      .catch((reason) => { if (!cancelled) report(reason?.message || 'Le dossier documentaire n’est pas disponible.') })
    return () => { cancelled = true }
  }, [referenceId, report])

  useEffect(() => {
    if (!dossier) return
    onSummary?.(dossierSummary(dossier.lignes || []))
  }, [dossier, onSummary])

  async function save(event) {
    event.preventDefault()
    setBusy(true)
    try {
      let revisionId = null
      if (etat === 'recu' && file) {
        const deposited = await ftpDocumentApi.deposit(file, {
          titre: file.name,
          origine: 'externe',
          confidentialite: 'interne',
          usage: 'justificatif',
          nature_depot: 'complementaire',
        })
        revisionId = deposited?.revision?.id
        if (!revisionId) throw new Error('Le document original n’a pas été conservé.')
      }
      const saved = await ftpDocumentApi.recordSuivi({
        reference_id: referenceId,
        nature,
        etat,
        detail,
        ...(revisionId ? { revision_id: revisionId } : {}),
        ...(etat === 'demande' ? { type_evenement: 'demande' } : {}),
      })
      setDossier(saved)
      setDetail('')
      setFile(null)
    } catch (reason) {
      report(reason?.message || 'Le suivi n’a pas été enregistré.')
    } finally {
      setBusy(false)
    }
  }

  const lines = dossier?.lignes || []
  return (
    <div className="flex flex-col gap-2">
      <p className="text-xs text-text-muted">Dossier documentaire. L’absence d’un document n’empêche pas l’enregistrement. Ce suivi n’est pas une validation technique.</p>
      {lines.length === 0 ? <p className="text-sm">Aucune exigence documentaire.</p> : (
        <Table
          rows={lines.map((line) => ({
            ...line,
            etatLabel: suiviLabel(line.etat),
            fichier: line.nom_original || '',
          }))}
          columns={[
            { key: 'libelle', label: 'Document' },
            { key: 'etatLabel', label: 'État' },
            { key: 'fichier', label: 'Fichier' },
          ]}
          emptyText="Aucune exigence documentaire."
        />
      )}
      {(dossier?.historique || []).length ? (
        <ul className="flex flex-col gap-1 text-xs text-text-muted">
          {dossier.historique.map((item, index) => (
            <li key={`${item.survenu_le}-${index}`} title={[item.survenu_le, item.type].filter(Boolean).join(' · ')}>{frenchDate(item.survenu_le)} · {item.type} · {item.detail || 'sans détail'} · {item.auteur}</li>
          ))}
        </ul>
      ) : null}
      <form className="grid gap-2 md:grid-cols-2" onSubmit={save}>
        <Select aria-label="Nature du document attendu" value={nature} onChange={(event) => setNature(event.target.value)}>
          {(lines.length ? lines : [{ nature: 'rapport_essai', libelle: 'Rapport d’essai' }]).map((line) => (
            <option key={line.nature} value={line.nature}>{line.libelle}</option>
          ))}
        </Select>
        <Select aria-label="État du document" value={etat} onChange={(event) => setEtat(event.target.value)}>
          {ETATS.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </Select>
        <input className="md:col-span-2 rounded border border-border px-2 py-1 text-sm" aria-label="Détail de la demande" value={detail} placeholder="Demande, relance ou réponse" onChange={(event) => setDetail(event.target.value)} />
        {etat === 'recu' ? (
          <input className="md:col-span-2 text-sm" aria-label="Document original reçu" type="file" onChange={(event) => setFile(event.target.files?.[0] || null)} />
        ) : null}
        <Button size="sm" type="submit" disabled={busy}>Enregistrer le suivi</Button>
      </form>
    </div>
  )
}
