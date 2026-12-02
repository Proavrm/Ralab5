import { useEffect, useMemo, useState } from 'react'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import Table from '@/components/ui/Table'
import FtpDepotPanel from '@/components/ftp/FtpDepotPanel'
import { referenceColumns } from '@/lib/ftp/catalogueColumns'
import { ftpDocumentApi } from '@/services/api'

const EDIT_FIELDS = [
  ['appellation_europeenne', 'Appellation européenne'],
  ['appellation_francaise', 'Appellation française'],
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

function detailValue(reference, key) {
  if (key === 'designation_commerciale') {
    const commercial = String(reference.designation_commerciale || '').trim()
    const french = String(reference.appellation_francaise || '').trim()
    if (!commercial || commercial.localeCompare(french, 'fr', { sensitivity: 'accent' }) === 0) return ''
  }
  return String(reference[key] ?? '').trim()
}

export default function CatalogueReferences({ item, commit, report, navigate }) {
  const references = item.references || []
  const [query, setQuery] = useState('')
  const [gamme, setGamme] = useState('')
  const [category, setCategory] = useState('')
  const [ftpPresence, setFtpPresence] = useState('')
  const [selectedId, setSelectedId] = useState(null)
  const [draft, setDraft] = useState(null)
  const [productId, setProductId] = useState('')
  const [products, setProducts] = useState([])
  const [depositOpen, setDepositOpen] = useState(false)
  const [code, setCode] = useState('')
  const [appellation, setAppellation] = useState('')
  const [siteId, setSiteId] = useState(item.sites?.[0]?.id || '')
  const gammes = choices(references, 'groupe')
  const categories = choices(references, 'categorie')
  const visible = useMemo(() => references.filter((reference) => {
    if (gamme && String(reference.groupe || '') !== gamme) return false
    if (category && String(reference.categorie || '') !== category) return false
    const linked = Boolean(reference.version_id || reference.produit_id)
    if (ftpPresence === 'avec' && !linked) return false
    if (ftpPresence === 'sans' && linked) return false
    const needle = query.trim().toLowerCase()
    if (!needle) return true
    return [reference.code, reference.appellation_francaise, reference.appellation_europeenne, reference.designation_commerciale, reference.groupe, reference.categorie, reference.site_nom, reference.identifiant]
      .join(' ')
      .toLowerCase()
      .includes(needle)
  }), [category, ftpPresence, gamme, query, references])
  const columns = referenceColumns(visible).map((column) => {
    if (column.key === 'code') return { ...column, render: (value) => <span className="whitespace-nowrap">{value}</span> }
    if (column.key === 'identifiant') return { ...column, render: (value) => value || '—' }
    return column
  })

  useEffect(() => {
    ftpDocumentApi.products().then((loaded) => setProducts(loaded.produits || [])).catch(() => setProducts([]))
  }, [item.id])

  function siteName(reference) {
    return reference?.site_nom || item.sites?.find((site) => site.id === reference?.site_id)?.nom || (item.sites?.length === 1 ? item.sites[0].nom : '')
  }

  function toggleRow(row) {
    setDraft(null)
    setDepositOpen(false)
    setProductId('')
    setSelectedId((current) => (current === row.id ? null : row.id))
  }

  async function linkDeposit(response, reference) {
    const revisionId = response?.revision?.id
    if (!revisionId || !reference) return
    await ftpDocumentApi.linkDocument({
      revision_id: revisionId,
      nature: 'technique',
      catalogue_id: item.id,
      reference_id: reference.id,
      ...(reference.site_id || item.sites?.[0]?.id ? { site_id: reference.site_id || item.sites?.[0]?.id } : {}),
    })
    setDepositOpen(false)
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
          <option value="">FTP</option>
          <option value="avec">Avec FTP</option>
          <option value="sans">Sans FTP</option>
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
              depositOpen={depositOpen && selectedId === row.id}
              setDepositOpen={setDepositOpen}
              catalogueTitle={item.titre}
              catalogueId={item.id}
              commit={commit}
              report={report}
              navigate={navigate}
              onLinkDeposit={(response) => linkDeposit(response, row)}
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
        <Select aria-label="Site de la référence" value={siteId} onChange={(event) => setSiteId(event.target.value)}>
          <option value="">Site</option>
          {item.sites?.map((site) => <option key={site.id} value={site.id}>{site.nom}</option>)}
        </Select>
        <Button size="sm" type="submit" disabled={!code.trim()}>Ajouter la référence</Button>
      </form>
    </div>
  )
}

function ReferenceDetail({
  reference, draft, setDraft, siteLabel, products, productId, setProductId,
  depositOpen, setDepositOpen, catalogueTitle, catalogueId, commit, report, navigate, onLinkDeposit,
}) {
  const linked = Boolean(reference.version_id || reference.produit_id)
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
            <div key={key}><dt className="text-xs text-text-muted">{label}</dt><dd>{detailValue(reference, key)}</dd></div>
          ))}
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
        {linked ? null : <Button size="sm" type="button" onClick={() => setDepositOpen((open) => !open)}>Déposer une nouvelle FTP</Button>}
        {reference.produit_id ? <Button size="sm" type="button" onClick={() => navigate(`/ftp/produits/${reference.produit_id}`)}>Consulter la FTP associée</Button> : null}
        {linked ? (
          <Button size="sm" type="button" onClick={() => {
            if (!window.confirm(`Retirer l'association de ${reference.code} ? Le code de production n'est pas modifié.`)) return
            commit(() => ftpDocumentApi.detachReferenceFtp(catalogueId, reference.id))
          }}>Retirer une association</Button>
        ) : null}
      </div>
      {depositOpen ? (
        <div>
          <p className="mb-2 text-sm">Catalogue {catalogueTitle}. {siteLabel ? `Site ${siteLabel}. ` : ''}Code de production {reference.code}. Aucune FTP n’est créée par ce dépôt.</p>
          <FtpDepotPanel onDeposited={async (response) => {
            try {
              await onLinkDeposit(response)
            } catch (reason) {
              report(reason?.message || 'Le document est conservé, mais le lien avec la référence n’a pas été enregistré.')
            }
          }} />
        </div>
      ) : null}
    </div>
  )
}
