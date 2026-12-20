import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import Modal from '@/components/ui/Modal'
import Table from '@/components/ui/Table'
import { FicheMain, FichePageShell, FicheTopbar } from '@/components/layout/FicheLayout'
import FtpAnalysePanel from '@/components/ftp/FtpAnalysePanel'
import FtpDepotPanel from '@/components/ftp/FtpDepotPanel'
import CatalogueImportPanel from '@/components/ftp/CatalogueImportPanel'
import FtpVerificationPanel from '@/components/ftp/FtpVerificationPanel'
import { useFtpAccess } from '@/lib/ftp/access'
import { contextFromDocument, depositPath, readDepositContext } from '@/lib/ftp/catalogueDeposit'
import { distinctFormulation, joinFilled } from '@/lib/ftp/designation'
import FtpBibliotheque from '@/components/ftp/FtpBibliotheque'
import { matchesOrganisation, organisationLabel } from '@/lib/ftp/organisationLabel'
import { compatibleSite, siteChoiceLabel, siteSearch, sitesForOrganisation } from '@/lib/ftp/siteChoices'
import { visibleActions } from '@/lib/ftp/documentSituation'
import { ftpDocumentApi } from '@/services/api'

const VIEWS = [
  { id: 'produits', label: 'Produits' },
  { id: 'organisations', label: 'Organisations' },
  { id: 'sites', label: 'Sites de production' },
  { id: 'catalogues', label: 'Catalogues' },
  { id: 'documents', label: 'Documents' },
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
  const [searchParams, setSearchParams] = useSearchParams()
  const access = useFtpAccess()
  const [view, setViewState] = useState(() => {
    const asked = searchParams.get('vue')
    return VIEWS.some((item) => item.id === asked) ? asked : 'bibliotheque'
  })
  function setView(next) {
    const resolved = typeof next === 'function' ? next(view) : next
    setViewState(resolved)
    const params = new URLSearchParams(searchParams)
    if (!resolved || resolved === 'bibliotheque') params.delete('vue')
    else params.set('vue', resolved)
    setSearchParams(params, { replace: true })
  }
  useEffect(() => {
    const asked = searchParams.get('vue')
    setViewState(VIEWS.some((item) => item.id === asked) ? asked : 'bibliotheque')
  }, [searchParams])
  const [focusedView, setFocusedView] = useState(null)
  const [organisationName, setOrganisationName] = useState('')
  const [siteName, setSiteName] = useState('')
  const [query, setQuery] = useState('')
  const [family, setFamily] = useState('')
  const [category, setCategory] = useState('')
  const [fabricantId, setFabricantId] = useState('')
  const [fournisseurId, setFournisseurId] = useState('')
  const [siteId, setSiteId] = useState('')
  const [siteQuery, setSiteQuery] = useState('')
  const [productStatus, setProductStatus] = useState('')
  const [directoryQuery, setDirectoryQuery] = useState('')
  const [depositOpen, setDepositOpen] = useState(false)
  const [pendingFile, setPendingFile] = useState(null)
  const [entryMissed, setEntryMissed] = useState(false)
  const [revisionTarget, setRevisionTarget] = useState('')
  const [dossier, setDossier] = useState(null)
  const [documents, setDocuments] = useState([])
  const [history, setHistory] = useState([])
  const [families, setFamilies] = useState([])
  const [parameters, setParameters] = useState([])
  const [products, setProducts] = useState([])
  const [directory, setDirectory] = useState({ organisations: [], sites: [], laboratoires: [], catalogues: [] })
  const [found, setFound] = useState([])
  const [organisations, setOrganisations] = useState([])
  const [sites, setSites] = useState([])
  const [laboratories, setLaboratories] = useState([])
  const [catalogueNote, setCatalogueNote] = useState('')
  const [catalogueTitle, setCatalogueTitle] = useState('')
  const [catalogueManual, setCatalogueManual] = useState(false)
  const [catalogueImport, setCatalogueImport] = useState(false)
  const [catalogueRevisionId, setCatalogueRevisionId] = useState(null)
  const [depositKindLock, setDepositKindLock] = useState('')
  const [docQuery, setDocQuery] = useState('')
  const [historyName, setHistoryName] = useState('')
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
  const [newParameter, setNewParameter] = useState({ libelle: '', unite: '', famille: '', categorie: '' })
  const [newSynonym, setNewSynonym] = useState({ code: '', libelle: '' })
  const [documentsReady, setDocumentsReady] = useState(false)
  const depositContext = useMemo(() => readDepositContext(searchParams), [searchParams])
  const storedContext = useMemo(() => contextFromDocument(dossier), [dossier])
  const catalogueContext = depositContext || storedContext
  const resumeStarted = useRef(false)
  const documentsLoaded = useRef(false)

  const heavy = view !== 'bibliotheque' || Boolean(dossier) || Boolean(depositContext)

  useEffect(() => {
    let cancelled = false
    if (heavy) documentsLoaded.current = false
    const done = (familyList, organisationList, directoryList, listed, historic, parameterList, productList) => {
      if (cancelled) return
      setFamilies(familyList.familles || parameterList?.familles || [])
      setOrganisations(organisationList.organisations || [])
      setSites(organisationList.sites || [])
      setLaboratories(organisationList.laboratoires || [])
      setDirectory(directoryList || { organisations: [], sites: [], laboratoires: [], catalogues: [] })
      if (listed) {
        setDocuments(listed.documents || [])
        setHistory(historic.historique || [])
        setParameters(parameterList.parametres || [])
        setCatalogueNote(parameterList.note || '')
        setProducts(productList.produits || [])
        documentsLoaded.current = true
      }
      setDocumentsReady(true)
      setLoadError('')
    }
    const request = heavy
      ? Promise.all([
        ftpDocumentApi.list(),
        ftpDocumentApi.history(),
        ftpDocumentApi.families(),
        ftpDocumentApi.parameters({ }),
        ftpDocumentApi.products(),
        ftpDocumentApi.organisations(),
        ftpDocumentApi.directory(),
      ]).then(([listed, historic, familyList, parameterList, productList, organisationList, directoryList]) => {
        done(familyList, organisationList, directoryList, listed, historic, parameterList, productList)
      })
      : Promise.all([
        ftpDocumentApi.families(),
        ftpDocumentApi.organisations(),
        ftpDocumentApi.directory(),
      ]).then(([familyList, organisationList, directoryList]) => {
        done(familyList, organisationList, directoryList)
      })
    request.catch((reason) => {
      if (!cancelled) {
        if (heavy) documentsLoaded.current = true
        setDocumentsReady(true)
        setLoadError(reason?.message || 'Les données PostgreSQL n’ont pas pu être chargées.')
      }
    })
    return () => { cancelled = true }
  }, [depositContext, dossier, heavy, refreshKey, view])

  const categories = useMemo(() => {
    const source = family ? families.filter((item) => item.code === family) : families
    return source.flatMap((item) => (item.categories || []).map((entry) => ({ ...entry, key: `${item.code}-${entry.code}` })))
  }, [families, family])

  const visibleProducts = useMemo(() => products.filter((item) => {
    if (family && item.famille_code !== family) return false
    if (category && item.categorie_code !== category) return false
    if (fabricantId && !(item.fabricants || []).some((actor) => String(actor.id) === fabricantId)) return false
    if (fournisseurId && !(item.fournisseurs || []).some((actor) => String(actor.id) === fournisseurId)) return false
    if (siteId && !(item.sites || []).some((actor) => String(actor.id) === siteId)) return false
    if (productStatus && item.statut !== productStatus) return false
    const needle = query.trim().toLowerCase()
    if (!needle) return true
    return [item.identifiant, item.nom, item.reference, item.formulation, item.centrale, item.fournisseur, item.famille_libelle, item.categorie_libelle]
      .join(' ')
      .toLowerCase()
      .includes(needle)
  }), [category, fabricantId, family, fournisseurId, productStatus, products, query, siteId])

  useEffect(() => {
    if (view !== 'produits') return undefined
    let cancelled = false
    const handle = setTimeout(() => {
      ftpDocumentApi.searchFiches({
        q: query,
        famille: family,
        categorie: category,
        fabricant: fabricantId,
        fournisseur: fournisseurId,
        site: siteId,
      }).then((result) => {
        if (!cancelled) setFound((result.resultats || []).filter((item) => item?.kind === 'reference_catalogue'))
      }).catch(() => { if (!cancelled) setFound([]) })
    }, 250)
    return () => { cancelled = true; clearTimeout(handle) }
  }, [category, fabricantId, family, fournisseurId, query, siteId, view])

  const visibleParameters = useMemo(() => parameters.filter((item) => {
    if (parameterFamily && !(item.familles || []).some((entry) => entry.code === parameterFamily)) return false
    if (parameterState === 'actifs' && item.actif === false) return false
    if (parameterState === 'inactifs' && item.actif !== false) return false
    const needle = parameterQuery.trim().toLowerCase()
    if (!needle) return true
    return `${item.libelle} ${(item.synonymes || []).map((synonym) => synonym.libelle).join(' ')}`.toLowerCase().includes(needle)
  }), [parameterFamily, parameterQuery, parameterState, parameters])

  const pendingDocuments = useMemo(() => documents.filter((item) => {
    if (docOrigin && item.document?.origine !== docOrigin) return false
    if (docFamily && item.document?.famille_code !== docFamily) return false
    if (docStatus && item.statut !== docStatus) return false
    const needle = docQuery.trim().toLowerCase()
    if (!needle) return true
    return `${item.revision?.nom_original || ''} ${item.document?.titre || ''}`.toLowerCase().includes(needle)
  }), [docFamily, docOrigin, docQuery, docStatus, documents])

  useEffect(() => {
    if (!depositContext) {
      resumeStarted.current = false
      return
    }
    if (resumeStarted.current) return
    if (depositContext.action !== 'reprendre') {
      resumeStarted.current = true
      setRevisionTarget('')
      setDepositOpen(true)
      return
    }
    if (!documentsLoaded.current) return
    resumeStarted.current = true
    const chosen = documents.find((item) => String(item.revision?.id) === depositContext.revisionId)
    if (chosen) {
      setDossier(chosen)
      setDepositOpen(false)
      setEntryMissed(false)
      return
    }
    setEntryMissed(true)
    setDepositOpen(false)
  }, [depositContext, documents, documentsReady])

  function leaveDossier() {
    if (depositContext?.retour) {
      navigate(depositContext.retour)
      return
    }
    setDossier(null)
  }

  async function rememberCatalogue(item) {
    if (!depositContext) return item
    try {
      await ftpDocumentApi.linkDocument({
        revision_id: item.revision.id,
        nature: 'technique',
        catalogue_id: Number(depositContext.catalogueId),
        reference_id: Number(depositContext.referenceId),
        ...(depositContext.siteId ? { site_id: Number(depositContext.siteId) } : {}),
        ...(depositContext.organisationId ? { organisation_id: Number(depositContext.organisationId) } : {}),
      })
      return {
        ...item,
        liens: [
          ...(item.liens || []),
          {
            catalogue_id: Number(depositContext.catalogueId),
            reference_id: Number(depositContext.referenceId),
            site_id: depositContext.siteId ? Number(depositContext.siteId) : null,
            organisation_id: depositContext.organisationId ? Number(depositContext.organisationId) : null,
            nature: 'technique',
          },
        ],
      }
    } catch (reason) {
      setLoadError(reason?.message || 'Le document est conservé, mais le lien avec la référence n’a pas été enregistré.')
      return item
    }
  }

  async function finishCatalogue({ produitId, attach, rattache, correction }) {
    if (correction) return
    if (catalogueContext && attach) {
      try {
        await ftpDocumentApi.attachReferenceFtp(
          Number(catalogueContext.catalogueId),
          Number(catalogueContext.referenceId),
          produitId,
        )
      } catch (reason) {
        const message = reason?.message || ''
        if (!message.includes('déjà une FTP')) {
          setLoadError(message || 'La fiche est publiée, mais le rattachement a été refusé.')
          return
        }
      }
    } else if (catalogueContext && rattache && !attach) {
      try {
        await ftpDocumentApi.detachReferenceFtp(
          Number(catalogueContext.catalogueId),
          Number(catalogueContext.referenceId),
        )
      } catch (reason) {
        setLoadError(reason?.message || 'La fiche est publiée, mais le retrait du rattachement a été refusé.')
        return
      }
    }
    if (!produitId) return
    const retour = catalogueContext?.retour || ''
    navigate(`/ftp/produits/${produitId}${retour ? `?retour=${encodeURIComponent(retour)}` : ''}`)
  }

  function openTreatment(item) {
    setDossier(item)
    setDepositOpen(false)
    setCatalogueImport(false)
  }

  function openCatalogueImport(revisionId = null) {
    setDossier(null)
    setDepositOpen(false)
    setCatalogueRevisionId(revisionId ? Number(revisionId) : null)
    setCatalogueImport(true)
  }

  async function runDocumentAction(item, action) {
    if (action === 'original') {
      const blob = await ftpDocumentApi.original(item.revision.id)
      window.open(URL.createObjectURL(blob), '_blank', 'noopener')
      return
    }
    if (action === 'reprendre_catalogue') {
      openCatalogueImport(item.revision?.id)
      return
    }
    if (action === 'reprendre_ftp') {
      openTreatment(item)
      return
    }
    if (action === 'ouvrir_catalogue' && item.situation?.catalogue_id) {
      navigate(`/ftp/catalogues/${item.situation.catalogue_id}?origine=catalogues`)
      return
    }
    if (action === 'ouvrir_ftp' && item.situation?.produit_id) {
      navigate(`/ftp/produits/${item.situation.produit_id}`)
      return
    }
    if (action === 'ajouter_revision') {
      setRevisionTarget(String(item.document.id))
      setDepositKindLock('')
      setDepositOpen(true)
      return
    }
    if (action === 'historique') {
      setHistoryName(item.revision?.nom_original || '')
      document.getElementById('historique-documentaire')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }

  function openManage(target) {
    if (target?.kind === 'site' && target.id) {
      navigate(`/ftp/sites/${target.id}`)
      return
    }
    if (target?.kind === 'organisation' && target.id) {
      navigate(`/ftp/organisations/${target.id}`)
      return
    }
    if (target?.kind === 'catalogue' && target.id) {
      navigate(`/ftp/catalogues/${target.id}?origine=catalogues`)
      return
    }
    if (target?.kind === 'sites') {
      setFocusedView('sites')
      setView('sites')
      if (target.action === 'creer') setSiteName('')
      return
    }
    if (target?.kind === 'organisations') {
      setFocusedView('organisations')
      setView('organisations')
      if (target.action === 'creer') setOrganisationName('')
      return
    }
    if (target?.kind === 'catalogues') {
      setFocusedView('catalogues')
      setView('catalogues')
      if (target.action === 'nouveau') {
        setCatalogueManual(true)
        setCatalogueImport(false)
      } else if (target.action === 'importer') {
        openCatalogueImport(null)
      }
    }
  }

  async function afterDeposit(item, kind) {
    setDepositOpen(false)
    const route = kind?.route || 'ftp'
    if (route === 'catalogue') {
      openCatalogueImport(item?.revision?.id)
      return
    }
    if (route === 'store') {
      setLoadError('')
      setRefreshKey((value) => value + 1)
      setView('documents')
      setFocusedView('documents')
      return
    }
    setDossier(await rememberCatalogue(item))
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
        categories: newParameter.categorie ? [newParameter.categorie] : [],
      })
      setNewParameter({ libelle: '', unite: '', famille: '', categorie: '' })
      setRefreshKey((value) => value + 1)
    } catch (reason) {
      setLoadError(reason?.message || 'Le paramètre n’a pas été créé.')
    }
  }

  const verifying = dossier?.statut === 'interpretee'
  const showLibrary = view === 'bibliotheque' && !dossier && !depositContext

  function libraryContext(entry, action) {
    return {
      catalogue: entry.catalogue_id,
      catalogueTitre: entry.catalogue,
      reference: entry.reference_id,
      site: entry.site_id || '',
      siteNom: entry.site,
      organisation: entry.organisation_id || '',
      organisationNom: entry.organisation,
      code: entry.code,
      famille: entry.famille_code,
      categorie: entry.libelle_source || entry.categorie,
      action,
      retour: '/ftp',
    }
  }

  function depositFromLibrary(entry) {
    if (entry?.catalogue_id && entry?.reference_id) {
      navigate(depositPath(libraryContext(entry, 'deposer')))
      return
    }
    setRevisionTarget('')
    setDepositKindLock('ftp')
    setDepositOpen(true)
  }

  async function resumeFromLibrary(entry) {
    const revisionId = entry?.reprise_revision_id || entry?.revision_id
    if (entry?.catalogue_id && entry?.reference_id && revisionId) {
      navigate(depositPath({ ...libraryContext(entry, 'reprendre'), revision: revisionId }))
      return
    }
    const documentId = entry?.reprise_document_id || entry?.document_id
    if (!documentId) return
    setDossier(await ftpDocumentApi.detail(documentId))
  }

  return (
    <FichePageShell className={dossier ? 'overflow-hidden' : ''}>
      {showLibrary ? (
        <FtpBibliotheque
          mode="referentiel"
          canCreate={access.canCreate}
          onConsult={(entry) => {
            if (entry?.produit_id) navigate(`/ftp/produits/${entry.produit_id}`)
          }}
          onResume={resumeFromLibrary}
          onDeposit={depositFromLibrary}
          onOpenDocuments={() => { setFocusedView('documents'); setView('documents') }}
          onOpenParameters={() => { setFocusedView('catalogue'); setView('catalogue') }}
          onManage={openManage}
        />
      ) : (
      <>
      <FicheTopbar eyebrow="Référentiels techniques" title="Fiches techniques produits" backLabel="Retour" onBack={dossier ? leaveDossier : null}>
        {!dossier ? <Button size="sm" onClick={() => { setFocusedView(null); setView('bibliotheque'); navigate('/ftp') }}>Bibliothèque</Button> : null}
        {view === 'documents' ? <Button size="sm" disabled={!access.canCreate} onClick={() => { setRevisionTarget(''); setDepositKindLock(''); setDepositOpen(true) }}>Déposer un document</Button> : null}
      </FicheTopbar>
      <FicheMain className={dossier ? 'min-h-0 flex-1 overflow-hidden py-2' : ''}>
        {loadError ? <p className="text-sm text-red-700">{loadError}</p> : null}
        {depositContext && !dossier ? (
          <div className="flex flex-col gap-2">
            <p className="text-sm">
              {[depositContext.code, depositContext.organisation, depositContext.site].filter(Boolean).join(' · ') || 'Référence en cours'}
            </p>
            <p className="text-xs text-text-muted">
              {depositContext.kind === 'ftp'
                ? 'Dépôt de la FTP originale. La nature FTP / FTAE est imposée.'
                : depositContext.action === 'deposer'
                  ? 'Ajout d’un document associé. La nature se choisit dans le formulaire.'
                  : entryMissed
                    ? 'Ce document n’est plus disponible pour cette référence.'
                    : 'Ouverture du document. La référence, l’organisation et le site restent affichés.'}
            </p>
            {depositContext.retour ? <Button size="sm" type="button" onClick={leaveDossier}>Retour à la référence</Button> : null}
          </div>
        ) : null}
        {dossier ? (
          verifying
            ? (
              <FtpVerificationPanel
                fillViewport
                dossier={dossier}
                families={families}
                parameters={parameters}
                organisations={organisations}
                sites={sites}
                laboratories={laboratories}
                catalogueContext={catalogueContext}
                onOpenProduct={(productId) => navigate(`/ftp/produits/${productId}`)}
                onReturn={() => {
                  if (depositContext?.retour) navigate(depositContext.retour)
                  else { setDossier(null); setView(focusedView || 'bibliotheque'); setRefreshKey((value) => value + 1) }
                }}
                onPublished={finishCatalogue}
              />
            )
            : (
              <FtpAnalysePanel
                fillViewport
                dossier={dossier}
                families={families}
                catalogueContext={catalogueContext}
                onExtracted={(saved) => {
                  if (saved?.statut === 'interpretee') {
                    setDossier((current) => (current ? { ...current, statut: 'interpretee', statut_extraction: 'interpretee' } : current))
                  }
                }}
              />
            )
        ) : depositContext ? null : (
          <>
            <p className="text-xs text-text-muted">Les produits, les organisations, les documents et le catalogue viennent de PostgreSQL. {catalogueNote}</p>
            {focusedView ? (
              <Button size="sm" type="button" onClick={() => { setFocusedView(null); setView('bibliotheque') }}>Retour à la bibliothèque</Button>
            ) : (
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
            )}

            {['produits', 'catalogues', 'documents'].includes(view) && !dossier ? (
          <label
            className="mb-3 block cursor-pointer rounded border border-dashed border-[#003170] bg-white px-3 py-3 text-center text-sm text-[#003170]"
            onDragOver={(event) => event.preventDefault()}
            onDrop={(event) => {
              event.preventDefault()
              const dropped = event.dataTransfer?.files?.[0]
              if (!dropped || !access.canCreate) return
              setPendingFile(dropped)
              setRevisionTarget('')
              setDepositKindLock('')
              setDepositOpen(true)
            }}
          >
            Glissez-déposez votre document PDF ici ou cliquez pour sélectionner un fichier
            <input
              type="file"
              accept="application/pdf,.pdf"
              className="sr-only"
              onChange={(event) => {
                const selected = event.target.files?.[0]
                if (!selected) return
                setPendingFile(selected)
                setRevisionTarget('')
                setDepositKindLock('')
                setDepositOpen(true)
                event.target.value = ''
              }}
            />
          </label>
        ) : null}
        {view === 'produits' ? (
              <>
                <div className="grid gap-2 md:grid-cols-3">
                  <Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Numéro FTP, désignation, référence fabricant" aria-label="Recherche" />
                  <Select value={family} onChange={(event) => { setFamily(event.target.value); setCategory('') }} aria-label="Famille">
                    <option value="">Famille</option>
                    {families.map((item) => <option key={item.code} value={item.code}>{item.libelle}</option>)}
                  </Select>
                  <Select value={category} onChange={(event) => setCategory(event.target.value)} aria-label="Catégorie">
                    <option value="">Catégorie</option>
                    {categories.map((item) => <option key={item.key} value={item.code}>{item.libelle}</option>)}
                  </Select>
                  <Select value={fabricantId} onChange={(event) => {
                    const next = event.target.value
                    setFabricantId(next)
                    setSiteId((current) => compatibleSite(current, directory.sites, next))
                    if (next) setSiteQuery('')
                  }} aria-label="Fabricant">
                    <option value="">Fabricant</option>
                    {directory.organisations.map((item) => <option key={item.id} value={item.id}>{organisationLabel(item)}</option>)}
                  </Select>
                  <Select value={fournisseurId} onChange={(event) => setFournisseurId(event.target.value)} aria-label="Fournisseur">
                    <option value="">Fournisseur</option>
                    {directory.organisations.map((item) => <option key={item.id} value={item.id}>{organisationLabel(item)}</option>)}
                  </Select>
                  {fabricantId ? null : (
                    <Input value={siteQuery} onChange={(event) => setSiteQuery(event.target.value)} placeholder="Rechercher un site" aria-label="Recherche de site de production" />
                  )}
                  <Select value={siteId} onChange={(event) => setSiteId(event.target.value)} aria-label="Site de production" className="w-full">
                    <option value="">Site de production</option>
                    {(fabricantId ? sitesForOrganisation(directory.sites, fabricantId) : siteSearch(directory.sites, siteQuery)).map((item) => <option key={item.id} value={item.id}>{siteChoiceLabel(item)}</option>)}
                  </Select>
                  <Select value={productStatus} onChange={(event) => setProductStatus(event.target.value)} aria-label="Statut">
                    <option value="">Statut</option>
                    <option value="actif">Actif</option>
                    <option value="archive">Archivé</option>
                  </Select>
                </div>
                <div className="overflow-hidden rounded border border-border bg-surface">
                  <Table
                    rows={visibleProducts.map((item) => ({
                      ...item,
                      code: item.code || item.reference || '',
                      formulation: distinctFormulation(item.formulation, item.code, item.reference, item.nom),
                      centrale: item.centrale || '',
                      organisation: item.organisation || '',
                      numero_document: item.numero_document || '',
                    }))}
                    emptyText="Aucun produit publié dans PostgreSQL."
                    onRowClick={(row) => navigate(`/ftp/produits/${row.id}`)}
                    columns={[
                      { key: 'nom', label: 'Désignation' },
                      { key: 'code', label: 'Code de production' },
                      { key: 'organisation', label: 'Organisation' },
                      { key: 'centrale', label: 'Site de production' },
                      { key: 'numero_document', label: 'N° FTP' },
                      { key: 'formulation', label: 'Formulation' },
                    ]}
                  />
                </div>
                {query.trim() || fabricantId || fournisseurId || siteId ? found.map((item) => (
                  <button key={`catalogue-${item.reference_id}`} type="button" className="block text-left text-sm text-nge" onClick={() => item.produit_id && navigate(`/ftp/produits/${item.produit_id}`)}>
                    {joinFilled([item.code, item.appellation_francaise, item.site, item.utilisable ? '' : 'sans FTP utilisable'])}
                  </button>
                )) : null}
              </>
            ) : null}

            {view === 'organisations' ? (
              <>
                {access.canCreate ? (
                  <form className="flex flex-wrap gap-2" onSubmit={async (event) => {
                    event.preventDefault()
                    const nom = organisationName.trim()
                    if (!nom) return
                    try {
                      const created = await ftpDocumentApi.createOrganisation({ nom })
                      setOrganisationName('')
                      navigate(`/ftp/organisations/${created.id}`)
                    } catch (reason) {
                      setLoadError(reason?.message || 'L’organisation n’a pas été créée.')
                    }
                  }}>
                    <Input aria-label="Nouvelle organisation" placeholder="Créer une organisation" value={organisationName} onChange={(event) => setOrganisationName(event.target.value)} />
                    <Button size="sm" type="submit" disabled={!organisationName.trim()}>Créer</Button>
                  </form>
                ) : null}
                <Input value={directoryQuery} onChange={(event) => setDirectoryQuery(event.target.value)} placeholder="Sigle ou raison sociale" aria-label="Recherche d'organisation" />
                <DirectoryTable
                  rows={directory.organisations.filter((item) => matchesOrganisation(item, directoryQuery))}
                  emptyText="Aucune organisation."
                  onRowClick={(row) => navigate(`/ftp/organisations/${row.id}`)}
                  columns={[{ key: 'libelle', label: 'Organisation' }, { key: 'roles', label: 'Rôles' }]}
                  mapRow={(item) => ({ ...item, libelle: organisationLabel(item), roles: (item.roles || []).join(', ') || '—' })}
                />
              </>
            ) : null}

            {view === 'sites' ? (
              <>
                {access.canCreate ? (
                  <form className="flex flex-wrap gap-2" onSubmit={async (event) => {
                    event.preventDefault()
                    const nom = siteName.trim()
                    if (!nom) return
                    try {
                      const created = await ftpDocumentApi.createSite({ nom, type_site: 'autre' })
                      setSiteName('')
                      navigate(`/ftp/sites/${created.id}`)
                    } catch (reason) {
                      setLoadError(reason?.message || 'Le site n’a pas été créé.')
                    }
                  }}>
                    <Input aria-label="Nouveau site de production" placeholder="Créer un site de production" value={siteName} onChange={(event) => setSiteName(event.target.value)} />
                    <Button size="sm" type="submit" disabled={!siteName.trim()}>Créer</Button>
                  </form>
                ) : null}
                <Input value={directoryQuery} onChange={(event) => setDirectoryQuery(event.target.value)} placeholder="Site, sigle ou raison sociale" aria-label="Recherche de site" />
                <DirectoryTable
                  rows={directory.sites.filter((item) => {
                    const needle = directoryQuery.trim().toLowerCase()
                    if (!needle) return true
                    return `${item.nom} ${item.organisation || ''} ${item.sigle || ''} ${item.raison_sociale || ''}`.toLowerCase().includes(needle)
                  })}
                  emptyText="Aucun site de production."
                  onRowClick={(row) => navigate(`/ftp/sites/${row.id}`)}
                  columns={[{ key: 'nom', label: 'Site' }, { key: 'typeLabel', label: 'Type' }, { key: 'organisation', label: 'Organisation' }]}
                  mapRow={(item) => ({ ...item, typeLabel: SITE_LABELS[item.type_site] || item.type_site, organisation: item.organisation || 'Non renseignée' })}
                />
              </>
            ) : null}

            {view === 'catalogues' ? (
              <>
              <div className="flex flex-wrap gap-2">
                {access.canCreate ? (
                  <>
                    <Button size="sm" type="button" onClick={() => setCatalogueManual((open) => !open)}>Nouveau catalogue</Button>
                    <Button size="sm" type="button" onClick={() => openCatalogueImport(null)}>Importer un catalogue</Button>
                  </>
                ) : null}
              </div>
              {catalogueManual && access.canCreate ? (
                <form className="flex flex-wrap gap-2" onSubmit={async (event) => {
                  event.preventDefault()
                  if (!catalogueTitle.trim()) return
                  try {
                    const created = await ftpDocumentApi.createCatalogue({ titre: catalogueTitle.trim(), statut: 'brouillon', disponible: false })
                    setCatalogueTitle('')
                    navigate(`/ftp/catalogues/${created.id}?origine=catalogues`)
                  } catch (reason) {
                    setLoadError(reason?.message || 'Le catalogue n’a pas été créé.')
                  }
                }}>
                  <Input aria-label="Titre du nouveau catalogue" value={catalogueTitle} placeholder="Titre du catalogue" onChange={(event) => setCatalogueTitle(event.target.value)} />
                  <Button size="sm" type="submit" disabled={!catalogueTitle.trim()}>Créer le catalogue</Button>
                  <Button size="sm" type="button" onClick={() => setCatalogueManual(false)}>Annuler</Button>
                </form>
              ) : null}
              <DirectoryTable
                rows={directory.catalogues}
                emptyText="Aucun catalogue de production."
                onRowClick={(row) => navigate(`/ftp/catalogues/${row.id}?origine=catalogues`)}
                columns={[{ key: 'titre', label: 'Catalogue' }, { key: 'indice', label: 'Indice' }, { key: 'organisation', label: 'Émetteur' }, { key: 'disponibilite', label: 'Disponibilité' }]}
                mapRow={(item) => ({ ...item, organisation: item.organisation || '—', disponibilite: item.disponible ? 'Confirmée' : 'Non confirmée' })}
              />
              </>
            ) : null}

            {view === 'documents' ? (
              <div className="flex flex-col gap-4">
                <h2 className="text-sm font-medium">Documents déposés</h2>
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
                          {' · '}{item.situation?.libelle || STATUS_LABELS[item.statut] || item.statut}
                        </p>
                      </div>
                      <div className="flex gap-2">
                        {visibleActions(item.situation).map((action) => {
                          if (action.id === 'original' && !(item.revision?.taille_octets > 0)) return null
                          if (action.id === 'ajouter_revision' && !(item.revision?.taille_octets > 0)) return null
                          return (
                            <Button key={action.id} type="button" onClick={() => runDocumentAction(item, action.id)}>{action.label}</Button>
                          )
                        })}
                        {access.canUpdate && !(item.revision?.taille_octets > 0) ? <Button type="button" onClick={async () => {
                          if (!window.confirm('Supprimer ce brouillon non publié ?')) return
                          try {
                            await ftpDocumentApi.deleteUnpublishedDraft(item.revision.id)
                            setRefreshKey((value) => value + 1)
                          } catch (reason) {
                            setLoadError(reason?.message || 'Le brouillon n’a pas été supprimé.')
                          }
                        }}>Supprimer le brouillon</Button> : null}
                      </div>
                    </article>
                  ))}
                </div>
              </div>
                <h2 id="historique-documentaire" className="text-sm font-medium">Historique documentaire</h2>
                <div className="overflow-hidden rounded border border-border bg-surface">
                {history.length === 0 ? <p className="px-3 py-4 text-sm text-text-muted">Aucun événement documentaire.</p> : null}
                {history.filter((item) => !historyName || item.nom_original === historyName).map((item, index) => (
                  <p key={`${item.survenu_le}-${index}`} className="border-b border-border px-3 py-2 text-sm last:border-0">
                    <span className="font-medium">{item.nom_original}</span>
                    <span className="mt-0.5 block text-xs text-text-muted">
                      {item.type} · révision {item.numero} · {formatWhen(item.survenu_le)} · {item.auteur}
                    </span>
                  </p>
                ))}
                </div>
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
                <form className="grid gap-2 rounded border border-border bg-surface p-3 md:grid-cols-5" onSubmit={createParameter}>
                  <Input value={newParameter.libelle} onChange={(event) => setNewParameter({ ...newParameter, libelle: event.target.value })} placeholder="Nouveau paramètre" aria-label="Nouveau paramètre" />
                  <Input value={newParameter.unite} onChange={(event) => setNewParameter({ ...newParameter, unite: event.target.value })} placeholder="Unité de référence" aria-label="Unité de référence" />
                  <Select value={newParameter.famille} onChange={(event) => setNewParameter({ ...newParameter, famille: event.target.value, categorie: '' })} aria-label="Famille du nouveau paramètre">
                    <option value="">Famille</option>
                    {families.map((item) => <option key={item.code} value={item.code}>{item.libelle}</option>)}
                  </Select>
                  <Select value={newParameter.categorie} onChange={(event) => setNewParameter({ ...newParameter, categorie: event.target.value })} aria-label="Catégorie du nouveau paramètre">
                    <option value="">Catégorie</option>
                    {(families.find((item) => item.code === newParameter.famille)?.categories || []).map((item) => <option key={item.code} value={item.code}>{item.libelle}</option>)}
                  </Select>
                  <Button type="submit" disabled={!access.canCreate || !newParameter.libelle.trim()}>Créer le paramètre</Button>
                </form>
                <form className="grid gap-2 rounded border border-border bg-surface p-3 md:grid-cols-3" onSubmit={async (event) => {
                  event.preventDefault()
                  setLoadError('')
                  try {
                    await ftpDocumentApi.addSynonym(newSynonym.code, { libelle: newSynonym.libelle })
                    setNewSynonym({ code: '', libelle: '' })
                    setRefreshKey((value) => value + 1)
                  } catch (reason) {
                    setLoadError(reason?.message || 'Le synonyme n’a pas été créé.')
                  }
                }}>
                  <Select value={newSynonym.code} onChange={(event) => setNewSynonym({ ...newSynonym, code: event.target.value })} aria-label="Paramètre du synonyme">
                    <option value="">Paramètre</option>
                    {parameters.map((item) => <option key={item.code} value={item.code}>{item.libelle}</option>)}
                  </Select>
                  <Input value={newSynonym.libelle} onChange={(event) => setNewSynonym({ ...newSynonym, libelle: event.target.value })} placeholder="Nouveau synonyme" aria-label="Nouveau synonyme" />
                  <Button type="submit" disabled={!access.canUpdate || !newSynonym.code || !newSynonym.libelle.trim()}>Créer le synonyme</Button>
                </form>
              </div>
            ) : null}
          </>
        )}
      </FicheMain>
      </>
      )}

      <Modal open={depositOpen} onClose={() => setDepositOpen(false)} title="Déposer un document">
        <FtpDepotPanel
          documentId={revisionTarget}
          context={depositContext}
          initialFile={pendingFile}
          lockedKind={depositKindLock || (depositContext?.kind === 'ftp' || depositContext?.action === 'reprendre' ? 'ftp' : '')}
          onDeposited={afterDeposit}
        />
      </Modal>
      <Modal open={catalogueImport} onClose={() => { setCatalogueImport(false); setCatalogueRevisionId(null) }} title="Importer un catalogue" size="4xl">
        <CatalogueImportPanel
          revisionId={catalogueRevisionId}
          onCancel={() => { setCatalogueImport(false); setCatalogueRevisionId(null) }}
          onImported={(saved) => {
            setCatalogueImport(false)
            setCatalogueRevisionId(null)
            if (saved?.id) navigate(`/ftp/catalogues/${saved.id}?origine=catalogues`)
            else setRefreshKey((value) => value + 1)
          }}
          report={setLoadError}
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
