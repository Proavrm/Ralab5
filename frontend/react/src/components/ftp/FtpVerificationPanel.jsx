import { Fragment, useEffect, useMemo, useState } from 'react'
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
  discardEntry,
  granulometryLayout,
  groupSheet,
  originalValue,
  parameterSuggestion,
  pendingLabels,
  reclassify,
  removeSeriesPoint,
  retainValue,
  retainedValue,
  sourceReport,
  validateRow,
  validateSeriesPoint,
  valueNature,
  verificationStatus,
  visibleRow,
} from '@/lib/ftp/verificationSheet'
import { ftpDocumentApi } from '@/services/api'

const STATUS_LABEL = {
  a_verifier: 'À vérifier',
  valide: 'Validé',
  ecarte: 'Écarté',
}

function codeFrom(label) {
  return String(label || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '')
}

const SECTIONS = [
  ['', 'Section proposée'],
  ['documentaire', 'Identification'],
  ['melange', 'Caractéristique technique'],
  ['condition', "Condition d'essai"],
  ['duriez', 'Duriez'],
  ['itsr', 'ITSR'],
  ['ornierage', "Résistance à l'orniérage"],
  ['pcg', 'PCG'],
  ['module', 'Module de rigidité'],
  ['fatigue', 'Résistance à la fatigue'],
]

