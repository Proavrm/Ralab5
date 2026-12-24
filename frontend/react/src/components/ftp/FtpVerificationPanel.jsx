import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import { SectionCard } from '@/components/layout/FicheLayout'
import { useAuth } from '@/hooks/useAuth'
import { useFtpAccess } from '@/lib/ftp/access'
import {
  addConstituent,
  addManualResult,
  addSeries,
  addSeriesPoint,
  cancelReclassify,
  conditionProposal,
  formatConditions,
  correctNature,
  decisionText,
  discardEntry,
  formulationLevel,
  absorbedCharacteristics,
  activeProblems,
  attachmentIssues,
  binderColumnLabel,
  binderGrid,
  compositionTable,
  contactTable,
  employmentReading,
  granulometryLayout,
  groupSheet,
  organisationRows,
  recycledAggregate,
  referenceHeading,
  seriesTable,
  sharedReference,
  originalValue,
  parameterSuggestion,
  NATURE_CHOICES,
  performanceHasResult,
  proposalPending,
  reclassify,
  removeSeriesPoint,
  restoreEntry,
  retainValue,
  retainField,
  retainedUnit,
  retainedOperator,
  retainedMethod,
  retainedConditions,
  OPERATOR_LABEL,
  rowEditors,
  retainedValue,
  sampleDescriptions,
  sourceReport,
  validateRow,
  visibleClassification,
  updateConditions,
  validateSeriesPoint,
  valueNature,
  visibleRow,
} from '@/lib/ftp/verificationSheet'
import { catalogueContradictions, catalogueSuggestions, contradictionMessage } from '@/lib/ftp/catalogueDeposit'
import { AGGREGATE_TYPES, characteristicTable, combinedAggregateLayout, documentaryClassification, exportBaseName, matrixTable, PERIOD_LABEL, periodKind, suggestedAggregateType } from '@/lib/ftp/aggregateSheet'
import ActionMenu from '@/components/ftp/ActionMenu'
import { buildVerificationExport, downloadJson, exportFileOrganisation, printVerificationReport, verificationReportHtml } from '@/lib/ftp/verificationExport'
import { classificationProposal } from '@/lib/ftp/classificationProposal'
import { DIVERGENCE_STATE, divergenceRecords, divergenceStateLabel, recordDivergenceDecision } from '@/lib/ftp/divergenceDecision'
import { engagementStatus } from '@/lib/ftp/documentaryValidity'
import RaLabLoader from '@/components/common/RaLabLoader'
import { clearRecovery, readRecovery, recoveryIsNewer, writeRecovery } from '@/lib/ftp/workRecovery'
import { ftpDocumentApi } from '@/services/api'
import GranulometryView from '@/components/ftp/GranulometryView'
import DocumentWorkspace from '@/components/documents/DocumentWorkspace'
import { pageNumber, sourceTarget } from '@/lib/documents/viewerState'
import { actorKind } from '@/lib/ftp/actorRoles'
import { setRoleAssociation } from '@/lib/ftp/associationRoles'
import { siteChoiceLabel, siteSearch, sitesForOrganisation } from '@/lib/ftp/siteChoices'
import { stamp } from '@/lib/ftp/complement'
import { AlertTriangle, CheckCircle2, CircleAlert, FileText, RefreshCw, Save, Send } from 'lucide-react'

const STATUS_LABEL = {
  a_verifier: 'À vérifier',
  valide: 'Validé',
  ecarte: 'Écarté',
}

const LINE_ACTIONS = [
  ['modifier', 'Corriger la valeur'],
  ['nature', 'Corriger la nature de l’information'],
  ['retirer', 'Retirer de la fiche'],
  ['source', 'Consulter la source'],
]

function codeFrom(label) {
  return String(label || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '')
}

const SECTIONS = [
  ['', 'Section proposée'],
  ['documentaire', 'Identification'],
  ['melange', 'Caractéristique technique'],
  ['condition', "Condition d'essai"],
  ['applicabilite', "Information d'applicabilité"],
  ['duriez', 'Duriez'],
  ['itsr', 'ITSR'],
  ['ornierage', "Résistance à l'orniérage"],
  ['pcg', 'PCG'],
  ['module', 'Module de rigidité'],
  ['fatigue', 'Résistance à la fatigue'],
]

