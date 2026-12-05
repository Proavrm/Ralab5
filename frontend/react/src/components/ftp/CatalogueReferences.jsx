import { useEffect, useMemo, useState } from 'react'
import { registerUnsaved, requestLeave } from '@/lib/unsavedChanges'
import { useSearchParams } from 'react-router-dom'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import Table from '@/components/ui/Table'
import {
  depositPath,
  DOCUMENT_STATUS_LABELS,
  DOCUMENTARY_LABELS,
  documentaryAction,
  documentaryState,
  openFtpDocuments,
} from '@/lib/ftp/catalogueDeposit'
import { referenceColumns } from '@/lib/ftp/catalogueColumns'
import { compatibleSite, siteChoiceLabel, sitesForOrganisation } from '@/lib/ftp/siteChoices'
import { formatInformation } from '@/lib/ftp/documentSituation'
import ReferenceDossier from '@/components/ftp/ReferenceDossier'
import { ftpDocumentApi } from '@/services/api'

const EDIT_FIELDS = [
  ['appellation_europeenne', 'Désignation européenne'],
  ['appellation_francaise', 'Désignation du produit'],
  ['designation_commerciale', 'Désignation commerciale'],
  ['groupe', 'Gamme de production'],
  ['granularite', 'Granularité'],
  ['classe', 'Classe'],
  ['liant', 'Liant'],
  ['taux_recyclage', 'Taux de recyclage'],
  ['niveau_etude', 'Niveau de formulation'],
  ['famille', 'Famille'],
  ['categorie', 'Catégorie'],
  ['reference_normative', 'Norme'],
  ['complement', 'Complément'],
]

function choices(references, key) {
  return [...new Set((references || []).map((row) => String(row[key] || '').trim()).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'fr', { numeric: true }))
}

function sameText(left, right) {
  const a = String(left || '').trim()
  const b = String(right || '').trim()
  return Boolean(a) && a.localeCompare(b, 'fr', { sensitivity: 'accent' }) === 0
}

function detailValue(reference, key) {
  if (key === 'designation_commerciale') {
    const commercial = String(reference.designation_commerciale || '').trim()
    if (!commercial || sameText(commercial, reference.appellation_francaise) || sameText(commercial, reference.appellation_europeenne)) return ''
  }
  if (key === 'appellation_francaise' && sameText(reference.appellation_francaise, reference.appellation_europeenne)) return String(reference.appellation_francaise || '').trim()
  return String(reference[key] ?? '').trim()
}

function detailLabel(reference, key, label) {
  if (key === 'appellation_francaise' && String(reference.appellation_europeenne || '').trim()) return 'Désignation française'
  return label
}