export default function FtpVerificationPanel({ dossier, families = [], parameters = [] }) {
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
  const [showPending, setShowPending] = useState(false)
  const [editing, setEditing] = useState({})
  const [details, setDetails] = useState({})
  const [pdfWidth, setPdfWidth] = useState(760)
  const [zoom, setZoom] = useState(1)
  const [enlarged, setEnlarged] = useState(false)
  const [productQuery, setProductQuery] = useState('')
  const [products, setProducts] = useState([])
  const [catalogue, setCatalogue] = useState(parameters)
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
      setError('')
    }).catch((reason) => {
      if (!cancelled) setError(reason?.message || 'La vérification est indisponible.')
    }).finally(() => {
      if (!cancelled) setBusy(false)
    })
    return () => { cancelled = true }
  }, [revisionId, extractionId])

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

  function addResult(fields) {
    patch((current) => addManualResult(current, { ...fields, author }))
  }

  async function createParameter(libelle, unite) {
    const created = await ftpDocumentApi.addParameter({
      code: codeFrom(libelle),
      libelle,
      type_donnee: 'numerique',
      unite,
      familles: contenu?.famille?.famille_code ? [contenu.famille.famille_code] : [],
    })
    setCatalogue((current) => [...current, { code: created.code, libelle: created.libelle, actif: true, synonymes: [], unite }])
    return created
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
      await ftpDocumentApi.publishVerification(revisionId, state.extraction.extraction_id)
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
          <Button size="sm" variant="primary" disabled={!access.canValidate || busy || !state?.brouillon} onClick={publish}>Publier la fiche</Button>
          <Button size="sm" onClick={() => setShowAbsent((value) => !value)}>
            {showAbsent ? 'Masquer les valeurs absentes' : 'Afficher les valeurs absentes'}
          </Button>
        </div>
        <div>
          <h2 className="text-base font-medium">{dossier?.revision?.nom_original}</h2>
          <p className="text-xs text-text-muted">Révision {dossier?.revision?.numero} · extraction {state?.extraction?.statut}. La publication reste explicite.</p>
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

        <div className="grid items-start gap-3 xl:grid-cols-3">
        <SectionCard title="Identification documentaire">
          <dl className="grid grid-cols-[minmax(0,auto)_minmax(0,1fr)] gap-x-3 gap-y-1 text-sm">
            {sheet.documentary.filter((item) => visibleRow(item, showAbsent)).map((item) => (
              <Fragment key={item.cle}>
                <dt className="text-text-muted">{item.original?.libelle}</dt>
                <dd>
                  {originalValue(item)}
                  <Provenance item={item} />
                  <Select aria-label={`Section ${item.original?.libelle || item.cle}`} value={item.section || 'documentaire'} onChange={(event) => updateCle(item.cle, (current) => reclassify(current, event.target.value === 'documentaire' ? 'documentaire' : event.target.value))}>
                    {SECTIONS.filter(([value]) => value).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                  </Select>
                </dd>
              </Fragment>
            ))}
          </dl>
          <Button className="mt-2" size="sm" onClick={() => validateKeys(sheet.documentary)}>Valider l'identification</Button>
          <QuickAdd title="Ajouter une information d'identification" onSubmit={(fields) => addResult({ ...fields, section: 'documentaire', nature: 'information' })} />
        </SectionCard>

        <SectionCard title="Identification du produit">
          <div className="grid gap-2">
            <label className="text-sm">
              <span className="mb-1 block text-xs text-text-muted">Désignation</span>
              <Input aria-label="Désignation" value={contenu.produit?.nom || ''} onChange={(event) => patch((current) => ({ ...current, produit: { ...current.produit, nom: event.target.value } }))} />
            </label>
            <p className="text-sm"><span className="block text-xs text-text-muted">Référence</span>{document.reference || contenu.identification?.reference || '—'}</p>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={Boolean(contenu.produit?.origine_recyclee)} onChange={(event) => patch((current) => ({ ...current, produit: { ...current.produit, origine_recyclee: event.target.checked } }))} />
              Origine recyclée
            </label>
            <label className="text-sm">
              <span className="mb-1 block text-xs text-text-muted">Produit</span>
              <Select aria-label="Rattachement du produit" value={contenu.produit?.action || ''} onChange={(event) => patch((current) => ({ ...current, produit: { ...current.produit, action: event.target.value, produit_id: event.target.value === 'creer' ? null : current.produit?.produit_id } }))}>
                <option value="">Produit à décider</option>
                <option value="creer">Créer le produit</option>
                <option value="rattacher">Rattacher à un produit existant</option>
              </Select>
            </label>
          </div>
          {contenu.produit?.action === 'rattacher' ? (
            <div className="mt-3">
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
        </SectionCard>

        <SectionCard title="Classification">
          <p className="mb-2 text-xs text-text-muted">Extrait : {contenu.famille?.extrait || '—'}{document.categorie ? ` · ${document.categorie}` : ''}. {contenu.famille?.statut === 'valide' ? 'Classification retenue.' : 'Une correspondance proposée reste à valider.'}</p>
          <div className="grid gap-2 md:grid-cols-2">
            <Select aria-label="Famille validée" value={contenu.famille?.famille_code || ''} onChange={(event) => patch((current) => ({ ...current, famille: { ...current.famille, famille_code: event.target.value, categorie_code: '', statut: 'attente' } }))}>
              <option value="">Famille</option>
              {families.map((item) => <option key={item.code} value={item.code}>{item.libelle}</option>)}
            </Select>
            <Select aria-label="Catégorie validée" value={contenu.famille?.categorie_code || ''} onChange={(event) => patch((current) => ({ ...current, famille: { ...current.famille, categorie_code: event.target.value, statut: event.target.value ? 'valide' : 'attente' } }))}>
              <option value="">Catégorie</option>
              {categories.map((item) => <option key={item.code} value={item.code}>{item.libelle}</option>)}
            </Select>
          </div>
        </SectionCard>
        </div>

        <SectionCard title="Organisations et laboratoires">
            <table className="w-full text-sm">
              <tbody>
                {(contenu.acteurs || []).filter((item) => item.nom).map((actor, index) => (
                  <tr key={`${actor.role}-${actor.nom}`} className="border-b border-border">
                    <td className="py-1 pr-2 text-xs text-text-muted">{actor.role}</td>
                    <td className="py-1 pr-2">{actor.nom}</td>
                    <td className="py-1">
                      <Select aria-label={`Décision ${actor.nom}`} value={actor.action || 'attente'} onChange={(event) => patch((current) => ({ ...current, acteurs: current.acteurs.map((item, position) => (position === index ? { ...item, action: event.target.value } : item)) }))}>
                        <option value="attente">En attente</option>
                        <option value="retrouver">Retrouver</option>
                        <option value="creer">Créer après vérification</option>
                        <option value="ecarter">Écarter</option>
                      </Select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <QuickAdd title="Ajouter une organisation ou un laboratoire" withRole onSubmit={(fields) => patch((current) => addActor(current, { ...fields, author, nom: fields.libelle }))} />
          </SectionCard>

        {formulation ? (
          <SectionCard title="Formulation">
            <p className="text-sm">{formulation.designation}</p>
            {formulation.laboratoire_formulateur ? <p className="text-sm text-text-muted">Laboratoire formulateur : {formulation.laboratoire_formulateur}</p> : null}
          </SectionCard>
        ) : null}

        <SectionCard title="Constituants">
          {sheet.constituents.map((series) => (
            <SeriesBlock key={series.cle} series={series} showAbsent={showAbsent} parameters={catalogue} onChange={updateCle} onValidate={validateKeys} onAddPoint={(fields) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? addSeriesPoint(item, { ...fields, author, x: fields.libelle }) : item) }))} onRemovePoint={(cle) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? removeSeriesPoint(item, cle) : item) }))} />
          ))}
          <QuickAdd title="Ajouter un constituant" onSubmit={(fields) => patch((current) => addConstituent(current, { ...fields, author }))} />
        </SectionCard>

        <SectionCard title="Composition">
          {sheet.composition.map((series) => (
            <SeriesBlock key={series.cle} series={series} showAbsent={showAbsent} parameters={catalogue} granulometry onChange={updateCle} onValidate={validateKeys} onAddPoint={(fields) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? addSeriesPoint(item, { ...fields, author }) : item) }))} onRemovePoint={(cle) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? removeSeriesPoint(item, cle) : item) }))} />
          ))}
          {(sheet.autres || []).map((series) => (
            <SeriesBlock key={series.cle} series={series} showAbsent={showAbsent} parameters={catalogue} onChange={updateCle} onValidate={validateKeys} onAddPoint={(fields) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? addSeriesPoint(item, { ...fields, author }) : item) }))} onRemovePoint={(cle) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? removeSeriesPoint(item, cle) : item) }))} />
          ))}
          <QuickAdd title="Ajouter une série de résultats" withFamily onSubmit={(fields) => patch((current) => addSeries(current, { ...fields, author, famille: fields.famille }))} />
        </SectionCard>

        <SectionCard title="Caractéristiques du mélange">
          <ResultTable
            rows={sheet.mixture.filter((item) => visibleRow(item, showAbsent))}
            parameters={catalogue}
            editing={editing}
            details={details}
            canCreate={access.canUpdate}
            onToggleEdit={(cle) => setEditing((current) => ({ ...current, [cle]: !current[cle] }))}
            onToggleDetail={(cle) => setDetails((current) => ({ ...current, [cle]: !current[cle] }))}
            onChange={updateCle}
            onCreateParameter={createParameter}
            onValidate={(row) => validateKeys([row])}
            onValidateAll={() => validateKeys(sheet.mixture.filter((item) => visibleRow(item, showAbsent)))}
          />
          <QuickAdd title="Ajouter une caractéristique technique" onSubmit={(fields) => addResult({ ...fields, section: 'melange', nature: 'mesure' })} />
          <QuickAdd title="Ajouter une condition d'essai" withGroup onSubmit={(fields) => addResult({ ...fields, section: 'condition', nature: 'information', groupe: fields.groupe })} />
          <QuickAdd title="Ajouter une mesure" withGroup onSubmit={(fields) => addResult({ ...fields, section: fields.groupe || 'melange', nature: 'mesure' })} />
          <QuickAdd title="Ajouter une exigence" withGroup onSubmit={(fields) => addResult({ ...fields, section: fields.groupe || 'melange', nature: 'exigence' })} />
        </SectionCard>

        {sheet.performances.filter((group) => group.rows.some((item) => visibleRow(item, showAbsent)) || group.conditions.some((item) => visibleRow(item, showAbsent)) || group.series.some((series) => (series.points || []).some((point) => visibleRow(point, showAbsent)))).map((group) => (
          <SectionCard key={group.id} title={group.label}>
            {group.conditions.length ? (
              <p className="mb-2 text-xs text-text-muted">
                Conditions : {group.conditions.filter((item) => visibleRow(item, showAbsent)).map((item) => `${item.original.libelle} ${originalValue(item)} ${item.original.unite_originale || ''}`).join(' · ') || 'absentes de l’affichage'}
              </p>
            ) : null}
            <ResultTable
              rows={group.rows.filter((item) => visibleRow(item, showAbsent))}
              parameters={catalogue}
              editing={editing}
              details={details}
              canCreate={access.canUpdate}
              onToggleEdit={(cle) => setEditing((current) => ({ ...current, [cle]: !current[cle] }))}
              onToggleDetail={(cle) => setDetails((current) => ({ ...current, [cle]: !current[cle] }))}
              onChange={updateCle}
              onCreateParameter={createParameter}
              onValidate={(row) => validateKeys([row])}
              onValidateAll={() => validateKeys(group.rows.filter((item) => visibleRow(item, showAbsent)))}
            />
            <QuickAdd title="Ajouter une mesure" onSubmit={(fields) => addResult({ ...fields, section: group.id, nature: 'mesure' })} />
            <QuickAdd title="Ajouter une exigence" onSubmit={(fields) => addResult({ ...fields, section: group.id, nature: 'exigence' })} />
            <QuickAdd title="Ajouter une condition d'essai" onSubmit={(fields) => addResult({ ...fields, section: 'condition', groupe: group.id, nature: 'information' })} />
            {group.series.map((series) => (
              <SeriesBlock key={series.cle} series={series} showAbsent={showAbsent} parameters={catalogue} onChange={updateCle} onValidate={validateKeys} onAddPoint={(fields) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? addSeriesPoint(item, { ...fields, author }) : item) }))} onRemovePoint={(cle) => patch((current) => ({ ...current, series: current.series.map((item) => item.cle === series.cle ? removeSeriesPoint(item, cle) : item) }))} />
            ))}
          </SectionCard>
        ))}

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

