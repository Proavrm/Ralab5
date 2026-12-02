import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import { SectionCard } from '@/components/layout/FicheLayout'
import { useAuth } from '@/hooks/useAuth'
import { useFtpAccess } from '@/lib/ftp/access'
import {
  addActor,
  addConstituent,
  addManualResult,
  addSeries,
  addSeriesPoint,
  cancelReclassify,
  conditionProposal,
  formatConditions,
  decisionText,
  discardEntry,
  granulometryLayout,
  groupSheet,
  originalValue,
  parameterSuggestion,
  pendingLabels,
  proposalPending,
  reclassify,
  removeSeriesPoint,
  restoreEntry,
  retainValue,
  retainedConditions,
  rowEditors,
  retainedValue,
  sourceReport,
  validateRow,
  updateConditions,
  validateSeriesPoint,
  valueNature,
  visibleRow,
} from '@/lib/ftp/verificationSheet'
import { catalogueContradictions, catalogueSuggestions, contradictionMessage } from '@/lib/ftp/catalogueDeposit'
import { ftpDocumentApi } from '@/services/api'
import FtpComplementPanel from '@/components/ftp/FtpComplementPanel'
import GranulometryView from '@/components/ftp/GranulometryView'

const STATUS_LABEL = {
  a_verifier: 'À vérifier',
  valide: 'Validé',
  ecarte: 'Écarté',
}

const ROLE_LABEL = {
  laboratoire_essais: "Laboratoire d'essai",
  laboratoire_formulateur: 'Laboratoire formulateur',
  laboratoire_controle: 'Laboratoire de contrôle',
  laboratoire_emetteur: 'Laboratoire émetteur',
  fabricant: 'Fabricant',
  fournisseur: 'Fournisseur',
  emetteur: 'Organisation émettrice',
  site: 'Site',
}

const DECISION_LABEL = {
  attente: 'En attente',
  retrouver: 'Retrouver',
  creer: 'Créer',
  ecarter: 'Écarter',
}

const PRODUCT_ACTION = {
  creer: 'Créer le produit',
  rattacher: 'Rattacher',
}