export default function CatalogueReferences({ item, commit, report, navigate }) {
  const [searchParams] = useSearchParams()
  const references = item.references || []
  const asked = Number(searchParams.get('reference'))
  const [query, setQuery] = useState('')
  const [gamme, setGamme] = useState('')
  const [category, setCategory] = useState('')
  const [ftpPresence, setFtpPresence] = useState('')
  const [selectedId, setSelectedId] = useState(Number.isInteger(asked) && asked > 0 ? asked : null)
  const [draft, setDraft] = useState(null)
  const [productId, setProductId] = useState('')
  const [products, setProducts] = useState([])
  const [code, setCode] = useState('')
  const [appellation, setAppellation] = useState('')
  const referenceSites = sitesForOrganisation(item.sites || [], item.organisation_id)
  const [siteId, setSiteId] = useState(() => compatibleSite(item.sites?.[0]?.id || '', item.sites || [], item.organisation_id))
  const gammes = choices(references, 'groupe')
  const categories = choices(references, 'categorie')
  const visible = useMemo(() => references.filter((reference) => {
    if (gamme && String(reference.groupe || '') !== gamme) return false
    if (category && String(reference.categorie || '') !== category) return false
    const state = documentaryState(reference)
    const published = Boolean(reference.version_id || reference.produit_id || reference.identifiant)
    if (ftpPresence === 'sans' && state !== 'sans') return false
    if (ftpPresence === 'cours' && (state === 'sans' || state === 'publiee')) return false
    if (ftpPresence === 'publiee' && !published) return false
    const needle = query.trim().toLowerCase()
    if (!needle) return true
    return [reference.code, reference.appellation_francaise, reference.appellation_europeenne, reference.designation_commerciale, reference.groupe, reference.categorie, reference.site_nom, reference.identifiant, DOCUMENTARY_LABELS[state], ...(reference.documents || []).map((item) => item.nom_original)]
      .join(' ')
      .toLowerCase()
      .includes(needle)
  }), [category, ftpPresence, gamme, query, references])
  const columns = referenceColumns(visible).map((column) => {
    if (column.key === 'code') return { ...column, render: (value) => <span className="whitespace-nowrap">{value}</span> }
    if (column.key === 'identifiant') return { ...column, render: (value) => value || '—' }
    if (column.key === 'etat') return { ...column, render: (_value, row) => DOCUMENTARY_LABELS[documentaryState(row)] || 'Sans document' }
    return column
  })

  useEffect(() => {
    ftpDocumentApi.products().then((loaded) => setProducts(loaded.produits || [])).catch(() => setProducts([]))
  }, [item.id])

  useEffect(() => {
    setSiteId((current) => compatibleSite(current, item.sites || [], item.organisation_id))
  }, [item.id, item.organisation_id, item.sites])

  function siteName(reference) {
    return reference?.site_nom || item.sites?.find((site) => site.id === reference?.site_id)?.nom || (item.sites?.length === 1 ? item.sites[0].nom : '')
  }

  useEffect(() => {
    const current = draft
    registerUnsaved('catalogue-reference', {
      dirty: Boolean(current),
      save: current ? async () => {
        const body = Object.fromEntries(EDIT_FIELDS.map(([key]) => [key, current[key] || '']))
        await commit(async () => {
          const saved = await ftpDocumentApi.updateReference(item.id, current.id, body)
          setDraft(null)
          return saved
        })
      } : null,
    })
    return () => registerUnsaved('catalogue-reference', { dirty: false })
  }, [commit, draft, item.id])

  async function toggleRow(row) {
    if (draft) {
      const choice = await requestLeave()
      if (choice === 'stay') return
    }
    setDraft(null)
    setProductId('')
    setSelectedId((current) => (current === row.id ? null : row.id))
  }

  function treatmentPath(reference, action, revisionId) {
    const back = new URLSearchParams()
    const origine = searchParams.get('origine')
    const originSite = searchParams.get('site')
    if (origine) back.set('origine', origine)
    if (originSite) back.set('site', originSite)
    back.set('reference', String(reference.id))
    return depositPath({
      catalogue: item.id,
      catalogueTitre: item.titre,
      site: reference.site_id || '',
      siteNom: siteName(reference),
      organisation: item.organisation_id || '',
      organisationNom: item.organisation || '',
      reference: reference.id,
      code: reference.code,
      famille: reference.famille || '',
      categorie: reference.categorie || '',
      action,
      revision: revisionId || '',
      retour: `/ftp/catalogues/${item.id}?${back}`,
    })
  }

  async function openOriginal(document) {
    try {
      const blob = await ftpDocumentApi.original(document.revision_id)
      window.open(URL.createObjectURL(blob), '_blank', 'noopener')
    } catch (reason) {
      report(reason?.message || 'Le PDF original n’a pas pu être ouvert.')
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="grid gap-2 md:grid-cols-4">
        <Input aria-label="Recherche de référence" value={query} placeholder="Code ou appellation" onChange={(event) => setQuery(event.target.value)} />
        <Select aria-label="Filtrer par gamme" value={gamme} onChange={(event) => setGamme(event.target.value)}>
          <option value="">Gamme</option>
          {gammes.map((value) => <option key={value} value={value}>{value}</option>)}
        </Select>
        <Select aria-label="Filtrer par catégorie" value={category} onChange={(event) => setCategory(event.target.value)}>
          <option value="">Catégorie</option>
          {categories.map((value) => <option key={value} value={value}>{value}</option>)}
        </Select>
        <Select aria-label="Filtrer par FTP" value={ftpPresence} onChange={(event) => setFtpPresence(event.target.value)}>
          <option value="">État documentaire</option>
          <option value="sans">Sans document</option>
          <option value="cours">En cours de traitement</option>
          <option value="publiee">Avec FTP publiée</option>
        </Select>
      </div>
      <div className="overflow-hidden rounded border border-border bg-surface">
        <Table
          rows={visible}
          columns={columns}
          emptyText="Aucune référence pour ce filtre."
          expandedRowId={selectedId}
          onRowClick={toggleRow}
          renderExpanded={(row) => (
            <ReferenceDetail
              reference={references.find((item) => item.id === row.id) || row}
              draft={draft?.id === row.id ? draft : null}
              setDraft={setDraft}
              siteLabel={siteName(row)}
              products={products}
              productId={productId}
              setProductId={setProductId}
              catalogueId={item.id}
              commit={commit}
              report={report}
              navigate={navigate}
              onDeposit={() => navigate(treatmentPath(references.find((entry) => entry.id === row.id) || row, 'deposer'))}
              onResume={(document) => navigate(treatmentPath(references.find((entry) => entry.id === row.id) || row, 'reprendre', document.revision_id))}
              onOpenPdf={openOriginal}
            />
          )}
        />
      </div>
      <form className="grid gap-2 md:grid-cols-4" onSubmit={(event) => {
        event.preventDefault()
        commit(async () => {
          await ftpDocumentApi.addReference(item.id, { code, appellation_francaise: appellation, site_id: siteId || null })
          setCode('')
          setAppellation('')
          return ftpDocumentApi.catalogue(item.id)
        })
      }}>
        <Input aria-label="Code de production" value={code} placeholder="Code" onChange={(event) => setCode(event.target.value)} />
        <Input aria-label="Appellation française" value={appellation} placeholder="Appellation française" onChange={(event) => setAppellation(event.target.value)} />
        <Select aria-label="Site de la référence" className="w-full" value={siteId} onChange={(event) => setSiteId(event.target.value)}>
          <option value="">Site</option>
          {referenceSites.map((site) => <option key={site.id} value={site.id}>{siteChoiceLabel(site)}</option>)}
        </Select>
        <Button size="sm" type="submit" disabled={!code.trim()}>Ajouter la référence</Button>
      </form>
    </div>
  )
}

function ReferenceDetail({
  reference, draft, setDraft, siteLabel, products, productId, setProductId,
  catalogueId, commit, report, navigate, onDeposit, onResume, onOpenPdf,
}) {
  const linked = Boolean(reference.version_id || reference.produit_id)
  const state = documentaryState(reference)
  const documents = reference.documents || []
  const single = openFtpDocuments(reference).length === 1 ? openFtpDocuments(reference)[0] : null
  return (
    <div className="flex flex-col gap-3" onClick={(event) => event.stopPropagation()}>
      {draft ? (
        <form className="grid gap-2 md:grid-cols-2" onSubmit={(event) => {
          event.preventDefault()
          const body = Object.fromEntries(EDIT_FIELDS.map(([key]) => [key, draft[key] || '']))
          commit(async () => {
            const saved = await ftpDocumentApi.updateReference(catalogueId, reference.id, body)
            setDraft(null)
            return saved
          })
        }}>
          <p className="text-sm md:col-span-2">Code de production : {reference.code}</p>
          {EDIT_FIELDS.map(([key, label]) => (
            <Input key={key} aria-label={label} value={draft[key] || ''} placeholder={label} onChange={(event) => setDraft({ ...draft, [key]: event.target.value })} />
          ))}
          <div className="flex gap-2 md:col-span-2">
            <Button size="sm" type="submit">Enregistrer</Button>
            <Button size="sm" type="button" onClick={() => setDraft(null)}>Annuler</Button>
          </div>
        </form>
      ) : (
        <dl className="grid gap-3 text-sm sm:grid-cols-2">
          <div><dt className="text-xs text-text-muted">Code de production</dt><dd>{reference.code}</dd></div>
          {EDIT_FIELDS.filter(([key]) => detailValue(reference, key)).map(([key, label]) => (
            <div key={key}><dt className="text-xs text-text-muted">{detailLabel(reference, key, label)}</dt><dd>{detailValue(reference, key)}</dd></div>
          ))}
          {String(reference.libelle_documentaire || '').trim() ? (
            <div><dt className="text-xs text-text-muted">Libellé documentaire</dt><dd>{reference.libelle_documentaire}</dd></div>
          ) : null}
          {Array.isArray(reference.informations) && reference.informations.length ? (
            <div className="sm:col-span-2">
              <dt className="text-xs text-text-muted">Informations du document</dt>
              <dd>
                <ul className="flex flex-col gap-1">
                  {reference.informations.map((info, index) => <li key={`${info.intitule}-${index}`}>{formatInformation(info)}</li>)}
                </ul>
              </dd>
            </div>
          ) : null}
          {siteLabel ? <div><dt className="text-xs text-text-muted">Site</dt><dd>{siteLabel}</dd></div> : null}
          <div><dt className="text-xs text-text-muted">FTP associée</dt><dd>{reference.identifiant || 'Aucune'}</dd></div>
        </dl>
      )}
      <div className="flex flex-wrap gap-2">
        {draft ? null : <Button size="sm" type="button" onClick={() => setDraft({ ...reference })}>Modifier</Button>}
        {linked ? null : (
          <form className="flex flex-wrap gap-2" onSubmit={(event) => {
            event.preventDefault()
            if (!productId) return
            commit(() => ftpDocumentApi.attachReferenceFtp(catalogueId, reference.id, Number(productId)))
          }}>
            <Select aria-label="FTP existante à rattacher" value={productId} onChange={(event) => setProductId(event.target.value)}>
              <option value="">FTP publiée</option>
              {products.map((product) => <option key={product.id} value={product.id}>{product.identifiant ? `${product.identifiant} · ${product.nom}` : product.nom}</option>)}
            </Select>
            <Button size="sm" type="submit" disabled={!productId}>Associer la FTP existante</Button>
          </form>
        )}
        {state === 'plusieurs' || single ? null : state === 'publiee' ? null : <Button size="sm" type="button" onClick={onDeposit}>Déposer une FTP</Button>}
        {single ? <Button size="sm" type="button" onClick={() => onResume(single)}>{documentaryAction(reference, single)}</Button> : null}
        {reference.produit_id ? <Button size="sm" type="button" onClick={() => navigate(`/ftp/produits/${reference.produit_id}`)}>Consulter la FTP</Button> : null}
        {state === 'sans' ? null : <Button size="sm" type="button" onClick={onDeposit}>Déposer un autre document</Button>}
        {linked ? (
          <Button size="sm" type="button" onClick={() => {
            if (!window.confirm(`Retirer l'association de ${reference.code} ? Le code de production n'est pas modifié.`)) return
            commit(() => ftpDocumentApi.detachReferenceFtp(catalogueId, reference.id))
          }}>Retirer une association</Button>
        ) : null}
      </div>
      <div className="flex flex-col gap-2">
        <p className="text-xs text-text-muted">Documents FTP</p>
        <ReferenceDossier referenceId={reference.id} report={report} />
        {documents.length === 0 ? <p className="text-sm">Aucun document déposé pour cette référence.</p> : documents.map((document) => (
          <div key={document.revision_id} className="flex flex-wrap items-center gap-2">
            <span className="text-sm">{document.nom_original || document.titre} · {DOCUMENT_STATUS_LABELS[document.statut] || document.statut}</span>
            <Button size="sm" type="button" onClick={() => onOpenPdf(document)}>Consulter le PDF</Button>
            {state === 'plusieurs' && documentaryAction(reference, document) ? (
              <Button size="sm" type="button" onClick={() => onResume(document)}>{documentaryAction(reference, document)}</Button>
            ) : null}
          </div>
        ))}
      </div>
    </div>
  )
}
