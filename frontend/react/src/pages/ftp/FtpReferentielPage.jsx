import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import Modal from '@/components/ui/Modal'
import Table from '@/components/ui/Table'
import { FicheMain, FichePageShell, FicheTopbar } from '@/components/layout/FicheLayout'
import FtpAnalysePanel from '@/components/ftp/FtpAnalysePanel'
import FtpDepotPanel from '@/components/ftp/FtpDepotPanel'
import FtpVerificationPanel from '@/components/ftp/FtpVerificationPanel'
import { useFtpAccess } from '@/lib/ftp/access'
import { ftpDocumentApi } from '@/services/api'

const VIEWS = [
  { id: 'produits', label: 'Produits' },
  { id: 'organisations', label: 'Organisations' },
  { id: 'sites', label: 'Sites de production' },
  { id: 'laboratoires', label: 'Laboratoires' },
  { id: 'catalogues', label: 'Catalogues' },
  { id: 'attente', label: 'Documents en attente' },
  { id: 'historique', label: 'Historique documentaire' },
  { id: 'catalogue', label: 'Paramètres' },
]

const SITE_LABELS = {
  centrale_enrobage: "Centrale d'enrobage",
  centrale_beton: 'Centrale à béton',
  carriere: 'Carrière',
  usine: 'Usine',
  recyclage: 'Installation de recyclage',
  autre: 'Autre installation',
}

const ORIGIN_LABELS = {
  inconnue: 'Origine inconnue',
  interne: 'Origine interne NGE',
  externe: 'Origine externe',
  collaboration: 'Collaboration',
}

const STATUS_LABELS = {
  recue: 'Reçu',
  interpretee: 'Interprété',
  traitee: 'Traité',
  ecartee: 'Écarté',
}

function formatWhen(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('fr-FR')
}

function codeFrom(label) {
  return String(label || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '')
}

