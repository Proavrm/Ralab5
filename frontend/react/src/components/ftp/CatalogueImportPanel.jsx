import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import { copyTextToClipboard } from '@/lib/copilotPrompts'
import { prepareFtpCopilotPaste } from '@/lib/ftp/copilotPaste'
import { importColumns } from '@/lib/ftp/catalogueImportColumns'
import { registerUnsaved, requestLeave } from '@/lib/unsavedChanges'
import { organisationLabel } from '@/lib/ftp/organisationLabel'
import {
  compatibleSite,
  optionsWithValue,
  siteChoiceLabel,
  siteSearch,
  sitesForOrganisation,
} from '@/lib/ftp/siteChoices'
import { ftpDocumentApi } from '@/services/api'

const REFERENCE_FIELDS = [
  'code', 'appellation_francaise', 'designation_produit', 'appellation_europeenne',
  'designation_commerciale', 'famille', 'categorie', 'type_produit', 'libelle_documentaire',
  'groupe', 'granularite', 'classe', 'liant', 'taux_recyclage', 'niveau_etude',
  'reference_normative', 'complement',
]

function emptyReference() {
  return Object.fromEntries([['site_id', ''], ...REFERENCE_FIELDS.map((key) => [key, ''])])
}

const EMPTY_GAPS = { titre: '', indice: '', date_edition: '', organisation_id: '' }


