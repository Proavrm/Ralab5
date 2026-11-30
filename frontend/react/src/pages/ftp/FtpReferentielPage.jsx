import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import Modal from '@/components/ui/Modal'
import Table from '@/components/ui/Table'
import { FicheMain, FichePageShell, FicheTopbar } from '@/components/layout/FicheLayout'
import { useFtpAccess } from '@/lib/ftp/access'
import {
  CATEGORIES,
  FAMILIES,
  PARAMETERS,
  categoryLabel,
  familyLabel,
  statusLabel,
} from '@/lib/ftp/demoData'
import FtpAnalysePanel from '@/components/ftp/FtpAnalysePanel'
import FtpDepotPanel from '@/components/ftp/FtpDepotPanel'
import { useFtpDemo } from '@/lib/ftp/FtpDemoProvider'
import { ftpDocumentApi } from '@/services/api'

const VIEWS = [
  { id: 'produits', label: 'Produits' },
  { id: 'attente', label: 'Documents en attente' },
  { id: 'historique', label: 'Historique documentaire' },
  { id: 'catalogue', label: 'Catalogue des paramètres' },
]

const ORIGIN_LABELS = {
  inconnue: 'Origine inconnue',
  interne: 'Origine interne NGE',
  externe: 'Origine externe',
  collaboration: 'Collaboration',
}

const STATUS_LABELS = {
  recue: 'Reçu',
  interpretee: 'Interprété',
}

function formatWhen(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('fr-FR')
}

function actorName(list, id) {
  return list.find((item) => item.id === id)?.name || ''
}