const LINE_ACTIONS = [
  ['modifier', 'Modifier'],
  ['conditions', 'Conditions'],
  ['reclasser', 'Reclasser'],
  ['ecarter', 'Écarter'],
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

export default function FtpVerificationPanel({ dossier, families = [], parameters = [], organisations = [], sites = [], catalogueContext = null, onOpenProduct, onReturn, onPublished }) {
  const access = useFtpAccess()
  const { user } = useAuth()
  const author = user?.email || ''
  const revisionId = dossier?.revision?.id
  const [state, setState] = useState(null)
  const [contenu, setContenu] = useState(null)
  const [extractionId, setExtractionId] = useState(null)
  const [pdfUrl, setPdfUrl] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [showAbsent, setShowAbsent] = useState(false)
  const [editing, setEditing] = useState('')
  const [showPending, setShowPending] = useState(false)
  const [rowAction, setRowAction] = useState({})
  const [pdfWidth, setPdfWidth] = useState(760)
  const [zoom, setZoom] = useState(1)
  const [enlarged, setEnlarged] = useState(false)
  const [productQuery, setProductQuery] = useState('')
  const [products, setProducts] = useState([])
  const [publishedProduct, setPublishedProduct] = useState(null)
  const [catalogue, setCatalogue] = useState(parameters)
  const suggestionApplied = useRef(false)
  const manual = contenu?.origine === 'manuelle' || Number(dossier?.revision?.taille_octets || 0) === 0

  useEffect(() => {
    setCatalogue(parameters)
  }, [parameters])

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
    if (!revisionId) return undefined
    let cancelled = false
    setBusy(true)
    ftpDocumentApi.verification(revisionId, extractionId).then((loaded) => {
      if (cancelled) return
      setState(loaded)
      setContenu(loaded.contenu)
      setExtractionId(loaded.extraction?.extraction_id || null)
      setPublishedProduct(loaded.publie ? loaded.produit_id : null)
      setError('')
    }).catch((reason) => {
      if (!cancelled) setError(reason?.message || 'La vérification est indisponible.')
    }).finally(() => {
      if (!cancelled) setBusy(false)
    })
    return () => { cancelled = true }
  }, [revisionId, extractionId])

  useEffect(() => {
    suggestionApplied.current = false
  }, [revisionId])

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
  const sheet = useMemo(() => groupSheet(contenu || {}), [contenu])
  const pending = useMemo(() => pendingLabels(contenu || {}), [contenu])
  const sources = useMemo(() => sourceReport(contenu || {}, parameters), [contenu, parameters])
  const productMatches = products.filter((item) => String(item.nom || '').toLowerCase().includes(productQuery.trim().toLowerCase())).slice(0, 6)

  function patch(recipe) {
    setContenu((current) => recipe({ ...current }))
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
      resultats: (current.resultats || []).map((item) => (keys.has(item.cle) ? validateRow(item, catalogue) : item)),
      series: (current.series || []).map((series) => ({
        ...series,
        points: (series.points || []).map((point) => (keys.has(point.cle) ? validateSeriesPoint(point, series.original?.famille_serie) : point)),
      })),
    }))
  }

  function toggleAction(cle, action) {
    setRowAction((current) => ({ ...current, [cle]: current[cle] === action ? '' : action }))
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
    setBusy(true)
    setError('')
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
    }
  }

  async function save() {
    setBusy(true)
    setError('')
    try {
      const saved = await ftpDocumentApi.saveVerification(revisionId, {
        extraction_id: state.extraction.extraction_id,
        contenu,
      })
      setState(saved)
      setContenu(saved.contenu)
      setMessage('Brouillon enregistré.')
    } catch (reason) {
      setError(reason?.message || 'Le brouillon n’a pas été enregistré.')
    } finally {
      setBusy(false)
    }
  }

  async function publish() {
    setBusy(true)
    setError('')
    try {
      const saved = await ftpDocumentApi.saveVerification(revisionId, {
        extraction_id: state.extraction.extraction_id,
        contenu,
      })
      setState(saved)
      setContenu(saved.contenu)
      const published = await ftpDocumentApi.publishVerification(revisionId, saved.extraction.extraction_id)
      setPublishedProduct(published.produit_id)
      setState((current) => ({ ...(current || saved), publie: true, produit_id: published.produit_id }))
      if (catalogueContext) {
        const issues = catalogueContradictions(contenu, catalogueContext, families)
        const attach = issues.length
          ? window.confirm(contradictionMessage(issues, catalogueContext.code))
          : true
        setMessage(attach
          ? 'La fiche a été publiée. Rattachement à la référence du catalogue.'
          : 'La fiche a été publiée. Elle n’est pas rattachée à la référence du catalogue.')
        await onPublished?.({ produitId: published.produit_id, attach })
        return
      }
      setMessage('La fiche a été publiée.')
    } catch (reason) {
      setError(reason?.message || 'La publication a été refusée.')
    } finally {
      setBusy(false)
    }
  }

  if (!contenu) {
    return <p className="text-sm text-text-muted">{busy ? 'Ouverture de l’extraction enregistrée.' : error}</p>
  }

  const document = contenu.produits?.[0] || {}
  const formulation = (contenu.formulations || [])[0] || null

  return (
    <div className="flex flex-col gap-3 xl:flex-row xl:items-start">
      <div className="min-w-0 flex-1 flex flex-col gap-3">
        <div className="sticky top-0 z-20 flex flex-wrap items-center gap-2 rounded-[18px] border border-[#dbe1ea] bg-white/95 px-3 py-2 shadow-[0_6px_22px_rgba(0,49,112,0.06)]">
          <Button size="sm" disabled={!access.canUpdate || busy} onClick={save}>Enregistrer le brouillon</Button>
          <Button size="sm" disabled={busy} onClick={recalculate}>Recalculer les correspondances</Button>
          <Button size="sm" onClick={() => setShowPending((value) => !value)}>
            Afficher les informations restant à vérifier ({pending.length})
          </Button>
          {publishedProduct ? (
            <>
              <Button size="sm" variant="primary" onClick={() => onOpenProduct?.(publishedProduct)}>Consulter la fiche publiée</Button>
              <Button size="sm" onClick={() => onReturn?.()}>Retour au référentiel</Button>
            </>
          ) : (
            <Button size="sm" variant="primary" disabled={!access.canValidate || busy || !state?.brouillon} onClick={publish}>Publier la fiche</Button>
          )}
          <Button size="sm" onClick={() => setShowAbsent((value) => !value)}>
            {showAbsent ? 'Masquer les valeurs absentes' : 'Afficher les valeurs absentes'}
          </Button>
        </div>
        <div>
          <h2 className="text-base font-medium">{dossier?.revision?.nom_original}</h2>
          <p className="text-xs text-text-muted">Révision {dossier?.revision?.numero} · extraction {state?.extraction?.statut}. La publication reste explicite.</p>
          {catalogueContext ? (
            <p className="text-xs text-text-muted">
              Contexte du catalogue, distinct du document
              {catalogueContext.code ? ` · code ${catalogueContext.code}` : ''}
              {catalogueContext.site ? ` · ${catalogueContext.site}` : ''}
              {catalogueContext.organisation ? ` · ${catalogueContext.organisation}` : ''}
              {catalogueContext.famille ? ` · ${catalogueContext.famille}` : ''}
              {catalogueContext.categorie ? ` · ${catalogueContext.categorie}` : ''}.
              Le numéro de FTP vient du document publié.
            </p>
          ) : null}
        </div>
        {state?.extractions?.length > 1 ? (
          <Select aria-label="Extraction" value={String(extractionId || '')} onChange={(event) => setExtractionId(Number(event.target.value))}>
            {state.extractions.map((item) => <option key={item.id} value={item.id}>Extraction {item.id} · {item.statut}</option>)}
          </Select>
        ) : null}
        {error ? <p className="whitespace-pre-line text-sm text-red-700">{error}</p> : null}
        {message ? <p className="text-sm">{message}</p> : null}
        {showPending ? (
          <SectionCard title="Informations restant à vérifier">
            {pending.length ? pending.map((label, index) => <p key={`${label}-${index}`} className="text-sm">{label}</p>) : <p className="text-sm text-text-muted">Aucune information en attente.</p>}
          </SectionCard>
        ) : null}

        <SectionCard title="Identification documentaire">
          <SectionEdit id="documentaire" editing={editing} setEditing={setEditing} />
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
          <dl className="grid grid-cols-[7.5rem_minmax(0,1fr)] gap-x-3 gap-y-1 text-sm">
            <dt className="text-text-muted">Désignation</dt>
            <dd className="truncate">{contenu.produit?.nom || '—'}</dd>
            <dt className="text-text-muted">Référence</dt>
            <dd className="truncate">{document.reference || contenu.identification?.reference || '—'}</dd>
            <dt className="text-text-muted">Origine</dt>
            <dd>{originLabel(contenu.produit)}</dd>
            <dt className="text-text-muted">Décision</dt>
            <dd>{PRODUCT_ACTION[contenu.produit?.action] || 'À décider'}</dd>
          </dl>
          <div className="mt-2"><RowActions cle="produit" active={rowAction.produit} onToggle={toggleAction} actions={[['modifier', 'Modifier']]} /></div>
          {rowEditors(rowAction.produit).modifier ? (
            <div className="mt-2 grid gap-2">
              <Input aria-label="Désignation" value={contenu.produit?.nom || ''} onChange={(event) => patch((current) => ({ ...current, produit: { ...current.produit, nom: event.target.value } }))} />
              <Select aria-label="Origine recyclée" value={originChoice(contenu.produit)} onChange={(event) => patch((current) => ({
                ...current,
                produit: {
                  ...current.produit,
                  origine_statut: event.target.value === 'inconnue' ? 'inconnue' : 'indiquee',
                  origine_recyclee: event.target.value === 'recyclee' ? true : event.target.value === 'non' ? false : null,
                },
              }))}>
                <option value="inconnue">Non indiquée</option>
                <option value="recyclee">Recyclée</option>
                <option value="non">Non recyclée</option>
              </Select>
              <Select aria-label="Rattachement du produit" value={contenu.produit?.action || ''} onChange={(event) => patch((current) => ({ ...current, produit: { ...current.produit, action: event.target.value, produit_id: event.target.value === 'creer' ? null : current.produit?.produit_id } }))}>
                <option value="">Produit à décider</option>
                <option value="creer">Créer le produit</option>
                <option value="rattacher">Rattacher à un produit existant</option>
              </Select>
              {contenu.produit?.action === 'rattacher' ? (
                <div>
                  <Input aria-label="Rechercher un produit" value={productQuery} placeholder="Rechercher un produit existant" onChange={(event) => setProductQuery(event.target.value)} />
                  <div className="mt-2 flex flex-col gap-1">
                    {productMatches.map((item) => (
                      <button key={item.id} type="button" className="text-left text-sm text-nge" onClick={() => patch((current) => ({ ...current, produit: { ...current.produit, action: 'rattacher', produit_id: item.id, nom: item.nom } }))}>
                        {item.nom}{contenu.produit?.produit_id === item.id ? ' · retenu' : ''}
                      </button>
                    ))}
                    {productQuery && !productMatches.length ? <p className="text-xs text-text-muted">Aucun produit publié ne correspond.</p> : null}
                  </div>
                </div>
              ) : null}
            </div>
          ) : null}
        </SectionCard>

        <SectionCard title="Classification">
          <dl className="grid grid-cols-[7.5rem_minmax(0,1fr)] gap-x-3 gap-y-1 text-sm">
            <dt className="text-text-muted">Extrait</dt>
            <dd className="truncate">{contenu.famille?.extrait || '—'}{document.categorie ? ` · ${document.categorie}` : ''}</dd>
            <dt className="text-text-muted">Famille</dt>
            <dd className="truncate">{families.find((item) => item.code === contenu.famille?.famille_code)?.libelle || '—'}</dd>
            <dt className="text-text-muted">Catégorie</dt>
            <dd className="truncate">{categories.find((item) => item.code === contenu.famille?.categorie_code)?.libelle || '—'}</dd>
            <dt className="text-text-muted">Statut</dt>
            <dd>{contenu.famille?.statut === 'valide' ? 'Retenue' : 'À valider'}</dd>
          </dl>
          <div className="mt-2"><RowActions cle="classification" active={rowAction.classification} onToggle={toggleAction} actions={[['modifier', 'Modifier']]} /></div>
          {rowEditors(rowAction.classification).modifier ? (
            <div className="mt-2 grid gap-2">
              <Select aria-label="Famille validée" value={contenu.famille?.famille_code || ''} onChange={(event) => patch((current) => ({ ...current, famille: { ...current.famille, famille_code: event.target.value, categorie_code: '', statut: 'attente' } }))}>
                <option value="">Famille</option>
                {families.map((item) => <option key={item.code} value={item.code}>{item.libelle}</option>)}
              </Select>
              <Select aria-label="Catégorie validée" value={contenu.famille?.categorie_code || ''} onChange={(event) => patch((current) => ({ ...current, famille: { ...current.famille, categorie_code: event.target.value, statut: event.target.value ? 'valide' : 'attente' } }))}>
                <option value="">Catégorie</option>
                {categories.map((item) => <option key={item.code} value={item.code}>{item.libelle}</option>)}
              </Select>
            </div>
          ) : null}
        </SectionCard>
        </div>

        <SectionCard title="Organisations et laboratoires">
          <SectionEdit id="acteurs" editing={editing} setEditing={setEditing} />
          <table className="w-full table-fixed text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs text-text-muted">
                <th className="w-[22%] py-1 pr-2 font-medium">Rôle</th>
                <th className="w-[34%] py-1 pr-2 font-medium">Nom</th>
                <th className="w-[18%] py-1 pr-2 font-medium">Décision</th>
                <th className="py-1 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody>
              {(contenu.acteurs || []).map((actor, index) => {
                if (!actor.nom) return null
                const cle = actor.cle || `acteur-${index}`
                const editors = rowEditors(rowAction[cle])
                const open = editors.modifier || editors.reclasser || editors.ecarter || editors.source
                return (
                  <Fragment key={cle}>
                    <tr className="border-b border-border align-middle">
                      <td className="truncate py-1 pr-2">{ROLE_LABEL[actor.role] || actor.role}</td>
                      <td className="truncate py-1 pr-2">{actor.nom}</td>
                      <td className="truncate py-1 pr-2">{DECISION_LABEL[actor.action || 'attente'] || actor.action}</td>
                      <td className="py-1">{editing === 'acteurs' ? <RowActions cle={cle} active={rowAction[cle]} onToggle={toggleAction} /> : DECISION_LABEL[actor.action || 'attente']}</td>
                    </tr>
                    {open ? (
                      <tr className="border-b border-border">
                        <td colSpan={4} className="bg-[#f7f9fc] px-2 py-2">
                          {editors.modifier ? (
                            <Select aria-label={`Décision ${actor.nom}`} value={actor.action || 'attente'} onChange={(event) => patch((current) => ({ ...current, acteurs: current.acteurs.map((item, position) => (position === index ? { ...item, action: event.target.value } : item)) }))}>
                              <option value="attente">En attente</option>
                              <option value="retrouver">Retrouver</option>
                              <option value="creer">Créer après vérification</option>
                              <option value="ecarter">Écarter</option>
                            </Select>
                          ) : null}
                          {editors.reclasser ? (
                            <Select aria-label={`Rôle ${actor.nom}`} value={actor.role || ''} onChange={(event) => patch((current) => ({ ...current, acteurs: current.acteurs.map((item, position) => (position === index ? { ...item, role: event.target.value } : item)) }))}>
                              {Object.entries(ROLE_LABEL).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                            </Select>
                          ) : null}
                          {editors.ecarter ? <Button size="sm" onClick={() => patch((current) => ({ ...current, acteurs: current.acteurs.map((item, position) => (position === index ? { ...item, action: 'ecarter' } : item)) }))}>Confirmer l'écart</Button> : null}
                          {editors.source ? <Provenance item={actor} /> : null}
                        </td>
                      </tr>
                    ) : null}
                  </Fragment>
                )
              })}
            </tbody>
          </table>
          {editing === 'acteurs' ? <QuickAdd title="Ajouter une organisation ou un laboratoire" withRole onSubmit={(fields) => patch((current) => addActor(current, { ...fields, author, nom: fields.libelle }))} /> : null}
        </SectionCard>

        <FtpComplementPanel contenu={contenu} patch={patch} author={author} organisations={organisations} sites={sites} />

        {formulation || sheet.formulation?.length || sheet.binderIdentity?.length ? (
          <SectionCard title="Formulation">
            {formulation ? <p className="text-sm">{formulation.designation}</p> : null}
            {formulation?.laboratoire_formulateur ? <p className="text-sm text-text-muted">Laboratoire formulateur : {formulation.laboratoire_formulateur}</p> : null}
            {sheet.formulation?.length ? <p className="text-sm">Niveau de formulation : {sheet.formulation.map((item) => item.original?.libelle).join(' · ')}</p> : null}
            {sheet.binderIdentity?.length ? <p className="text-sm">Liant : {sheet.binderIdentity.map((item) => item.original?.libelle).join(' · ')}</p> : null}
          </SectionCard>
        ) : null}

        {sheet.constituents.length || sheet.fractions?.length || editing === 'constituants' ? (
          <SectionCard title="Composition et constituants">
            <SectionEdit id="constituants" editing={editing} setEditing={setEditing} />
            {sheet.constituents.map((series) => (
              <SeriesBlock key={series.cle} series={series} showAbsent={showAbsent} editing={editing === 'constituants'} parameters={catalogue} rowAction={rowAction} onToggleAction={toggleAction} onReclassify={reclassifySeries} onChange={updateCle} onValidate={validateKeys} onAddPoint={(fields) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? addSeriesPoint(item, { ...fields, author, x: fields.libelle }) : item) }))} onRemovePoint={(cle, motif) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? removeSeriesPoint(item, cle, motif) : item) }))} />
            ))}
            {(sheet.fractions || []).map((series) => (
              <SeriesBlock key={series.cle} series={series} showAbsent={showAbsent} editing={editing === 'constituants'} parameters={catalogue} rowAction={rowAction} onToggleAction={toggleAction} onReclassify={reclassifySeries} onChange={updateCle} onValidate={validateKeys} />
            ))}
            {editing === 'constituants' ? <QuickAdd title="Ajouter un constituant" onSubmit={(fields) => patch((current) => addConstituent(current, { ...fields, author }))} /> : null}
          </SectionCard>
        ) : null}

        {(sheet.autres || []).length ? (
          <SectionCard title="Autres séries">
            {(sheet.autres || []).map((series) => (
              <SeriesBlock key={series.cle} series={series} showAbsent={showAbsent} editing={editing === 'autres'} parameters={catalogue} rowAction={rowAction} onToggleAction={toggleAction} onReclassify={reclassifySeries} onChange={updateCle} onValidate={validateKeys} />
            ))}
            <SectionEdit id="autres" editing={editing} setEditing={setEditing} />
          </SectionCard>
        ) : null}

        {sheet.composition.length || editing === 'granulometrie' ? (
          <SectionCard title="Granulométrie">
            <SectionEdit id="granulometrie" editing={editing} setEditing={setEditing} />
            {sheet.composition.map((series) => (
              <SeriesBlock key={series.cle} series={series} showAbsent={showAbsent} editing={editing === 'granulometrie'} parameters={catalogue} rowAction={rowAction} onToggleAction={toggleAction} onReclassify={reclassifySeries} granulometry onChange={updateCle} onValidate={validateKeys} onChoosePrincipal={(column) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? { ...item, courbe_principale: column } : item) }))} onAddPoint={(fields) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? addSeriesPoint(item, { ...fields, author }) : item) }))} onRemovePoint={(cle, motif) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? removeSeriesPoint(item, cle, motif) : item) }))} />
            ))}
          </SectionCard>
        ) : null}

        {sheet.binder?.length || editing === 'liant' ? (
          <SectionCard title="Caractéristiques du liant">
            <SectionEdit id="liant" editing={editing} setEditing={setEditing} />
            <ResultTable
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

        {sheet.mixture.length || editing === 'melange' ? (
          <SectionCard title={contenu.famille?.famille_code && contenu.famille.famille_code !== 'bitumineux' && !sheet.binder?.length ? 'Caractéristiques' : 'Caractéristiques du mélange'}>
            <SectionEdit id="melange" editing={editing} setEditing={setEditing} />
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
            {editing === 'melange' ? <QuickAdd title="Ajouter une caractéristique technique" onSubmit={(fields) => addResult({ ...fields, section: 'melange', nature: 'mesure' })} /> : null}
          </SectionCard>
        ) : null}

        {sheet.performances.filter((group) => groupHasVisible(group, showAbsent)).map((group) => (
          <SectionCard key={group.id} title={group.label}>
            <SectionEdit id={group.id} editing={editing} setEditing={setEditing} />
            <ResultTable
              rows={[...(group.applicability || []), ...group.conditions, ...group.rows].filter((item) => visibleRow(item, showAbsent))}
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
            {group.series.filter((series) => (series.points || []).some((point) => visibleRow(point, showAbsent)) || editing === group.id).map((series) => (
              <SeriesBlock key={series.cle} series={series} showAbsent={showAbsent} editing={editing === group.id} parameters={catalogue} rowAction={rowAction} onToggleAction={toggleAction} onReclassify={reclassifySeries} onChange={updateCle} onValidate={validateKeys} onAddPoint={(fields) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? addSeriesPoint(item, { ...fields, author }) : item) }))} onRemovePoint={(cle, motif) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? removeSeriesPoint(item, cle, motif) : item) }))} />
            ))}
          </SectionCard>
        ))}
        {mentionedGroups(sheet).length && !showAbsent ? (
          <details className="rounded-[18px] border border-[#dbe1ea] bg-white px-3 py-2">
            <summary className="cursor-pointer text-sm">Essais mentionnés mais non renseignés ({mentionedGroups(sheet).length})</summary>
            {mentionedGroups(sheet).map((group) => <p key={group.id} className="mt-1 text-sm text-text-muted">{group.label}</p>)}
          </details>
        ) : null}
        {editing === 'completer' ? (
          <SectionCard title="Compléter la fiche">
            <QuickAdd title="Ajouter une série de résultats" withFamily onSubmit={(fields) => patch((current) => addSeries(current, { ...fields, author, famille: fields.famille }))} />
            <QuickAdd title="Ajouter une condition d'essai" withGroup onSubmit={(fields) => addResult({ ...fields, section: 'condition', nature: 'information', groupe: fields.groupe })} />
            <QuickAdd title="Ajouter une mesure" withGroup onSubmit={(fields) => addResult({ ...fields, section: fields.groupe || 'melange', nature: 'mesure' })} />
            <QuickAdd title="Ajouter une exigence" withGroup onSubmit={(fields) => addResult({ ...fields, section: fields.groupe || 'melange', nature: 'exigence' })} />
          </SectionCard>
        ) : <Button size="sm" onClick={() => setEditing('completer')}>Compléter la fiche</Button>}

        {(contenu.domaines_emploi || []).length ? (
          <SectionCard title="Domaine d'emploi">
            {(contenu.domaines_emploi || []).map((item) => <p key={item} className="text-sm">{item}</p>)}
          </SectionCard>
        ) : null}

        <SectionCard title="Sources et contradictions">
          <p className="text-sm">{sources.bloquants.length ? `Bilan bloquant : ${sources.bloquants.join(' · ')}.` : 'Aucun problème bloquant dans le bilan actuel.'}</p>
          <p className="mt-2 text-xs font-medium text-[#003170]">Correspondances restant à résoudre</p>
          {sources.correspondances.length ? sources.correspondances.map((label) => <p key={label} className="text-sm">{label}</p>) : <p className="text-sm text-text-muted">Aucune correspondance active.</p>}
          <p className="mt-2 text-xs font-medium text-[#003170]">Contradictions techniques</p>
          {sources.contradictions.length ? sources.contradictions.map((item) => <p key={item.sujet} className="text-sm">{item.sujet} — {item.detail}</p>) : <p className="text-sm text-text-muted">Aucune contradiction technique.</p>}
          <p className="mt-2 text-xs font-medium text-[#003170]">Informations absentes</p>
          <p className="text-sm text-text-muted">{sources.absentes.length ? `${sources.absentes.length} valeur(s) absente(s) ou inconnue(s). Elles ne bloquent pas la publication.` : 'Aucune valeur absente.'}</p>
          <p className="mt-2 text-xs font-medium text-[#003170]">Avertissements historiques</p>
          <p className="text-sm text-text-muted">{sources.historiquesConserves} avertissement(s) conservé(s), dont {sources.historiquesRetires} ne sont plus actifs.</p>
          {sources.historiques.map((item) => <p key={item.message} className="text-sm text-text-muted">{item.message}{item.count > 1 ? ` · ${item.count} occurrences` : ''}</p>)}
        </SectionCard>
      </div>
      {manual ? null : <PdfPane url={pdfUrl} width={pdfWidth} zoom={zoom} enlarged={enlarged} onWidth={setPdfWidth} onZoom={setZoom} onEnlarge={() => setEnlarged((value) => !value)} />}
    </div>
  )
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

