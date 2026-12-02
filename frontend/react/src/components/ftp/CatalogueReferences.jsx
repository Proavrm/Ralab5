import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import Modal from '@/components/ui/Modal'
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
  const [menuId, setMenuId] = useState(null)
  const [editing, setEditing] = useState(null)
  const [attaching, setAttaching] = useState(null)
  const [productId, setProductId] = useState('')
  const [products, setProducts] = useState([])
  const [deposit, setDeposit] = useState(null)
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
  const columns = referenceColumns(visible).map((column) => (
    column.key === 'code'
      ? { ...column, render: (value) => <span className="whitespace-nowrap">{value}</span> }
      : column
  ))
  const selected = references.find((reference) => reference.id === selectedId) || null

  useEffect(() => {
    ftpDocumentApi.products().then((loaded) => setProducts(loaded.produits || [])).catch(() => setProducts([]))
  }, [item.id])

  function siteName(reference) {
    return reference?.site_nom || item.sites?.find((site) => site.id === reference?.site_id)?.nom || (item.sites?.length === 1 ? item.sites[0].nom : '')
  }

  async function linkDeposit(response) {
    const revisionId = response?.revision?.id
    if (!revisionId || !deposit) return
    await ftpDocumentApi.linkDocument({
      revision_id: revisionId,
      nature: 'technique',
      catalogue_id: item.id,
      reference_id: deposit.id,
      ...(deposit.site_id || item.sites?.[0]?.id ? { site_id: deposit.site_id || item.sites?.[0]?.id } : {}),
    })
    setDeposit(null)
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
          columns={[
            ...columns,
            {
              key: 'actions',
              label: '',
              sortable: false,
              render: (_value, row) => (
                <ReferenceMenu
                  reference={row}
                  open={menuId === row.id}
                  onToggle={() => setMenuId((current) => (current === row.id ? null : row.id))}
                  onClose={() => setMenuId(null)}
                  onConsult={() => setSelectedId(row.id)}
                  onEdit={() => setEditing({ ...row })}
                  onAttach={() => { setAttaching(row); setProductId('') }}
                  onDeposit={() => setDeposit(row)}
                  onOpenFtp={() => navigate(`/ftp/produits/${row.produit_id}`)}
                  onDetach={() => {
                    if (!window.confirm(`Retirer l'association de ${row.code} ? Le code de production n'est pas modifié.`)) return
                    commit(() => ftpDocumentApi.detachReferenceFtp(item.id, row.id))
                  }}
                />
              ),
            },
          ]}
          emptyText="Aucune référence pour ce filtre."
          onRowClick={(row) => { setSelectedId(row.id); setMenuId(null) }}
        />
      </div>
      {selected ? (
        <dl className="grid gap-3 rounded border border-border bg-surface p-3 text-sm sm:grid-cols-2">
          <div><dt className="text-xs text-text-muted">Code de production</dt><dd>{selected.code}</dd></div>
          {EDIT_FIELDS.filter(([key]) => detailValue(selected, key)).map(([key, label]) => (
            <div key={key}><dt className="text-xs text-text-muted">{label}</dt><dd>{detailValue(selected, key)}</dd></div>
          ))}
          {siteName(selected) ? <div><dt className="text-xs text-text-muted">Site</dt><dd>{siteName(selected)}</dd></div> : null}
          <div><dt className="text-xs text-text-muted">FTP associée</dt><dd>{selected.identifiant || 'Aucune'}</dd></div>
        </dl>
      ) : null}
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
      <Modal open={Boolean(editing)} onClose={() => setEditing(null)} title={editing ? `Modifier ${editing.code}` : 'Modifier'} size="xl">
        {editing ? (
          <form className="grid gap-2 md:grid-cols-2" onSubmit={(event) => {
            event.preventDefault()
            const body = Object.fromEntries(EDIT_FIELDS.map(([key]) => [key, editing[key] || '']))
            commit(async () => {
              const saved = await ftpDocumentApi.updateReference(item.id, editing.id, body)
              setEditing(null)
              return saved
            })
          }}>
            <p className="text-sm md:col-span-2">Code de production : {editing.code}</p>
            {EDIT_FIELDS.map(([key, label]) => (
              <Input key={key} aria-label={label} value={editing[key] || ''} placeholder={label} onChange={(event) => setEditing({ ...editing, [key]: event.target.value })} />
            ))}
            <div className="flex gap-2 md:col-span-2">
              <Button size="sm" type="submit">Enregistrer</Button>
              <Button size="sm" type="button" onClick={() => setEditing(null)}>Annuler</Button>
            </div>
          </form>
        ) : null}
      </Modal>
      <Modal open={Boolean(attaching)} onClose={() => setAttaching(null)} title={attaching ? `Associer une FTP à ${attaching.code}` : 'Associer une FTP'}>
        {attaching ? (
          <form className="flex flex-col gap-2" onSubmit={(event) => {
            event.preventDefault()
            if (!productId) return
            commit(async () => {
              const saved = await ftpDocumentApi.attachReferenceFtp(item.id, attaching.id, Number(productId))
              setAttaching(null)
              return saved
            })
          }}>
            <Select aria-label="FTP existante à rattacher" value={productId} onChange={(event) => setProductId(event.target.value)}>
              <option value="">FTP publiée</option>
              {products.map((product) => <option key={product.id} value={product.id}>{product.identifiant ? `${product.identifiant} · ${product.nom}` : product.nom}</option>)}
            </Select>
            <Button size="sm" type="submit" disabled={!productId}>Associer la FTP existante</Button>
          </form>
        ) : null}
      </Modal>
      <Modal open={Boolean(deposit)} onClose={() => setDeposit(null)} title={deposit ? `Déposer une FTP pour ${deposit.code}` : 'Déposer une FTP'} size="xl">
        {deposit ? (
          <>
            <p className="mb-2 text-sm">Catalogue {item.titre}. {siteName(deposit) ? `Site ${siteName(deposit)}. ` : ''}Code de production {deposit.code}. Aucune FTP n’est créée par ce dépôt.</p>
            <FtpDepotPanel onDeposited={async (response) => {
              try {
                await linkDeposit(response)
              } catch (reason) {
                report(reason?.message || 'Le document est conservé, mais le lien avec la référence n’a pas été enregistré.')
              }
            }} />
          </>
        ) : null}
      </Modal>
    </div>
  )
}

