import { useEffect, useRef, useState } from 'react'
import RaLabLoader from '@/components/common/RaLabLoader'
import { joinFilled, productDesignation } from '@/lib/ftp/designation'
import { ftpDocumentApi } from '@/services/api'
import { useAuth } from '@/hooks/useAuth'
import {
  FIELD_ICONS,
  FIELDS,
  ROUTES,
  STATUSES,
  confirmAllowed,
  facetValue,
  filtersFromPath,
  formatDate,
  nextKey,
  readPreference,
  rememberRecent,
  suggestPath,
  writePreference,
} from '@/lib/ftp/bibliotheque'
import { libraryItemAllowed } from '@/lib/ftp/sheetCascade'
import { compatibleSite, siteSearch, sitesForOrganisation } from '@/lib/ftp/siteChoices'
import './ftp-bibliotheque.css'

function Icon({ name }) {
  const common = { className: 'ico', viewBox: '0 0 24 24', 'aria-hidden': true }
  if (name === 'layers') return <svg {...common}><path d="m3 8 9-5 9 5-9 5zM3 12l9 5 9-5M3 16l9 5 9-5" /></svg>
  if (name === 'factory') return <svg {...common}><path d="M3 21V10l6 4V8l6 4V3h4l2 18zM7 17h2m4 0h2m3 0h1" /></svg>
  if (name === 'building') return <svg {...common}><path d="M4 21V4h10v17M14 10h6v11M2 21h20M7 8h4m-4 4h4m-4 4h4" /></svg>
  if (name === 'book') return <svg {...common}><path d="M12 5C8 2 4 3 2 4v15c4-2 7-1 10 1 3-2 6-3 10-1V4c-4-1-7-1-10 1v15" /></svg>
  if (name === 'search') return <svg {...common}><circle cx="10" cy="10" r="6" /><path d="m15 15 6 6" /></svg>
  if (name === 'arrow') return <svg {...common}><path d="M5 12h14m-6-6 6 6-6 6" /></svg>
  if (name === 'back') return <svg {...common}><path d="M19 12H5m6-6-6 6 6 6" /></svg>
  if (name === 'grid') return <svg {...common}><path d="M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z" /></svg>
  if (name === 'file') return <svg {...common}><path d="M6 3h8l5 5v13H6zM14 3v6h5M9 13h7m-7 4h7" /></svg>
  if (name === 'check') return <svg {...common}><path d="m5 12 4 4L19 6" /></svg>
  if (name === 'clock') return <svg {...common}><circle cx="12" cy="12" r="9" /><path d="M12 6v6l4 2" /></svg>
  if (name === 'plus') return <svg {...common}><path d="M12 4v16M4 12h16" /></svg>
  return <svg {...common}><path d="m10 14 4-4M8 16l-2 2a4 4 0 0 1-6-6l5-5a4 4 0 0 1 6 0m2 1 2-2a4 4 0 0 1 6 6l-5 5a4 4 0 0 1-6 0" /></svg>
}

async function readLibrary(load) {
  try {
    return await load()
  } catch (reason) {
    if (reason instanceof TypeError) return load()
    throw reason
  }
}

function paramsOf(path, query, statut, extra = {}) {
  const params = { ...filtersFromPath(path, query, statut), ...extra }
  return Object.fromEntries(
    Object.entries(params).filter(([, value]) => value !== undefined && value !== null && String(value) !== ''),
  )
}

function Status({ entry }) {
  const status = STATUSES[entry.statut] || STATUSES.catalogue
  return (
    <span className={`status ${status.className}`}>
      <Icon name={status.icon} />
      {status.label}
    </span>
  )
}

function Tile({ icon, title, desc, meta, onClick }) {
  return (
    <button type="button" className="tile" onClick={onClick}>
      <span className="symbol"><Icon name={icon} /></span>
      <span className="go"><Icon name="arrow" /></span>
      <strong>{title}</strong>
      {desc ? <small>{desc}</small> : null}
      <span className="meta">{meta}</span>
    </button>
  )
}