export default function FtpReferentielPage() {
  const navigate = useNavigate()
  const demo = useFtpDemo()
  const access = useFtpAccess()
  const [view, setView] = useState('produits')
  const [query, setQuery] = useState('')
  const [family, setFamily] = useState('')
  const [category, setCategory] = useState('')
  const [manufacturerId, setManufacturerId] = useState('')
  const [supplierId, setSupplierId] = useState('')
  const [siteId, setSiteId] = useState('')
  const [status, setStatus] = useState('')
  const [manualOpen, setManualOpen] = useState(false)
  const [depositOpen, setDepositOpen] = useState(false)
  const [revisionTarget, setRevisionTarget] = useState('')
  const [dossier, setDossier] = useState(null)
  const [documents, setDocuments] = useState([])
  const [history, setHistory] = useState([])
  const [families, setFamilies] = useState([])
  const [parameters, setParameters] = useState([])
  const [docQuery, setDocQuery] = useState('')
  const [docOrigin, setDocOrigin] = useState('')
  const [docFamily, setDocFamily] = useState('')
  const [docStatus, setDocStatus] = useState('')
  const [loadError, setLoadError] = useState('')
  const [actorKind, setActorKind] = useState('manufacturer')
  const [actorNameDraft, setActorNameDraft] = useState('')
  const [manual, setManual] = useState({
    designation: '',
    reference: '',
    familyCode: 'bitumineux',
    categoryCode: 'grave-bitume',
    manufacturerId: '',
    supplierId: '',
    siteId: '',
  })

  const rows = useMemo(() => demo.products.filter((product) => {
    if (family && product.familyCode !== family) return false
    if (category && product.categoryCode !== category) return false
    if (manufacturerId && product.manufacturerId !== manufacturerId) return false
    if (supplierId && !(product.supplierIds || []).includes(supplierId)) return false
    if (siteId && !(product.siteIds || []).includes(siteId)) return false
    if (status && product.status !== status) return false
    const needle = query.trim().toLowerCase()
    if (!needle) return true
    return `${product.designation} ${product.reference}`.toLowerCase().includes(needle)
  }).map((product) => {
    const version = product.versions[0]
    const docs = demo.documents.filter((item) => item.productIds?.includes(product.id) || product.documentIds?.includes(item.id))
    return {
      ...product,
      famille: familyLabel(product.familyCode),
      categorie: categoryLabel(product.categoryCode),
      fabricant: product.manufacturerName || actorName(demo.manufacturers, product.manufacturerId),
      version: version?.label || '—',
      documents: docs.map((item) => `${item.revision || 'sans indice'} · ${statusLabel(item.status)}`).join(', ') || '—',
      etat: statusLabel(product.status),
    }
  }), [category, demo.documents, demo.manufacturers, demo.products, family, manufacturerId, query, siteId, status, supplierId])

  useEffect(() => {
    let cancelled = false
    Promise.all([
      ftpDocumentApi.list(),
      ftpDocumentApi.history(),
      ftpDocumentApi.families(),
      ftpDocumentApi.parameters(),
    ]).then(([listed, historic, familyList, parameterList]) => {
      if (cancelled) return
      setDocuments(listed.documents || [])
      setHistory(historic.historique || [])
      setFamilies(familyList.familles || [])
      setParameters(parameterList.parametres || [])
      setLoadError('')
    }).catch((reason) => {
      if (!cancelled) setLoadError(reason?.message || 'Les documents PostgreSQL n’ont pas pu être chargés.')
    })
    return () => { cancelled = true }
  }, [dossier])

  const pendingDocuments = useMemo(() => documents.filter((item) => {
    if (docOrigin && item.document?.origine !== docOrigin) return false
    if (docFamily && item.document?.famille_code !== docFamily) return false
    if (docStatus && item.statut !== docStatus) return false
    const needle = docQuery.trim().toLowerCase()
    if (!needle) return true
    return `${item.revision?.nom_original || ''} ${item.document?.titre || ''}`.toLowerCase().includes(needle)
  }), [docFamily, docOrigin, docQuery, docStatus, documents])

  function openTreatment(item) {
    setDossier(item)
    setDepositOpen(false)
  }

  function saveManual() {
    if (!manual.designation.trim() || !manual.reference.trim()) return
    const product = demo.addManualProduct(manual)
    setManualOpen(false)
    navigate(`/ftp/produits/${product.id}`)
  }

  return (
    <FichePageShell>
      <FicheTopbar eyebrow="Référentiels techniques" title="Fiches techniques produits" backLabel="Retour" onBack={dossier ? () => setDossier(null) : null}>
        <Button size="sm" onClick={() => navigate('/ftp/contexte-neutre')}>Essayer le sélecteur</Button>
        <Button size="sm" disabled={!access.canCreate} onClick={() => { setRevisionTarget(''); setDepositOpen(true) }}>Déposer un document</Button>
        <Button size="sm" variant="primary" disabled={!access.canCreate} onClick={() => setManualOpen(true)}>Ajouter</Button>
      </FicheTopbar>
      <FicheMain>
        {loadError ? <p className="text-sm text-red-700">{loadError}</p> : null}
        {dossier ? <FtpAnalysePanel dossier={dossier} families={families} /> : (
        <>
        <p className="text-xs text-text-muted">Les produits et les fabricants restent un jeu d’illustration. Les documents, l’historique et le catalogue viennent de PostgreSQL.</p>
        <div className="flex flex-wrap gap-2">
          {VIEWS.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-pressed={view === item.id}
              className={`rounded border px-3 py-1.5 text-sm ${view === item.id ? 'border-nge bg-nge text-white' : 'border-border bg-surface text-text'}`}
              onClick={() => setView(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>

        {view === 'produits' ? (
          <>
            <div className="grid gap-2 md:grid-cols-4 xl:grid-cols-7">
              <Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Référence ou désignation" aria-label="Recherche globale" />
              <Select value={family} onChange={(event) => setFamily(event.target.value)} aria-label="Famille">
                <option value="">Famille</option>
                {FAMILIES.filter((item) => item.code !== 'inconnue').map((item) => <option key={item.code} value={item.code}>{item.label}</option>)}
              </Select>
              <Select value={category} onChange={(event) => setCategory(event.target.value)} aria-label="Catégorie">
                <option value="">Catégorie</option>
                {CATEGORIES.filter((item) => !family || item.familyCode === family).map((item) => <option key={item.code} value={item.code}>{item.label}</option>)}
              </Select>
              <Select value={manufacturerId} onChange={(event) => setManufacturerId(event.target.value)} aria-label="Fabricant">
                <option value="">Fabricant</option>
                {demo.manufacturers.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </Select>
              <Select value={supplierId} onChange={(event) => setSupplierId(event.target.value)} aria-label="Fournisseur">
                <option value="">Fournisseur</option>
                {demo.suppliers.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </Select>
              <Select value={siteId} onChange={(event) => setSiteId(event.target.value)} aria-label="Site">
                <option value="">Site</option>
                {demo.sites.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </Select>
              <Select value={status} onChange={(event) => setStatus(event.target.value)} aria-label="Statut">
                <option value="">Statut</option>
                <option value="publiee">Publiée</option>
                <option value="a_verifier">À vérifier</option>
                <option value="brouillon">Brouillon</option>
              </Select>
            </div>
            <div className="overflow-hidden rounded border border-border bg-surface">
              <Table
                rows={rows}
                onRowClick={(row) => navigate(`/ftp/produits/${row.id}`)}
                emptyText="Aucun produit dans ce filtre."
                columns={[
                  { key: 'designation', label: 'Désignation' },
                  { key: 'reference', label: 'Référence' },
                  { key: 'famille', label: 'Famille' },
                  { key: 'fabricant', label: 'Fabricant' },
                  { key: 'version', label: 'Version' },
                  { key: 'documents', label: 'Documents' },
                  { key: 'etat', label: 'État' },
                ]}
              />
            </div>
          </>
        ) : null}

        {view === 'attente' ? (
          <div className="flex flex-col gap-3">
            <div className="grid gap-2 md:grid-cols-4">
              <Input value={docQuery} onChange={(event) => setDocQuery(event.target.value)} placeholder="Nom du document" aria-label="Recherche de document" />
              <Select value={docOrigin} onChange={(event) => setDocOrigin(event.target.value)} aria-label="Origine du document">
                <option value="">Origine</option>
                {Object.entries(ORIGIN_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </Select>
              <Select value={docFamily} onChange={(event) => setDocFamily(event.target.value)} aria-label="Famille du document">
                <option value="">Famille</option>
                {families.map((item) => <option key={item.code} value={item.code}>{item.libelle}</option>)}
              </Select>
              <Select value={docStatus} onChange={(event) => setDocStatus(event.target.value)} aria-label="Statut de traitement">
                <option value="">Statut de traitement</option>
                {Object.entries(STATUS_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </Select>
            </div>
            <div className="overflow-hidden rounded border border-border bg-surface">
              {pendingDocuments.length === 0 ? <p className="px-3 py-4 text-sm text-text-muted">Aucun document déposé dans ce filtre.</p> : null}
              {pendingDocuments.map((item) => (
                <article key={item.revision.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-3 py-2 last:border-0">
                  <div>
                    <p className="text-sm font-medium">{item.revision.nom_original}</p>
                    <p className="text-xs text-text-muted">
                      {ORIGIN_LABELS[item.document.origine] || item.document.origine}
                      {' · '}{formatWhen(item.revision.date_depot)}
                      {' · révision '}{item.revision.numero}{item.revision.indice_texte ? ` · ${item.revision.indice_texte}` : ''}
                      {' · '}{item.document.famille_libelle || 'famille non connue'}
                      {' · '}{STATUS_LABELS[item.statut] || item.statut}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <Button type="button" onClick={() => openTreatment(item)}>Reprendre</Button>
                    <Button type="button" onClick={() => { setRevisionTarget(String(item.document.id)); setDepositOpen(true) }}>Ajouter une révision</Button>
                  </div>
                </article>
              ))}
            </div>
          </div>
        ) : null}

        {view === 'historique' ? (
          <div className="overflow-hidden rounded border border-border bg-surface">
            {history.length === 0 ? <p className="px-3 py-4 text-sm text-text-muted">Aucun événement documentaire.</p> : null}
            {history.map((item, index) => (
              <p key={`${item.survenu_le}-${index}`} className="border-b border-border px-3 py-2 text-sm last:border-0">
                <span className="font-medium">{item.nom_original}</span>
                <span className="mt-0.5 block text-xs text-text-muted">
                  {item.type} · révision {item.numero} · {formatWhen(item.survenu_le)} · {item.auteur}
                </span>
              </p>
            ))}
          </div>
        ) : null}

        {view === 'catalogue' ? (
          <div className="flex flex-col gap-4">
            <div className="overflow-hidden rounded border border-border bg-surface">
              <Table
                rows={parameters.map((item) => ({
                  ...item,
                  id: item.code,
                  familles: item.familles.map((family) => family.libelle).join(', ') || '—',
                }))}
                emptyText="Aucun paramètre catalogué dans PostgreSQL."
                columns={[
                  { key: 'code', label: 'Code' },
                  { key: 'libelle', label: 'Libellé' },
                  { key: 'familles', label: 'Familles' },
                ]}
              />
            </div>
            <p className="text-xs text-text-muted">Le tableau suivant reste le jeu d’illustration. Il n’est pas le catalogue PostgreSQL.</p>
            <div className="overflow-hidden rounded border border-border bg-surface">
              <Table
                rows={PARAMETERS.map((item) => ({
                  ...item,
                  id: item.code,
                  familles: item.familyCodes.map(familyLabel).join(', '),
                  natureLabel: item.nature === 'performance' ? 'Performance' : item.nature === 'composition' ? 'Composition' : 'Caractéristique',
                }))}
                columns={[
                  { key: 'code', label: 'Code' },
                  { key: 'label', label: 'Libellé' },
                  { key: 'unit', label: 'Unité' },
                  { key: 'natureLabel', label: 'Nature' },
                  { key: 'familles', label: 'Familles' },
                ]}
              />
            </div>
          </div>
        ) : null}

        {view === 'produits' ? (
          <div className="grid gap-4 lg:grid-cols-3">
            {[
              ['manufacturer', 'Fabricants', demo.manufacturers],
              ['supplier', 'Fournisseurs', demo.suppliers],
              ['site', 'Sites de production', demo.sites],
            ].map(([kind, title, list]) => (
              <section key={kind} className="rounded border border-border bg-surface">
                <h2 className="border-b border-border px-3 py-2 text-sm font-medium">{title}</h2>
                {list.map((item) => (
                  <p key={item.id} className="border-b border-border px-3 py-2 text-sm last:border-0">{item.name}</p>
                ))}
              </section>
            ))}
            <form
              className="flex flex-col gap-2 rounded border border-border bg-surface p-3 lg:col-span-3"
              onSubmit={(event) => {
                event.preventDefault()
                if (!access.canCreate) return
                demo.addActor(actorKind, actorNameDraft)
                setActorNameDraft('')
              }}
            >
              <div className="grid gap-2 md:grid-cols-[180px_1fr_auto]">
                <Select value={actorKind} onChange={(event) => setActorKind(event.target.value)} aria-label="Type d’acteur">
                  <option value="manufacturer">Fabricant</option>
                  <option value="supplier">Fournisseur</option>
                  <option value="site">Site</option>
                </Select>
                <Input value={actorNameDraft} onChange={(event) => setActorNameDraft(event.target.value)} placeholder="Nom d’illustration" aria-label="Nom" />
                <Button type="submit" disabled={!access.canCreate}>Ajouter</Button>
              </div>
            </form>
          </div>
        ) : null}

        </>
        )}
      </FicheMain>

      <Modal open={depositOpen} onClose={() => setDepositOpen(false)} title="Déposer un document">
        <FtpDepotPanel
          documentId={revisionTarget}
          onDeposited={(item) => {
            setDepositOpen(false)
            setDossier(item)
          }}
        />
      </Modal>
      <Modal open={manualOpen} onClose={() => setManualOpen(false)} title="Ajouter un produit d’illustration">
        <div className="grid gap-3">
          <Input value={manual.designation} onChange={(event) => setManual({ ...manual, designation: event.target.value })} placeholder="Désignation" aria-label="Désignation" />
          <Input value={manual.reference} onChange={(event) => setManual({ ...manual, reference: event.target.value })} placeholder="FTP-EX-000" aria-label="Référence" />
          <Select value={manual.familyCode} onChange={(event) => setManual({ ...manual, familyCode: event.target.value })} aria-label="Famille">
            {FAMILIES.filter((item) => item.code !== 'inconnue').map((item) => <option key={item.code} value={item.code}>{item.label}</option>)}
          </Select>
          <Select value={manual.categoryCode} onChange={(event) => setManual({ ...manual, categoryCode: event.target.value })} aria-label="Catégorie">
            {CATEGORIES.filter((item) => item.familyCode === manual.familyCode).map((item) => <option key={item.code} value={item.code}>{item.label}</option>)}
          </Select>
          <Select value={manual.manufacturerId} onChange={(event) => setManual({ ...manual, manufacturerId: event.target.value })} aria-label="Fabricant">
            <option value="">Fabricant</option>
            {demo.manufacturers.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </Select>
          <div className="flex justify-end gap-2">
            <Button onClick={() => setManualOpen(false)}>Annuler</Button>
            <Button variant="primary" onClick={saveManual} disabled={!access.canCreate}>Créer</Button>
          </div>
        </div>
      </Modal>
    </FichePageShell>
  )
}
