import { useState } from 'react'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import { copyTextToClipboard } from '@/lib/copilotPrompts'
import { prepareFtpCopilotPaste } from '@/lib/ftp/copilotPaste'
import { ftpDocumentApi } from '@/services/api'

const COLUMNS = [
  ['code', 'Code'],
  ['appellation_francaise', 'Désignation'],
  ['designation_commerciale', 'Désignation commerciale'],
  ['famille', 'Famille'],
  ['categorie', 'Catégorie'],
  ['groupe', 'Groupe'],
  ['granularite', 'Granularité'],
  ['classe', 'Classe'],
  ['liant', 'Liant'],
  ['taux_recyclage', 'Recyclage'],
  ['niveau_etude', 'Niveau'],
  ['reference_normative', 'Norme'],
  ['complement', 'Complément'],
]

function emptyReference() {
  return Object.fromEntries([['site_id', ''], ...COLUMNS.map(([key]) => [key, ''])])
}

export default function CatalogueImportPanel({ catalogue, onImported, report }) {
  const [file, setFile] = useState(null)
  const [prompt, setPrompt] = useState('')
  const [raw, setRaw] = useState('')
  const [rows, setRows] = useState(null)
  const [identity, setIdentity] = useState(null)
  const [warnings, setWarnings] = useState([])
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const pdf = file && /\.pdf$/i.test(file.name)
  const excel = file && /\.(xlsx|xlsm)$/i.test(file.name)

  function applyPreview(preview) {
    setRows((preview.references || []).map((item) => ({ ...emptyReference(), ...item, site_id: item.site_id || '' })))
    setIdentity(preview.identite || null)
    setWarnings(preview.avertissements || [])
    setNotice(preview.references?.length
      ? `${preview.references.length} référence(s) à vérifier. Rien n'est encore enregistré.`
      : 'Aucune référence reconnue. Aucune valeur n’a été inventée.')
  }

  async function prepare() {
    if (!file) return
    setBusy(true)
    report('')
    setPrompt('')
    setRows(null)
    setWarnings([])
    try {
      if (excel) {
        applyPreview(await ftpDocumentApi.previewCatalogueExcel(catalogue.id, file))
      } else if (pdf) {
        const deposited = await ftpDocumentApi.depositLinkedDocument('catalogues', catalogue.id, file, { nature: 'catalogue_production' })
        const revision = (deposited.documents || []).at(-1)
        if (!revision) throw new Error('Le document original n’a pas été conservé.')
        const response = await ftpDocumentApi.cataloguePrompt(revision.revision_id)
        setPrompt(response.prompt || '')
        setNotice('Document conservé. Copiez le prompt, joignez le PDF vous-même dans Copilot, puis collez le JSON.')
        onImported(deposited)
      } else {
        setNotice('')
        report('Déposez un PDF ou un fichier Excel .xlsx.')
      }
    } catch (reason) {
      setNotice('')
      report(reason?.message || 'Le catalogue n’a pas pu être préparé.')
    } finally {
      setBusy(false)
    }
  }

  async function copyPrompt() {
    if (!prompt) return
    const ok = await copyTextToClipboard(prompt)
    setNotice(ok ? 'Prompt copié. RaLab5 ne transmet pas le document.' : 'Copie impossible. Affichez le prompt et sélectionnez-le.')
  }

  async function controlJson() {
    setBusy(true)
    report('')
    try {
      const prepared = prepareFtpCopilotPaste(raw)
      applyPreview(await ftpDocumentApi.controlCatalogueImport(catalogue.id, prepared.data))
    } catch (reason) {
      setRows(null)
      report(reason?.message || 'Le JSON est inutilisable.')
    } finally {
      setBusy(false)
    }
  }

  function editRow(index, key, value) {
    setRows((current) => current.map((item, itemIndex) => (itemIndex === index ? { ...item, [key]: value } : item)))
  }

  async function validate() {
    if (!rows) return
    setBusy(true)
    report('')
    try {
      if (excel) {
        await ftpDocumentApi.depositLinkedDocument('catalogues', catalogue.id, file, { nature: 'catalogue_production' })
      }
      const saved = await ftpDocumentApi.commitCatalogueImport(catalogue.id, {
        references: rows.map((item) => ({ ...item, site_id: item.site_id || null })),
        ...(identity?.titre ? { titre: identity.titre } : {}),
        ...(identity?.indice ? { indice: identity.indice } : {}),
        ...(identity?.date_edition ? { date_edition: identity.date_edition } : {}),
        ...(identity?.organisation_id ? { organisation_id: identity.organisation_id } : {}),
        ...(identity?.sites?.length ? { sites: identity.sites } : {}),
      })
      setRows(null)
      setFile(null)
      setPrompt('')
      setRaw('')
      setNotice('Importation enregistrée. La disponibilité actuelle n’a pas été déduite.')
      onImported(saved)
    } catch (reason) {
      report(reason?.message || 'La validation a échoué. Les références déjà présentes n’ont pas été dupliquées.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="rounded border border-border bg-surface p-3">
      <h2 className="text-sm font-medium">Importer un catalogue</h2>
      <p className="mt-1 text-xs text-text-muted">Le fichier original est conservé. Les cases vides restent vides. Aucune FTP n’est créée.</p>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <input aria-label="Fichier de catalogue PDF ou Excel" type="file" accept=".pdf,.xlsx,.xlsm,application/pdf" onChange={(event) => { setFile(event.target.files?.[0] || null); setRows(null); setPrompt('') }} />
        <Button size="sm" type="button" disabled={!file || busy} onClick={prepare}>{pdf ? 'Conserver et préparer le prompt' : 'Lire le fichier'}</Button>
      </div>
      {notice ? <p className="mt-2 text-sm text-text-muted">{notice}</p> : null}
      {warnings.length ? <ul className="mt-2 list-disc pl-5 text-sm text-text-muted">{warnings.map((item) => <li key={item}>{item}</li>)}</ul> : null}
      {prompt ? (
        <div className="mt-3 flex flex-col gap-2">
          <div className="flex gap-2">
            <Button size="sm" type="button" onClick={copyPrompt}>Copier le prompt</Button>
            <Button size="sm" type="button" onClick={() => setPrompt('')}>Masquer le prompt</Button>
          </div>
          <textarea aria-label="Prompt du catalogue" className="min-h-24 rounded border border-border p-2 text-xs" readOnly value={prompt} />
          <textarea aria-label="JSON renvoyé par Copilot" className="min-h-28 rounded border border-border p-2 text-xs" value={raw} onChange={(event) => setRaw(event.target.value)} placeholder="Collez ici le JSON produit manuellement dans Copilot" />
          <Button size="sm" type="button" disabled={!raw.trim() || busy} onClick={controlJson}>Contrôler le JSON</Button>
        </div>
      ) : null}
      {rows ? (
        <div className="mt-3 overflow-x-auto">
          <table className="min-w-[1100px] border-collapse text-sm">
            <thead>
              <tr>{COLUMNS.map(([, label]) => <th key={label} className="border-b border-border px-1 py-1 text-left text-xs font-medium">{label}</th>)}<th className="border-b border-border px-1 py-1 text-left text-xs font-medium">Site</th></tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={`${row.code}-${index}`}>
                  {COLUMNS.map(([key]) => (
                    <td key={key} className="px-1 py-1">
                      <Input aria-label={`${COLUMNS.find(([field]) => field === key)?.[1]} ${index + 1}`} value={row[key] || ''} onChange={(event) => editRow(index, key, event.target.value)} />
                    </td>
                  ))}
                  <td className="px-1 py-1">
                    <Select aria-label={`Site ${index + 1}`} value={row.site_id || ''} onChange={(event) => editRow(index, 'site_id', event.target.value)}>
                      <option value="">Sans site</option>
                      {(catalogue.sites || []).map((site) => <option key={site.id} value={site.id}>{site.nom}</option>)}
                    </Select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="mt-2 flex gap-2">
            <Button size="sm" type="button" onClick={() => setRows((current) => [...current, emptyReference()])}>Ajouter une référence</Button>
            <Button size="sm" type="button" disabled={busy} onClick={validate}>Valider l’importation</Button>
          </div>
        </div>
      ) : null}
    </section>
  )
}