export default function FtpVerificationPanel({ dossier, families = [], parameters = [], organisations = [], sites = [], laboratories = [], catalogueContext = null, onOpenProduct, onReturn, onPublished, mode = 'verification', seed = null, productId = null, sheetKind = '', fillViewport = false, publishedMeasures = null }) {
  const access = useFtpAccess()
  const { user } = useAuth()
  const author = user?.email || ''
  const readOnly = mode === 'consultation'
  const revisionId = dossier?.revision?.id
  const [motif, setMotif] = useState('')
  const [state, setState] = useState(null)
  const [contenu, setContenu] = useState(null)
  const [extractionId, setExtractionId] = useState(null)
  const [pdfUrl, setPdfUrl] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(() => Boolean(revisionId) && !readOnly)
  const [operation, setOperation] = useState('')
  const [showAbsent, setShowAbsent] = useState(false)
  const [editing, setEditing] = useState('')
  const [showPending, setShowPending] = useState(false)
  const [rowAction, setRowAction] = useState({})
  const [associationDraft, setAssociationDraft] = useState(null)
  const [editSnapshot, setEditSnapshot] = useState(null)
  const [focus, setFocus] = useState(null)
  const [productQuery, setProductQuery] = useState('')
  const [products, setProducts] = useState([])
  const [publishedProduct, setPublishedProduct] = useState(null)
  const [attachPrompt, setAttachPrompt] = useState(null)
  const [recoveryOffer, setRecoveryOffer] = useState(null)
  const [catalogue, setCatalogue] = useState(parameters)
  const suggestionApplied = useRef(false)
  const savedStamp = useRef('')
  const exportKey = useRef({ key: '', base: '' })
  const manual = contenu?.origine === 'manuelle' || Number(dossier?.revision?.taille_octets || 0) === 0

  function remember(value) {
    savedStamp.current = JSON.stringify(value ?? null)
  }

  useEffect(() => {
    setCatalogue(parameters)
  }, [parameters])

  useEffect(() => {
    if (readOnly || !author || !revisionId || !contenu) return
    if (JSON.stringify(contenu) === savedStamp.current) return
    writeRecovery(window.localStorage, { user: author, revisionId, scope: 'brouillon', payload: contenu })
  }, [author, contenu, readOnly, revisionId])

  useEffect(() => {
    if (readOnly || !author || !revisionId) return
    const record = readRecovery(window.localStorage, { user: author, revisionId, scope: 'brouillon' })
    const official = state?.brouillon?.enregistre_le || ''
    if (record && recoveryIsNewer(record, official) && JSON.stringify(record.payload) !== savedStamp.current) setRecoveryOffer(record)
    else setRecoveryOffer(null)
  }, [author, readOnly, revisionId, state?.brouillon?.enregistre_le])

  useEffect(() => {
    if (!revisionId || Number(dossier?.revision?.taille_octets || 0) === 0) return undefined
    let cancelled = false
    let url = ''
    ftpDocumentApi.original(revisionId).then((blob) => {
      if (cancelled) return
      url = URL.createObjectURL(blob)
      setPdfUrl(url)
    }).catch((reason) => {
      if (!cancelled) setError(reason?.message || 'Le PDF original est indisponible.')
    })
    return () => {
      cancelled = true
      if (url) URL.revokeObjectURL(url)
    }
  }, [revisionId])

  useEffect(() => {
    if (readOnly) {
      setContenu(seed || null)
      remember(seed || null)
      setState({ publie: true, produit_id: productId })
      setBusy(false)
      return undefined
    }
    if (!revisionId) return undefined
    let cancelled = false
    setBusy(true)
    ftpDocumentApi.verification(revisionId, extractionId).then((loaded) => {
      if (cancelled) return
      setState(loaded)
      setContenu(loaded.contenu)
      remember(loaded.contenu)
      setExtractionId(loaded.extraction?.extraction_id || null)
      setPublishedProduct(loaded.publie ? loaded.produit_id : null)
      setError('')
    }).catch((reason) => {
      if (!cancelled) setError(reason?.message || 'La vérification est indisponible.')
    }).finally(() => {
      if (!cancelled) setBusy(false)
    })
    return () => { cancelled = true }
  }, [revisionId, extractionId, readOnly, seed, productId])

  useEffect(() => {
    suggestionApplied.current = false
  }, [revisionId])

  useEffect(() => {
    if (readOnly || !contenu || contenu.famille?.type_code) return
    const suggested = suggestedAggregateType(contenu.produit?.nom || contenu.identification?.designation, contenu.famille?.categorie_code)
    if (!suggested) return
    setContenu((current) => (
      current?.famille?.type_code
        ? current
        : { ...current, famille: { ...(current.famille || {}), type_code: suggested } }
    ))
  }, [readOnly, contenu, contenu?.famille?.categorie_code, contenu?.famille?.type_code, contenu?.produit?.nom])

  useEffect(() => {
    if (!contenu || !catalogueContext || suggestionApplied.current) return
    if (catalogueContext.famille && families.length === 0) return
    const suggestion = catalogueSuggestions(contenu, catalogueContext, families)
    suggestionApplied.current = true
    if (!suggestion) return
    setContenu((current) => ({ ...current, ...suggestion }))
  }, [catalogueContext, contenu, families])

  useEffect(() => {
    let cancelled = false
    ftpDocumentApi.products().then((payload) => {
      if (!cancelled) setProducts(payload.produits || [])
    }).catch(() => {
      if (!cancelled) setProducts([])
    })
    return () => { cancelled = true }
  }, [])

  const categories = useMemo(() => {
    const family = families.find((item) => item.code === contenu?.famille?.famille_code)
    return family?.categories || []
  }, [contenu?.famille?.famille_code, families])
  const productTypes = useMemo(() => {
    const category = categories.find((item) => item.code === contenu?.famille?.categorie_code)
    const stored = category?.types || []
    const extra = AGGREGATE_TYPES[contenu?.famille?.categorie_code] || []
    const seen = new Set(stored.map((item) => item.code))
    return [...stored, ...extra.filter((item) => !seen.has(item.code))]
  }, [categories, contenu?.famille?.categorie_code])
  const enrobe = contenu?.famille?.categorie_code === 'enrobes'
  const sheet = useMemo(() => groupSheet(contenu || {}), [contenu])
  const sources = useMemo(() => sourceReport(contenu || {}, parameters), [contenu, parameters])
  const active = useMemo(() => activeProblems(contenu || {}), [contenu])
  const productMatches = products.filter((item) => String(item.nom || '').toLowerCase().includes(productQuery.trim().toLowerCase())).slice(0, 6)

  function patch(recipe) {
    setContenu((current) => recipe({ ...current }))
  }

  function changeEditing(id) {
    if (id) setEditSnapshot(contenu)
    else setEditSnapshot(null)
    setEditing(id)
  }

  function cancelEditing() {
    if (editSnapshot) setContenu(editSnapshot)
    setEditing('')
    setEditSnapshot(null)
    setRowAction({})
    setAssociationDraft(null)
  }

  function associationChoice(actor) {
    if (actor?.site_id) return String(actor.site_id)
    if (actor?.laboratoire_id) return `${actor.laboratoire_interne ? 'i' : 'e'}${actor.laboratoire_id}`
    if (actor?.organisation_id) return String(actor.organisation_id)
    return ''
  }

  function beginAssociations() {
    const rows = organisationRows(contenu, catalogueContext, organisations, sites, laboratories)
    const draft = {}
    for (const row of rows) {
      draft[row.role] = {
        nom: row.actor?.nom || row.nom || '',
        choice: associationChoice(row.actor),
        query: '',
        createdName: '',
        confirmed: row.actor?.validation === 'confirmee',
      }
    }
    setAssociationDraft(draft)
    changeEditing('acteurs')
  }

  function updateAssociation(role, recipe) {
    setAssociationDraft((current) => ({ ...current, [role]: recipe(current?.[role] || {}) }))
  }

  async function validateAssociations() {
    let next = contenu
    const rows = organisationRows(contenu, catalogueContext, organisations, sites, laboratories)
    for (const row of rows) {
      const draft = associationDraft?.[row.role]
      if (!draft) continue
      const kind = actorKind(row.role)
      const isSite = kind === 'site'
      const isLab = kind === 'laboratoire'
      const options = isSite ? siteSearch(sitesForOrganisation(sites, ''), draft.query) : (isLab ? laboratories : organisations)
      const selected = options.find((item) => `${isLab ? (item.interne ? 'i' : 'e') : ''}${item.id}` === draft.choice)
      let payload = {
        nom: String(draft.nom || '').trim(),
        ...(draft.confirmed ? { validation: 'confirmee' } : {}),
      }
      if (String(draft.createdName || '').trim()) {
        const createdName = draft.createdName.trim()
        if (isSite) {
          const created = await ftpDocumentApi.createSite({ nom: createdName, type_site: /carri[eè]re/i.test(createdName) ? 'carriere' : 'autre' })
          payload = { ...payload, nom: payload.nom || createdName, site_id: created.id, organisation_id: null, laboratoire_id: null, action: 'rattacher' }
        } else if (isLab) {
          const created = await ftpDocumentApi.createLaboratory({ nom: createdName })
          payload = { ...payload, nom: payload.nom || createdName, laboratoire_id: created.id, laboratoire_interne: false, organisation_id: null, site_id: null, action: 'rattacher' }
        } else {
          const created = await ftpDocumentApi.createOrganisation({ nom: createdName, role: row.role })
          payload = { ...payload, nom: payload.nom || createdName, organisation_id: created.id, site_id: null, laboratoire_id: null, action: 'rattacher' }
        }
      } else if (selected) {
        if (isSite) payload = { ...payload, site_id: selected.id, organisation_id: null, laboratoire_id: null, action: 'rattacher', nom: payload.nom || row.actor?.nom || selected.nom }
        else if (isLab) payload = { ...payload, laboratoire_id: selected.id, laboratoire_interne: Boolean(selected.interne), organisation_id: null, site_id: null, action: 'rattacher', nom: payload.nom || row.actor?.nom || selected.nom }
        else payload = { ...payload, organisation_id: selected.id, site_id: null, laboratoire_id: null, action: 'rattacher', nom: payload.nom || row.actor?.nom || selected.nom }
      } else if (draft.confirmed || payload.nom !== (row.actor?.nom || '')) {
        payload = {
          ...payload,
          action: row.actor?.action && row.actor.action !== 'ecarter' ? row.actor.action : 'attente',
          organisation_id: row.actor?.organisation_id ?? null,
          site_id: row.actor?.site_id ?? null,
          laboratoire_id: row.actor?.laboratoire_id ?? null,
          laboratoire_interne: row.actor?.laboratoire_interne,
        }
      } else {
        continue
      }
      next = setRoleAssociation(next, row.role, payload, author)
    }
    setContenu(next)
    setAssociationDraft(null)
    changeEditing('')
  }

  function updateCle(cle, recipe) {
    patch((current) => ({
      ...current,
      resultats: (current.resultats || []).map((item) => (item.cle === cle ? recipe(item) : item)),
      series: (current.series || []).map((series) => ({
        ...series,
        points: (series.points || []).map((point) => (point.cle === cle ? recipe(point) : point)),
      })),
    }))
  }

  function validateKeys(rows) {
    const keys = new Set(rows.map((item) => item.cle))
    patch((current) => ({
      ...current,
      resultats: (current.resultats || []).map((item) => (keys.has(item.cle) ? { ...validateRow(item, catalogue), confirme: true } : item)),
      series: (current.series || []).map((series) => ({
        ...series,
        points: (series.points || []).map((point) => (keys.has(point.cle) ? { ...validateSeriesPoint(point, series.original?.famille_serie), confirme: true } : point)),
      })),
    }))
  }

  function entryByCle(cle) {
    const result = (contenu?.resultats || []).find((item) => item.cle === cle)
    if (result) return result
    for (const series of contenu?.series || []) {
      const point = (series.points || []).find((item) => item.cle === cle)
      if (point) return point
    }
    return null
  }

  function toggleAction(cle, action) {
    setRowAction((current) => ({ ...current, [cle]: current[cle] === action ? '' : action }))
    if (action !== 'source') return
    const target = sourceTarget(entryByCle(cle))
    if (target) setFocus({ ...target, token: Date.now() })
  }

  function reclassifySeries(cle, famille) {
    patch((current) => ({
      ...current,
      series: (current.series || []).map((item) => (item.cle === cle ? { ...item, original: { ...(item.original || {}), famille_serie: famille } } : item)),
    }))
  }

  function addResult(fields) {
    patch((current) => addManualResult(current, { ...fields, author }))
  }

  async function createParameter(libelle, unite) {
    try {
      const created = await ftpDocumentApi.addParameter({
        code: codeFrom(libelle),
        libelle,
        type_donnee: 'numerique',
        unite,
        familles: contenu?.famille?.famille_code ? [contenu.famille.famille_code] : [],
        categories: contenu?.famille?.categorie_code ? [contenu.famille.categorie_code] : [],
      })
      setCatalogue((current) => (
        current.some((item) => item.code === created.code)
          ? current
          : [...current, { code: created.code, libelle: created.libelle, actif: true, synonymes: [], unite }]
      ))
      return created
    } catch (reason) {
      const message = reason?.message || 'Le paramètre n’a pas été créé.'
      setError(message)
      throw new Error(message)
    }
  }

  async function recalculate() {
    if (busy) return
    setBusy(true)
    setOperation('correspondances')
    setError('')
    setMessage('')
    try {
      const refreshed = await ftpDocumentApi.reinterpretVerification(revisionId, {
        extraction_id: state.extraction.extraction_id,
        contenu,
      })
      setContenu(refreshed.contenu)
      setMessage('Correspondances recalculées depuis le catalogue. Le JSON original et les validations déjà enregistrées sont conservés.')
    } catch (reason) {
      setError(reason?.message || 'Le recalcul des correspondances a été refusé.')
    } finally {
      setBusy(false)
      setOperation('')
    }
  }

  async function save() {
    if (busy) return
    setBusy(true)
    setOperation('brouillon')
    setError('')
    setMessage('')
    try {
      const saved = await ftpDocumentApi.saveVerification(revisionId, {
        extraction_id: state.extraction.extraction_id,
        contenu,
      })
      setState(saved)
      setContenu(saved.contenu)
      remember(saved.contenu)
      clearRecovery(window.localStorage, { user: author, revisionId, scope: 'brouillon' })
      setRecoveryOffer(null)
      setMessage('Brouillon enregistré.')
    } catch (reason) {
      setError(reason?.message || 'Le brouillon n’a pas été enregistré.')
    } finally {
      setBusy(false)
      setOperation('')
    }
  }

  async function publish() {
    if (busy) return
    setBusy(true)
    setOperation('publication')
    setError('')
    setMessage('')
    try {
      const saved = await ftpDocumentApi.saveVerification(revisionId, {
        extraction_id: state.extraction.extraction_id,
        contenu,
      })
      setState(saved)
      setContenu(saved.contenu)
      remember(saved.contenu)
      const published = await ftpDocumentApi.publishVerification(revisionId, saved.extraction.extraction_id)
      setPublishedProduct(published.produit_id)
      setState((current) => ({ ...(current || saved), publie: true, produit_id: published.produit_id }))
      if (catalogueContext) {
        const issues = catalogueContradictions(saved.contenu || contenu, catalogueContext, families)
        if (issues.length) {
          setAttachPrompt({ issues, produitId: published.produit_id, rattache: Boolean(published.rattache) })
          setMessage('La fiche a été publiée. Une divergence réelle doit être confirmée avant le rattachement.')
          return
        }
        setMessage('La fiche a été publiée. Rattachement à la référence du catalogue.')
        await onPublished?.({ produitId: published.produit_id, attach: true, rattache: Boolean(published.rattache) })
        return
      }
      setMessage('La fiche a été publiée.')
      await onPublished?.({ produitId: published.produit_id, attach: false, rattache: false })
    } catch (reason) {
      setError(`Publication refusée. ${reason?.message || 'La publication n’a pas abouti.'}`)
    } finally {
      setBusy(false)
      setOperation('')
    }
  }

  async function publishCorrection() {
    const reason = motif.trim()
    if (!reason) {
      setError('Le motif de correction est requis.')
      return
    }
    setBusy(true)
    setError('')
    try {
      await ftpDocumentApi.saveVerification(revisionId, {
        extraction_id: state.extraction.extraction_id,
        contenu,
      })
      const published = await ftpDocumentApi.publishCorrection(productId, reason)
      setMessage('Correction publiée. Le document original et son numéro de FTP sont inchangés.')
      onPublished?.({ produitId: published.produit_id, attach: false, correction: true })
    } catch (reasonError) {
      setError(reasonError?.message || 'La correction n’a pas été publiée.')
    } finally {
      setBusy(false)
    }
  }

  async function abandonCorrection() {
    setBusy(true)
    setError('')
    try {
      await ftpDocumentApi.abandonCorrection(productId)
      setMessage('Correction abandonnée. La version publiée est inchangée.')
      onReturn?.()
    } catch (reason) {
      setError(reason?.message || 'La correction n’a pas été abandonnée.')
    } finally {
      setBusy(false)
    }
  }

  function confirmSection(id) {
    patch((current) => ({
      ...current,
      confirmations: { ...(current.confirmations || {}), [id]: { auteur: author, le: new Date().toISOString() } },
    }))
  }

  if (!contenu) {
    return (
      <div className="relative min-h-[50vh]">
        {error && !busy ? <p className="text-sm text-red-700">{error}</p> : <RaLabLoader open blocking message="Ouverture de l'extraction enregistrée." />}
      </div>
    )
  }

  const document = contenu.produits?.[0] || {}
  const formulation = (contenu.formulations || [])[0] || null
  const aggregateChart = combinedAggregateLayout([...(sheet.composition || []), ...(sheet.autres || [])], granulometryLayout)
  const dirty = savedStamp.current !== '' && JSON.stringify(contenu ?? null) !== savedStamp.current
  const links = attachmentIssues(contenu, organisations, sites)
  const savedStampText = state?.brouillon?.enregistre_le ? new Date(state.brouillon.enregistre_le) : null
  const savedLabel = savedStampText && !Number.isNaN(savedStampText.getTime())
    ? savedStampText.toLocaleString('fr-FR', { timeZone: 'Europe/Paris', dateStyle: 'short', timeStyle: 'short' })
    : ''
  const ficheEtat = mode === 'consultation' || state?.publie
    ? 'Version publiée'
    : operation === 'publication'
      ? 'Publication en cours'
      : !state?.brouillon
        ? 'Brouillon non enregistré'
        : dirty
          ? 'Modifications non enregistrées'
          : 'Brouillon enregistré'
  const operationMessage = {
    brouillon: 'Enregistrement du brouillon',
    correspondances: 'Recalcul des correspondances',
    publication: 'Publication de la fiche',
  }[operation] || ''

  function exportVerification(kind) {
    const dirty = savedStamp.current !== '' && JSON.stringify(contenu ?? null) !== savedStamp.current
    const payload = buildVerificationExport({
      contenu,
      dossier,
      catalogueContext,
      mode,
      dirty,
      parameters: catalogue,
      productId: productId || publishedProduct,
      extractionId: state?.extraction?.extraction_id || extractionId,
      publishedSeries: mode === 'consultation' ? publishedMeasures?.series : null,
      publishedResults: mode === 'consultation' ? publishedMeasures?.resultats : null,
    })
    const key = `${payload.export.nature}|${payload.identification.reference || ''}|${payload.produit?.nom || ''}`
    if (exportKey.current.key !== key) {
      exportKey.current = {
        key,
        base: exportBaseName({
          organisation: exportFileOrganisation(contenu, catalogueContext),
          reference: document.reference || contenu.identification?.reference || catalogueContext?.code || (dossier?.revision?.id ? `Revision${dossier.revision.id}` : ''),
        }),
      }
    }
    const base = exportKey.current.base
    if (kind === 'json') downloadJson(payload, `${base}.json`)
    else printVerificationReport(verificationReportHtml(payload, contenu, base), base)
  }

  async function completeAttach(attach) {
    const produitId = attachPrompt?.produitId
    setAttachPrompt(null)
    setMessage(attach
      ? 'La fiche a été publiée. Rattachement à la référence du catalogue.'
      : 'La fiche a été publiée. Elle n’est pas rattachée à la référence du catalogue.')
    await onPublished?.({ produitId, attach, rattache: Boolean(attachPrompt?.rattache) })
  }

  return (
    <DocumentWorkspace url={manual ? '' : pdfUrl} fileName={dossier?.revision?.nom_original || 'document.pdf'} focus={focus} fill={fillViewport}>
      <RaLabLoader open={busy} blocking message={operationMessage} />
      <div className="flex min-w-0 flex-col gap-3">
        {attachPrompt ? (
          <div role="dialog" aria-modal="true" aria-labelledby="ftp-attach-title" className="rounded-[18px] border border-[#dbe1ea] bg-white px-3 py-3">
            <p id="ftp-attach-title" className="text-sm font-medium">Confirmer le rattachement</p>
            <p className="mt-1 whitespace-pre-line text-sm">{contradictionMessage(attachPrompt.issues, catalogueContext?.code)}</p>
            <div className="mt-2 flex flex-wrap gap-2">
              <Button size="sm" variant="primary" onClick={() => completeAttach(true)}>Rattacher à la référence</Button>
              <Button size="sm" onClick={() => completeAttach(false)}>Ne pas rattacher</Button>
            </div>
          </div>
        ) : null}
        <div className="sticky top-0 z-20 flex flex-wrap items-center gap-2 rounded-[18px] border border-[#dbe1ea] bg-white/95 px-3 py-2 shadow-[0_6px_22px_rgba(0,49,112,0.06)]">
          <p className="w-full text-xs font-medium text-[#003170]">{ficheEtat}{dirty ? ' · Modifications non enregistrées' : ''}{savedLabel ? ` · Dernière sauvegarde ${savedLabel}` : ''}{dossier?.revision?.numero ? ` · Révision documentaire ${dossier.revision.numero}` : ''}</p>
          <p className="w-full truncate text-sm font-medium">{[contenu.produit?.nom || dossier?.revision?.nom_original, catalogueContext?.code, catalogueContext?.organisation, catalogueContext?.site].filter(Boolean).join(' · ')}</p>
          <div className="flex w-full flex-wrap gap-2">
            <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs ${active.length ? 'bg-red-50 text-red-800' : 'bg-emerald-50 text-emerald-800'}`}>
              {active.length ? <CircleAlert size={14} /> : <CheckCircle2 size={14} />}
              {active.length ? `${active.length} point${active.length > 1 ? 's' : ''} bloquant${active.length > 1 ? 's' : ''}` : 'Aucun blocage de publication'}
            </span>
            <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs ${links.length ? 'bg-[#fff8e8] text-[#8a6a2f]' : 'bg-[#f4f7fb] text-[#003170]'}`}>
              {links.length ? <AlertTriangle size={14} /> : <CheckCircle2 size={14} />}
              {links.length ? `${links.length} avertissement${links.length > 1 ? 's' : ''}` : 'Associations sans alerte'}
            </span>
            <span className="inline-flex items-center gap-1 rounded-full bg-[#f4f7fb] px-2 py-0.5 text-xs text-[#003170]">
              <FileText size={14} />
              {readOnly ? 'Consultation' : 'Édition'}
            </span>
          </div>
          {sheetKind === 'base' ? <p className="text-sm">FTP de base. Les sections se remplissent à mesure que le document est déposé et vérifié.</p> : readOnly ? <p className="text-sm">Consultation. La fiche publiée est en lecture seule.</p> : null}
          {mode === 'correction' ? <Input aria-label="Motif de correction" value={motif} onChange={(event) => setMotif(event.target.value)} placeholder="Motif de la correction documentaire" /> : null}
          {readOnly ? null : <Button size="sm" disabled={!access.canUpdate || busy} onClick={save}><Save size={14} />Enregistrer le brouillon</Button>}
          {readOnly ? null : mode === 'correction' ? (
            <>
              <Button size="sm" variant="primary" disabled={!access.canValidate || busy} onClick={publishCorrection}><Send size={14} />Publier la correction</Button>
              <Button size="sm" disabled={busy} onClick={abandonCorrection}>Abandonner la correction</Button>
            </>
          ) : publishedProduct ? (
            <>
              <Button size="sm" variant="primary" onClick={() => onOpenProduct?.(publishedProduct)}>Consulter la fiche publiée</Button>
              <Button size="sm" onClick={() => onReturn?.()}>Retour au référentiel</Button>
            </>
          ) : (
            <Button size="sm" variant="primary" disabled={!access.canValidate || busy || !state?.brouillon} onClick={publish}><Send size={14} />Publier la fiche</Button>
          )}
          {readOnly ? null : <Button size="sm" disabled={busy} onClick={recalculate}><RefreshCw size={14} />Recalculer les correspondances</Button>}
          {readOnly ? null : (
            <Button size="sm" onClick={() => { setShowPending(true); document.getElementById('ftp-pending')?.scrollIntoView({ behavior: 'smooth', block: 'start' }) }}>
              Vérifier ({active.length})
            </Button>
          )}
          <ActionMenu label="Autres actions">
            <Button size="sm" type="button" onClick={() => setShowAbsent((value) => !value)}>
              {showAbsent ? 'Masquer les valeurs absentes' : 'Afficher les valeurs absentes'}
            </Button>
            <Button size="sm" type="button" onClick={() => exportVerification('pdf')}>Rapport PDF</Button>
            <Button size="sm" type="button" onClick={() => exportVerification('json')}>Données JSON</Button>
          </ActionMenu>
          {readOnly ? null : (
            <div className="flex w-full flex-wrap gap-2 text-xs">
              {active.length ? <a className="text-nge" href="#ftp-pending">Aller aux points à vérifier</a> : null}
              {(contenu.contradictions || []).length ? <a className="text-nge" href="#ftp-divergences">Aller aux divergences</a> : null}
              {links.length ? <a className="text-nge" href="#ftp-acteurs">Aller aux organisations et sites</a> : null}
              {contenu.famille?.statut !== 'valide' ? <a className="text-nge" href="#ftp-classification">Aller à la classification</a> : null}
            </div>
          )}
          {links.length ? <div className="w-full rounded border border-[#8a6a2f] bg-[#fff8e8] px-2 py-1 text-sm">{links.map((item) => <p key={item}>{item}</p>)}</div> : null}
          {error ? <p className="w-full whitespace-pre-line text-sm text-red-700">{error}</p> : null}
          {message ? <p className="w-full text-sm text-[#003170]">{message}</p> : null}
        </div>
        <div>
          <h2 className="text-base font-medium">{sheetKind === 'base' ? (contenu.produit?.nom || 'FTP de base') : dossier?.revision?.nom_original}</h2>
          <p className="text-xs text-text-muted">
            {sheetKind === 'base' ? 'Identification reprise de la FTP de base. Aucune version technique n’est publiée.' : mode === 'consultation' ? 'Consultation de la représentation publiée.' : mode === 'correction' ? 'Correction de la représentation numérique. Le document du producteur ne change pas.' : `Révision ${dossier?.revision?.numero} · extraction ${state?.extraction?.statut}. La publication reste explicite.`}
          </p>
          {recoveryOffer ? (
            <div className="mt-2 rounded border border-[#8a6a2f] bg-[#fff8e8] px-3 py-2 text-sm">
              <p>Récupération automatique du {new Date(recoveryOffer.enregistre_le).toLocaleString('fr-FR', { timeZone: 'Europe/Paris' })}. Ce n’est ni l’enregistrement du brouillon ni la publication.</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <Button size="sm" type="button" onClick={() => { setContenu(recoveryOffer.payload); setRecoveryOffer(null) }}>Reprendre le travail en cours</Button>
                <Button size="sm" type="button" onClick={() => { clearRecovery(window.localStorage, { user: author, revisionId, scope: 'brouillon' }); setRecoveryOffer(null) }}>Abandonner le travail récupéré</Button>
              </div>
            </div>
          ) : null}
          {catalogueContext ? (
            <p className="text-xs text-text-muted">
              Contexte du catalogue, distinct du document
              {catalogueContext.code ? ` · code ${catalogueContext.code}` : ''}
              {catalogueContext.site ? ` · ${catalogueContext.site}` : ''}
              {catalogueContext.organisation ? ` · organisation du catalogue ${catalogueContext.organisation}` : ''}
              {catalogueContext.famille ? ` · ${catalogueContext.famille}` : ''}
              {catalogueContext.categorie ? ` · ${catalogueContext.categorie}` : ''}.
              Le numéro de FTP vient exclusivement du document original. Le code de production n’est pas un numéro de FTP.
            </p>
          ) : null}
        </div>
        {state?.extractions?.length > 1 ? (
          <Select aria-label="Extraction" value={String(extractionId || '')} onChange={(event) => setExtractionId(Number(event.target.value))}>
            {state.extractions.map((item) => <option key={item.id} value={item.id}>Extraction {item.id} · {item.statut}</option>)}
          </Select>
        ) : null}
        {showPending ? (
          <div id="ftp-pending">
            <SectionCard title="Informations restant à vérifier">
              {active.length ? active.map((label, index) => <p key={`${label}-${index}`} className="text-sm text-red-800">{label}</p>) : <p className="text-sm text-text-muted">Aucun problème actif.</p>}
            </SectionCard>
          </div>
        ) : null}
        <div id="ftp-divergences">
          <DivergenceCard contenu={contenu} readOnly={readOnly} author={author} onChange={patch} />
        </div>
        <EngagementLine contenu={contenu} readOnly={readOnly} editing={editing === 'validite'} onEdit={() => changeEditing('validite')} onValidate={() => changeEditing('')} onCancel={cancelEditing} onChange={(validite) => patch((current) => ({ ...current, validite }))} />

        <SectionCard title="Identification documentaire">
          <SectionEdit hidden={readOnly} id="documentaire" editing={editing} setEditing={changeEditing} confirmations={contenu.confirmations} onConfirm={confirmSection} onCancel={cancelEditing} />
          <ResultTable
            rows={sheet.documentary.filter((item) => visibleRow(item, showAbsent))}
            parameters={catalogue}
            rowAction={rowAction}
            editing={editing === 'documentaire'}
            documentary
            onToggleAction={toggleAction}
            onChange={updateCle}
            onValidate={(row) => validateKeys([row])}
            onValidateAll={() => validateKeys(sheet.documentary.filter((item) => visibleRow(item, showAbsent)))}
          />
          {editing === 'documentaire' ? <QuickAdd title="Ajouter une information d'identification" onSubmit={(fields) => addResult({ ...fields, section: 'documentaire', nature: 'information' })} /> : null}
        </SectionCard>

        <div className="grid items-start gap-3 xl:grid-cols-2">
        <SectionCard title="Identification du produit">
          {editing === 'produit' ? (
            <div className="grid gap-2">
              <label className="grid gap-1 text-sm">
                <span className="text-xs text-text-muted">Désignation</span>
                <Input aria-label="Désignation" value={contenu.produit?.nom || ''} onChange={(event) => patch((current) => ({ ...current, produit: { ...current.produit, nom: event.target.value } }))} />
              </label>
              <label className="grid gap-1 text-sm">
                <span className="text-xs text-text-muted">Désignation commerciale</span>
                <Input
                  aria-label="Désignation commerciale"
                  value={commercialName(contenu)}
                  onChange={(event) => patch((current) => ({
                    ...current,
                    identification: { ...(current.identification || {}), designation_commerciale: event.target.value },
                    identification_complementaire: {
                      ...(current.identification_complementaire || {}),
                      designation_commerciale: stamp(author, 'manuelle', { valeur: event.target.value, source: 'saisie' }),
                    },
                  }))}
                />
              </label>
              <label className="grid gap-1 text-sm">
                <span className="text-xs text-text-muted">Référence</span>
                <Input aria-label="Référence" value={contenu.identification?.reference || ''} onChange={(event) => patch((current) => ({ ...current, identification: { ...(current.identification || {}), reference: event.target.value } }))} />
              </label>
              <label className="grid gap-1 text-sm">
                <span className="text-xs text-text-muted">N° document</span>
                <Input aria-label="Numéro documentaire" value={contenu.identification?.numero_document || contenu.identification?.numero_ftp || ''} onChange={(event) => patch((current) => ({ ...current, identification: { ...(current.identification || {}), numero_document: event.target.value } }))} />
              </label>
              {catalogueContext?.code ? (
                <label className="grid gap-1 text-sm">
                  <span className="text-xs text-text-muted">Code</span>
                  <Input aria-label="Code" value={catalogueContext.code} readOnly />
                </label>
              ) : null}
              {(sheet.identification || []).map((item) => (
                <label key={item.cle} className="grid gap-1 text-sm">
                  <span className="text-xs text-text-muted">{item.original?.libelle || 'Identification'}</span>
                  <Input
                    aria-label={item.original?.libelle || 'Identification'}
                    value={item.corrige && Object.prototype.hasOwnProperty.call(item.corrige, 'valeur') ? String(item.corrige.valeur ?? '') : plainIdentity(item)}
                    onChange={(event) => updateCle(item.cle, (current) => retainValue(current, event.target.value))}
                  />
                </label>
              ))}
              {enrobe ? (
                <>
                  <label className="grid gap-1 text-sm">
                    <span className="text-xs text-text-muted">Agrégats d'enrobés (AE)</span>
                    <Select aria-label="Agrégats d'enrobés (AE)" value={contenu.produit?.agregats_enrobes_presence || ''} onChange={(event) => patch((current) => ({
                      ...current,
                      produit: {
                        ...current.produit,
                        agregats_enrobes_presence: event.target.value || null,
                        taux_agregats_enrobes: event.target.value === 'presente' ? current.produit?.taux_agregats_enrobes || null : null,
                      },
                    }))}>
                      <option value="">Non indiquée</option>
                      <option value="presente">Présents</option>
                      <option value="absente">Absents, indiqué par la source</option>
                    </Select>
                  </label>
                  {contenu.produit?.agregats_enrobes_presence === 'presente' ? (
                    <label className="grid gap-1 text-sm">
                      <span className="text-xs text-text-muted">Taux d'agrégats d'enrobés (AE)</span>
                      <Input aria-label="Taux d'agrégats d'enrobés (AE)" value={contenu.produit?.taux_agregats_enrobes || ''} placeholder="Taux non indiqué" onChange={(event) => patch((current) => ({
                        ...current,
                        produit: { ...current.produit, taux_agregats_enrobes: event.target.value || null },
                      }))} />
                    </label>
                  ) : null}
                </>
              ) : (
                <label className="grid gap-1 text-sm">
                  <span className="text-xs text-text-muted">Caractère recyclé</span>
                    <Select aria-label="Caractère recyclé" value={originChoice(contenu.produit)} onChange={(event) => patch((current) => ({
                      ...current,
                      produit: {
                        ...current.produit,
                        origine_statut: event.target.value === 'inconnue' ? 'inconnue' : 'indiquee',
                        origine_recyclee: event.target.value === 'recyclee' ? true : event.target.value === 'non' ? false : null,
                      },
                    }))}>
                      <option value="inconnue">Non indiqué</option>
                      <option value="recyclee">Recyclé</option>
                      <option value="non">Non recyclé</option>
                    </Select>
                  </label>
              )}
            </div>
          ) : (
            <dl className="grid grid-cols-[11rem_minmax(0,1fr)] gap-x-3 gap-y-1 text-sm">
              <dt className="text-text-muted">Désignation</dt>
              <dd className="truncate">{contenu.produit?.nom || '—'}</dd>
              <dt className="text-text-muted">Désignation commerciale</dt>
              <dd className="truncate">{commercialName(contenu) || '—'}</dd>
              <dt className="text-text-muted">Référence</dt>
              <dd className="truncate">{contenu.identification?.reference || document.reference || '—'}</dd>
              <dt className="text-text-muted">N° document</dt>
              <dd className="truncate">{contenu.identification?.numero_document || contenu.identification?.numero_ftp || '—'}</dd>
              {catalogueContext?.code ? (
                <>
                  <dt className="text-text-muted">Code</dt>
                  <dd className="truncate">{catalogueContext.code}</dd>
                </>
              ) : null}
              {(sheet.identification || []).map((item) => (
                <Fragment key={item.cle}>
                  <dt className="text-text-muted">{item.original?.libelle || 'Identification'}</dt>
                  <dd className="truncate">{retainedValue(item) || '—'}</dd>
                </Fragment>
              ))}
              <dt className="text-text-muted">{enrobe ? "Agrégats d'enrobés (AE)" : 'Origine géographique'}</dt>
              <dd>
                {enrobe ? recycledAggregate(contenu, catalogueContext).label : identityText(sheet.identification, 'lieu de prelevement')}
                {enrobe && recycledAggregate(contenu, catalogueContext).provenance ? <span className="mt-0.5 block text-xs text-text-muted">{recycledAggregate(contenu, catalogueContext).provenance}</span> : null}
              </dd>
              {enrobe ? null : (
                <>
                  <dt className="text-text-muted">Nature pétrographique</dt>
                  <dd>{identityText(sheet.identification, 'nature petrographique')}</dd>
                  <dt className="text-text-muted">Caractère recyclé</dt>
                  <dd>{originLabel(contenu.produit)}</dd>
                </>
              )}
            </dl>
          )}
          {contenu._situation?.type === 'identique' ? (
            <div className="mt-2 grid gap-2">
              <p className="text-sm">Ce document est déjà publié sous « {contenu._situation.nom} ». Confirmez qu’il s’agit du même document. Aucune seconde fiche n’est créée.</p>
              <Button size="sm" onClick={() => patch((current) => ({ ...current, produit: { ...current.produit, confirmation: 'identique', produit_id: current._situation?.produit_id } }))}>Confirmer le document déjà publié</Button>
            </div>
          ) : null}
          {contenu._situation?.type === 'revision' ? (
            <div className="mt-2 grid gap-2">
              <p className="text-sm">Une fiche publiée porte déjà le nom « {contenu._situation.nom} ».</p>
              <div className="flex flex-wrap gap-2">
                <Button size="sm" onClick={() => patch((current) => ({ ...current, produit: { ...current.produit, confirmation: 'revision', produit_id: current._situation?.produit_id } }))}>Nouvelle révision de cette fiche</Button>
                <Button size="sm" onClick={() => patch((current) => ({ ...current, produit: { ...current.produit, confirmation: 'distincte', produit_id: null } }))}>Produit distinct</Button>
              </div>
            </div>
          ) : null}
          {readOnly ? null : (
            <div className="mt-2 flex justify-end gap-2">
              {editing === 'produit' ? (
                <>
                  <Button size="sm" variant="primary" onClick={() => changeEditing('')}>Valider</Button>
                  <Button size="sm" onClick={cancelEditing}>Annuler</Button>
                </>
              ) : (
                <Button size="sm" onClick={() => changeEditing('produit')}>Modifier cette section</Button>
              )}
            </div>
          )}
        </SectionCard>

        <div id="ftp-classification">
        <SectionCard title="Classification">
          <dl className="grid grid-cols-[7.5rem_minmax(0,1fr)] gap-x-3 gap-y-1 text-sm">
            <dt className="text-text-muted">Extrait</dt>
            <dd className="truncate">{contenu.famille?.extrait || '—'}{document.categorie ? ` · ${document.categorie}` : ''}</dd>
            <dt className="text-text-muted">Famille</dt>
            <dd className="truncate">{families.find((item) => item.code === contenu.famille?.famille_code)?.libelle || '—'}</dd>
            <dt className="text-text-muted">Catégorie</dt>
            <dd className="truncate">{presentedCategory(categories.find((item) => item.code === contenu.famille?.categorie_code))}</dd>
            <dt className="text-text-muted">Type</dt>
            <dd className="truncate">{productTypes.find((item) => item.code === contenu.famille?.type_code)?.libelle || 'Non identifié'}</dd>
            <dt className="text-text-muted">Statut</dt>
            <dd>{contenu.famille?.statut === 'valide' ? 'Retenue' : 'À valider'}</dd>
          </dl>
          <ClassificationHint contenu={contenu} fileName={dossier?.revision?.nom_original || ''} onRetain={readOnly ? null : (proposal) => patch((current) => ({ ...current, famille: { ...current.famille, famille_code: proposal.famille, categorie_code: proposal.categorie, type_code: proposal.type || current.famille?.type_code || '', statut: 'valide' } }))} />
          {visibleClassification(sheet.classification, productTypes.find((item) => item.code === contenu.famille?.type_code)?.libelle, contenu.famille?.type_code).map((item) => (
            <p key={item.cle} className="mt-1 text-sm">{item.original?.libelle} · {originalValue(item)}</p>
          ))}
          {readOnly ? null : (
            <div className="mt-2">
              <Button size="sm" type="button" onClick={() => { setEditSnapshot(contenu); setRowAction((current) => ({ ...current, classification: 'modifier' })) }}>Modifier</Button>
            </div>
          )}
          {!readOnly && rowEditors(rowAction.classification).modifier ? (
            <div className="mt-2 grid gap-2">
              <p className="text-xs text-text-muted">Famille</p>
              <Select aria-label="Famille validée" value={contenu.famille?.famille_code || ''} onChange={(event) => patch((current) => ({ ...current, famille: { ...current.famille, famille_code: event.target.value, categorie_code: '', type_code: '', statut: 'attente' } }))}>
                <option value="">Famille</option>
                {families.map((item) => <option key={item.code} value={item.code}>{item.libelle}</option>)}
              </Select>
              <p className="text-xs text-text-muted">Catégorie</p>
              <Select aria-label="Catégorie validée" value={contenu.famille?.categorie_code || ''} onChange={(event) => patch((current) => ({ ...current, famille: { ...current.famille, categorie_code: event.target.value, type_code: '', statut: 'attente' } }))}>
                <option value="">Catégorie</option>
                {categories.map((item) => <option key={item.code} value={item.code}>{presentedCategory(item)}</option>)}
              </Select>
              {productTypes.length ? (
                <>
                <p className="text-xs text-text-muted">Type</p>
                <Select aria-label="Type de produit" value={contenu.famille?.type_code || ''} onChange={(event) => patch((current) => ({ ...current, famille: { ...current.famille, type_code: event.target.value } }))}>
                  <option value="">Type non identifié</option>
                  {productTypes.map((item) => <option key={item.code} value={item.code}>{item.libelle}</option>)}
                </Select>
                </>
              ) : null}
              <div className="flex flex-wrap gap-2">
                <Button size="sm" type="button" variant="primary" disabled={!contenu.famille?.famille_code || !contenu.famille?.categorie_code} onClick={() => { patch((current) => ({ ...current, famille: { ...current.famille, statut: 'valide' } })); setEditSnapshot(null); setRowAction((current) => ({ ...current, classification: '' })) }}>Valider la classification</Button>
                <Button size="sm" type="button" onClick={() => { if (editSnapshot) setContenu(editSnapshot); setEditSnapshot(null); setRowAction((current) => ({ ...current, classification: '' })) }}>Annuler</Button>
              </div>
            </div>
          ) : null}
        </SectionCard>
        </div>
        </div>

        {(sheet.normative || []).length || editing === 'normatif' ? (
          <SectionCard title="Classification documentaire">
            <SectionEdit hidden={readOnly} id="normatif" editing={editing} setEditing={changeEditing} confirmations={contenu.confirmations} onConfirm={confirmSection} onCancel={cancelEditing} />
            <p className="mb-2 text-xs text-text-muted">Informations normatives du document. Distinctes de la famille, de la catégorie et du type retenus dans RaLab5.</p>
            <DocumentaryFacts items={sheet.normative} series={contenu.series || []} />
            <ResultTable
              rows={(sheet.normative || []).filter((item) => visibleRow(item, showAbsent))}
              parameters={catalogue}
              rowAction={rowAction}
              editing={editing === 'normatif'}
              documentary
              onToggleAction={toggleAction}
              onChange={updateCle}
              onValidate={(row) => validateKeys([row])}
              onValidateAll={() => validateKeys(sheet.normative || [])}
            />
          </SectionCard>
        ) : null}

        <SectionCard title="Domaine d'emploi">
          <SectionEdit hidden={readOnly} id="emploi" editing={editing} setEditing={changeEditing} confirmations={contenu.confirmations} onConfirm={confirmSection} onCancel={cancelEditing} />
          {(contenu.domaines_emploi || []).length || (sheet.employment || []).length ? (
            <>
              {(contenu.domaines_emploi || []).map((item, index) => (
                editing === 'emploi' ? (
                  <Input key={`domaine-${index}`} aria-label={`Domaine d'emploi ${index + 1}`} value={item} onChange={(event) => patch((current) => ({ ...current, domaines_emploi: (current.domaines_emploi || []).map((entry, entryIndex) => entryIndex === index ? event.target.value : entry) }))} />
                ) : <p key={item} className="text-sm">{item}</p>
              ))}
              <ResultTable
                rows={(sheet.employment || []).filter((item) => visibleRow(item, showAbsent))}
                parameters={catalogue}
                rowAction={rowAction}
                editing={editing === 'emploi'}
                documentary
                onToggleAction={toggleAction}
                onChange={updateCle}
                onValidate={(row) => validateKeys([row])}
                onValidateAll={() => validateKeys(sheet.employment || [])}
              />
            </>
          ) : <p className="text-sm text-text-muted">Non indiqué</p>}
          {editing === 'emploi' ? <Button size="sm" className="mt-2" onClick={() => patch((current) => ({ ...current, domaines_emploi: [...(current.domaines_emploi || []), ''] }))}>Ajouter un domaine</Button> : null}
        </SectionCard>

        {(sheet.restrictions || []).length || editing === 'restrictions' ? (
          <SectionCard title="Restrictions et conditions d'emploi">
            <SectionEdit hidden={readOnly} id="restrictions" editing={editing} setEditing={changeEditing} confirmations={contenu.confirmations} onConfirm={confirmSection} onCancel={cancelEditing} />
            {editing === 'restrictions' ? (
              <ResultTable
                rows={(sheet.restrictions || []).filter((item) => visibleRow(item, showAbsent))}
                wrap
                parameters={catalogue}
                rowAction={rowAction}
                editing
                documentary
                onToggleAction={toggleAction}
                onChange={updateCle}
                onValidate={(row) => validateKeys([row])}
                onValidateAll={() => validateKeys(sheet.restrictions || [])}
              />
            ) : (
              (sheet.restrictions || []).filter((item) => visibleRow(item, showAbsent)).map((item) => (
                <div key={item.cle} className="mb-2">
                  <p className="text-xs text-text-muted">{item.original?.libelle || 'Restriction'}</p>
                  <p className="whitespace-pre-wrap break-words text-sm">{retainedValue(item)}</p>
                </div>
              ))
            )}
          </SectionCard>
        ) : null}

        {(sheet.periods || []).length || editing === 'periodes' ? (
          <SectionCard title="Périodes documentaires">
            <SectionEdit hidden={readOnly} id="periodes" editing={editing} setEditing={changeEditing} confirmations={contenu.confirmations} onConfirm={confirmSection} onCancel={cancelEditing} />
            <p className="mb-2 text-xs text-text-muted">La date d’émission, l’engagement du producteur et le contrôle de fabrication restent des textes distincts. Une période de prélèvement ou de fabrication n’est pas une validité.</p>
            <ResultTable
              rows={(sheet.periods || []).filter((item) => visibleRow(item, showAbsent))}
              parameters={catalogue}
              rowAction={rowAction}
              editing={editing === 'periodes'}
              documentary
              onToggleAction={toggleAction}
              onChange={updateCle}
              onValidate={(row) => validateKeys([row])}
              onValidateAll={() => validateKeys(sheet.periods || [])}
            />
          </SectionCard>
        ) : null}

        <div id="ftp-acteurs">
        <SectionCard title="Organisations et provenance">
          <table className="w-full table-auto text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs text-text-muted">
                <th className="w-[22%] py-1 pr-2 font-medium">Rôle</th>
                <th className="py-1 pr-2 font-medium">Organisation ou site retenu</th>
                <th className="w-[24%] py-1 font-medium">Statut</th>
              </tr>
            </thead>
            <tbody>
              {organisationRows(contenu, catalogueContext, organisations, sites, laboratories).map((row) => {
                const draft = associationDraft?.[row.role]
                const open = editing === 'acteurs' && draft
                const kind = actorKind(row.role)
                const isSite = kind === 'site'
                const isLab = kind === 'laboratoire'
                const pool = isSite ? sites : isLab ? laboratories : organisations
                const optionLabel = (item) => (isSite ? siteChoiceLabel(item) : (item.nom || item.libelle || item.code || ''))
                const filtered = open
                  ? (isSite ? siteSearch(sites, draft.query) : pool.filter((item) => !String(draft.query || '').trim() || optionLabel(item).toLocaleLowerCase('fr').includes(draft.query.trim().toLocaleLowerCase('fr'))))
                  : []
                const status = open && draft.confirmed && !draft.choice && !String(draft.createdName || '').trim()
                  ? (row.actor?.site_id || row.actor?.organisation_id || row.actor?.laboratoire_id ? 'Rattaché et confirmé' : 'Confirmé, non rattaché')
                  : row.status
                return (
                  <tr key={row.role} className="border-b border-border align-top">
                    <td className="py-1 pr-2">{row.label}</td>
                    <td className="py-1 pr-2">
                      {open ? (
                        <div className="grid gap-1">
                          <Input aria-label={`Valeur ${row.label}`} value={draft.nom} onChange={(event) => updateAssociation(row.role, (current) => ({ ...current, nom: event.target.value }))} />
                          <Input aria-label={`Recherche ${row.label}`} value={draft.query} placeholder="Organisation, site ou localité" onChange={(event) => updateAssociation(row.role, (current) => ({ ...current, query: event.target.value }))} />
                          <Select aria-label={`Référentiel ${row.label}`} value={draft.choice} onChange={(event) => updateAssociation(row.role, (current) => ({ ...current, choice: event.target.value }))}>
                            <option value="">Sans rattachement</option>
                            {filtered.map((item) => (
                              <option key={`${isLab ? (item.interne ? 'i' : 'e') : 'o'}-${item.id}`} value={`${isLab ? (item.interne ? 'i' : 'e') : ''}${item.id}`}>{optionLabel(item)}</option>
                            ))}
                          </Select>
                          <Input aria-label={`Créer ${row.label}`} value={draft.createdName} placeholder="Créer dans le référentiel si absent" onChange={(event) => updateAssociation(row.role, (current) => ({ ...current, createdName: event.target.value }))} />
                          <div>
                            <Button size="sm" type="button" onClick={() => updateAssociation(row.role, (current) => ({ ...current, confirmed: true }))}>{draft.confirmed ? 'Confirmé' : 'Confirmer'}</Button>
                          </div>
                        </div>
                      ) : (row.name || '—')}
                    </td>
                    <td className="py-1">{status}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          {readOnly ? null : (
            <div className="mt-2 flex justify-end gap-2">
              {editing === 'acteurs' ? (
                <>
                  <Button size="sm" variant="primary" type="button" onClick={() => validateAssociations().catch((reason) => setError(reason?.message || 'Les associations n’ont pas été validées.'))}>Valider</Button>
                  <Button size="sm" type="button" onClick={cancelEditing}>Annuler</Button>
                </>
              ) : (
                <Button size="sm" type="button" onClick={beginAssociations}>Modifier</Button>
              )}
            </div>
          )}
          {contactTable(sheet.contacts) ? (
            <table className="mt-3 w-full max-w-md text-sm">
              <thead>
                <tr className="border-b border-border text-left text-xs text-text-muted">
                  <th className="py-1 pr-2 font-medium">Téléphone</th>
                  <th className="py-1 font-medium">Fax</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td className="py-1 pr-2">{contactTable(sheet.contacts).telephone}</td>
                  <td className="py-1">{contactTable(sheet.contacts).fax}</td>
                </tr>
              </tbody>
            </table>
          ) : null}
        </SectionCard>
        </div>

        {formulation || sheet.formulation?.length || sheet.binderIdentity?.length || editing === 'formulation' ? (
          <SectionCard title="Formulation">
            <SectionEdit hidden={readOnly} id="formulation" editing={editing} setEditing={changeEditing} confirmations={contenu.confirmations} onConfirm={confirmSection} onCancel={cancelEditing} />
            {editing === 'formulation' ? (
              <div className="grid gap-2">
                <Input aria-label="Désignation de formulation" value={formulation?.designation || contenu.formulations?.[0]?.designation || ''} onChange={(event) => patch((current) => ({
                  ...current,
                  formulations: (current.formulations || []).length
                    ? current.formulations.map((item, index) => index === 0 ? { ...item, designation: event.target.value } : item)
                    : [{ designation: event.target.value }],
                }))} />
                <Input aria-label="Niveau de formulation" value={contenu.niveau_formulation?.valeur ?? ''} onChange={(event) => patch((current) => ({ ...current, niveau_formulation: { ...(current.niveau_formulation || {}), valeur: event.target.value } }))} />
              </div>
            ) : (
              <>
                {formulation ? <p className="text-sm">{formulation.designation}</p> : null}
                {sheet.formulation?.length || contenu.niveau_formulation?.valeur === 0 || contenu.niveau_formulation?.valeur ? (
                  <p className="text-sm">Niveau de formulation : {contenu.niveau_formulation?.valeur === 0 || contenu.niveau_formulation?.valeur ? contenu.niveau_formulation.valeur : sheet.formulation.map((item) => {
                    const level = formulationLevel(item)
                    return level === null ? item.original?.libelle : String(level)
                  }).join(' · ')}</p>
                ) : null}
              </>
            )}
          </SectionCard>
        ) : null}

        {sheet.constituents.length || sheet.constituentRows?.length || sheet.fractions?.length || editing === 'constituants' ? (
          <SectionCard title="Composition et constituants">
            <SectionEdit hidden={readOnly} id="constituants" editing={editing} setEditing={changeEditing} confirmations={contenu.confirmations} onConfirm={confirmSection} onCancel={cancelEditing} />
            {sheet.constituents.map((series) => (
              <SeriesBlock key={series.cle} series={series} characteristics={sheet.constituentRows} showAbsent={showAbsent} editing={editing === 'constituants'} parameters={catalogue} rowAction={rowAction} onToggleAction={toggleAction} onReclassify={reclassifySeries} onChange={updateCle} onValidate={validateKeys} onAddPoint={(fields) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? addSeriesPoint(item, { ...fields, author, x: fields.libelle }) : item) }))} onRemovePoint={(cle, motif) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? removeSeriesPoint(item, cle, motif) : item) }))} />
            ))}
            {(sheet.fractions || []).length ? <p className="mt-3 text-xs text-text-muted">Caractéristiques des fractions. Une fraction citée seulement ici n’est pas un constituant de la formule.</p> : null}
            {(sheet.fractions || []).map((series) => (
              <SeriesBlock key={series.cle} series={series} showAbsent={showAbsent} editing={editing === 'constituants'} parameters={catalogue} rowAction={rowAction} onToggleAction={toggleAction} onReclassify={reclassifySeries} onChange={updateCle} onValidate={validateKeys} />
            ))}
            {(sheet.constituentRows || []).some((item) => visibleRow(item, showAbsent) && !absorbedCharacteristics(sheet.constituents, sheet.constituentRows).has(item.cle)) ? <p className="mt-3 text-xs text-text-muted">Teneurs en liant, distinctes du dosage des constituants.</p> : null}
            <ResultTable
              rows={(sheet.constituentRows || []).filter((item) => visibleRow(item, showAbsent) && !absorbedCharacteristics(sheet.constituents, sheet.constituentRows).has(item.cle))}
              parameters={catalogue}
              rowAction={rowAction}
              editing={editing === 'constituants'}
              canCreate={access.canUpdate}
              onToggleAction={toggleAction}
              onChange={updateCle}
              onValidate={(row) => validateKeys([row])}
              onValidateAll={() => validateKeys((sheet.constituentRows || []).filter((item) => visibleRow(item, showAbsent) && !absorbedCharacteristics(sheet.constituents, sheet.constituentRows).has(item.cle)))}
            />
            {editing === 'constituants' ? <QuickAdd title="Reprendre une information présente dans le document" onSubmit={(fields) => patch((current) => addConstituent(current, { ...fields, author }))} /> : null}
          </SectionCard>
        ) : null}

        {(sheet.autres || []).length ? (
          <SectionCard title="Autres séries">
            {(sheet.autres || []).map((series) => (
              <SeriesBlock key={series.cle} series={series} specified={contenu.resultats || []} showAbsent={showAbsent} editing={editing === 'autres'} parameters={catalogue} rowAction={rowAction} onToggleAction={toggleAction} onReclassify={reclassifySeries} onChange={updateCle} onValidate={validateKeys} />
            ))}
            <SectionEdit hidden={readOnly} id="autres" editing={editing} setEditing={changeEditing} confirmations={contenu.confirmations} onConfirm={confirmSection} onCancel={cancelEditing} />
          </SectionCard>
        ) : null}

        {sheet.formule?.length ? (
          <SectionCard title="Caractéristiques générales de la formule">
            <SectionEdit hidden={readOnly} id="formule" editing={editing} setEditing={changeEditing} confirmations={contenu.confirmations} onConfirm={confirmSection} onCancel={cancelEditing} />
            <ResultTable
              rows={sheet.formule.filter((item) => visibleRow(item, showAbsent))}
              parameters={catalogue}
              rowAction={rowAction}
              editing={editing === 'formule'}
              canCreate={access.canUpdate}
              onToggleAction={toggleAction}
              onChange={updateCle}
              onValidate={(row) => validateKeys([row])}
              onValidateAll={() => validateKeys(sheet.formule.filter((item) => visibleRow(item, showAbsent)))}
            />
          </SectionCard>
        ) : null}

        {sheet.composition.length || editing === 'granulometrie' ? (
          <SectionCard title="Granulométrie">
            <SectionEdit hidden={readOnly} id="granulometrie" editing={editing} setEditing={changeEditing} confirmations={contenu.confirmations} onConfirm={confirmSection} onCancel={cancelEditing} />
            {aggregateChart ? <GranulometryView layout={aggregateChart} caption="Granulométrie" /> : null}
            {sheet.composition.map((series) => (
              <SeriesBlock key={series.cle} series={series} showAbsent={showAbsent} editing={editing === 'granulometrie'} parameters={catalogue} rowAction={rowAction} onToggleAction={toggleAction} onReclassify={reclassifySeries} granulometry={!aggregateChart} onChange={updateCle} onValidate={validateKeys} onChoosePrincipal={(column) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? { ...item, courbe_principale: column } : item) }))} onAddPoint={(fields) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? addSeriesPoint(item, { ...fields, author }) : item) }))} onRemovePoint={(cle, motif) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? removeSeriesPoint(item, cle, motif) : item) }))} />
            ))}
          </SectionCard>
        ) : null}

        {sheet.binder?.length || sheet.binderSeries?.length || sheet.binderIdentity?.length || editing === 'liant' ? (
          <SectionCard title="Caractéristiques des liants">
            <SectionEdit hidden={readOnly} id="liant" editing={editing} setEditing={changeEditing} confirmations={contenu.confirmations} onConfirm={confirmSection} onCancel={cancelEditing} />
            {sheet.binderIdentity?.length ? <p className="mb-2 text-sm">Grade nominal : {sheet.binderIdentity.map((item) => originalValue(item) || item.original?.libelle).join(' · ')}</p> : null}
            {(sheet.binderSeries || []).map((series) => (
              <BinderSeriesTable key={series.cle} series={series} recycled={contenu?.produit?.agregats_enrobes_presence === 'presente'} />
            ))}
            <BinderTable
              rows={sheet.binder.filter((item) => visibleRow(item, showAbsent))}
              parameters={catalogue}
              rowAction={rowAction}
              editing={editing === 'liant'}
              canCreate={access.canUpdate}
              onToggleAction={toggleAction}
              onChange={updateCle}
              onCreateParameter={createParameter}
              onValidate={(row) => validateKeys([row])}
              onValidateAll={() => validateKeys(sheet.binder.filter((item) => visibleRow(item, showAbsent)))}
            />
          </SectionCard>
        ) : null}

        {Object.entries(sheet.ftae || {}).some(([, rows]) => rows.length) ? (
          <SectionCard title="Structure FTAE">
            <SectionEdit hidden={readOnly} id="ftae" editing={editing} setEditing={changeEditing} confirmations={contenu.confirmations} onConfirm={confirmSection} onCancel={cancelEditing} />
            {Object.entries({
              identification: 'Identification du stock',
              constitution: 'Constitution et préparation du stock',
              emploi: "Domaine d'emploi",
              classification: 'Classification documentaire',
              etrangers: 'Teneur en éléments étrangers',
              liant: 'Teneur en liant',
              liantCaracteristiques: 'Caractéristiques du liant',
              granulats: 'Caractéristiques intrinsèques des granulats',
              masses: 'Masses volumiques',
              environnement: 'Analyses environnementales',
              mesures: 'Détail des mesures',
            }).map(([key, title]) => (sheet.ftae[key] || []).length ? (
              <div key={key} className="mt-2">
                <p className="text-xs text-text-muted">{title}</p>
                <ResultTable
                  rows={(sheet.ftae[key] || []).filter((item) => visibleRow(item, showAbsent))}
                  parameters={catalogue}
                  rowAction={rowAction}
                  editing={editing === 'ftae'}
                  documentary
                  onToggleAction={toggleAction}
                  onChange={updateCle}
                  onValidate={(row) => validateKeys([row])}
                  onValidateAll={() => validateKeys(sheet.ftae[key] || [])}
                />
              </div>
            ) : null)}
            {sampleDescriptions(sheet.ftae.echantillon).length ? (
              <div className="mt-2">
                <p className="text-xs text-text-muted">Description des échantillons</p>
                {sampleDescriptions(sheet.ftae.echantillon).map((sample) => (
                  <p key={sample.echantillon} className="text-sm">{sample.echantillon} · {sample.rapport} · {sample.laboratoire} · {sample.matrice} · {sample.apparence} · {sample.couleur}</p>
                ))}
              </div>
            ) : null}
          </SectionCard>
        ) : null}
        {(sheet.unassigned || []).length ? (
          <SectionCard title="Informations non rattachées">
            <SectionEdit hidden={readOnly} id="non-rattache" editing={editing} setEditing={changeEditing} confirmations={contenu.confirmations} onConfirm={confirmSection} onCancel={cancelEditing} />
            <ResultTable
              rows={sheet.unassigned.filter((item) => visibleRow(item, showAbsent))}
              parameters={catalogue}
              rowAction={rowAction}
              editing={editing === 'non-rattache'}
              canCreate={access.canUpdate}
              onToggleAction={toggleAction}
              onChange={updateCle}
              onCreateParameter={createParameter}
              onValidate={(row) => validateKeys([row])}
              onValidateAll={() => validateKeys(sheet.unassigned.filter((item) => visibleRow(item, showAbsent)))}
            />
          </SectionCard>
        ) : null}

        {sheet.mixture.length || editing === 'melange' ? (
          <SectionCard title={contenu.famille?.famille_code && contenu.famille.famille_code !== 'bitumineux' && !sheet.binder?.length ? 'Caractéristiques' : 'Caractéristiques du mélange'}>
            <SectionEdit hidden={readOnly} id="melange" editing={editing} setEditing={changeEditing} confirmations={contenu.confirmations} onConfirm={confirmSection} onCancel={cancelEditing} />
            <ResultTable
              rows={sheet.mixture.filter((item) => visibleRow(item, showAbsent))}
              parameters={catalogue}
              rowAction={rowAction}
              editing={editing === 'melange'}
              canCreate={access.canUpdate}
              onToggleAction={toggleAction}
              onChange={updateCle}
              onCreateParameter={createParameter}
              onValidate={(row) => validateKeys([row])}
              onValidateAll={() => validateKeys(sheet.mixture.filter((item) => visibleRow(item, showAbsent)))}
            />
            {editing === 'melange' ? <QuickAdd title="Reprendre une caractéristique présente dans le document" onSubmit={(fields) => addResult({ ...fields, section: 'melange', nature: 'mesure' })} /> : null}
          </SectionCard>
        ) : null}

        {sheet.performances.filter((group) => performanceHasResult(group, showAbsent)).map((group) => (
          <SectionCard key={group.id} title={group.label}>
            <SectionEdit hidden={readOnly} id={group.id} editing={editing} setEditing={changeEditing} confirmations={contenu.confirmations} onConfirm={confirmSection} onCancel={cancelEditing} />
            {group.conditions?.length && performanceHasResult(group, showAbsent) ? (
              <p className="mb-2 text-xs text-text-muted">Condition d’essai : {group.conditions.map((item) => item.original?.libelle).filter(Boolean).join(', ')}</p>
            ) : null}
            {referenceHeading(group.rows) ? <p className="mb-2 text-xs text-text-muted">{referenceHeading(group.rows)}</p> : null}
            <ResultTable
              rows={group.rows.filter((item) => visibleRow(item, showAbsent))}
              showMethod={sharedReference(group.rows).methods.length > 1}
              parameters={catalogue}
              rowAction={rowAction}
              editing={editing === group.id}
              canCreate={access.canUpdate}
              onToggleAction={toggleAction}
              onChange={updateCle}
              onCreateParameter={createParameter}
              onValidate={(row) => validateKeys([row])}
              onValidateAll={() => validateKeys([...(group.applicability || []), ...group.conditions, ...group.rows].filter((item) => visibleRow(item, showAbsent)))}
            />
            {group.series.filter((series) => seriesHasMeasure(series) || editing === group.id).map((series) => (
              <SeriesBlock key={series.cle} series={series} showAbsent={showAbsent} editing={editing === group.id} parameters={catalogue} rowAction={rowAction} onToggleAction={toggleAction} onReclassify={reclassifySeries} onChange={updateCle} onValidate={validateKeys} onAddPoint={(fields) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? addSeriesPoint(item, { ...fields, author }) : item) }))} onRemovePoint={(cle, motif) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? removeSeriesPoint(item, cle, motif) : item) }))} />
            ))}
          </SectionCard>
        ))}
        {mentionedGroups(sheet).length && !showAbsent ? (
          <details className="rounded-[18px] border border-[#dbe1ea] bg-white px-3 py-2">
            <summary className="cursor-pointer text-sm">Aucun résultat renseigné ({mentionedGroups(sheet).length})</summary>
            {mentionedGroups(sheet).map((group) => {
              const conditions = (group.conditions || []).map((item) => item.original?.libelle).filter(Boolean)
              return <p key={group.id} className="mt-1 text-sm text-text-muted">Essai cité sans résultat · {group.label}{conditions.length ? ` · condition : ${conditions.join(', ')}` : ''}</p>
            })}
          </details>
        ) : null}
        {readOnly ? null : editing === 'reprise' ? (
          <SectionCard title="Reprendre une information présente dans le document">
            <QuickAdd title="Information omise par l’extraction" onSubmit={(fields) => addResult({ ...fields, section: 'melange', nature: 'information' })} />
          </SectionCard>
        ) : <Button size="sm" onClick={() => changeEditing('reprise')}>Reprendre une information présente dans le document</Button>}

        <SectionCard title="Problèmes documentaires">
          <p className="text-xs font-medium text-[#003170]">Problèmes actifs</p>
          {active.length ? active.map((item) => <p key={item} className="text-sm">{item}</p>) : <p className="text-sm text-text-muted">Aucun problème documentaire. Une correspondance de dictionnaire non résolue n’empêche pas la publication.</p>}
          <p className="mt-2 text-xs font-medium text-[#003170]">Contradictions dans le document</p>
          {sources.contradictions.length ? <p className="text-sm">{sources.contradictions.length} divergence(s) à traiter dans la section Divergences documentaires.</p> : <p className="text-sm text-text-muted">Aucune contradiction.</p>}
          <p className="mt-2 text-xs font-medium text-[#003170]">Avertissements non bloquants</p>
          <p className="text-sm text-text-muted">{sources.absentes.length ? `${sources.absentes.length} valeur(s) absente(s) ou inconnue(s).` : 'Aucune valeur absente.'}</p>
          {sources.historiques.length ? sources.historiques.map((item) => <p key={item.message} className="text-sm text-text-muted">{item.message}{item.count > 1 ? ` · ${item.count} occurrences` : ''}</p>) : <p className="text-sm text-text-muted">Aucun avertissement technique en attente.</p>}
          <p className="mt-2 text-xs font-medium text-[#003170]">Avertissements historiques résolus</p>
          <p className="text-sm text-text-muted">{sources.historiquesRetires ? `${sources.historiquesRetires} avertissement(s) résolu(s) restent dans l’historique et ne bloquent plus la publication.` : 'Aucun avertissement historique résolu.'}</p>
        </SectionCard>
      </div>
    </DocumentWorkspace>
  )
}