export default function FtpReferentielPage() {
  const navigate = useNavigate()
  const access = useFtpAccess()
  const [view, setView] = useState('produits')
  const [query, setQuery] = useState('')
  const [family, setFamily] = useState('')
  const [depositOpen, setDepositOpen] = useState(false)
  const [revisionTarget, setRevisionTarget] = useState('')
  const [dossier, setDossier] = useState(null)
  const [documents, setDocuments] = useState([])
  const [history, setHistory] = useState([])
  const [families, setFamilies] = useState([])
  const [parameters, setParameters] = useState([])
  const [products, setProducts] = useState([])
  const [directory, setDirectory] = useState({ organisations: [], sites: [], laboratoires: [], catalogues: [] })
  const [finder, setFinder] = useState('')
  const [found, setFound] = useState([])
  const [organisations, setOrganisations] = useState([])
  const [sites, setSites] = useState([])
  const [catalogueNote, setCatalogueNote] = useState('')
  const [docQuery, setDocQuery] = useState('')
  const [docOrigin, setDocOrigin] = useState('')
  const [docFamily, setDocFamily] = useState('')
  const [docStatus, setDocStatus] = useState('')
  const [parameterQuery, setParameterQuery] = useState('')
  const [parameterFamily, setParameterFamily] = useState('')
  const [parameterState, setParameterState] = useState('')
  const [loadError, setLoadError] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)
  const [newFamily, setNewFamily] = useState('')
  const [newCategory, setNewCategory] = useState('')
  const [categoryFamily, setCategoryFamily] = useState('')
  const [newParameter, setNewParameter] = useState({ libelle: '', unite: '', famille: '' })
  const [manualOpen, setManualOpen] = useState(false)
  const [manualName, setManualName] = useState('')

  useEffect(() => {
    let cancelled = false
    Promise.all([
      ftpDocumentApi.list(),
      ftpDocumentApi.history(),
      ftpDocumentApi.families(),
      ftpDocumentApi.parameters({ }),
      ftpDocumentApi.products(),
      ftpDocumentApi.organisations(),
      ftpDocumentApi.directory(),
    ]).then(([listed, historic, familyList, parameterList, productList, organisationList, directoryList]) => {
      if (cancelled) return
      setDocuments(listed.documents || [])
      setHistory(historic.historique || [])
      setFamilies(familyList.familles || parameterList.familles || [])
      setParameters(parameterList.parametres || [])
      setCatalogueNote(parameterList.note || '')
      setProducts(productList.produits || [])
      setOrganisations(organisationList.organisations || [])
      setSites(organisationList.sites || [])
      setDirectory(directoryList || { organisations: [], sites: [], laboratoires: [], catalogues: [] })
      setLoadError('')
    }).catch((reason) => {
      if (!cancelled) setLoadError(reason?.message || 'Les données PostgreSQL n’ont pas pu être chargées.')
    })
    return () => { cancelled = true }
  }, [dossier, refreshKey])

  const visibleProducts = useMemo(() => products.filter((item) => {
    if (family && item.famille_code !== family) return false
    const needle = query.trim().toLowerCase()
    if (!needle) return true
    return `${item.nom} ${item.categorie_libelle || ''}`.toLowerCase().includes(needle)
  }), [family, products, query])

  const visibleParameters = useMemo(() => parameters.filter((item) => {
    if (parameterFamily && !(item.familles || []).some((entry) => entry.code === parameterFamily)) return false
    if (parameterState === 'actifs' && item.actif === false) return false
    if (parameterState === 'inactifs' && item.actif !== false) return false
    const needle = parameterQuery.trim().toLowerCase()
    if (!needle) return true
    return `${item.libelle} ${(item.synonymes || []).map((synonym) => synonym.libelle).join(' ')}`.toLowerCase().includes(needle)
  }), [parameterFamily, parameterQuery, parameterState, parameters])

  const pendingDocuments = useMemo(() => documents.filter((item) => {
    if (item.statut === 'traitee' || item.statut === 'ecartee') return false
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

  async function createFamily(event) {
    event.preventDefault()
    await ftpDocumentApi.addFamily({ code: codeFrom(newFamily), libelle: newFamily })
    setNewFamily('')
    setRefreshKey((value) => value + 1)
  }

  async function createCategory(event) {
    event.preventDefault()
    await ftpDocumentApi.addCategory({ famille_code: categoryFamily, code: codeFrom(newCategory), libelle: newCategory })
    setNewCategory('')
    setRefreshKey((value) => value + 1)
  }

  async function createParameter(event) {
    event.preventDefault()
    setLoadError('')
    try {
      await ftpDocumentApi.addParameter({
        code: codeFrom(newParameter.libelle),
        libelle: newParameter.libelle,
        type_donnee: 'numerique',
        unite: newParameter.unite,
        familles: newParameter.famille ? [newParameter.famille] : [],
      })
      setNewParameter({ libelle: '', unite: '', famille: '' })
      setRefreshKey((value) => value + 1)
    } catch (reason) {
      setLoadError(reason?.message || 'Le paramètre n’a pas été créé.')
    }
  }

  const verifying = dossier?.statut === 'interpretee'

  return (
    <FichePageShell>
      <FicheTopbar eyebrow="Référentiels techniques" title="Fiches techniques produits" backLabel="Retour" onBack={dossier ? () => setDossier(null) : null}>
        <Button size="sm" onClick={() => navigate('/ftp/contexte-neutre')}>Essayer le sélecteur</Button>
        <Button size="sm" disabled={!access.canCreate} onClick={() => { setRevisionTarget(''); setDepositOpen(true) }}>Déposer un document</Button>
        <Button size="sm" disabled={!access.canCreate} onClick={() => setManualOpen((value) => !value)}>Créer une fiche manuelle</Button>
      </FicheTopbar>
      <FicheMain>
        {loadError ? <p className="text-sm text-red-700">{loadError}</p> : null}
        {manualOpen && !dossier ? (
          <form className="flex flex-wrap items-center gap-2" onSubmit={async (event) => {
            event.preventDefault()
            const created = await ftpDocumentApi.createManualSheet(manualName)
            setManualName('')
            setManualOpen(false)
            setDossier(created.dossier)
          }}>
            <Input aria-label="Désignation de la fiche manuelle" value={manualName} placeholder="Désignation" onChange={(event) => setManualName(event.target.value)} />
            <Button size="sm" type="submit" disabled={!access.canCreate}>Ouvrir la fiche</Button>
          </form>
        ) : null}
        {dossier ? (
          verifying
            ? (
              <FtpVerificationPanel
                dossier={dossier}
                families={families}
                parameters={parameters}
                organisations={organisations}
                sites={sites}
                onOpenProduct={(productId) => navigate(`/ftp/produits/${productId}`)}
                onReturn={() => { setDossier(null); setView('produits'); setRefreshKey((value) => value + 1) }}
              />
            )
            : <FtpAnalysePanel dossier={dossier} families={families} />
        ) : (
          <>
            <p className="text-xs text-text-muted">Les produits, les organisations, les documents et le catalogue viennent de PostgreSQL. {catalogueNote}</p>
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
                <div className="grid gap-2 md:grid-cols-2">
                  <Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Désignation" aria-label="Recherche de produit" />
                  <Select value={family} onChange={(event) => setFamily(event.target.value)} aria-label="Famille">
                    <option value="">Famille</option>
                    {families.map((item) => <option key={item.code} value={item.code}>{item.libelle}</option>)}
                  </Select>
                </div>
                <form className="flex flex-wrap items-center gap-2" onSubmit={async (event) => {
                  event.preventDefault()
                  const result = await ftpDocumentApi.searchFiches({ q: finder })
                  setFound(result.resultats || [])
                }}>
                  <Input value={finder} onChange={(event) => setFinder(event.target.value)} placeholder="Produit, centrale, code, formulation, document" aria-label="Recherche transversale" />
                  <Button size="sm" type="submit">Rechercher</Button>
                </form>
                {found.map((item) => (
                  <button key={`${item.kind}-${item.produit_id || item.reference_id}`} type="button" className="block text-left text-sm text-nge" onClick={() => item.produit_id && navigate(`/ftp/produits/${item.produit_id}`)}>
                    {item.kind === 'version_publiee' ? `${item.nom} · version publiée ${item.version}` : `${item.code} · formule cataloguée${item.utilisable ? '' : ' · sans FTP utilisable'}`}
                  </button>
                ))}
                <div className="overflow-hidden rounded border border-border bg-surface">
                  <Table
                    rows={visibleProducts.map((item) => ({
                      ...item,
                      recyclee: item.origine_recyclee ? 'Oui' : 'Non',
                      versionLabel: item.version ? `${item.version} · ${item.version_statut || ''}` : '—',
                    }))}
                    emptyText="Aucun produit publié dans PostgreSQL."
                    onRowClick={(row) => navigate(`/ftp/produits/${row.id}`)}
                    columns={[
                      { key: 'nom', label: 'Désignation' },
                      { key: 'famille_libelle', label: 'Famille' },
                      { key: 'categorie_libelle', label: 'Catégorie' },
                      { key: 'recyclee', label: 'Origine recyclée' },
                      { key: 'versionLabel', label: 'Version' },
                      { key: 'statut', label: 'Statut' },
                    ]}
                  />
                </div>
                <div className="grid gap-4 lg:grid-cols-3">
                  {[
                    ['Fabricants', organisations.filter((item) => item.roles.includes('fabricant'))],
                    ['Fournisseurs', organisations.filter((item) => item.roles.includes('fournisseur'))],
                    ['Sites de production', sites],
                  ].map(([title, list]) => (
                    <section key={title} className="rounded border border-border bg-surface">
                      <h2 className="border-b border-border px-3 py-2 text-sm font-medium">{title}</h2>
                      {list.length === 0 ? <p className="px-3 py-2 text-sm text-text-muted">Aucune fiche publiée.</p> : null}
                      {list.map((item) => (
                        <p key={`${title}-${item.id}`} className="border-b border-border px-3 py-2 text-sm last:border-0">{item.nom}{item.organisation ? ` · ${item.organisation}` : ''}</p>
                      ))}
                    </section>
                  ))}
                </div>
              </>
            ) : null}

            {view === 'organisations' ? (
              <DirectoryTable
                rows={directory.organisations}
                emptyText="Aucune organisation."
                onRowClick={(row) => navigate(`/ftp/organisations/${row.id}`)}
                columns={[{ key: 'nom', label: 'Nom' }, { key: 'sigle', label: 'Sigle' }, { key: 'roles', label: 'Rôles' }]}
                mapRow={(item) => ({ ...item, roles: (item.roles || []).join(', ') || '—' })}
              />
            ) : null}

            {view === 'sites' ? (
              <DirectoryTable
                rows={directory.sites}
                emptyText="Aucun site de production."
                onRowClick={(row) => navigate(`/ftp/sites/${row.id}`)}
                columns={[{ key: 'nom', label: 'Site' }, { key: 'typeLabel', label: 'Type' }, { key: 'organisation', label: 'Organisation' }]}
                mapRow={(item) => ({ ...item, typeLabel: SITE_LABELS[item.type_site] || item.type_site, organisation: item.organisation || 'Non renseignée' })}
              />
            ) : null}

            {view === 'laboratoires' ? (
              <DirectoryTable
                rows={directory.laboratoires}
                emptyText="Aucun laboratoire."
                columns={[{ key: 'nom', label: 'Laboratoire' }, { key: 'code', label: 'Code' }, { key: 'origine', label: 'Origine' }]}
                mapRow={(item) => ({ ...item, origine: item.interne ? 'Interne' : 'Externe' })}
              />
            ) : null}

            {view === 'catalogues' ? (
              <DirectoryTable
                rows={directory.catalogues}
                emptyText="Aucun catalogue de production. Le catalogue SEG de 2018 n’est pas importé."
                onRowClick={(row) => navigate(`/ftp/catalogues/${row.id}`)}
                columns={[{ key: 'titre', label: 'Catalogue' }, { key: 'indice', label: 'Indice' }, { key: 'organisation', label: 'Émetteur' }, { key: 'disponibilite', label: 'Disponibilité' }]}
                mapRow={(item) => ({ ...item, disponibilite: item.disponible ? 'Confirmée' : 'Non confirmée' })}
              />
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
                    {Object.entries(STATUS_LABELS).filter(([value]) => value === 'recue' || value === 'interpretee').map(([value, label]) => <option key={value} value={value}>{label}</option>)}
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
                <div className="grid gap-2 md:grid-cols-3">
                  <Input value={parameterQuery} onChange={(event) => setParameterQuery(event.target.value)} placeholder="Désignation ou synonyme" aria-label="Recherche de paramètre" />
                  <Select value={parameterFamily} onChange={(event) => setParameterFamily(event.target.value)} aria-label="Famille du paramètre">
                    <option value="">Famille</option>
                    {families.map((item) => <option key={item.code} value={item.code}>{item.libelle}</option>)}
                  </Select>
                  <Select value={parameterState} onChange={(event) => setParameterState(event.target.value)} aria-label="État du paramètre">
                    <option value="">Tous</option>
                    <option value="actifs">Actifs</option>
                    <option value="inactifs">Désactivés</option>
                  </Select>
                </div>
                <div className="overflow-hidden rounded border border-border bg-surface">
                  <Table
                    rows={visibleParameters.map((item) => ({
                      ...item,
                      id: item.code,
                      familles: (item.familles || []).map((entry) => entry.libelle).join(', ') || '—',
                      etat: item.actif === false ? 'Désactivé' : 'Actif',
                    }))}
                    emptyText="Aucun paramètre catalogué dans PostgreSQL."
                    columns={[
                      { key: 'libelle', label: 'Désignation' },
                      { key: 'type_donnee', label: 'Type' },
                      { key: 'unite', label: 'Unité' },
                      { key: 'familles', label: 'Familles' },
                      { key: 'etat', label: 'État' },
                    ]}
                  />
                </div>
                <form className="grid gap-2 rounded border border-border bg-surface p-3 md:grid-cols-[1fr_1fr_auto]" onSubmit={createFamily}>
                  <Input value={newFamily} onChange={(event) => setNewFamily(event.target.value)} placeholder="Nouvelle famille" aria-label="Nouvelle famille" />
                  <span />
                  <Button type="submit" disabled={!access.canCreate || !newFamily.trim()}>Ajouter la famille</Button>
                </form>
                <form className="grid gap-2 rounded border border-border bg-surface p-3 md:grid-cols-[1fr_1fr_auto]" onSubmit={createCategory}>
                  <Select value={categoryFamily} onChange={(event) => setCategoryFamily(event.target.value)} aria-label="Famille de la catégorie">
                    <option value="">Famille</option>
                    {families.map((item) => <option key={item.code} value={item.code}>{item.libelle}</option>)}
                  </Select>
                  <Input value={newCategory} onChange={(event) => setNewCategory(event.target.value)} placeholder="Nouvelle catégorie" aria-label="Nouvelle catégorie" />
                  <Button type="submit" disabled={!access.canCreate || !categoryFamily || !newCategory.trim()}>Ajouter la catégorie</Button>
                </form>
                <form className="grid gap-2 rounded border border-border bg-surface p-3 md:grid-cols-4" onSubmit={createParameter}>
                  <Input value={newParameter.libelle} onChange={(event) => setNewParameter({ ...newParameter, libelle: event.target.value })} placeholder="Nouveau paramètre" aria-label="Nouveau paramètre" />
                  <Input value={newParameter.unite} onChange={(event) => setNewParameter({ ...newParameter, unite: event.target.value })} placeholder="Unité de référence" aria-label="Unité de référence" />
                  <Select value={newParameter.famille} onChange={(event) => setNewParameter({ ...newParameter, famille: event.target.value })} aria-label="Famille du nouveau paramètre">
                    <option value="">Famille</option>
                    {families.map((item) => <option key={item.code} value={item.code}>{item.libelle}</option>)}
                  </Select>
                  <Button type="submit" disabled={!access.canCreate || !newParameter.libelle.trim()}>Créer le paramètre</Button>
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
    </FichePageShell>
  )
}

function DirectoryTable({ rows, columns, emptyText, onRowClick, mapRow }) {
  return (
    <div className="overflow-hidden rounded border border-border bg-surface">
      <Table rows={(rows || []).map(mapRow)} columns={columns} emptyText={emptyText} onRowClick={onRowClick} />
    </div>
  )
}