function SectionEdit({ id, editing, setEditing }) {
  const open = editing === id
  return <div className="mb-2 flex justify-end"><Button size="sm" onClick={() => setEditing(open ? '' : id)}>{open ? 'Terminer' : 'Modifier la section'}</Button></div>
}

function groupHasVisible(group, showAbsent) {
  return group.rows.some((item) => visibleRow(item, showAbsent))
    || group.conditions.some((item) => visibleRow(item, showAbsent))
    || (group.applicability || []).some((item) => visibleRow(item, showAbsent))
    || group.series.some((series) => (series.points || []).some((point) => visibleRow(point, showAbsent)))
}

function mentionedGroups(sheet) {
  return (sheet.performances || []).filter((group) => !groupHasVisible(group, false))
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

function ResultTable({ rows, parameters, rowAction, documentary = false, editing = false, canCreate = false, onToggleAction, onChange, onCreateParameter, onValidate, onValidateAll }) {
  if (!rows.length) return <p className="text-sm text-text-muted">Aucune valeur à afficher.</p>
  return (
    <div>
      {editing ? <div className="mb-2 flex justify-end"><Button size="sm" onClick={onValidateAll}>Valider le tableau</Button></div> : null}
      <table className="w-full table-fixed border-collapse text-sm">
        <thead>
          <tr className="border-b border-border text-left text-xs text-text-muted">
            <th className="w-[24%] py-1 pr-2 font-medium">Paramètre</th>
            <th className="w-[16%] py-1 pr-2 font-medium">Nature</th>
            <th className="w-[14%] py-1 pr-2 font-medium">Valeur</th>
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
            const open = editors.modifier || editors.conditions || editors.reclasser || editors.ecarter || editors.source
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
                  <td className="truncate py-1 pr-2 text-xs">{[nature.natureLabel, nature.operatorLabel].filter(Boolean).join(' ') || '—'}</td>
                  <td className="truncate py-1 pr-2">{retainedValue(item)}</td>
                  <td className="truncate py-1 pr-2">{item.original?.unite_originale || '—'}</td>
                  <td className="py-1 pr-2">
                    <span>{decisionText(item, suggestion)}</span>
                    {editing ? <button type="button" className="ml-2 text-xs text-nge" onClick={() => onValidate(item)}>Valider</button> : null}
                  </td>
                  {editing ? (
                    <td className="py-1">
                      <RowActions cle={item.cle} active={rowAction[item.cle]} onToggle={onToggleAction} />
                      {item.section ? <button type="button" className="text-xs text-nge" onClick={() => onChange(item.cle, (current) => cancelReclassify(current))}>Annuler le reclassement</button> : null}
                      {item.resolution === 'ecarte' ? <button type="button" className="ml-2 text-xs text-nge" onClick={() => onChange(item.cle, (current) => restoreEntry(current))}>Restaurer</button> : null}
                    </td>
                  ) : null}
                </tr>
                {editing && open ? (
                  <tr className="border-b border-border">
                    <td colSpan={6} className="bg-[#f7f9fc] px-2 py-2">
                      {editors.modifier ? (
                        <div className="grid gap-2 md:grid-cols-2">
                          <Input aria-label={`Valeur retenue ${item.original?.libelle || item.cle}`} value={item.corrige?.valeur ?? ''} placeholder={retainedValue(item)} onChange={(event) => onChange(item.cle, (current) => retainValue(current, event.target.value))} />
                          {!documentary ? (
                            <Select aria-label={`Paramètre ${item.original?.libelle || item.cle}`} value={item.parametre_code || ''} onChange={(event) => onChange(item.cle, (current) => ({ ...current, parametre_code: event.target.value, resolution: 'attente' }))}>
                              <option value="">Paramètre du catalogue</option>
                              {parameters.filter((parameter) => parameter.actif !== false).map((parameter) => <option key={parameter.code} value={parameter.code}>{parameter.libelle}</option>)}
                            </Select>
                          ) : null}
                          {!documentary && canCreate ? (
                            <ParameterCreator
                              label={item.original?.libelle || ''}
                              onCreate={async (libelle, unite) => {
                                const created = await onCreateParameter(libelle, unite)
                                onChange(item.cle, (current) => ({ ...current, parametre_code: created.code, resolution: 'attente' }))
                              }}
                            />
                          ) : null}
                        </div>
                      ) : null}
                      {editors.conditions ? <ConditionEditor item={item} onChange={onChange} /> : null}
                      {editors.reclasser ? (
                        <Select aria-label={`Section ${item.original?.libelle || item.cle}`} value={item.section || (documentary ? 'documentaire' : '')} onChange={(event) => onChange(item.cle, (current) => reclassify(current, event.target.value))}>
                          {SECTIONS.map(([value, label]) => <option key={value || 'proposee'} value={value}>{label}</option>)}
                        </Select>
                      ) : null}
                      {editors.ecarter ? (
                        <div className="flex flex-wrap items-center gap-2">
                          <Input aria-label={`Motif ${item.original?.libelle || item.cle}`} value={item.motif || ''} placeholder="Motif" onChange={(event) => onChange(item.cle, (current) => ({ ...current, motif: event.target.value }))} />
                          <Button size="sm" onClick={() => onChange(item.cle, (current) => discardEntry(current, current.motif || 'Écarté par l’opérateur'))}>Confirmer l'écart</Button>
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

function SeriesBlock({ series, showAbsent, editing = false, parameters, rowAction = {}, onToggleAction, granulometry = false, onChange, onValidate, onAddPoint, onRemovePoint, onReclassify, onChoosePrincipal }) {
  const points = (series.points || []).filter((item) => visibleRow(item, showAbsent))
  const axes = series.original?.axes || []
  const chart = granulometry ? granulometryLayout(series.points || [], axes[0]?.nom || 'tamis', series.courbe_principale || '') : null
  const seriesEditors = rowEditors(rowAction[series.cle])
  return (
    <div className="mt-3">
      <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-medium">{series.original?.libelle || series.original?.famille_serie}</p>
        {editing ? (
          <div className="flex items-center gap-3">
            <RowActions cle={series.cle} active={rowAction[series.cle]} onToggle={onToggleAction} actions={[['reclasser', 'Reclasser']]} />
            <Button size="sm" onClick={() => onValidate(series.points || [])}>Valider la série</Button>
          </div>
        ) : null}
      </div>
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
      {chart && !editing ? null : (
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
                    {editing ? <button type="button" className="ml-2 text-xs text-nge" onClick={() => onValidate([point])}>Valider</button> : null}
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

function PdfPane({ url, width, zoom, enlarged, onWidth, onZoom, onEnlarge }) {
  function startResize(event) {
    const startX = event.clientX
    const startWidth = width
    function move(next) {
      onWidth(Math.min(1100, Math.max(360, startWidth - (next.clientX - startX))))
    }
    function stop() {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', stop)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', stop)
  }

  return (
    <aside
      className={enlarged ? 'fixed inset-4 z-40 flex flex-col rounded-[18px] border border-[#dbe1ea] bg-white shadow-[0_10px_34px_rgba(0,49,112,0.16)]' : 'sticky top-2 z-10 flex shrink-0 flex-col rounded-[18px] border border-[#dbe1ea] bg-white'}
      style={enlarged ? undefined : { width }}
    >
      <div className="flex items-center gap-2 border-b border-[#e5e9f0] px-2 py-1.5">
        <button type="button" className="cursor-col-resize px-1 text-xs text-text-muted" onPointerDown={startResize} aria-label="Redimensionner le PDF">↔</button>
        <span className="text-xs font-medium text-[#003170]">PDF original</span>
        <Button size="sm" onClick={() => onZoom(Math.max(0.8, Number((zoom - 0.2).toFixed(1))))}>−</Button>
        <Button size="sm" onClick={() => onZoom(Math.min(2, Number((zoom + 0.2).toFixed(1))))}>+</Button>
        <Button size="sm" onClick={onEnlarge}>{enlarged ? 'Réduire' : 'Agrandir'}</Button>
      </div>
      <div className="min-h-[70vh] flex-1 overflow-auto">
        {url ? (
          <iframe title="PDF original" src={`${url.split('#')[0]}#navpanes=0&pagemode=none`} className="h-[78vh] w-full" style={{ transform: `scale(${zoom})`, transformOrigin: 'top left', width: `${100 / zoom}%`, height: `${78 / zoom}vh` }} />
        ) : <p className="p-3 text-sm">Ouverture du PDF original.</p>}
      </div>
    </aside>
  )
}