function plainIdentity(item) {
  const original = item?.original || {}
  if (original.valeur_texte) return String(original.valeur_texte)
  if (original.valeur !== undefined && original.valeur !== null && original.valeur !== '') return String(original.valeur)
  return ''
}

function identityText(items, label) {
  const item = (items || []).find((entry) => foldLabel(entry?.original?.libelle) === label)
  if (!item) return 'Non indiquée'
  const retained = retainedValue(item)
  return retained && retained !== '—' ? retained : 'Non indiquée'
}

function foldLabel(value) {
  return String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()
}

function DocumentaryFacts({ items, series }) {
  const facts = documentaryClassification(items, series)
  const rows = [
    ['Norme', facts.norme],
    ['Article', facts.article],
    ['Code', facts.code],
    ['Angularité', facts.angularite],
    ['Granularité', facts.granularite],
    ['Libellé original', facts.libelle_original],
  ].filter(([, value]) => value)
  if (!rows.length) return null
  return (
    <dl className="mb-3 grid grid-cols-[9rem_minmax(0,1fr)] gap-x-3 gap-y-1 text-sm">
      {rows.map(([label, value]) => (
        <Fragment key={label}>
          <dt className="text-text-muted">{label}</dt>
          <dd>{value}</dd>
        </Fragment>
      ))}
    </dl>
  )
}

