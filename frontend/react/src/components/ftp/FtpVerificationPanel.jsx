import { useEffect, useMemo, useState } from 'react'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import { useFtpAccess } from '@/lib/ftp/access'
import { ftpDocumentApi } from '@/services/api'

function valueText(item) {
  if (!item) return '—'
  if (item.presence && item.presence !== 'connue') return item.presence
  if (item.type_donnee === 'intervalle') return `${item.valeur_min ?? '—'} – ${item.valeur_max ?? '—'}`
  if (item.type_donnee === 'booleen') return item.valeur_bool ? 'vrai' : 'faux'
  if (item.valeur_texte) return item.valeur_texte
  if (item.valeur !== undefined && item.valeur !== null) return String(item.valeur)
  return '—'
}

function Section({ title, children }) {
  if (!children) return null
  return (
    <section className="rounded border border-border bg-surface p-3">
      <h3 className="mb-2 text-sm font-medium">{title}</h3>
      {children}
    </section>
  )
}

function codeFrom(label) {
  return String(label || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '')
}

export default function FtpVerificationPanel({ dossier, families = [], parameters = [] }) {
  const access = useFtpAccess()
  const revisionId = dossier?.revision?.id
  const [state, setState] = useState(null)
  const [contenu, setContenu] = useState(null)
  const [extractionId, setExtractionId] = useState(null)
  const [pdfUrl, setPdfUrl] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!revisionId) return undefined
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

  const categories = useMemo(() => {
    const family = families.find((item) => item.code === contenu?.famille?.famille_code)
    return family?.categories || []
  }, [contenu?.famille?.famille_code, families])

  function patch(recipe) {
    setContenu((current) => recipe({ ...current }))
  }

  function updateResult(index, recipe) {
    patch((current) => {
      const resultats = current.resultats.map((item, position) => (position === index ? recipe(item) : item))
      return { ...current, resultats }
    })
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

  const results = contenu.resultats || []
  const actors = (contenu.acteurs || []).filter((item) => item.nom)
  const formulations = contenu.formulations || []
  const domains = contenu.domaines_emploi || []
  const contradictions = contenu.contradictions || []

  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
      <div className="flex flex-col gap-3">
        <div>
          <h2 className="text-base font-medium">{dossier?.revision?.nom_original}</h2>
          <p className="text-xs text-text-muted">Révision {dossier?.revision?.numero} · extraction {state?.extraction?.statut}</p>
        </div>
        {state?.extractions?.length > 1 ? (
          <Select
            aria-label="Extraction"
            value={String(extractionId || '')}
            onChange={(event) => setExtractionId(Number(event.target.value))}
          >
            {state.extractions.map((item) => (
              <option key={item.id} value={item.id}>Extraction {item.id} · {item.statut}</option>
            ))}
          </Select>
        ) : null}
        {error ? <p className="whitespace-pre-line text-sm text-red-700">{error}</p> : null}
        {message ? <p className="text-sm text-text">{message}</p> : null}

        <Section title="Identification">
          <div className="grid gap-2 md:grid-cols-2">
            <Input
              aria-label="Désignation"
              value={contenu.produit?.nom || ''}
              onChange={(event) => patch((current) => ({ ...current, produit: { ...current.produit, nom: event.target.value } }))}
            />
            <Select
              aria-label="Rattachement du produit"
              value={contenu.produit?.action || ''}
              onChange={(event) => patch((current) => ({ ...current, produit: { ...current.produit, action: event.target.value } }))}
            >
              <option value="">Produit à décider</option>
              <option value="creer">Créer le produit</option>
              <option value="rattacher">Rattacher à un produit existant</option>
            </Select>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={Boolean(contenu.produit?.origine_recyclee)}
                onChange={(event) => patch((current) => ({ ...current, produit: { ...current.produit, origine_recyclee: event.target.checked } }))}
              />
              Origine recyclée
            </label>
          </div>
        </Section>

        <Section title="Famille et catégorie">
          <p className="mb-2 text-xs text-text-muted">Extrait : {contenu.famille?.extrait || '—'}. Une correspondance proposée reste à valider.</p>
          {(contenu.famille?.propositions || []).filter((item) => item.categorie).map((item) => (
            <p key={`${item.famille}-${item.categorie}`} className="text-xs text-text-muted">Proposition : {item.famille} / {item.categorie}</p>
          ))}
          <div className="mt-2 grid gap-2 md:grid-cols-2">
            <Select
              aria-label="Famille validée"
              value={contenu.famille?.famille_code || ''}
              onChange={(event) => patch((current) => ({
                ...current,
                famille: { ...current.famille, famille_code: event.target.value, categorie_code: '', statut: 'attente' },
              }))}
            >
              <option value="">Famille</option>
              {families.map((item) => <option key={item.code} value={item.code}>{item.libelle}</option>)}
            </Select>
            <Select
              aria-label="Catégorie validée"
              value={contenu.famille?.categorie_code || ''}
              onChange={(event) => patch((current) => ({
                ...current,
                famille: { ...current.famille, categorie_code: event.target.value, statut: event.target.value ? 'valide' : 'attente' },
              }))}
            >
              <option value="">Catégorie</option>
              {categories.map((item) => <option key={item.code} value={item.code}>{item.libelle}</option>)}
            </Select>
          </div>
        </Section>

        {actors.length ? (
          <Section title="Organisations et laboratoires">
            {actors.map((actor, index) => (
              <div key={`${actor.role}-${actor.nom}`} className="mb-2 grid gap-2 md:grid-cols-[140px_1fr_180px]">
                <p className="text-sm">{actor.role}</p>
                <p className="text-sm">{actor.nom}</p>
                <Select
                  aria-label={`Décision ${actor.nom}`}
                  value={actor.action || 'attente'}
                  onChange={(event) => patch((current) => {
                    const next = current.acteurs.map((item, position) => (position === index ? { ...item, action: event.target.value } : item))
                    return { ...current, acteurs: next }
                  })}
                >
                  <option value="attente">En attente</option>
                  <option value="retrouver">Retrouver</option>
                  <option value="creer">Créer après vérification</option>
                  <option value="ecarter">Écarter</option>
                </Select>
              </div>
            ))}
          </Section>
        ) : null}

        {formulations.length ? (
          <Section title="Formulations">
            {formulations.map((item) => <p key={item.temp_id || item.designation} className="text-sm">{item.designation}</p>)}
          </Section>
        ) : null}
        {domains.length ? (
          <Section title="Domaine d'emploi">
            <p className="text-sm">{domains.join(', ')}</p>
          </Section>
        ) : null}

        {results.length ? (
          <Section title="Caractéristiques et performances">
            <div className="flex flex-col gap-3">
              {results.map((item, index) => {
                const original = item.original || {}
                return (
                  <article key={item.cle} className="rounded border border-border p-2">
                    <p className="text-sm font-medium">{original.libelle || original.parametre_code || item.cle}</p>
                    <p className="text-xs text-text-muted">
                      Original {valueText(original)} {original.unite_originale || ''}
                      {original.page ? ` · page ${original.page}` : ''}
                      {original.methode ? ` · ${original.methode}` : ''}
                    </p>
                    {(original.conditions || []).length ? (
                      <p className="text-xs text-text-muted">
                        Conditions : {original.conditions.map((condition) => `${condition.libelle} ${condition.valeur}`).join(', ')}
                      </p>
                    ) : null}
                    {(item.propositions || []).length ? (
                      <p className="text-xs text-text-muted">
                        Proposition non validée : {item.propositions.map((proposal) => proposal.libelle || proposal.categorie).filter(Boolean).join(', ')}
                      </p>
                    ) : null}
                    <div className="mt-2 grid gap-2 md:grid-cols-3">
                      <Select
                        aria-label={`Décision ${original.libelle || item.cle}`}
                        value={item.resolution || 'attente'}
                        onChange={(event) => updateResult(index, (current) => ({ ...current, resolution: event.target.value }))}
                      >
                        <option value="attente">En attente</option>
                        <option value="connu">Déjà reconnu</option>
                        <option value="associe">Associer à un paramètre</option>
                        <option value="synonyme">Ajouter un synonyme</option>
                        <option value="cree">Créer un paramètre</option>
                        <option value="ecarte">Écarter</option>
                      </Select>
                      <Select
                        aria-label={`Paramètre ${original.libelle || item.cle}`}
                        value={item.parametre_code || ''}
                        onChange={(event) => updateResult(index, (current) => ({ ...current, parametre_code: event.target.value }))}
                      >
                        <option value="">Paramètre du catalogue</option>
                        {parameters.filter((parameter) => parameter.actif !== false).map((parameter) => (
                          <option key={parameter.code} value={parameter.code}>{parameter.libelle}</option>
                        ))}
                      </Select>
                      <Input
                        aria-label={`Valeur corrigée ${original.libelle || item.cle}`}
                        value={item.corrige?.valeur ?? ''}
                        placeholder="Correction, vide pour conserver l’original"
                        onChange={(event) => updateResult(index, (current) => ({
                          ...current,
                          corrige: { ...current.corrige, valeur: event.target.value === '' ? undefined : Number(event.target.value) },
                          auteur: '',
                          corrige_le: new Date().toISOString(),
                        }))}
                      />
                    </div>
                    {item.resolution === 'cree' ? (
                      <div className="mt-2 grid gap-2 md:grid-cols-3">
                        <Input
                          aria-label={`Nouvelle désignation ${original.libelle || item.cle}`}
                          value={item.nouveau_parametre?.libelle || original.libelle || ''}
                          placeholder="Désignation"
                          onChange={(event) => updateResult(index, (current) => ({
                            ...current,
                            nouveau_parametre: {
                              ...(current.nouveau_parametre || {}),
                              libelle: event.target.value,
                              code: codeFrom(event.target.value),
                              type_donnee: current.nouveau_parametre?.type_donnee || 'numerique',
                              unite: current.nouveau_parametre?.unite || original.unite_originale || '',
                              familles: current.famille ? [contenu.famille?.famille_code].filter(Boolean) : [],
                            },
                          }))}
                        />
                        <Input
                          aria-label={`Unité ${original.libelle || item.cle}`}
                          value={item.nouveau_parametre?.unite || ''}
                          placeholder="Unité de référence"
                          onChange={(event) => updateResult(index, (current) => ({
                            ...current,
                            nouveau_parametre: { ...(current.nouveau_parametre || {}), unite: event.target.value, code: current.nouveau_parametre?.code || codeFrom(original.libelle) },
                          }))}
                        />
                      </div>
                    ) : null}
                    {item.resolution === 'ecarte' ? (
                      <Input
                        className="mt-2"
                        aria-label={`Motif ${original.libelle || item.cle}`}
                        value={item.motif || ''}
                        placeholder="Motif d’écart"
                        onChange={(event) => updateResult(index, (current) => ({ ...current, motif: event.target.value }))}
                      />
                    ) : null}
                  </article>
                )
              })}
            </div>
          </Section>
        ) : null}

        {(contenu.series || []).length ? (
          <Section title="Séries de mesures">
            {contenu.series.map((series) => (
              <p key={series.cle} className="text-sm">
                {(series.original?.libelle || series.original?.famille_serie || 'Série')} · {(series.points || []).length} point(s)
              </p>
            ))}
          </Section>
        ) : null}

        {contradictions.length ? (
          <Section title="Sources et contradictions">
            {contradictions.map((item) => <p key={item.sujet} className="text-sm">{item.sujet} — {item.detail}</p>)}
          </Section>
        ) : null}

        <div className="flex flex-wrap gap-2">
          <Button type="button" disabled={!access.canUpdate || busy} onClick={save}>Enregistrer le brouillon</Button>
          <Button type="button" variant="primary" disabled={!access.canValidate || busy || !state?.brouillon} onClick={publish}>Publier la fiche</Button>
        </div>
        <p className="text-xs text-text-muted">La publication est explicite. Elle n’est pas lancée par l’ouverture du document.</p>
      </div>
      <div className="min-h-[480px] overflow-hidden rounded border border-border bg-surface">
        {pdfUrl ? <iframe title="PDF original" src={pdfUrl} className="h-[720px] w-full" /> : <p className="p-3 text-sm">Ouverture du PDF original.</p>}
      </div>
    </div>
  )
}