function EntryRow({ entry, selected, onClick }) {
  return (
    <button type="button" className={`row${selected ? ' selected' : ''}`} onClick={onClick}>
      <strong>{entry.code || 'Code non renseigné'}</strong>
      <span>
        <b>{productDesignation(entry) || 'Désignation non renseignée'}</b>
        <small>
          {joinFilled([entry.designation_documentaire, entry.categorie, entry.libelle_source || entry.type_libelle, entry.famille]) || 'Référence'}
          {entry.statut === 'revision' ? ' · Nouvelle révision en cours' : ''}
          {entry.validite === 'expiree' ? ' · Engagement expiré' : ''}
          {entry.validite === 'echeance_proche' ? ' · Échéance proche' : ''}
          {entry.validite === 'valide' ? ' · Engagement valide' : ''}
        </small>
      </span>
      <span className="site">{entry.organisation || 'Organisation non renseignée'}<small>{entry.site || ''}</small></span>
      <Status entry={entry} />
      <span className="end"><Icon name="arrow" /></span>
    </button>
  )
}

export default function FtpBibliotheque({
  mode = 'referentiel',
  context = null,
  canCreate = false,
  onSelect,
  onConsult,
  onDeposit,
  onResume,
  onOpenDocuments,
  onOpenParameters,
  onManage,
  onClose,
}) {
  const { user } = useAuth()
  const email = user?.email || ''
  const [route, setRoute] = useState(null)
  const [path, setPath] = useState([])
  const [scopeAll, setScopeAll] = useState(false)
  const [query, setQuery] = useState('')
  const [debounced, setDebounced] = useState('')
  const [filter, setFilter] = useState('all')
  const [validite, setValidite] = useState('all')
  const [selectedId, setSelectedId] = useState(null)
  const [siteId, setSiteId] = useState('')
  const [organisationId, setOrganisationId] = useState('')
  const [siteQuery, setSiteQuery] = useState('')
  const [refinements, setRefinements] = useState({ sites: [], organisations: [] })
  const [historyTick, setHistoryTick] = useState(0)
  const [preferred, setPreferred] = useState(null)
  const [recent, setRecent] = useState([])
  const [facets, setFacets] = useState([])
  const [entries, setEntries] = useState([])
  const [recentEntries, setRecentEntries] = useState([])
  const [total, setTotal] = useState(0)
  const [hints, setHints] = useState({})
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const started = useRef(false)
  const past = useRef([])
  const future = useRef([])
  const snapshot = useRef(null)
  const restoring = useRef(false)
  const contextKey = JSON.stringify(context || null)
  const searching = query.trim().length > 0
  const showHome = !route && !searching
  const key = nextKey(route, path, scopeAll)
  const pathKey = path.map((step) => `${step.key}:${step.value}`).join('|')
  const filters = [
    ['all', 'Toutes'],
    ['published', 'FTP en vigueur'],
    ['pending', 'En vérification'],
    ['catalogue', 'FTP à déposer'],
    ...(mode === 'referentiel' ? [['archived', 'Retirées']] : []),
  ]
  const validityFilters = [
    ['all', 'Toute validité'],
    ['valide', 'Engagement valide'],
    ['echeance_proche', 'Échéance proche'],
    ['expiree', 'Engagement expiré'],
    ['non_renseignee', 'Non renseignée'],
  ]

  useEffect(() => {
    const handle = setTimeout(() => setDebounced(query.trim()), 250)
    return () => clearTimeout(handle)
  }, [query])

  useEffect(() => {
    const next = { route, path, scopeAll, filter, selectedId, siteId, organisationId, query: debounced }
    if (restoring.current) {
      restoring.current = false
      snapshot.current = next
      return
    }
    if (snapshot.current && JSON.stringify(snapshot.current) !== JSON.stringify(next)) {
      past.current.push(snapshot.current)
      future.current = []
      setHistoryTick((value) => value + 1)
    }
    snapshot.current = next
  }, [debounced, filter, organisationId, path, pathKey, route, scopeAll, selectedId, siteId])

  useEffect(() => {
    if (started.current) return
    started.current = true
    const preference = readPreference(localStorage, email)
    setPreferred(preference.route)
    setRecent(preference.recent)
    const suggested = suggestPath(context)
    if (suggested) {
      setRoute(suggested.route)
      setPath(suggested.path)
    }
  }, [context, contextKey, email])

  useEffect(() => {
    if (!showHome) return undefined
    let cancelled = false
    Promise.all([
      ftpDocumentApi.libraryFacets({ dimension: 'family' }),
      ftpDocumentApi.libraryFacets({ dimension: 'site', avec_vides: '1' }),
      ftpDocumentApi.libraryFacets({ dimension: 'organisation', avec_vides: '1' }),
      ftpDocumentApi.libraryFacets({ dimension: 'catalogue', avec_vides: '1' }),
    ]).then(([family, site, organisation, catalogue]) => {
      if (cancelled) return
      setHints({
        material: `${family.entrees?.length || 0} famille(s)`,
        site: `${site.entrees?.length || 0} site(s)`,
        org: `${organisation.entrees?.length || 0} organisation(s)`,
        catalogue: `${catalogue.entrees?.length || 0} catalogue(s)`,
      })
    }).catch(() => { if (!cancelled) setHints({}) })
    return () => { cancelled = true }
  }, [showHome])

  useEffect(() => {
    if (!showHome || recent.length === 0) {
      setRecentEntries([])
      return undefined
    }
    let cancelled = false
    ftpDocumentApi.libraryEntries({ ids: recent.join(','), limit: '5' }).then((result) => {
      if (!cancelled) setRecentEntries((result.entrees || []).filter((item) => libraryItemAllowed(item, context)))
    }).catch(() => { if (!cancelled) setRecentEntries([]) })
    return () => { cancelled = true }
  }, [context, recent, showHome])

  useEffect(() => {
    if (!key) return undefined
    let cancelled = false
    setLoading(true)
    const topLevel = path.length === 0 && (key === 'site' || key === 'organisation' || key === 'catalogue')
    readLibrary(() => ftpDocumentApi.libraryFacets(paramsOf(path, debounced, 'all', {
      dimension: key,
      avec_vides: topLevel ? '1' : '',
    }))).then((result) => {
      if (cancelled) return
      const rows = (result.entrees || []).filter((item) => libraryItemAllowed(item, context, key))
      setFacets(rows)
      if (key === 'type' && !debounced && rows.length === 0) setScopeAll(true)
      setError('')
    }).catch((reason) => {
      if (cancelled) return
      setFacets([])
      setError(reason instanceof TypeError
        ? 'Le chargement des entrées a échoué. Ce n’est pas une liste vide.'
        : (reason?.message || 'Les portes d’entrée n’ont pas pu être chargées.'))
    }).finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [context, debounced, key, path, pathKey])

  useEffect(() => {
    if (showHome || key) return undefined
    if (!route && !debounced) return undefined
    let cancelled = false
    setLoading(true)
    setError('')
    readLibrary(() => ftpDocumentApi.libraryEntries(paramsOf(path, debounced, filter, {
      limit: 40,
      offset: 0,
      ...(siteId ? { site: siteId } : {}),
      ...(organisationId ? { organisation: organisationId } : {}),
    }))).then((result) => {
      if (cancelled) return
      const rows = (result.entrees || []).filter((item) => libraryItemAllowed(item, context))
      setEntries(rows)
      setTotal(rows.length === (result.entrees || []).length ? (result.total || 0) : rows.length)
      setError('')
    }).catch((reason) => {
      if (cancelled) return
      setEntries([])
      setTotal(0)
      setError(reason instanceof TypeError
        ? 'Le chargement des références a échoué. La liste affichée n’est pas un résultat vide.'
        : (reason?.message || 'La recherche n’a pas abouti.'))
    }).finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [context, debounced, filter, key, organisationId, path, pathKey, route, showHome, siteId])

  useEffect(() => {
    if (route !== 'material' || key || showHome) return undefined
    let cancelled = false
    const base = paramsOf(path, '', 'all')
    Promise.all([
      ftpDocumentApi.libraryFacets({ ...base, dimension: 'site', avec_vides: '1' }),
      ftpDocumentApi.libraryFacets({ ...base, dimension: 'organisation', avec_vides: '1' }),
    ]).then(([sites, organisations]) => {
      if (!cancelled) setRefinements({ sites: sites.entrees || [], organisations: organisations.entrees || [] })
    }).catch(() => { if (!cancelled) setRefinements({ sites: [], organisations: [] }) })
    return () => { cancelled = true }
  }, [key, path, pathKey, route, showHome])

  function remember(nextRoute, nextRecent = recent) {
    setPreferred(nextRoute)
    writePreference(localStorage, email, { route: nextRoute, recent: nextRecent })
  }

  function chooseRoute(next) {
    setRoute(next)
    setPath([])
    setScopeAll(false)
    setQuery('')
    setDebounced('')
    setSelectedId(null)
    setFilter('all')
    setSiteId('')
    setOrganisationId('')
    remember(next)
  }

  function home() {
    setRoute(null)
    setPath([])
    setScopeAll(false)
    setQuery('')
    setDebounced('')
    setSelectedId(null)
    setFilter('all')
    setSiteId('')
    setOrganisationId('')
  }

  function applySnapshot(saved) {
    restoring.current = true
    setRoute(saved.route)
    setPath(saved.path || [])
    setScopeAll(Boolean(saved.scopeAll))
    setQuery(saved.query || '')
    setDebounced(saved.query || '')
    setFilter(saved.filter || 'all')
    setSelectedId(saved.selectedId || null)
    setSiteId(saved.siteId || '')
    setOrganisationId(saved.organisationId || '')
    setHistoryTick((value) => value + 1)
  }

  function goBack() {
    if (!past.current.length || !snapshot.current) return
    future.current.push(snapshot.current)
    applySnapshot(past.current.pop())
  }

  function goForward() {
    if (!future.current.length || !snapshot.current) return
    past.current.push(snapshot.current)
    applySnapshot(future.current.pop())
  }

  function pushValue(item) {
    setPath((current) => [...current, { key, value: facetValue(key, item), label: item.libelle }])
    setSelectedId(null)
  }

  async function more() {
    const result = await ftpDocumentApi.libraryEntries(paramsOf(path, debounced, filter, {
      limit: 40,
      offset: entries.length,
      ...(siteId ? { site: siteId } : {}),
      ...(organisationId ? { organisation: organisationId } : {}),
    }))
    const rows = (result.entrees || []).filter((item) => libraryItemAllowed(item, context))
    setEntries((current) => [...current, ...rows])
    setTotal(result.total || 0)
  }

  const selected = [...entries, ...recentEntries].find((item) => item.id === selectedId) || null

  return (
    <div className={mode === 'referentiel' ? 'ftp-biblio is-page' : 'ftp-biblio'}>
      <section className="shell">
        <div className="hero">
          <div className="eyebrow"><span className="gold">●</span> &nbsp; Référentiel documentaire</div>
          <h1>Bibliothèque des matériaux</h1>
          <p>Une fiche en vigueur. Plusieurs chemins pour la retrouver.</p>
          <div className="search">
            <Icon name="search" />
            <input
              value={query}
              placeholder="Rechercher une formulation, un code, une centrale…"
              aria-label="Recherche directe"
              autoComplete="off"
              onChange={(event) => {
                setQuery(event.target.value)
                setRoute(null)
                setPath([])
                setScopeAll(false)
                setSelectedId(null)
                setFilter('all')
                setSiteId('')
                setOrganisationId('')
              }}
            />
            <button type="button" onClick={home}>Effacer</button>
          </div>
        </div>
        <div className="context">
          <Icon name="link" />
          <strong>Contexte d’appel</strong>
          <span>{context?.label || (mode === 'referentiel' ? 'Référentiel documentaire' : 'Sélecteur universel')}</span>
          <span className="right">
            {mode === 'selecteur'
              ? <button type="button" className="btn" onClick={onClose}>Fermer</button>
              : 'Données PostgreSQL'}
          </span>
        </div>
        <main>
          {error ? <p className="notice" role="alert">{error}</p> : null}
          {showHome ? (
            <>
              <div className="sectionhead">
                <div>
                  <h2>Choisissez votre porte d’entrée</h2>
                  <span className="muted">Le même référentiel, selon votre façon de travailler.</span>
                </div>
              </div>
              <div className="grid">
                {Object.entries(ROUTES).map(([id, item]) => (
                  <Tile
                    key={id}
                    icon={item.icon}
                    title={item.title}
                    desc={item.desc}
                    meta={preferred === id ? 'Dernier parcours utilisé' : (hints[id] || item.desc)}
                    onClick={() => chooseRoute(id)}
                  />
                ))}
              </div>
              {mode === 'referentiel' ? (
                <div className="manage">
                  <div className="sectionhead">
                    <div>
                      <h2>Gestion du référentiel</h2>
                      <span className="muted">Documents, catalogues, organisations et sites, selon vos droits.</span>
                    </div>
                  </div>
                  <div className="grid">
                    <Tile icon="file" title="Documents" desc="Dépôts, traitements, publications et archives" meta="Gestion documentaire" onClick={onOpenDocuments} />
                    <Tile icon="book" title="Catalogues de production" desc="Création, importation PDF ou Excel, références" meta={hints.catalogue || 'Catalogues'} onClick={() => onManage?.({ kind: 'catalogues' })} />
                    <Tile icon="building" title="Organisations" desc="Création et fiche des producteurs" meta={hints.org || 'Organisations'} onClick={() => onManage?.({ kind: 'organisations' })} />
                    <Tile icon="factory" title="Sites de production" desc="Création et fiche des centrales" meta={hints.site || 'Sites'} onClick={() => onManage?.({ kind: 'sites' })} />
                    <Tile icon="grid" title="Paramètres" desc="Familles, classification, unités et correspondances" meta="Outils de gestion" onClick={onOpenParameters} />
                  </div>
                </div>
              ) : null}
              <div className="recent">
                <h3><Icon name="clock" /> Récemment utilisées</h3>
                <p className="muted">Accès direct à la FTP actuellement en vigueur.</p>
                {recentEntries.length ? (
                  <div className="rows">
                    {recentEntries.map((entry) => (
                      <EntryRow
                        key={entry.id}
                        entry={entry}
                        selected={selectedId === entry.id}
                        onClick={() => {
                          setQuery(entry.code || entry.nom)
                          setSelectedId(entry.id)
                        }}
                      />
                    ))}
                  </div>
                ) : <div className="empty">Aucune FTP récente pour cet utilisateur.</div>}
              </div>
            </>
          ) : (
            <>
              <div className="navline">
                <button type="button" className="btn" aria-label="Retour" disabled={historyTick < 0 || past.current.length === 0} onClick={goBack}><Icon name="back" /> Retour</button>
                <button type="button" className="btn" aria-label="Suivant" disabled={future.current.length === 0} onClick={goForward}><Icon name="arrow" /> Suivant</button>
                <div className="crumb">
                  <button type="button" onClick={home}>Bibliothèque</button>
                  {' › '}
                  <button type="button" onClick={() => { setScopeAll(false); setPath([]); setSiteId(''); setOrganisationId(''); setSelectedId(null) }}>
                    {ROUTES[route]?.title || 'Recherche directe'}
                  </button>
                  {path.map((step, index) => (
                    <span key={`${step.key}-${step.value}`}>
                      {' › '}
                      <button type="button" onClick={() => { setScopeAll(false); setPath(path.slice(0, index + 1)); setSelectedId(null) }}>
                        {step.label}
                      </button>
                    </span>
                  ))}
                </div>
              </div>
              <div className="strip">
                {Object.entries(ROUTES).map(([id, item]) => (
                  <button type="button" key={id} className={route === id ? 'active' : ''} onClick={() => chooseRoute(id)}>{item.title}</button>
                ))}
              </div>
              {key ? (
                <>
                  <div className="sectionhead">
                    <div>
                      <h2>{FIELDS[key]}</h2>
                      <span className="muted">Choisissez une entrée pour affiner la navigation.</span>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {mode === 'referentiel' && key === 'catalogue' && canCreate ? (
                        <>
                          <button type="button" className="btn" onClick={() => onManage?.({ kind: 'catalogues', action: 'nouveau' })}>Nouveau catalogue</button>
                          <button type="button" className="btn" onClick={() => onManage?.({ kind: 'catalogues', action: 'importer' })}>Importer un catalogue</button>
                        </>
                      ) : null}
                      {mode === 'referentiel' && key === 'organisation' && canCreate ? (
                        <button type="button" className="btn" onClick={() => onManage?.({ kind: 'organisations', action: 'creer' })}>Nouvelle organisation</button>
                      ) : null}
                      {mode === 'referentiel' && key === 'site' && canCreate ? (
                        <button type="button" className="btn" onClick={() => onManage?.({ kind: 'sites', action: 'creer' })}>Nouveau site de production</button>
                      ) : null}
                      {mode === 'referentiel' && (key === 'catalogue' || key === 'organisation' || key === 'site') ? (
                        <button type="button" className="btn" onClick={() => onManage?.({ kind: key === 'catalogue' ? 'catalogues' : key === 'organisation' ? 'organisations' : 'sites' })}>Gérer</button>
                      ) : null}
                      <button type="button" className="btn" onClick={() => { setScopeAll(true); setSelectedId(null) }}>Voir les produits de ce périmètre</button>
                    </div>
                  </div>
                  {loading && facets.length === 0 ? <div className="relative min-h-24"><RaLabLoader open message="Chargement du référentiel." /></div> : null}
                  <div className="grid subgrid">
                    {facets.map((item) => (
                      <Tile
                        key={`${item.code}-${item.id}`}
                        icon={FIELD_ICONS[key]}
                        title={item.libelle}
                        meta={`${item.nombre} référence(s)`}
                        onClick={() => pushValue(item)}
                      />
                    ))}
                  </div>
                  {!loading && !error && facets.length === 0 ? <div className="empty">Aucune entrée disponible dans ce périmètre.</div> : null}
                </>
              ) : (
                <>
                  <div className="sectionhead">
                    <div>
                      <h2>Produits et formulations</h2>
                      <span className="muted">{total} référence(s) · Une seule FTP en vigueur par produit</span>
                    </div>
                    {mode === 'referentiel' && route && route !== 'material' ? (
                      <button type="button" className="btn" onClick={() => onManage?.({
                        kind: route === 'site' ? (path.find((step) => step.key === 'site') ? 'site' : 'sites') : route === 'org' ? (path.find((step) => step.key === 'organisation') ? 'organisation' : 'organisations') : (path.find((step) => step.key === 'catalogue') ? 'catalogue' : 'catalogues'),
                        id: (route === 'site' ? path.find((step) => step.key === 'site') : route === 'org' ? path.find((step) => step.key === 'organisation') : path.find((step) => step.key === 'catalogue'))?.value,
                      })}>Gérer</button>
                    ) : null}
                  </div>
                  {route === 'material' ? (
                    <div className="sitefilter">
                      <label>
                        Organisation
                        <select aria-label="Affiner par organisation" value={organisationId} onChange={(event) => {
                          const next = event.target.value
                          setOrganisationId(next)
                          setSiteId((current) => compatibleSite(current, refinements.sites, next))
                          if (next) setSiteQuery('')
                          setSelectedId(null)
                        }}>
                          <option value="">Toutes les organisations</option>
                          {refinements.organisations.map((item) => <option key={item.id || item.code} value={item.id || ''}>{item.libelle}</option>)}
                        </select>
                      </label>
                      {organisationId ? null : (
                        <label>
                          Recherche
                          <input aria-label="Rechercher un site de production" value={siteQuery} placeholder="Site ou sigle" onChange={(event) => setSiteQuery(event.target.value)} />
                        </label>
                      )}
                      <label>
                        Site de production
                        <select aria-label="Affiner par site de production" value={siteId} onChange={(event) => { setSiteId(event.target.value); setSelectedId(null) }}>
                          <option value="">Tous les sites</option>
                          {(organisationId ? sitesForOrganisation(refinements.sites, organisationId) : siteSearch(refinements.sites, siteQuery)).map((item) => <option key={item.id || item.code} value={item.id || ''}>{item.libelle}</option>)}
                        </select>
                      </label>
                    </div>
                  ) : null}
                  <div className="strip">
                    {filters.map(([id, label]) => (
                      <button type="button" key={id} className={filter === id ? 'active' : ''} onClick={() => { setFilter(id); setSelectedId(null) }}>{label}</button>
                    ))}
                  </div>
                  <div className="strip">
                    {validityFilters.map(([id, label]) => (
                      <button type="button" key={id} className={validite === id ? 'active' : ''} onClick={() => { setValidite(id); setSelectedId(null) }}>{label}</button>
                    ))}
                  </div>
                  <div className={selected ? 'detail' : ''}>
                    <div>
                      <div className="rows">
                        {!error ? entries.filter((entry) => validite === 'all' || entry.validite === validite).map((entry) => (
                          <EntryRow key={entry.id} entry={entry} selected={selectedId === entry.id} onClick={() => setSelectedId(entry.id)} />
                        )) : null}
                        {!loading && !error && entries.length === 0 ? <div className="empty">Aucun résultat.</div> : null}
                        {loading && entries.length === 0 ? <div className="relative min-h-24"><RaLabLoader open message="Chargement du référentiel." /></div> : null}
                      </div>
                      {entries.length < total ? <button type="button" className="btn more" onClick={more}>Afficher la suite</button> : null}
                    </div>
                    {selected ? (
                      <aside className="preview">
                        <span className="symbol"><Icon name="file" /></span>
                        <h3>{productDesignation(selected) || 'Désignation non renseignée'}</h3>
                        <Status entry={selected} />
                        {selected.statut === 'revision' ? <p className="muted">Nouvelle révision en cours. La FTP en vigueur reste utilisable.</p> : null}
                        <p className="muted">{selected.note}</p>
                        {[
                          ['Code de production', selected.code || 'Non renseigné'],
                          ['Désignation', productDesignation(selected) || 'Non renseignée'],
                          ['Site de production', selected.site || 'Non renseigné'],
                          ['Organisation', selected.organisation || 'Non renseignée'],
                          ['Catalogue', selected.catalogue || 'Non renseigné'],
                          ['Date documentaire', formatDate(selected.date)],
                        ].map(([label, value]) => (
                          <div className="kv" key={label}><span>{label}</span><b>{value}</b></div>
                        ))}
                        {selected.numero && !/^FTP\d+\.\d+$/i.test(selected.numero) ? <div className="kv"><span>N° FTP</span><b>{selected.numero}</b></div> : null}
                        <button
                          type="button"
                          className="btn primary"
                          disabled={selected.statut === 'catalogue' && !canCreate}
                          onClick={() => {
                            if (selected.statut === 'pending' || (selected.statut === 'revision' && selected.reprise_revision_id)) onResume?.(selected)
                            else if (selected.statut === 'catalogue' && selected.produit_id) onConsult?.(selected)
                            else if (selected.statut === 'catalogue') onDeposit?.(selected)
                            else onConsult?.(selected)
                          }}
                        >
                          <Icon name={selected.statut === 'pending' || (selected.statut === 'revision' && selected.reprise_revision_id) ? 'clock' : selected.statut === 'catalogue' ? 'plus' : 'file'} />
                          {selected.statut === 'pending' || (selected.statut === 'revision' && selected.reprise_revision_id) ? 'Reprendre la vérification' : selected.statut === 'catalogue' && selected.produit_id ? 'Consulter la FTP' : selected.statut === 'catalogue' ? 'Déposer la FTP' : selected.statut === 'archived' ? 'Consulter l’historique' : 'Consulter la FTP'}
                        </button>
                        {selected.statut === 'revision' ? (
                          <button type="button" className="btn" onClick={() => onConsult?.(selected)}>Consulter la FTP en vigueur</button>
                        ) : null}
                      </aside>
                    ) : null}
                  </div>
                </>
              )}
            </>
          )}
        </main>
        <footer className="bottom">
          <button type="button" className="btn" onClick={home}>Accueil</button>
          {mode === 'referentiel' && showHome ? (
            <button type="button" className="btn" disabled={!canCreate} onClick={() => onDeposit?.(null)}>Déposer une FTP</button>
          ) : null}
          <span className="push">{selected ? joinFilled([selected.code, productDesignation(selected)]) || 'FTP' : 'Sélectionnez un parcours'}</span>
          {mode === 'selecteur' ? (
            <button type="button" className="btn primary" disabled={!confirmAllowed(selected)} onClick={() => {
              if (!confirmAllowed(selected)) return
              const nextRecent = rememberRecent(recent, selected.id)
              setRecent(nextRecent)
              writePreference(localStorage, email, { route: preferred, recent: nextRecent })
              onSelect?.(selected)
            }}>Sélectionner la FTP</button>
          ) : null}
        </footer>
      </section>
    </div>
  )
}