function presentedCategory(item) {
  if (!item) return '—'
  if (item.code === 'agregats_enrobes' && !/\(AE\)/.test(item.libelle || '')) return "Agrégats d'enrobés (AE)"
  return item.libelle || item.code || '—'
}

function originChoice(produit) {
  if (produit?.origine_statut === 'inconnue' || produit?.origine_recyclee == null) return 'inconnue'
  if (produit?.origine_statut === 'indiquee' || produit?.origine_recyclee === true || produit?.origine_recyclee === false) {
    return produit?.origine_recyclee ? 'recyclee' : 'non'
  }
  return 'inconnue'
}

function originLabel(produit) {
  const choice = originChoice(produit)
  if (choice === 'recyclee') return 'Recyclée'
  if (choice === 'non' && produit?.origine_statut === 'indiquee') return 'Non recyclée'
  if (choice === 'non' && produit?.origine_statut !== 'inconnue' && produit?.origine_recyclee === false && produit?.origine_statut !== 'indiquee') return 'Non recyclée'
  if (produit?.origine_recyclee === false && produit?.origine_statut == null) return 'Non recyclée'
  return 'Non indiquée'
}

function SectionEdit({ id, editing, setEditing, confirmations, onConfirm, onCancel, hidden = false }) {
  if (hidden) return null
  const open = editing === id
  const confirmed = Boolean(confirmations?.[id])
  return (
    <div className="mb-2 flex flex-wrap justify-end gap-2">
      <Button size="sm" onClick={() => onConfirm?.(id)}>{confirmed ? 'Conformité confirmée' : 'Confirmer la conformité au document source'}</Button>
      {open ? (
        <>
          <Button size="sm" variant="primary" onClick={() => setEditing('')}>Valider</Button>
          <Button size="sm" onClick={() => onCancel?.()}>Annuler</Button>
        </>
      ) : (
        <Button size="sm" onClick={() => setEditing(id)}>Modifier cette section</Button>
      )}
    </div>
  )
}