function ReferenceMenu({ reference, open, onToggle, onClose, onConsult, onEdit, onAttach, onDeposit, onOpenFtp, onDetach }) {
  const anchor = useRef(null)
  const [box, setBox] = useState(null)
  const linked = Boolean(reference.version_id || reference.produit_id)
  useEffect(() => {
    if (!open || !anchor.current) return undefined
    const rect = anchor.current.getBoundingClientRect()
    setBox({ top: rect.bottom + 4, left: Math.max(8, rect.right - 240) })
    return undefined
  }, [open])
  const actions = [
    ['Consulter la référence', onConsult],
    ['Modifier', onEdit],
    ...(!linked ? [['Associer une FTP existante', onAttach], ['Déposer une nouvelle FTP', onDeposit]] : []),
    ...(reference.produit_id ? [['Consulter la FTP associée', onOpenFtp]] : []),
    ...(linked ? [['Retirer une association', onDetach]] : []),
  ]
  return (
    <span ref={anchor} onClick={(event) => event.stopPropagation()}>
      <Button size="sm" type="button" aria-label={`Actions ${reference.code}`} aria-expanded={open} onClick={onToggle}>Actions</Button>
      {open && box ? createPortal(
        <div className="fixed z-[80] min-w-60 rounded border border-border bg-surface p-1 shadow" style={{ top: box.top, left: box.left }}>
          {actions.map(([label, action]) => (
            <button key={label} type="button" className="block w-full rounded px-2 py-1 text-left text-sm hover:bg-bg" onClick={() => { onClose(); action() }}>
              {label}
            </button>
          ))}
        </div>,
        document.body,
      ) : null}
    </span>
  )
}
