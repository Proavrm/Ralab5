import { useEffect, useState } from 'react'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import { copyTextToClipboard } from '@/lib/copilotPrompts'
import { prepareFtpCopilotPaste } from '@/lib/ftp/copilotPaste'
import { organisationLabel } from '@/lib/ftp/organisationLabel'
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

const EMPTY_GAPS = { titre: '', indice: '', date_edition: '', organisation_id: '' }

export default function CatalogueImportPanel({ catalogue = null, siteContexte = null, onImported, onCancel, report }) {
  const [file, setFile] = useState(null)
  const [prompt, setPrompt] = useState('')
  const [raw, setRaw] = useState('')
  const [rows, setRows] = useState(null)
  const [identity, setIdentity] = useState(null)
  const [gaps, setGaps] = useState(EMPTY_GAPS)
  const [revisionId, setRevisionId] = useState(null)
  const [organisations, setOrganisations] = useState([])
  const [knownSites, setKnownSites] = useState([])
  const [warnings, setWarnings] = useState([])
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const pdf = file && /\.pdf$/i.test(file.name)
  const excel = file && /\.(xlsx|xlsm)$/i.test(file.name)
  const creating = !catalogue
  useEffect(() => {
    if (!creating) return
    ftpDocumentApi.organisations().then((loaded) => setOrganisations(loaded.organisations || [])).catch(() => setOrganisations([]))
    ftpDocumentApi.directory().then((loaded) => setKnownSites(loaded.sites || [])).catch(() => setKnownSites([]))
  }, [creating])

  function applyPreview(preview) {
    setRows((preview.references || []).map((item) => ({
      ...emptyReference(),
      ...item,
      site_id: item.site_id || siteContexte?.id || '',
    })))
    const found = preview.identite || null
    setIdentity(found)
    setGaps(EMPTY_GAPS)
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
        applyPreview(catalogue
          ? await ftpDocumentApi.previewCatalogueExcel(catalogue.id, file)
          : await ftpDocumentApi.previewCatalogueFile(file))
      } else if (pdf) {
        const deposited = catalogue
          ? await ftpDocumentApi.depositLinkedDocument('catalogues', catalogue.id, file, { nature: 'catalogue_production' })
          : await ftpDocumentApi.deposit(file, { titre: file.name, origine: 'externe', confidentialite: 'interne' })
        const revision = catalogue ? (deposited.documents || []).at(-1)?.revision_id : deposited.revision?.id
        if (!revision) throw new Error('Le document original n’a pas été conservé.')
        setRevisionId(revision)
        const response = await ftpDocumentApi.cataloguePrompt(revision)
        setPrompt(response.prompt || '')
        setNotice('Document conservé. Copiez le prompt, joignez le PDF vous-même dans Copilot, puis collez le JSON.')
        if (catalogue) onImported(deposited)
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
      applyPreview(catalogue
        ? await ftpDocumentApi.controlCatalogueImport(catalogue.id, prepared.data)
        : await ftpDocumentApi.controlCatalogueFile(prepared.data))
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
      const references = rows.map((item) => ({
        ...item,
        site_id: item.site_id || siteContexte?.id || null,
      }))
      let saved
      if (catalogue) {
        if (excel) {
          await ftpDocumentApi.depositLinkedDocument('catalogues', catalogue.id, file, { nature: 'catalogue_production' })
        }
        saved = await ftpDocumentApi.commitCatalogueImport(catalogue.id, {
          references,
          ...(identity?.titre ? { titre: identity.titre } : {}),
          ...(identity?.indice ? { indice: identity.indice } : {}),
          ...(identity?.date_edition ? { date_edition: identity.date_edition } : {}),
          ...(identity?.organisation_id ? { organisation_id: identity.organisation_id } : {}),
          ...((identity?.sites?.length || siteContexte) ? { sites: [...(siteContexte ? [siteContexte.id] : []), ...(identity?.sites || [])] } : {}),
        })
      } else {
        saved = await ftpDocumentApi.beginCatalogueImport({
          titre: identity?.titre || gaps.titre.trim() || (file?.name || '').replace(/\.[^.]+$/, ''),
          indice: identity?.indice || gaps.indice.trim(),
          date_edition: identity?.date_edition || gaps.date_edition,
          emetteur: identity?.emetteur || '',
          organisation_id: identity?.organisation_id || (gaps.organisation_id ? Number(gaps.organisation_id) : null),
          sites: [...(siteContexte ? [siteContexte.id] : []), ...(identity?.sites || [])],
          references,
          ...(revisionId ? { revision_id: revisionId } : {}),
        })
        if (excel) {
          await ftpDocumentApi.depositLinkedDocument('catalogues', saved.id, file, { nature: 'catalogue_production' })
        }
      }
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
      {creating && rows ? (
        <div className="mt-3 grid gap-2">
          <p className="text-xs text-text-muted">Les informations trouvées dans le document sont reprises. Si le titre est absent, le nom du fichier est conservé. La date, l’indice et l’émetteur ne sont pas déduits.</p>
          {identity?.titre ? <p className="text-sm">Titre : {identity.titre}</p> : (
            <Input aria-label="Titre absent du document" value={gaps.titre} placeholder="Titre absent, le nom du fichier sera conservé" onChange={(event) => setGaps({ ...gaps, titre: event.target.value })} />
          )}
          {identity?.indice ? <p className="text-sm">Indice : {identity.indice}</p> : (
            <Input aria-label="Indice absent" value={gaps.indice} placeholder="Indice non renseigné" onChange={(event) => setGaps({ ...gaps, indice: event.target.value })} />
          )}
          {identity?.date_edition ? <p className="text-sm">Date d’édition : {identity.date_edition}</p> : (
            <Input aria-label="Date d'édition absente" type="date" value={gaps.date_edition} onChange={(event) => setGaps({ ...gaps, date_edition: event.target.value })} />
          )}
          {identity?.organisation_id ? <p className="text-sm">Émetteur : {identity.emetteur}</p> : (
            <Select aria-label="Émetteur absent" value={gaps.organisation_id} onChange={(event) => setGaps({ ...gaps, organisation_id: event.target.value })}>
              <option value="">Émetteur non renseigné</option>
              {organisations.map((item) => <option key={item.id} value={item.id}>{organisationLabel(item)}</option>)}
            </Select>
          )}
          {siteContexte ? <p className="text-sm">Site : {siteContexte.nom}</p> : null}
        </div>
      ) : null}
      {rows ? (
        <div className="mt-3 overflow-x-auto">
          <table className="min-w-[1100px] border-collapse text-sm">
            <thead>
              <tr>
                {COLUMNS.map(([, label]) => <th key={label} className="border-b border-border px-1 py-1 text-left text-xs font-medium">{label}</th>)}
                {siteContexte ? null : <th className="border-b border-border px-1 py-1 text-left text-xs font-medium">Site</th>}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={`${row.code}-${index}`}>
                  {COLUMNS.map(([key]) => (
                    <td key={key} className="px-1 py-1">
                      <Input aria-label={`${COLUMNS.find(([field]) => field === key)?.[1]} ${index + 1}`} value={row[key] || ''} onChange={(event) => editRow(index, key, event.target.value)} />
                    </td>
                  ))}
                  {siteContexte ? null : (
                    <td className="px-1 py-1">
                      <Select aria-label={`Site ${index + 1}`} value={row.site_id || ''} onChange={(event) => editRow(index, 'site_id', event.target.value)}>
                        <option value="">Sans site</option>
                        {(catalogue?.sites?.length ? catalogue.sites : knownSites).map((site) => <option key={site.id} value={site.id}>{site.nom}</option>)}
                      </Select>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
          <div className="mt-2 flex gap-2">
            <Button size="sm" type="button" onClick={() => setRows((current) => [...current, emptyReference()])}>Ajouter une référence</Button>
            <Button size="sm" type="button" disabled={busy} onClick={validate}>Valider l’importation</Button>
            {onCancel ? <Button size="sm" type="button" onClick={onCancel}>Annuler</Button> : null}
          </div>
        </div>
      ) : null}
      {!rows && onCancel ? <div className="mt-2"><Button size="sm" type="button" onClick={onCancel}>Annuler</Button></div> : null}
    </section>
  )
}