function seriesHasMeasure(series) {
  return (series?.points || []).some((point) => {
    const value = point?.corrige?.valeur ?? point?.original?.valeur ?? point?.valeur
    return value !== null && value !== undefined && value !== ''
  })
}

function mentionedGroups(sheet) {
  return (sheet.performances || []).filter((group) => !performanceHasResult(group, false))
}

function recyclingLabel(produit) {
  if (produit?.agregats_enrobes_presence === 'presente') {
    return produit.taux_agregats_enrobes
      ? `Présents, taux ${produit.taux_agregats_enrobes}`
      : 'Présents, taux non indiqué'
  }
  if (produit?.agregats_enrobes_presence === 'absente') return 'Absents, indiqué par la source'
  return 'Non indiquée'
}

function RowActions({ cle, active, onToggle, actions = LINE_ACTIONS }) {
  return (
    <div className="flex flex-wrap gap-x-2 gap-y-0.5">
      {actions.map(([id, label]) => (
        <button
          key={id}
          type="button"
          className={`text-xs ${active === id ? 'font-medium text-[#003170]' : 'text-nge'}`}
          aria-pressed={active === id}
          onClick={() => onToggle(cle, id)}
        >
          {label}
        </button>
      ))}
    </div>
  )
}

function unitText(value) {
  return String(value || '').replace(/m3/g, 'm³').replace(/m2/g, 'm²')
}