function ResultTable({ rows, parameters, editing, details, documentary = false, canCreate = false, onToggleEdit, onToggleDetail, onChange, onCreateParameter, onValidate, onValidateAll }) {
  if (!rows.length) return <p className="text-sm text-text-muted">Aucune valeur à afficher.</p>
  return (
    <div>
      <div className="mb-2 flex justify-end">
        <Button size="sm" onClick={onValidateAll}>Valider le tableau</Button>
      </div>
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-border text-left text-xs text-text-muted">
            <th className="py-1 pr-2 font-medium">Paramètre</th>
            <th className="py-1 pr-2 font-medium">Valeur originale</th>
            <th className="py-1 pr-2 font-medium">Unité</th>
            <th className="py-1 pr-2 font-medium">Valeur retenue</th>
            <th className="py-1 font-medium">Statut</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((item) => {
            const suggestion = parameterSuggestion(item, parameters)
            const status = verificationStatus(item)
            const showSelect = !documentary && (editing[item.cle] || suggestion.ambiguous || !suggestion.code)
            return (
              <tr key={item.cle} className="border-b border-border align-top">
                <td className="py-2 pr-2">
                  <p>{item.original?.libelle || item.cle}</p>
                  <Provenance item={item} />
                  {documentary ? <p className="text-xs text-text-muted">Métadonnée documentaire</p> : null}
                  {!documentary && suggestion.code && !showSelect ? <p className="text-xs text-text-muted">Correspondance proposée : {suggestion.libelle}</p> : null}
                  {showSelect ? (
                    <>
                      <Select aria-label={`Paramètre ${item.original?.libelle || item.cle}`} value={item.parametre_code || ''} onChange={(event) => onChange(item.cle, (current) => ({ ...current, parametre_code: event.target.value, resolution: 'attente' }))}>
                        <option value="">Paramètre du catalogue</option>
                        {parameters.filter((parameter) => parameter.actif !== false).map((parameter) => <option key={parameter.code} value={parameter.code}>{parameter.libelle}</option>)}
                      </Select>
                      {canCreate ? (
                        <ParameterCreator
                          label={item.original?.libelle || ''}
                          onCreate={async (libelle, unite) => {
                            const created = await onCreateParameter(libelle, unite)
                            onChange(item.cle, (current) => ({ ...current, parametre_code: created.code, resolution: 'attente' }))
                          }}
                        />
                      ) : null}
                    </>
                  ) : null}
                  {!documentary ? <button type="button" className="text-xs text-nge" onClick={() => onToggleEdit(item.cle)}>{showSelect ? 'Fermer' : 'Modifier'}</button> : null}
                  <button type="button" className="ml-2 text-xs text-nge" onClick={() => onToggleDetail(item.cle)}>Détail</button>
                  {details[item.cle] ? <Detail item={item} /> : null}
                  {item.resolution === 'cree' ? (
                    <Input className="mt-1" aria-label={`Nouvelle désignation ${item.original?.libelle || item.cle}`} value={item.nouveau_parametre?.libelle || item.original?.libelle || ''} onChange={(event) => onChange(item.cle, (current) => ({ ...current, nouveau_parametre: { ...(current.nouveau_parametre || {}), libelle: event.target.value, code: codeFrom(event.target.value), type_donnee: 'numerique', unite: current.nouveau_parametre?.unite || current.original?.unite_originale || '' } }))} />
                  ) : null}
                </td>
                <td className="py-2 pr-2">
                  <p>{originalValue(item)}</p>
                  <p className="text-xs text-text-muted">{[valueNature(item).natureLabel, valueNature(item).operatorLabel].filter(Boolean).join(' ')}</p>
                </td>
                <td className="py-2 pr-2">{item.original?.unite_originale || '—'}</td>
                <td className="py-2 pr-2">
                  <Input aria-label={`Valeur retenue ${item.original?.libelle || item.cle}`} value={item.corrige?.valeur ?? ''} placeholder={retainedValue(item)} onChange={(event) => onChange(item.cle, (current) => retainValue(current, event.target.value))} />
                </td>
                <td className="py-2">
                  <p>{STATUS_LABEL[status]}</p>
                  <button type="button" className="text-xs text-nge" onClick={() => onValidate(item)}>Valider</button>
                  <button type="button" className="ml-2 text-xs text-nge" onClick={() => onChange(item.cle, (current) => discardEntry(current))}>Écarter</button>
                  <Select className="mt-1" aria-label={`Section ${item.original?.libelle || item.cle}`} value={item.section || ''} onChange={(event) => onChange(item.cle, (current) => reclassify(current, event.target.value))}>
                    {SECTIONS.map(([value, label]) => <option key={value || 'proposee'} value={value}>{label}</option>)}
                  </Select>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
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

function SeriesBlock({ series, showAbsent, parameters, granulometry = false, onChange, onValidate, onAddPoint, onRemovePoint }) {
  const points = (series.points || []).filter((item) => visibleRow(item, showAbsent))
  const axes = series.original?.axes || []
  const chart = granulometry ? granulometryLayout(points, axes[0]?.nom || 'tamis') : null
  return (
    <div className="mt-3">
      <div className="mb-1 flex items-center justify-between gap-2">
        <p className="text-sm font-medium">{series.original?.libelle || series.original?.famille_serie}</p>
        <Button size="sm" onClick={() => onValidate(series.points || [])}>Valider la série</Button>
      </div>
      <div className={chart ? 'grid items-start gap-3 xl:grid-cols-2' : ''}>
      {chart ? <GranulometryChart layout={chart} caption={series.original?.libelle || 'Passants cumulés'} /> : null}
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-border text-left text-xs text-text-muted">
            {axes.map((axis) => <th key={axis.nom} className="py-1 pr-2 font-medium">{axis.nom}</th>)}
            <th className="py-1 pr-2 font-medium">Valeur originale</th>
            <th className="py-1 pr-2 font-medium">Unité</th>
            <th className="py-1 pr-2 font-medium">Valeur retenue</th>
            <th className="py-1 font-medium">Statut</th>
          </tr>
        </thead>
        <tbody>
          {points.map((point) => (
            <tr key={point.cle} className="border-b border-border">
              {axes.map((axis) => (
                <td key={axis.nom} className="py-1 pr-2">
                  <Input
                    aria-label={`${axis.nom} ${point.original?.libelle || point.cle}`}
                    value={point.corrige?.coordonnees?.[axis.nom] ?? point.original?.coordonnees?.[axis.nom] ?? ''}
                    onChange={(event) => onChange(point.cle, (current) => ({
                      ...current,
                      resolution: 'attente',
                      corrige: {
                        ...(current.corrige || {}),
                        coordonnees: { ...(current.original?.coordonnees || {}), ...(current.corrige?.coordonnees || {}), [axis.nom]: event.target.value },
                      },
                    }))}
                  />
                </td>
              ))}
              <td className="py-1 pr-2">{originalValue(point)} {point.original?.unite_originale || ''}</td>
              <td className="py-1 pr-2">{point.original?.unite_originale || '—'}</td>
              <td className="py-1 pr-2">
                <Input aria-label={`Valeur retenue ${point.original?.libelle || point.cle}`} value={point.corrige?.valeur ?? ''} placeholder={retainedValue(point)} onChange={(event) => onChange(point.cle, (current) => retainValue(current, event.target.value))} />
              </td>
              <td className="py-1">
                <p>{STATUS_LABEL[verificationStatus(point)]}</p>
                <button type="button" className="text-xs text-nge" onClick={() => onValidate([point])}>Valider</button>
                <button type="button" className="ml-2 text-xs text-nge" onClick={() => onRemovePoint?.(point.cle)}>Retirer</button>
                <Provenance item={point} />
                {parameterSuggestion(point, parameters).code ? <p className="text-xs text-text-muted">Correspondance proposée : {parameterSuggestion(point, parameters).libelle}</p> : null}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
      {!points.length ? <p className="text-xs text-text-muted">Points absents masqués.</p> : null}
      <QuickAdd title="Ajouter un point" withCoordinate onSubmit={(fields) => onAddPoint?.(fields)} />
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

function GranulometryChart({ layout, caption }) {
  const path = layout.samples.map((item) => `${item.px},${item.py}`).join(' ')
  return (
    <svg viewBox={`0 0 ${layout.width} ${layout.height}`} className="h-72 w-full" role="img" aria-label="Courbe granulométrique">
      {layout.ticksY.map((tick) => (
        <g key={`y-${tick.value}`}>
          <line x1="46" x2={layout.width - 18} y1={tick.py} y2={tick.py} stroke="#d5dbe4" />
          <text x="40" y={tick.py + 3} textAnchor="end" fontSize="10" fill="#5c6b7a">{tick.value}</text>
        </g>
      ))}
      {layout.ticksX.map((tick) => (
        <g key={`x-${tick.value}`}>
          <line x1={tick.px} x2={tick.px} y1="18" y2={layout.height - 36} stroke="#e6ebf1" />
          <text x={tick.px} y={layout.height - 18} textAnchor="middle" fontSize="10" fill="#5c6b7a">{tick.value}</text>
        </g>
      ))}
      <polyline fill="none" stroke="#003170" strokeWidth="2" points={path} />
      {layout.samples.map((item) => <circle key={`${item.x}-${item.y}`} cx={item.px} cy={item.py} r="3.5" fill="#003170" />)}
      <text x="46" y="14" fontSize="11" fill="#003170">{caption} · passants cumulés (%)</text>
    </svg>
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
          <iframe title="PDF original" src={url} className="h-[78vh] w-full" style={{ transform: `scale(${zoom})`, transformOrigin: 'top left', width: `${100 / zoom}%`, height: `${78 / zoom}vh` }} />
        ) : <p className="p-3 text-sm">Ouverture du PDF original.</p>}
      </div>
    </aside>
  )
}