export default function CatalogueImportPanel({
  catalogue = null,
  siteContexte = null,
  revisionId: initialRevisionId = null,
  onImported,
  onCancel,
  report,
}) {
  const [sourceMode, setSourceMode] = useState(initialRevisionId ? 'existant' : 'fichier')
  const [file, setFile] = useState(null)
  const [prompt, setPrompt] = useState('')
  const [raw, setRaw] = useState('')
  const [rows, setRows] = useState(null)
  const [identity, setIdentity] = useState(null)
  const [gaps, setGaps] = useState(EMPTY_GAPS)
  const [revisionId, setRevisionId] = useState(initialRevisionId ? Number(initialRevisionId) : null)
  const [existingId, setExistingId] = useState(initialRevisionId ? String(initialRevisionId) : '')
  const [revisions, setRevisions] = useState([])
  const [organisations, setOrganisations] = useState([])
  const [knownSites, setKnownSites] = useState([])
  const [warnings, setWarnings] = useState([])
  const [links, setLinks] = useState([])
  const [choices, setChoices] = useState({})
  const [catalogueInformations, setCatalogueInformations] = useState([])
  const [principalSite, setPrincipalSite] = useState('')
  const [siteQuery, setSiteQuery] = useState('')
  const [newOrganisation, setNewOrganisation] = useState('')
  const [newSite, setNewSite] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [sourcesOpen, setSourcesOpen] = useState(false)
  const [verifyOpen, setVerifyOpen] = useState(false)
  const pdf = file && /\.pdf$/i.test(file.name)
  const excel = file && /\.(xlsx|xlsm)$/i.test(file.name)
  const creating = !catalogue
  const organisationSites = sitesForOrganisation(knownSites, gaps.organisation_id)
  const listedSites = gaps.organisation_id ? organisationSites : siteSearch(organisationSites, siteQuery)
  const columns = importColumns(rows || [])
  useEffect(() => {
    ftpDocumentApi.organisations().then((loaded) => setOrganisations(loaded.organisations || [])).catch(() => setOrganisations([]))
    ftpDocumentApi.directory().then((loaded) => setKnownSites(loaded.sites || [])).catch(() => setKnownSites([]))
  }, [])

  useEffect(() => {
    if (sourceMode !== 'existant') return undefined
    let cancelled = false
    ftpDocumentApi.revisions().then((loaded) => {
      if (!cancelled) setRevisions(loaded.revisions || [])
    }).catch(() => { if (!cancelled) setRevisions([]) })
    return () => { cancelled = true }
  }, [sourceMode])

  useEffect(() => {
    if (!initialRevisionId) return undefined
    let cancelled = false
    setBusy(true)
    ftpDocumentApi.cataloguePrompt(Number(initialRevisionId)).then((response) => {
      if (cancelled) return
      setRevisionId(Number(initialRevisionId))
      setPrompt(response.prompt || '')
      setNotice('Document déjà déposé. Copiez le prompt, joignez le PDF vous-même dans Copilot, puis collez le JSON. Aucun nouveau dépôt.')
    }).catch((reason) => {
      if (!cancelled) report(reason?.message || 'Le document déjà déposé n’a pas pu être repris.')
    }).finally(() => { if (!cancelled) setBusy(false) })
    return () => { cancelled = true }
  }, [initialRevisionId, report])

  useEffect(() => {
    registerUnsaved('catalogue-import', { dirty: Boolean(verifyOpen && rows) })
    return () => registerUnsaved('catalogue-import', { dirty: false })
  }, [verifyOpen, rows])

  async function abandonVerification(closePanel) {
    const choice = await requestLeave()
    if (choice === 'stay') return
    setRows(null)
    setVerifyOpen(false)
    if (closePanel) onCancel?.()
  }

  useEffect(() => {
    if (!verifyOpen) return undefined
    function onKey(event) {
      if (event.key !== 'Escape') return
      event.stopImmediatePropagation()
      abandonVerification(false)
    }
    document.addEventListener('keydown', onKey, true)
    return () => document.removeEventListener('keydown', onKey, true)
  }, [verifyOpen])

  function applyPreview(preview) {
    setRows((preview.references || []).map((item) => ({
      ...emptyReference(),
      ...item,
      site_id: item.site_id || siteContexte?.id || '',
    })))
    const found = preview.identite || null
    setIdentity(found)
    setGaps({
      titre: found?.titre || '',
      indice: found?.indice || '',
      date_edition: found?.date_edition || '',
      organisation_id: found?.organisation_id ? String(found.organisation_id) : '',
    })
    setPrincipalSite((found?.sites || []).length === 1 ? String(found.sites[0]) : '')
    setWarnings(preview.avertissements || [])
    setLinks(preview.correspondances || [])
    setChoices({})
    setCatalogueInformations(preview.informations || [])
    setVerifyOpen(true)
    setNotice(preview.references?.length
      ? `${preview.references.length} référence(s) à vérifier. Rien n'est encore enregistré.`
      : 'Aucune référence reconnue. Aucune valeur n’a été inventée.')
  }

  async function prepareExisting() {
    if (!existingId) return
    setBusy(true)
    report('')
    setPrompt('')
    setRows(null)
    setWarnings([])
    try {
      const revision = Number(existingId)
      if (catalogue) {
        await ftpDocumentApi.linkDocument({
          revision_id: revision,
          nature: 'catalogue_production',
          catalogue_id: catalogue.id,
        })
      }
      setRevisionId(revision)
      const response = await ftpDocumentApi.cataloguePrompt(revision)
      setPrompt(response.prompt || '')
      setNotice('Document déjà déposé repris. Aucun doublon créé. Copiez le prompt, joignez le PDF vous-même dans Copilot, puis collez le JSON.')
      if (catalogue) onImported(await ftpDocumentApi.catalogue(catalogue.id))
    } catch (reason) {
      setNotice('')
      report(reason?.message || 'Le document déjà déposé n’a pas pu être repris.')
    } finally {
      setBusy(false)
    }
  }

  async function prepare() {
    if (sourceMode === 'existant') {
      await prepareExisting()
      return
    }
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
          : await ftpDocumentApi.deposit(file, { titre: file.name, origine: 'externe', confidentialite: 'interne', usage: 'justificatif', nature_depot: 'catalogue' })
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

  async function controlJson(source) {
    const payload = typeof source === 'string' ? source : raw
    setBusy(true)
    report('')
    try {
      const prepared = prepareFtpCopilotPaste(payload)
      if (typeof source === 'string') setRaw(payload)
      applyPreview(catalogue
        ? await ftpDocumentApi.controlCatalogueImport(catalogue.id, prepared.data)
        : await ftpDocumentApi.controlCatalogueFile(prepared.data))
      setVerifyOpen(true)
      setSourcesOpen(false)
    } catch (reason) {
      report(reason?.message || 'Le JSON est inutilisable. Le brouillon déjà affiché est conservé.')
    } finally {
      setBusy(false)
    }
  }

  async function loadJsonFile(event) {
    const chosen = event.target.files?.[0]
    event.target.value = ''
    if (!chosen) return
    try {
      await controlJson(await chosen.text())
    } catch (reason) {
      report(reason?.message || 'Le fichier JSON n’a pas pu être lu.')
    }
  }

  function editRow(index, key, value) {
    setRows((current) => current.map((item, itemIndex) => (itemIndex === index ? { ...item, [key]: value } : item)))
  }

  function chooseOrganisation(organisationId) {
    setGaps((current) => ({ ...current, organisation_id: organisationId }))
    setPrincipalSite((current) => compatibleSite(current, knownSites, organisationId))
    setRows((current) => (current || []).map((row) => ({
      ...row,
      site_id: compatibleSite(row.site_id, knownSites, organisationId),
    })))
    if (organisationId) setSiteQuery('')
  }

  function applyPrincipalSite() {
    if (!principalSite) return
    setRows((current) => (current || []).map((item) => ({ ...item, site_id: principalSite })))
    setNotice('Site de production appliqué à toutes les références. Chaque ligne reste modifiable.')
  }

  async function createOrganisationInline() {
    const nom = newOrganisation.trim()
    if (!nom) return
    setBusy(true)
    report('')
    try {
      const created = await ftpDocumentApi.createOrganisation({ nom })
      setOrganisations((current) => [...current.filter((item) => item.id !== created.id), created])
      chooseOrganisation(String(created.id))
      setNewOrganisation('')
      setNotice('Organisation créée. Elle est sélectionnée comme émetteur. L’importation n’est pas validée.')
    } catch (reason) {
      report(reason?.message || 'L’organisation n’a pas été créée.')
    } finally {
      setBusy(false)
    }
  }

  async function createSiteInline() {
    const nom = newSite.trim()
    if (!nom) return
    setBusy(true)
    report('')
    try {
      const created = await ftpDocumentApi.createSite({
        nom,
        type_site: 'centrale_enrobage',
        ...(gaps.organisation_id ? { organisation_id: Number(gaps.organisation_id) } : {}),
      })
      setKnownSites((current) => [...current.filter((item) => item.id !== created.id), created])
      setPrincipalSite(String(created.id))
      setRows((current) => (current || []).map((row) => ({ ...row, site_id: row.site_id || String(created.id) })))
      setNewSite('')
      setNotice('Site de production créé et proposé pour les références sans site.')
    } catch (reason) {
      report(reason?.message || 'Le site n’a pas été créé.')
    } finally {
      setBusy(false)
    }
  }

  async function validate() {
    if (!rows) return
    setBusy(true)
    report('')
    try {
      const references = rows.map((item) => ({
        ...item,
        site_id: item.site_id || siteContexte?.id || principalSite || null,
      }))
      const resolutions = links
        .filter((item) => item.situation === 'ambigue')
        .map((item) => {
          const choice = choices[`${item.code}::${item.site_id || ''}`]
          return choice ? { code: item.code, site_id: item.site_id || null, ...choice } : null
        })
        .filter(Boolean)
      const chosenOrganisation = gaps.organisation_id
        ? Number(gaps.organisation_id)
        : (identity?.organisation_id || null)
      const catalogueSites = [
        ...(siteContexte ? [siteContexte.id] : []),
        ...(principalSite ? [Number(principalSite)] : []),
        ...(identity?.sites || []),
      ].filter((value, index, list) => value && list.indexOf(value) === index)
      const titre = gaps.titre.trim() || identity?.titre || ''
      const indice = gaps.indice.trim() || identity?.indice || ''
      const dateEdition = gaps.date_edition || identity?.date_edition || ''
      let saved
      if (catalogue) {
        if (excel) {
          await ftpDocumentApi.depositLinkedDocument('catalogues', catalogue.id, file, { nature: 'catalogue_production' })
        }
        saved = await ftpDocumentApi.commitCatalogueImport(catalogue.id, {
          references,
          informations: catalogueInformations,
          resolutions,
          ...(titre ? { titre } : {}),
          ...(indice ? { indice } : {}),
          ...(dateEdition ? { date_edition: dateEdition } : {}),
          ...(chosenOrganisation ? { organisation_id: chosenOrganisation } : {}),
          ...(catalogueSites.length ? { sites: catalogueSites } : {}),
        })
      } else {
        saved = await ftpDocumentApi.beginCatalogueImport({
          titre: titre || (file?.name || '').replace(/\.[^.]+$/, ''),
          indice,
          date_edition: dateEdition,
          emetteur: identity?.emetteur || '',
          organisation_id: chosenOrganisation,
          sites: catalogueSites,
          references,
          informations: catalogueInformations,
          resolutions,
          ...(revisionId ? { revision_id: revisionId } : {}),
        })
        if (excel) {
          await ftpDocumentApi.depositLinkedDocument('catalogues', saved.id, file, { nature: 'catalogue_production' })
        }
      }
      setRows(null)
      setVerifyOpen(false)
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
      <p className="mt-1 text-xs text-text-muted">Le fichier original est conservé. Les cases vides restent vides. La validation crée ou rattache une FTP de base, sans la publier. Un document déjà déposé peut être repris sans doublon.</p>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <Select aria-label="Source du catalogue" value={sourceMode} onChange={(event) => { setSourceMode(event.target.value); setFile(null); setRows(null); setVerifyOpen(false); setPrompt(''); setRaw('') }}>
          <option value="fichier">Nouveau fichier PDF ou Excel</option>
          <option value="existant">Document déjà déposé</option>
        </Select>
        {sourceMode === 'fichier' ? (
          <>
            <input aria-label="Fichier de catalogue PDF ou Excel" type="file" accept=".pdf,.xlsx,.xlsm,application/pdf" onChange={(event) => { setFile(event.target.files?.[0] || null); setRows(null); setVerifyOpen(false); setPrompt(''); setRaw('') }} />
            <Button size="sm" type="button" disabled={!file || busy} onClick={prepare}>{pdf ? 'Conserver et préparer le prompt' : 'Lire le fichier'}</Button>
          </>
        ) : (
          <>
            <Select aria-label="Document déjà déposé" value={existingId} onChange={(event) => setExistingId(event.target.value)}>
              <option value="">Choisir un document</option>
              {revisions.map((revision) => (
                <option key={revision.id} value={revision.id}>{revision.nom_original || revision.titre}</option>
              ))}
            </Select>
            <Button size="sm" type="button" disabled={!existingId || busy} onClick={prepare}>Reprendre sans redéposer</Button>
          </>
        )}
      </div>
      {notice ? <p className="mt-2 text-sm text-text-muted">{notice}</p> : null}
      {warnings.length ? <ul className="mt-2 list-disc pl-5 text-sm text-text-muted">{warnings.map((item) => <li key={item}>{item}</li>)}</ul> : null}
      {!verifyOpen ? (
        <div className="mt-3 flex flex-col gap-2">
          <div className="flex flex-wrap items-center gap-2">
            {prompt ? <Button size="sm" type="button" onClick={copyPrompt}>Copier le prompt</Button> : null}
            <Button size="sm" type="button" onClick={() => setSourcesOpen((open) => !open)}>{sourcesOpen ? 'Masquer le JSON' : 'Coller le JSON'}</Button>
            <input aria-label="Fichier JSON du catalogue" type="file" accept=".json,application/json" onChange={loadJsonFile} />
          </div>
          {sourcesOpen ? (
            <>
              {prompt ? <textarea aria-label="Prompt du catalogue" className="min-h-24 rounded border border-border p-2 text-xs" readOnly value={prompt} /> : null}
              <textarea aria-label="JSON renvoyé par Copilot" className="min-h-28 rounded border border-border p-2 text-xs" value={raw} onChange={(event) => setRaw(event.target.value)} placeholder="Collez ici le JSON produit manuellement dans Copilot" />
              <Button size="sm" type="button" disabled={!raw.trim() || busy} onClick={() => controlJson()}>Contrôler le JSON</Button>
            </>
          ) : null}
        </div>
      ) : null}
      {rows && !verifyOpen ? (
        <div className="mt-3">
          <Button size="sm" type="button" onClick={() => setVerifyOpen(true)}>Reprendre la vérification ({rows.length} référence(s))</Button>
        </div>
      ) : null}
      {verifyOpen && rows ? createPortal(
        <div className="fixed inset-2 z-[80] flex flex-col rounded-lg border border-border bg-surface shadow-xl" role="dialog" aria-label="Vérification du catalogue">
          <div className="min-h-0 flex-1 overflow-auto px-4 py-3">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-medium">Références · {rows.length}</h2>
              <Button size="sm" type="button" onClick={() => setSourcesOpen((open) => !open)}>{sourcesOpen ? 'Masquer le JSON' : 'JSON'}</Button>
            </div>
            {sourcesOpen ? (
              <div className="mb-3 flex flex-col gap-2">
                {prompt ? <Button size="sm" type="button" onClick={copyPrompt}>Copier le prompt</Button> : null}
                {prompt ? <textarea aria-label="Prompt du catalogue" className="min-h-24 rounded border border-border p-2 text-xs" readOnly value={prompt} /> : null}
                <textarea aria-label="JSON renvoyé par Copilot" className="min-h-28 rounded border border-border p-2 text-xs" value={raw} onChange={(event) => setRaw(event.target.value)} placeholder="Collez ici le JSON produit manuellement dans Copilot" />
                <div className="flex flex-wrap items-center gap-2">
                  <input aria-label="Fichier JSON du catalogue" type="file" accept=".json,application/json" onChange={loadJsonFile} />
                  <Button size="sm" type="button" disabled={!raw.trim() || busy} onClick={() => controlJson()}>Contrôler le JSON</Button>
                </div>
              </div>
            ) : null}
            <VerificationIdentity
              creating={creating}
              identity={identity}
              gaps={gaps}
              setGaps={setGaps}
              organisations={organisations}
              sites={listedSites}
              knownSites={knownSites}
              siteQuery={siteQuery}
              setSiteQuery={setSiteQuery}
              onOrganisation={chooseOrganisation}
              principalSite={principalSite}
              setPrincipalSite={setPrincipalSite}
              onApplySite={applyPrincipalSite}
              newOrganisation={newOrganisation}
              setNewOrganisation={setNewOrganisation}
              onCreateOrganisation={createOrganisationInline}
              newSite={newSite}
              setNewSite={setNewSite}
              onCreateSite={createSiteInline}
              siteContexte={siteContexte}
              busy={busy}
            />
            {links.some((item) => item.situation === 'ambigue') ? (
              <div className="mb-3 flex flex-col gap-2">
                <p className="text-sm">Correspondances ambiguës. Le code seul ne désigne pas une FTP. Choisissez avant de valider.</p>
                {links.filter((item) => item.situation === 'ambigue').map((item) => {
                  const key = `${item.code}::${item.site_id || ''}`
                  return (
                    <label key={key} className="flex flex-wrap items-center gap-2 text-sm">
                      <span>{item.code}</span>
                      <Select aria-label={`Correspondance ${item.code}`} value={choices[key] ? `${choices[key].action}${choices[key].produit_id ? `:${choices[key].produit_id}` : ''}` : ''} onChange={(event) => {
                        const [action, product] = event.target.value.split(':')
                        setChoices((current) => ({ ...current, [key]: { action, produit_id: product ? Number(product) : null } }))
                      }}>
                        <option value="">Choisir</option>
                        <option value="creer">Créer une FTP de base</option>
                        {(item.candidats || []).map((candidate) => (
                          <option key={candidate.produit_id} value={`rattacher:${candidate.produit_id}`}>
                            Rattacher {candidate.nom}{candidate.organisation ? ` · ${candidate.organisation}` : ''}{candidate.site ? ` · ${candidate.site}` : ''}
                          </option>
                        ))}
                      </Select>
                    </label>
                  )
                })}
              </div>
            ) : null}
            <table className="w-max min-w-full border-collapse text-sm">
              <thead>
                <tr>
                  {columns.map((column) => (
                    <th key={column.key} className="sticky top-0 z-10 whitespace-nowrap border border-border bg-surface px-2 py-1 text-left text-xs font-medium">{column.label}</th>
                  ))}
                  {siteContexte ? null : <th className="sticky top-0 z-10 whitespace-nowrap border border-border bg-surface px-2 py-1 text-left text-xs font-medium">Site de production</th>}
                </tr>
              </thead>
              <tbody>
                {rows.map((row, index) => (
                  <tr key={`${index}-${row.code}`}>
                    {columns.map((column) => (
                      <td key={column.key} className="border border-border p-0 align-middle">
                        <Input
                          aria-label={`${column.label} ${index + 1}`}
                          className="w-full min-w-[8rem] rounded-none border-0"
                          value={row[column.key] ?? ''}
                          onChange={(event) => editRow(index, column.key, event.target.value)}
                        />
                      </td>
                    ))}
                    {siteContexte ? null : (
                      <td className="border border-border p-0 align-middle">
                        <Select aria-label={`Site ${index + 1}`} className="w-full min-w-[12rem] rounded-none border-0" value={row.site_id || ''} onChange={(event) => editRow(index, 'site_id', event.target.value)}>
                          <option value="">Sans site</option>
                          {optionsWithValue(listedSites, organisationSites, row.site_id).map((site) => <option key={site.id} value={site.id}>{siteChoiceLabel(site)}</option>)}
                        </Select>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex shrink-0 gap-2 border-t border-border px-4 py-3">
            <Button size="sm" type="button" onClick={() => setRows((current) => [...current, emptyReference()])}>Ajouter une référence</Button>
            <Button size="sm" type="button" disabled={busy || links.some((item) => item.situation === 'ambigue' && !choices[`${item.code}::${item.site_id || ''}`])} onClick={validate}>Valider l’importation</Button>
            {onCancel ? <Button size="sm" type="button" onClick={() => abandonVerification(true)}>Annuler</Button> : null}
          </div>
        </div>,
        document.body,
      ) : null}
      {!rows && onCancel ? <div className="mt-2"><Button size="sm" type="button" onClick={onCancel}>Annuler</Button></div> : null}
    </section>
  )
}

function VerificationIdentity({
  creating,
  identity,
  gaps,
  setGaps,
  organisations,
  sites,
  knownSites,
  siteQuery,
  setSiteQuery,
  onOrganisation,
  principalSite,
  setPrincipalSite,
  onApplySite,
  newOrganisation,
  setNewOrganisation,
  onCreateOrganisation,
  newSite,
  setNewSite,
  onCreateSite,
  siteContexte,
  busy,
}) {
  const proposals = identity?.propositions_organisation || []
  return (
    <div className="mb-3 grid gap-2 md:grid-cols-2">
      <p className="text-xs text-text-muted md:col-span-2">Les informations trouvées dans le document sont reprises. Les codes de production restent complets. Rien n’est enregistré tant que l’importation n’est pas validée.</p>
      <label className="grid gap-1 text-xs">
        <span>Titre</span>
        <Input aria-label="Titre du catalogue" value={gaps.titre} placeholder={creating ? 'Titre absent, le nom du fichier sera conservé' : (identity?.titre || '')} onChange={(event) => setGaps({ ...gaps, titre: event.target.value })} />
      </label>
      <label className="grid gap-1 text-xs">
        <span>Indice</span>
        <Input aria-label="Indice du catalogue" value={gaps.indice} onChange={(event) => setGaps({ ...gaps, indice: event.target.value })} />
      </label>
      <label className="grid gap-1 text-xs">
        <span>Date d’édition</span>
        <Input aria-label="Date d'édition" type="date" value={gaps.date_edition || ''} onChange={(event) => setGaps({ ...gaps, date_edition: event.target.value })} />
      </label>
      {identity?.emetteur && !gaps.organisation_id ? <p className="text-sm">Émetteur extrait : {identity.emetteur}. Choisissez l’organisation, ou créez-la.</p> : null}
      {identity?.organisation_id && String(gaps.organisation_id) === String(identity.organisation_id) ? <p className="text-sm">Émetteur reconnu : {identity.emetteur}</p> : null}
      {proposals.length && !gaps.organisation_id ? (
        <div className="flex flex-wrap gap-2">
          {proposals.map((item) => (
            <Button key={item.id} size="sm" type="button" onClick={() => onOrganisation(String(item.id))}>
              {organisationLabel(item)}
            </Button>
          ))}
        </div>
      ) : null}
      <label className="grid gap-1 text-xs md:col-span-2">
        <span>Organisation</span>
        <Select aria-label="Organisation" value={gaps.organisation_id} onChange={(event) => onOrganisation(event.target.value)}>
          <option value="">Organisation non renseignée</option>
          {organisations.map((item) => <option key={item.id} value={item.id}>{organisationLabel(item)}</option>)}
        </Select>
      </label>
      <form className="flex flex-wrap items-end gap-2 md:col-span-2" onSubmit={(event) => { event.preventDefault(); onCreateOrganisation() }}>
        <label className="grid min-w-[16rem] flex-1 gap-1 text-xs">
          <span>Nouvelle organisation</span>
          <Input aria-label="Nouvelle organisation" value={newOrganisation} onChange={(event) => setNewOrganisation(event.target.value)} />
        </label>
        <Button size="sm" type="submit" disabled={busy || !newOrganisation.trim()}>Créer l’organisation</Button>
      </form>
      {siteContexte ? <p className="text-sm">Site de production : {siteContexte.nom}</p> : (
        <>
          {gaps.organisation_id ? null : (
            <Input aria-label="Recherche de site de production" value={siteQuery} placeholder="Rechercher un site ou une organisation" onChange={(event) => setSiteQuery(event.target.value)} />
          )}
          <div className="flex flex-wrap items-end gap-2 md:col-span-2">
            <label className="grid min-w-[16rem] flex-1 gap-1 text-xs">
              <span>Site de production</span>
              <Select aria-label="Site de production" className="w-full" value={principalSite} onChange={(event) => setPrincipalSite(event.target.value)}>
                <option value="">Site non renseigné</option>
                {optionsWithValue(sites, sitesForOrganisation(knownSites, gaps.organisation_id), principalSite).map((site) => <option key={site.id} value={site.id}>{siteChoiceLabel(site)}</option>)}
              </Select>
            </label>
            <Button size="sm" type="button" disabled={!principalSite} onClick={onApplySite}>Appliquer à toutes les références</Button>
          </div>
          <form className="flex flex-wrap items-end gap-2 md:col-span-2" onSubmit={(event) => { event.preventDefault(); onCreateSite() }}>
            <label className="grid min-w-[16rem] flex-1 gap-1 text-xs">
              <span>Nouveau site de production</span>
              <Input aria-label="Nouveau site de production" value={newSite} onChange={(event) => setNewSite(event.target.value)} />
            </label>
            <Button size="sm" type="submit" disabled={busy || !newSite.trim()}>Créer le site</Button>
          </form>
        </>
      )}
    </div>
  )
}