function ResultTable({ rows, parameters, rowAction, documentary = false, editing = false, canCreate = false, showMethod = false, wrap = false, onToggleAction, onChange, onCreateParameter, onValidate, onValidateAll }) {
  if (!rows.length) return null
  return (
    <div>
      {editing ? null : null}
      <table className={`w-full ${wrap ? 'table-auto' : 'table-fixed'} border-collapse text-sm`}>
        <thead>
          <tr className="border-b border-border text-left text-xs text-text-muted">
            <th className="w-[24%] py-1 pr-2 font-medium">Paramètre</th>
            {showMethod ? <th className="w-[16%] py-1 pr-2 font-medium">Méthode</th> : null}
            <th className="w-[16%] py-1 pr-2 font-medium">Nature</th>
            <th className={`${wrap ? 'min-w-[16rem]' : 'w-[14%]'} py-1 pr-2 font-medium`}>Valeur</th>
            <th className="w-[10%] py-1 pr-2 font-medium">Unité</th>
            <th className="w-[18%] py-1 pr-2 font-medium">Statut</th>
            {editing ? <th className="py-1 font-medium">Actions</th> : null}
          </tr>
        </thead>
        <tbody>
          {rows.map((item) => {
            const suggestion = parameterSuggestion(item, parameters)
            const nature = valueNature(item)
            const editors = rowEditors(rowAction[item.cle])
            const open = editors.modifier || editors.nature || editors.conditions || editors.reclasser || editors.ecarter || editors.source
            return (
              <Fragment key={item.cle}>
                <tr className="border-b border-border align-middle">
                  <td className="truncate py-1 pr-2">
                    <span>{item.original?.libelle || item.cle}</span>
                    {formatConditions(retainedConditions(item)) ? <span className="mt-0.5 block truncate text-xs text-text-muted">{formatConditions(retainedConditions(item))}</span> : null}
                    {proposalPending(item) ? <span className="mt-0.5 block truncate text-xs text-text-muted">Proposition à valider : {formatConditions(conditionProposal(item))}</span> : null}
                    {item.section === 'applicabilite' ? <span className="mt-0.5 block truncate text-xs text-text-muted">Information d'applicabilité</span> : null}
                    {item.section === 'condition' ? <span className="mt-0.5 block truncate text-xs text-text-muted">Condition d'essai</span> : null}
                    {!documentary && suggestion.code ? <span className="mt-0.5 block truncate text-xs text-text-muted">{suggestion.libelle}</span> : null}
                  </td>
                  {showMethod ? <td className="truncate py-1 pr-2">{retainedMethod(item)}</td> : null}
                  <td className="truncate py-1 pr-2 text-xs">{[nature.natureLabel, nature.operatorLabel].filter(Boolean).join(' ') || '—'}</td>
                  <td className={`${wrap ? 'whitespace-pre-wrap break-words' : 'truncate'} py-1 pr-2`}>{retainedValue(item)}</td>
                  <td className="truncate py-1 pr-2">{retainedUnit(item) ? unitText(retainedUnit(item)) : '—'}</td>
                  <td className="py-1 pr-2">
                    <span>{decisionText(item, suggestion)}</span>
                    {pageNumber(item.original?.page) ? <button type="button" className="ml-2 text-xs text-nge" onClick={() => onToggleAction(item.cle, 'source')}>Page {pageNumber(item.original.page)}</button> : null}
                    {editing ? null : null}
                  </td>
                  {editing ? (
                    <td className="py-1">
                      <RowActions cle={item.cle} active={rowAction[item.cle]} onToggle={onToggleAction} />
                      {item.section ? <button type="button" className="text-xs text-nge" onClick={() => onChange(item.cle, (current) => cancelReclassify(current))}>Annuler le reclassement</button> : null}
                      {item.resolution === 'ecarte' ? <button type="button" className="ml-2 text-xs text-nge" onClick={() => onChange(item.cle, (current) => restoreEntry(current))}>Restaurer dans la fiche</button> : null}
                    </td>
                  ) : null}
                </tr>
                {editing && open ? (
                  <tr className="border-b border-border">
                    <td colSpan={showMethod ? 7 : 6} className="bg-[#f7f9fc] px-2 py-2">
                      {editors.modifier ? (
                        <div className="grid gap-2 md:grid-cols-2">
                          <Input aria-label={`Valeur retenue ${item.original?.libelle || item.cle}`} value={item.corrige && Object.prototype.hasOwnProperty.call(item.corrige, 'valeur') ? String(item.corrige.valeur ?? '') : retainedValue(item)} onChange={(event) => onChange(item.cle, (current) => retainValue(current, event.target.value))} />
                          <Select aria-label={`Unité ${item.original?.libelle || item.cle}`} value={retainedUnit(item)} onChange={(event) => onChange(item.cle, (current) => retainField(current, 'unite_originale', event.target.value))}>
                            <option value="">Unité</option>
                            {[...new Set([retainedUnit(item), ...(parameters || []).flatMap((parameter) => [parameter.unite, ...(parameter.unites || [])])].filter(Boolean))].map((unit) => <option key={unit} value={unit}>{unit}</option>)}
                          </Select>
                          <Select aria-label={`Opérateur ${item.original?.libelle || item.cle}`} value={retainedOperator(item)} onChange={(event) => onChange(item.cle, (current) => retainField(current, 'operateur', event.target.value))}>
                            <option value="">Opérateur du document</option>
                            {Object.entries(OPERATOR_LABEL).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                          </Select>
                          <Input aria-label={`Méthode ${item.original?.libelle || item.cle}`} value={retainedMethod(item)} placeholder="Méthode" onChange={(event) => onChange(item.cle, (current) => retainField(current, 'methode', event.target.value))} />
                          <Select aria-label={`Paramètre ${item.original?.libelle || item.cle}`} value={item.parametre_code || ''} onChange={(event) => onChange(item.cle, (current) => ({ ...current, parametre_code: event.target.value, resolution: event.target.value ? 'associe' : 'attente' }))}>
                            <option value="">Associer un paramètre</option>
                            {(parameters || []).map((parameter) => <option key={parameter.code} value={parameter.code}>{parameter.libelle}</option>)}
                          </Select>
                          <Button size="sm" type="button" disabled={!item.parametre_code} onClick={async () => {
                            if (!item.parametre_code || !item.original?.libelle) return
                            await ftpDocumentApi.addSynonym(item.parametre_code, { libelle: item.original.libelle })
                            onChange(item.cle, (current) => ({ ...current, resolution: 'synonyme', parametre_code: item.parametre_code, synonyme: { libelle: item.original.libelle } }))
                          }}>Créer le synonyme</Button>
                          <Button size="sm" type="button" onClick={() => onChange(item.cle, (current) => reclassify(current, 'documentaire'))}>Conserver comme information complémentaire</Button>
                          {canCreate && onCreateParameter ? <ParameterCreator label={item.original?.libelle || ''} onCreate={async (libelle, unite) => {
                            const created = await onCreateParameter(libelle, unite)
                            onChange(item.cle, (current) => ({ ...current, resolution: 'cree', parametre_code: created.code, nouveau_parametre: { code: created.code, libelle, unite, type_donnee: 'numerique' } }))
                          }} /> : null}
                        </div>
                      ) : null}
                      {editors.conditions ? <ConditionEditor item={item} onChange={onChange} /> : null}
                      {editors.nature ? (
                        <Select aria-label={`Nature ${item.original?.libelle || item.cle}`} value={item.corrige?.nature || ''} onChange={(event) => onChange(item.cle, (current) => correctNature(current, event.target.value))}>
                          <option value="">Nature du document</option>
                          {NATURE_CHOICES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                        </Select>
                      ) : null}
                      {editors.reclasser ? (
                        <Select aria-label={`Section ${item.original?.libelle || item.cle}`} value={item.section || (documentary ? 'documentaire' : '')} onChange={(event) => onChange(item.cle, (current) => reclassify(current, event.target.value))}>
                          {SECTIONS.map(([value, label]) => <option key={value || 'proposee'} value={value}>{label}</option>)}
                        </Select>
                      ) : null}
                      {editors.ecarter ? (
                        <div className="flex flex-wrap items-center gap-2">
                          <Input aria-label={`Motif ${item.original?.libelle || item.cle}`} value={item.motif || ''} placeholder="Motif" onChange={(event) => onChange(item.cle, (current) => ({ ...current, motif: event.target.value }))} />
                          <Button size="sm" onClick={() => onChange(item.cle, (current) => discardEntry(current, current.motif || 'Retirée de la fiche'))}>Retirer de la fiche</Button>
                        </div>
                      ) : null}
                      {editors.source ? (
                        <>
                          <p className="text-xs text-text-muted">Valeur d'origine : {originalValue(item)}</p>
                          <Detail item={item} />
                          <Provenance item={item} />
                        </>
                      ) : null}
                    </td>
                  </tr>
                ) : null}
              </Fragment>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function ConditionEditor({ item, onChange }) {
  const current = retainedConditions(item)
  const proposal = conditionProposal(item)
  const label = item.original?.libelle || item.cle
  return (
    <div className="grid gap-2">
      {current.length ? current.map((condition, index) => (
        <div key={`${label}-${index}`} className="grid gap-2 md:grid-cols-4">
          <Input aria-label={`Libellé de condition ${index + 1} ${label}`} value={condition.libelle || ''} placeholder="Condition" onChange={(event) => onChange(item.cle, (row) => updateConditions(row, retainedConditions(row).map((entry, position) => position === index ? { ...entry, libelle: event.target.value } : entry)))} />
          <Input aria-label={`Valeur de condition ${index + 1} ${label}`} value={condition.valeur ?? ''} placeholder="Valeur" onChange={(event) => onChange(item.cle, (row) => updateConditions(row, retainedConditions(row).map((entry, position) => position === index ? { ...entry, valeur: event.target.value } : entry)))} />
          <Input aria-label={`Unité de condition ${index + 1} ${label}`} value={condition.unite || ''} placeholder="Unité" onChange={(event) => onChange(item.cle, (row) => updateConditions(row, retainedConditions(row).map((entry, position) => position === index ? { ...entry, unite: event.target.value } : entry)))} />
          <Button size="sm" onClick={() => onChange(item.cle, (row) => updateConditions(row, retainedConditions(row).filter((_, position) => position !== index)))}>Retirer</Button>
        </div>
      )) : <p className="text-xs text-text-muted">Aucune condition enregistrée.</p>}
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" onClick={() => onChange(item.cle, (row) => updateConditions(row, [...retainedConditions(row), { libelle: '', valeur: '', unite: '' }]))}>Ajouter une condition</Button>
        {proposalPending(item) ? <Button size="sm" onClick={() => onChange(item.cle, (row) => updateConditions(row, proposal))}>Retenir la proposition</Button> : null}
      </div>
      {proposalPending(item) ? <p className="text-xs text-text-muted">Proposition à valider : {formatConditions(proposal)}. Le paramètre technique reste inchangé.</p> : null}
    </div>
  )
}

function Detail({ item }) {
  const original = item.original || {}
  const conditions = original.conditions || []
  return (
    <p className="mt-1 text-xs text-text-muted">
      {original.nature ? `${original.nature} · ` : ''}
      {original.methode || 'méthode non indiquée'}
      {original.norme ? ` · ${original.norme}` : ''}
      {original.page ? ` · page ${original.page}` : ''}
      {original.emplacement ? ` · ${original.emplacement}` : ''}
      {conditions.length ? ` · ${conditions.map((condition) => `${condition.libelle} ${condition.valeur} ${condition.unite || ''}`).join(', ')}` : ''}
    </p>
  )
}

function PivotTable({ table }) {
  return (
    <table className="w-full border-collapse text-sm">
      <thead>
        <tr className="border-b border-border text-left text-xs text-text-muted">
          <th className="py-1 pr-2 font-medium">{table.axis}</th>
          {table.measures.map((label) => <th key={label} className="py-1 pr-2 font-medium">{label}</th>)}
          {table.details ? <th className="py-1 pr-2 font-medium">Conditions</th> : null}
          {table.specification ? <th className="py-1 font-medium">Spécification</th> : null}
        </tr>
      </thead>
      <tbody>
        {table.rows.map((row) => (
          <tr key={row.key} className="border-b border-border">
            <td className="py-1 pr-2">{row.coord}</td>
            {table.measures.map((label) => <td key={label} className="py-1 pr-2">{row.measures[label] || ''}</td>)}
            {table.details ? <td className="py-1 pr-2">{row.details}</td> : null}
            {table.specification ? <td className="py-1">{row.specification}</td> : null}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function commercialName(contenu) {
  if (contenu?.identification && Object.prototype.hasOwnProperty.call(contenu.identification, 'designation_commerciale')) {
    return String(contenu.identification.designation_commerciale || '')
  }
  const extra = contenu?.identification_complementaire?.designation_commerciale
  if (extra && Object.prototype.hasOwnProperty.call(extra, 'valeur')) return String(extra.valeur || '')
  const hit = (contenu?.resultats || []).find((item) => /poste|client|designation commerciale/i.test(item?.original?.libelle || ''))
  return hit ? originalValue(hit) : ''
}

function BinderSeriesTable({ series, recycled = false }) {
  const points = series?.points || []
  const raw = [...new Set(points.map((point) => point?.original?.coordonnees?.liant).filter(Boolean))]
  const populated = raw.filter((binder) => points.some((point) => point?.original?.coordonnees?.liant === binder && originalValue(point) !== '' && originalValue(point) !== '—'))
  const visible = recycled ? raw : (populated.length ? populated : raw.slice(0, 1))
  const labels = visible.map((binder) => binderColumnLabel(binder, { recycled, populated: populated.length || (visible.length ? 1 : 0) }))
  const canonical = recycled ? ["Liant d'apport", "Liant issu des agrégats d'enrobés", 'Liant total'] : []
  const columns = [...labels]
  for (const label of canonical) {
    if (!columns.includes(label)) columns.push(label)
  }
  const characteristics = [...new Set(points.filter((point) => visible.includes(point?.original?.coordonnees?.liant)).map((point) => point?.original?.coordonnees?.caracteristique || point?.original?.libelle).filter(Boolean))]
  if (!columns.length || !characteristics.length) return null
  const valueAt = (label, characteristic) => {
    const source = visible.find((binder, index) => labels[index] === label)
    if (!source) return ''
    const point = points.find((item) => item?.original?.coordonnees?.liant === source && (item?.original?.coordonnees?.caracteristique || item?.original?.libelle) === characteristic)
    return point ? originalValue(point) : ''
  }
  return (
    <div className="mb-3 overflow-x-auto">
      <p className="mb-1 text-sm">{series?.original?.libelle}</p>
      <table className="w-full border-collapse text-sm">
        <thead>
          <tr className="border-b border-border text-left">
            <th className="py-1 pr-2 font-medium">Caractéristique</th>
            {columns.map((binder) => <th key={binder} className="py-1 pr-2 text-right font-medium">{binder}</th>)}
          </tr>
        </thead>
        <tbody>
          {characteristics.map((characteristic) => (
            <tr key={characteristic} className="border-b border-border">
              <td className="py-1 pr-2">{characteristic}</td>
              {columns.map((binder) => <td key={binder} className="py-1 pr-2 text-right">{valueAt(binder, characteristic)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function ConstituentTable({ rows }) {
  const percent = rows.every((row) => !row.unit || row.unit === '%')
  const extras = []
  for (const row of rows) {
    for (const key of Object.keys(row.features || {})) {
      if (!extras.includes(key)) extras.push(key)
    }
  }
  return (
    <table className="w-full border-collapse text-sm">
      <thead>
        <tr className="border-b border-border text-left text-xs text-text-muted">
          <th className="py-1 pr-2 text-left font-medium">Constituant</th>
          <th className="py-1 pr-2 text-left font-medium">Nature</th>
          <th className="py-1 pr-2 text-left font-medium">Provenance</th>
          <th className="py-1 pr-2 text-right font-medium">{percent ? 'Dosage (%)' : 'Dosage'}</th>
          {percent ? null : <th className="py-1 pr-2 text-left font-medium">Unité</th>}
          <th className="py-1 pr-2 text-left font-medium">Base</th>
          {extras.map((key) => <th key={key} className="py-1 font-medium">{key}</th>)}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.name} className="border-b border-border">
            <td className="py-1 pr-2">{row.name}</td>
            <td className="py-1 pr-2">{row.nature || ''}</td>
            <td className="py-1 pr-2">{row.origin || ''}</td>
            <td className="py-1 pr-2 text-right">{row.value}</td>
            {percent ? null : <td className="py-1 pr-2">{row.unit}</td>}
            <td className="py-1 pr-2">{row.calculated ? 'Calcul RaLab5' : (row.base || '')}</td>
            {extras.map((key) => <td key={key} className="py-1">{row.features?.[key] || ''}</td>)}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function BinderTable(props) {
  const grid = binderGrid(props.rows)
  if (!grid || props.editing) return <ResultTable {...props} />
  return (
    <table className="w-full border-collapse text-sm">
      <thead>
        <tr className="border-b border-border text-left text-xs text-text-muted">
          <th className="py-1 pr-2 font-medium">Caractéristique</th>
          {grid.columns.map((column) => <th key={column} className="py-1 pr-2 font-medium">{column}</th>)}
        </tr>
      </thead>
      <tbody>
        {grid.lines.map((line) => (
          <tr key={line.label} className="border-b border-border">
            <td className="py-1 pr-2">{line.label}{line.unit ? ` (${line.unit})` : ''}</td>
            {grid.columns.map((column) => <td key={column} className="py-1 pr-2">{line.cells[column] || ''}</td>)}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function MatrixTable({ table }) {
  const groups = table?.groupes?.length ? table.groupes : [table]
  return groups.map((group) => (
    <div key={group.titre || group.rowAxis || 'matrice'} className="mt-2 overflow-x-auto">
      {group.titre ? <p className="mb-1 text-xs text-text-muted">{group.titre}</p> : null}
      <table className="w-full text-sm">
        <thead>
          <tr>
            <th className="py-1 pr-2 text-left font-medium">{group.rowAxis || table.rowAxis}</th>
            {group.columns.map((column) => <th key={column || 'colonne'} className="py-1 pr-2 font-medium">{column}</th>)}
          </tr>
        </thead>
        <tbody>
          {group.rows.map((row) => (
            <tr key={row.label || 'ligne'} className="border-b border-border">
              <th className="py-1 pr-2 text-left font-medium">{row.label}</th>
              {group.columns.map((column) => <td key={column || 'colonne'} className="py-1 pr-2">{row.cells[column] || ''}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  ))
}

function CharacteristicTable({ table }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-sm">
        <thead>
          <tr className="border-b border-border text-left text-xs text-text-muted">
            {['Caractéristique', 'Symbole', 'Valeur spécifiée', 'Moyenne', 'Maximum', 'Minimum', 'Nombre de valeurs', 'Unité', 'Date de prélèvement', 'Contexte'].map((label) => (
              <th key={label} className="py-1 pr-2 font-medium">{label}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {table.rows.map((row) => (
            <tr key={row.symbole} className="border-b border-border">
              <td className="py-1 pr-2">{row.caracteristique}</td>
              <td className="py-1 pr-2">{row.symbole}</td>
              <td className="py-1 pr-2">{row.specifiee}</td>
              <td className="py-1 pr-2">{row.moyenne}</td>
              <td className="py-1 pr-2">{row.maximum}</td>
              <td className="py-1 pr-2">{row.minimum}</td>
              <td className="py-1 pr-2">{row.effectif}</td>
              <td className="py-1 pr-2">{row.unite}</td>
              <td className="py-1 pr-2">{row.date}</td>
              <td className="py-1 pr-2">{row.contexte}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function SeriesBlock({ series, characteristics = [], specified = [], showAbsent, editing = false, parameters, rowAction = {}, onToggleAction, granulometry = false, onChange, onValidate, onAddPoint, onRemovePoint, onReclassify, onChoosePrincipal }) {
  const points = (series.points || []).filter((item) => visibleRow(item, showAbsent))
  const axes = series.original?.axes || []
  const chart = granulometry ? granulometryLayout(series.points || [], axes[0]?.nom || 'tamis', series.courbe_principale || '') : null
  const pivot = chart ? null : seriesTable(series)
  const matrix = pivot ? null : matrixTable(series)
  const compact = characteristicTable(series, specified)
  const constituents = compositionTable(series, characteristics)
  const heading = referenceHeading([series.original, ...(series.points || [])])
  const seriesEditors = rowEditors(rowAction[series.cle])
  return (
    <div className="mt-3">
      <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-medium">{series.original?.libelle || series.original?.famille_serie}</p>
        {editing ? <p className="text-xs text-text-muted">Correction des valeurs extraites</p> : null}
      </div>
      {heading ? <p className="mb-1 text-xs text-text-muted">{heading}</p> : null}
      {seriesEditors.reclasser ? (
        <Select className="mb-2" aria-label={`Famille ${series.original?.libelle || series.cle}`} value={series.original?.famille_serie || 'autre'} onChange={(event) => onReclassify?.(series.cle, event.target.value)}>
          <option value="granulometrie">Granulométrie</option>
          <option value="composition">Constituants</option>
          <option value="pcg">PCG</option>
          <option value="ornierage">Orniérage</option>
          <option value="module">Module</option>
          <option value="fatigue">Fatigue</option>
          <option value="autre">Autre</option>
        </Select>
      ) : null}
      {chart ? (
        <GranulometryView
          layout={chart}
          caption={series.original?.libelle || 'Passants cumulés'}
          editing={editing}
          onChoosePrincipal={onChoosePrincipal}
          onChange={(cle, value) => onChange(cle, (current) => retainValue(current, value))}
        />
      ) : null}
      {pivot && !editing ? <PivotTable table={pivot} /> : null}
      {compact && !editing ? <CharacteristicTable table={compact} /> : null}
      {matrix && !compact && !chart && !editing ? <MatrixTable table={matrix} /> : null}
      {constituents && !editing ? <ConstituentTable rows={constituents} /> : null}
      {(chart || pivot || constituents || compact || (matrix && !chart)) && !editing ? null : (
      <table className="w-full table-fixed border-collapse text-sm">
        <thead>
          <tr className="border-b border-border text-left text-xs text-text-muted">
            {axes.map((axis) => <th key={axis.nom} className="py-1 pr-2 font-medium">{axis.nom}</th>)}
            <th className="w-[16%] py-1 pr-2 font-medium">Valeur</th>
            <th className="w-[10%] py-1 pr-2 font-medium">Unité</th>
            <th className="w-[14%] py-1 pr-2 font-medium">Statut</th>
            {editing ? <th className="w-[28%] py-1 font-medium">Actions</th> : null}
          </tr>
        </thead>
        <tbody>
          {points.map((point) => {
            const editors = rowEditors(rowAction[point.cle])
            const open = editors.modifier || editors.conditions || editors.ecarter || editors.source
            const suggestion = parameterSuggestion(point, parameters)
            return (
              <Fragment key={point.cle}>
                <tr className="border-b border-border align-middle">
                  {axes.map((axis) => (
                    <td key={axis.nom} className="truncate py-1 pr-2">{point.corrige?.coordonnees?.[axis.nom] ?? point.original?.coordonnees?.[axis.nom] ?? '—'}</td>
                  ))}
                  <td className="truncate py-1 pr-2">{retainedValue(point)}</td>
                  <td className="truncate py-1 pr-2">{point.original?.unite_originale || '—'}</td>
                  <td className="py-1 pr-2">
                    <span>{decisionText(point, suggestion)}</span>
                    {pageNumber(point.original?.page) ? <button type="button" className="ml-2 text-xs text-nge" onClick={() => onToggleAction(point.cle, 'source')}>Page {pageNumber(point.original.page)}</button> : null}
                    {editing ? <button type="button" className="ml-2 text-xs text-nge" onClick={() => onValidate([point])}>Vérifier</button> : null}
                  </td>
                  {editing ? (
                    <td className="py-1">
                      <RowActions cle={point.cle} active={rowAction[point.cle]} onToggle={onToggleAction} actions={[['modifier', 'Modifier'], ['conditions', 'Conditions'], ['ecarter', 'Écarter'], ['source', 'Consulter la source']]} />
                      {point.resolution === 'ecarte' ? <button type="button" className="ml-2 text-xs text-nge" onClick={() => onChange(point.cle, (current) => restoreEntry(current))}>Restaurer</button> : null}
                    </td>
                  ) : null}
                </tr>
                {open ? (
                  <tr className="border-b border-border">
                    <td colSpan={axes.length + 4} className="bg-[#f7f9fc] px-2 py-2">
                      {editors.modifier ? (
                        <div className="grid gap-2 md:grid-cols-2">
                          {axes.map((axis) => (
                            <Input
                              key={axis.nom}
                              aria-label={`${axis.nom} ${point.original?.libelle || point.cle}`}
                              value={point.corrige?.coordonnees?.[axis.nom] ?? point.original?.coordonnees?.[axis.nom] ?? ''}
                              placeholder={axis.nom}
                              onChange={(event) => onChange(point.cle, (current) => ({
                                ...current,
                                resolution: 'attente',
                                corrige: {
                                  ...(current.corrige || {}),
                                  coordonnees: { ...(current.original?.coordonnees || {}), ...(current.corrige?.coordonnees || {}), [axis.nom]: event.target.value },
                                },
                              }))}
                            />
                          ))}
                          <Input aria-label={`Valeur retenue ${point.original?.libelle || point.cle}`} value={point.corrige?.valeur ?? ''} placeholder={retainedValue(point)} onChange={(event) => onChange(point.cle, (current) => retainValue(current, event.target.value))} />
                        </div>
                      ) : null}
                      {editors.conditions ? <ConditionEditor item={point} onChange={onChange} /> : null}
                      {editors.ecarter ? (
                        <div className="flex flex-wrap items-center gap-2">
                          <Input aria-label={`Motif ${point.original?.libelle || point.cle}`} value={point.motif || ''} placeholder="Motif" onChange={(event) => onChange(point.cle, (current) => ({ ...current, motif: event.target.value }))} />
                          <Button size="sm" onClick={() => onRemovePoint?.(point.cle, point.motif || 'Point retiré')}>Confirmer l'écart</Button>
                        </div>
                      ) : null}
                      {editors.source ? (
                        <>
                          <p className="text-xs text-text-muted">Valeur d'origine : {originalValue(point)}</p>
                          {suggestion.code ? <p className="text-xs text-text-muted">Correspondance proposée : {suggestion.libelle}</p> : null}
                          <Detail item={point} />
                          <Provenance item={point} />
                        </>
                      ) : null}
                    </td>
                  </tr>
                ) : null}
              </Fragment>
            )
          })}
        </tbody>
      </table>
      )}
      {!chart && !points.length ? <p className="text-xs text-text-muted">Points absents masqués.</p> : null}
      {editing ? <QuickAdd title="Ajouter un point" withCoordinate onSubmit={(fields) => onAddPoint?.(fields)} /> : null}
    </div>
  )
}

function Provenance({ item }) {
  if (item?.origine_saisie !== 'manuelle') return null
  const when = item.saisie?.saisi_le ? new Date(item.saisie.saisi_le).toLocaleString('fr-FR') : ''
  return <p className="text-xs text-text-muted">Saisie manuelle{item.saisie?.auteur ? ` · ${item.saisie.auteur}` : ''}{when ? ` · ${when}` : ''}{item.saisie?.source ? ` · ${item.saisie.source}` : ''}</p>
}

function ParameterCreator({ label, onCreate }) {
  const [libelle, setLibelle] = useState(label)
  const [unite, setUnite] = useState('')
  return (
    <div className="mt-1 grid gap-1">
      <Input aria-label="Nouveau paramètre" value={libelle} onChange={(event) => setLibelle(event.target.value)} />
      <Input aria-label="Unité du nouveau paramètre" value={unite} placeholder="Unité" onChange={(event) => setUnite(event.target.value)} />
      <Button size="sm" onClick={() => libelle.trim() && onCreate(libelle.trim(), unite)}>Créer le paramètre</Button>
    </div>
  )
}

function QuickAdd({ title, onSubmit, withRole = false, withFamily = false, withGroup = false, withCoordinate = false }) {
  const [open, setOpen] = useState(false)
  const [libelle, setLibelle] = useState('')
  const [valeur, setValeur] = useState('')
  const [unite, setUnite] = useState('')
  const [source, setSource] = useState('')
  const [role, setRole] = useState('laboratoire_essais')
  const [famille, setFamille] = useState('granulometrie')
  const [groupe, setGroupe] = useState('')
  const [x, setX] = useState('')
  if (!open) return <Button className="mt-2" size="sm" onClick={() => setOpen(true)}>{title}</Button>
  return (
    <form className="mt-2 grid gap-2 md:grid-cols-2" onSubmit={(event) => {
      event.preventDefault()
      if (!libelle.trim()) return
      onSubmit({ libelle: libelle.trim(), valeur, unite, source, role, famille, groupe, x })
      setLibelle('')
      setValeur('')
      setUnite('')
      setSource('')
      setX('')
      setOpen(false)
    }}>
      <Input aria-label={`${title} libellé`} value={libelle} placeholder="Libellé" onChange={(event) => setLibelle(event.target.value)} />
      {withRole ? (
        <Select aria-label="Rôle" value={role} onChange={(event) => setRole(event.target.value)}>
          <option value="laboratoire_essais">Laboratoire d'essai</option>
          <option value="laboratoire_formulateur">Laboratoire formulateur</option>
          <option value="laboratoire_controle">Laboratoire de contrôle</option>
          <option value="laboratoire_emetteur">Laboratoire émetteur</option>
          <option value="fabricant">Fabricant</option>
          <option value="fournisseur">Fournisseur</option>
          <option value="emetteur">Organisation émettrice</option>
        </Select>
      ) : null}
      {withFamily ? (
        <Select aria-label="Famille de série" value={famille} onChange={(event) => setFamille(event.target.value)}>
          <option value="granulometrie">Granulométrie</option>
          <option value="composition">Constituants</option>
          <option value="pcg">PCG</option>
          <option value="ornierage">Orniérage</option>
          <option value="module">Module</option>
          <option value="fatigue">Fatigue</option>
          <option value="autre">Autre</option>
        </Select>
      ) : null}
      {withGroup ? (
        <Select aria-label="Groupe technique" value={groupe} onChange={(event) => setGroupe(event.target.value)}>
          <option value="">Caractéristiques du mélange</option>
          <option value="duriez">Duriez</option>
          <option value="itsr">ITSR</option>
          <option value="ornierage">Orniérage</option>
          <option value="pcg">PCG</option>
          <option value="module">Module</option>
          <option value="fatigue">Fatigue</option>
        </Select>
      ) : null}
      {withCoordinate ? <Input aria-label={`${title} abscisse`} value={x} placeholder="Abscisse" onChange={(event) => setX(event.target.value)} /> : null}
      <Input aria-label={`${title} valeur`} value={valeur} placeholder="Valeur" onChange={(event) => setValeur(event.target.value)} />
      <Input aria-label={`${title} unité`} value={unite} placeholder="Unité" onChange={(event) => setUnite(event.target.value)} />
      <Input aria-label={`${title} source`} value={source} placeholder="Source éventuelle" onChange={(event) => setSource(event.target.value)} />
      <Button size="sm" type="submit">Ajouter</Button>
      <Button size="sm" onClick={() => setOpen(false)}>Annuler</Button>
    </form>
  )
}



function ClassificationHint({ contenu, fileName, onRetain }) {
  const proposal = classificationProposal({
    designation: contenu?.produit?.nom || contenu?.identification?.designation || '',
    codification: (contenu?.resultats || []).find((item) => /codification/i.test(item?.original?.libelle || ''))?.original?.valeur_texte || '',
    fileName,
    manual: contenu?.famille,
  })
  if (!proposal.motif) return null
  return (
    <>
      <p className="mt-2 text-xs text-text-muted">
        {proposal.motif}
        {proposal.certaine && !proposal.retenue ? ` Proposition ${proposal.famille} / ${proposal.categorie}.` : ''}
      </p>
      {proposal.certaine && !proposal.retenue && onRetain ? <Button size="sm" type="button" className="mt-2" onClick={() => onRetain(proposal)}>Retenir cette proposition</Button> : null}
    </>
  )
}

function EngagementLine({ contenu, readOnly = false, editing = false, onEdit, onValidate, onCancel, onChange }) {
  const today = new Date().toISOString().slice(0, 10)
  const status = engagementStatus(contenu, { today })
  const validite = contenu?.validite || {}
  return (
    <div className="rounded border border-[#dbe1ea] bg-white px-3 py-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm">{status.echeance || status.etat !== 'non_renseignee' ? `${status.libelle}${status.echeance?.texte ? ` · ${status.echeance.texte}` : ''}. La fiche reste consultable.` : 'Validité non renseignée. Une période de prélèvement ou de fabrication n’est pas une validité.'}</p>
        {readOnly ? null : editing ? (
          <div className="flex flex-wrap gap-2">
            <Button size="sm" type="button" variant="primary" onClick={onValidate}>Valider</Button>
            <Button size="sm" type="button" onClick={onCancel}>Annuler</Button>
          </div>
        ) : <Button size="sm" type="button" onClick={onEdit}>Modifier la validité</Button>}
      </div>
      {editing ? (
        <div className="mt-2 grid gap-2 sm:grid-cols-2">
          <Input aria-label="Début de validité" type="date" value={validite.debut || status.echeance?.debut || ''} onChange={(event) => onChange({ ...validite, debut: event.target.value, fin: validite.fin || status.echeance?.fin || '' })} />
          <Input aria-label="Fin de validité" type="date" value={validite.fin || status.echeance?.fin || ''} onChange={(event) => onChange({ ...validite, debut: validite.debut || status.echeance?.debut || '', fin: event.target.value })} />
        </div>
      ) : null}
    </div>
  )
}

function divergenceTone(etat) {
  if (etat === 'resolue') return 'border-emerald-200 bg-emerald-50 text-emerald-800'
  if (etat === 'acceptee') return 'border-[#dbe1ea] bg-[#f4f7fb] text-[#003170]'
  if (etat === 'ignoree') return 'border-border bg-bg text-text-muted'
  return 'border-[#8a6a2f] bg-[#fff8e8] text-[#8a6a2f]'
}

function decisionSelected(item, decision, valeur = '') {
  if (!item.decision) return false
  if (item.decision.decision !== decision) return false
  if (decision === 'retenir') return String(item.decision.valeur_retenue || '') === String(valeur)
  return true
}

function DivergenceCard({ contenu, readOnly, author, onChange }) {
  const records = divergenceRecords(contenu)
  if (!records.length) return null
  function decide(record, etat, decision, valeur = '') {
    const comment = document.getElementById(`divergence-${record.cle}`)?.value || ''
    onChange((current) => recordDivergenceDecision(current, {
      cle: record.cle,
      etat,
      decision,
      commentaire: comment,
      valeur,
      auteur: author,
      quand: new Date().toISOString(),
    }))
  }
  return (
    <SectionCard title="Divergences documentaires">
      <p className="text-xs text-text-muted">Ignorer une divergence ne confirme pas la conformité technique, sanitaire ou environnementale.</p>
      {records.map((item) => (
        <details key={item.cle} className="mt-2 rounded border border-border p-2 text-sm" open={item.etat === 'a_traiter'}>
          <summary className="flex cursor-pointer flex-wrap items-center gap-2">
            <span className="font-medium">{item.sujet || 'Divergence'}</span>
            <span className={`rounded-full border px-2 py-0.5 text-xs ${divergenceTone(item.etat)}`}>{divergenceStateLabel(item)}</span>
            {item.decision?.valeur_retenue ? <span className="text-xs text-[#003170]">Valeur retenue : {item.decision.valeur_retenue}</span> : null}
          </summary>
          {item.detail ? <p className="mt-2">{item.detail}</p> : null}
          {item.valeurs?.length ? <p>Valeurs : {item.valeurs.join(' · ')}</p> : null}
          <p className="text-xs text-text-muted">
            {[item.page ? `page ${item.page}` : '', item.emplacement || '', item.provenance || ''].filter(Boolean).join(' · ') || 'Provenance non indiquée'}
            {` · ${item.nature === 'precision' ? 'Différence de précision' : item.nature === 'observation' ? 'Observation documentaire' : 'Contradiction'}`}
          </p>
          {item.decision?.auteur ? <p className="text-xs text-text-muted">{item.decision.auteur} · {item.decision.date || ''}</p> : null}
          {item.decision?.commentaire ? <p className="text-xs text-text-muted">{item.decision.commentaire}</p> : null}
          {readOnly ? null : (
            <div className="mt-2 flex flex-col gap-2">
              <Input id={`divergence-${item.cle}`} aria-label={`Commentaire ${item.sujet || 'divergence'}`} placeholder="Commentaire, facultatif" defaultValue={item.decision?.commentaire || ''} />
              <div className="flex flex-wrap gap-2">
                {(item.valeurs || []).map((value) => (
                  <Button key={value} size="sm" type="button" variant={decisionSelected(item, 'retenir', value) ? 'primary' : 'secondary'} onClick={() => decide(item, 'resolue', 'retenir', value)}>Retenir {value}</Button>
                ))}
                <Button size="sm" type="button" variant={decisionSelected(item, 'corriger') ? 'primary' : 'secondary'} onClick={() => decide(item, 'resolue', 'corriger')}>Corriger manuellement</Button>
                <Button size="sm" type="button" variant={decisionSelected(item, 'conserver') ? 'primary' : 'secondary'} onClick={() => decide(item, 'resolue', 'conserver')}>Conserver les valeurs</Button>
                <Button size="sm" type="button" variant={decisionSelected(item, 'accepter') ? 'primary' : 'secondary'} onClick={() => decide(item, 'acceptee', 'accepter')}>Accepter</Button>
                <Button size="sm" type="button" variant={decisionSelected(item, 'ignorer') ? 'primary' : 'secondary'} onClick={() => decide(item, 'ignoree', 'ignorer')}>Ignorer</Button>
              </div>
            </div>
          )}
        </details>
      ))}
    </SectionCard>
  )
}
