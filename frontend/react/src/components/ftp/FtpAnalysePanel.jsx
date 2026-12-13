import { useEffect, useState } from 'react'
import { useAuth } from '@/hooks/useAuth'
import { clearRecovery, readRecovery, writeRecovery } from '@/lib/ftp/workRecovery'
import Button from '@/components/ui/Button'
import { Select } from '@/components/ui/Input'
import { copyTextToClipboard } from '@/lib/copilotPrompts'
import { useFtpAccess } from '@/lib/ftp/access'
import { prepareFtpCopilotPaste } from '@/lib/ftp/copilotPaste'
import { familyMatch } from '@/lib/ftp/catalogueDeposit'
import { groupSheet } from '@/lib/ftp/verificationSheet'
import { describeExtraction, documentaryIdentity } from '@/lib/ftp/documentDeposit'
import { ftpDocumentApi } from '@/services/api'
import DocumentWorkspace from '@/components/documents/DocumentWorkspace'
import RaLabLoader from '@/components/common/RaLabLoader'

function valueText(item) {
  if (item.presence !== 'connue') return item.presence
  if (item.type_donnee === 'intervalle') return `${item.valeur_min} – ${item.valeur_max} ${item.unite_originale || ''}`.trim()
  if (item.type_donnee === 'booleen') return item.valeur_bool ? 'vrai' : 'faux'
  if (item.valeur_texte) return item.valeur_texte
  if (item.valeur != null) return `${item.valeur} ${item.unite_originale || ''}`.trim()
  return item.presence
}

export default function FtpAnalysePanel({ dossier, families = [], catalogueContext = null, onExtracted, fillViewport = false }) {
  const access = useFtpAccess()
  const { user } = useAuth()
  const author = user?.email || ''
  const [recoveryOffer, setRecoveryOffer] = useState(null)
  const identity = documentaryIdentity(dossier?.revision)
  const suggestedFamily = dossier?.document?.famille_code || familyMatch(families, catalogueContext?.famille) || ''
  const [famille, setFamille] = useState(suggestedFamily)
  const [prompt, setPrompt] = useState('')
  const [showPrompt, setShowPrompt] = useState(false)
  const [raw, setRaw] = useState('')
  const [normalized, setNormalized] = useState('')
  const [checked, setChecked] = useState(null)
  const [saved, setSaved] = useState(null)
  const [previous, setPrevious] = useState([])
  const [method, setMethod] = useState('')
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [operation, setOperation] = useState('')
  const [pdfUrl, setPdfUrl] = useState('')

  useEffect(() => {
    setFamille(dossier?.document?.famille_code || familyMatch(families, catalogueContext?.famille) || '')
    setPrompt('')
    setShowPrompt(false)
    setRaw('')
    setNormalized('')
    setChecked(null)
    setSaved(null)
    setPrevious([])
    setNotice('')
    setError('')
    setMethod('')
  }, [identity?.revisionId, catalogueContext?.famille, dossier?.document?.famille_code])

  useEffect(() => {
    if (famille || dossier?.document?.famille_code) return
    const matched = familyMatch(families, catalogueContext?.famille)
    if (matched) setFamille(matched)
  }, [catalogueContext?.famille, dossier?.document?.famille_code, families, famille])

  useEffect(() => {
    const waitingForCatalogueFamily = Boolean(catalogueContext?.famille) && !dossier?.document?.famille_code && families.length === 0
    if (method !== 'copilot' || !identity || !access.canView || waitingForCatalogueFamily) return undefined
    let cancelled = false
    setBusy(true)
    setError('')
    setNotice('Préparation du prompt.')
    ftpDocumentApi.prompt(identity.revisionId, famille)
      .then((response) => {
        if (cancelled) return
        setPrompt(response.prompt || '')
        setShowPrompt(true)
        setNotice('Prompt prêt. Copiez-le, puis joignez le PDF vous-même dans Copilot.')
      })
      .catch((reason) => {
        if (cancelled) return
        setPrompt('')
        setNotice('')
        setError(reason?.message || 'Le prompt n’a pas pu être préparé.')
      })
      .finally(() => {
        if (!cancelled) setBusy(false)
      })
    return () => { cancelled = true }
  }, [method, identity?.revisionId, access.canView, famille, families.length, catalogueContext?.famille, dossier?.document?.famille_code])

  useEffect(() => {
    if (!identity) return undefined
    let cancelled = false
    let objectUrl = ''
    ftpDocumentApi.original(identity.revisionId)
      .then((blob) => {
        if (cancelled) return
        objectUrl = URL.createObjectURL(blob)
        setPdfUrl(objectUrl)
      })
      .catch((reason) => {
        if (!cancelled) setError(reason?.message || 'Le PDF original n’a pas pu être ouvert.')
      })
    ftpDocumentApi.extractions(identity.revisionId)
      .then((response) => {
        if (!cancelled) setPrevious(response.extractions || [])
      })
      .catch(() => {
        if (!cancelled) setPrevious([])
      })
    return () => {
      cancelled = true
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [identity?.revisionId])

  async function startManual() {
    if (busy || !identity || !access.canUpdate) return
    setBusy(true)
    setError('')
    try {
      const response = await ftpDocumentApi.beginManualTranscription(identity.revisionId)
      onExtracted?.({ ...(response || {}), statut: 'interpretee' })
    } catch (reason) {
      setError(reason?.message || 'La saisie manuelle n’a pas pu commencer.')
    } finally {
      setBusy(false)
    }
  }

  async function generate() {
    if (busy || !identity || !access.canView) return
    setBusy(true)
    setError('')
    setNotice('Préparation du prompt.')
    try {
      const response = await ftpDocumentApi.prompt(identity.revisionId, famille)
      setPrompt(response.prompt || '')
      setNotice('Prompt prêt. Copiez-le, puis joignez le PDF vous-même dans Copilot.')
    } catch (reason) {
      setPrompt('')
      setNotice('')
      setError(reason?.message || 'Le prompt n’a pas pu être préparé.')
    } finally {
      setBusy(false)
    }
  }

  async function copyPrompt() {
    if (!prompt) return
    const ok = await copyTextToClipboard(prompt)
    setNotice(ok
      ? 'Prompt copié. Aucun document n’est transmis par RaLab5.'
      : 'Copie impossible depuis ce navigateur. Affichez le prompt et sélectionnez-le.')
  }

  function parsedResult() {
    const prepared = prepareFtpCopilotPaste(raw)
    setNormalized(prepared.normalized)
    return prepared
  }

  async function checkResult() {
    if (busy || !identity) return
    setError('')
    setSaved(null)
    let data
    try {
      data = parsedResult()
    } catch (reason) {
      setChecked(null)
      setNormalized('')
      setError(reason?.message || 'JSON invalide.')
      return
    }
    setBusy(true)
    setNotice('Contrôle de compatibilité.')
    try {
      const response = await ftpDocumentApi.checkExtraction(identity.revisionId, data.data)
      setChecked(response)
      setNotice(data.normalized === data.original
        ? 'Résultat compatible. Les candidats ne sont pas encore enregistrés.'
        : 'Le collage original est conservé. Le contrôle porte sur le JSON normalisé. Résultat compatible. Les candidats ne sont pas encore enregistrés.')
    } catch (reason) {
      setChecked(null)
      setNotice('')
      setError(reason?.message || 'Le résultat est incompatible.')
    } finally {
      setBusy(false)
    }
  }

  async function save() {
    if (busy || !identity || !checked || !access.canUpdate) return
    setBusy(true)
    setOperation('extraction')
    setError('')
    try {
      const response = await ftpDocumentApi.saveExtraction(identity.revisionId, parsedResult().data)
      clearRecovery(window.localStorage, { user: author, revisionId: identity.revisionId, scope: 'extraction' })
      setRecoveryOffer(null)
      setSaved(response)
      setNotice(describeExtraction(response))
      if (response?.statut === 'interpretee') onExtracted?.(response)
      const listed = await ftpDocumentApi.extractions(identity.revisionId)
      setPrevious(listed.extractions || [])
    } catch (reason) {
      setSaved(null)
      setError(reason?.message || 'L’enregistrement a échoué.')
    } finally {
      setBusy(false)
      setOperation('')
    }
  }

  useEffect(() => {
    if (!author || !identity?.revisionId) return
    if (!raw && !prompt && !checked) return
    writeRecovery(window.localStorage, {
      user: author,
      revisionId: identity.revisionId,
      scope: 'extraction',
      payload: { famille, prompt, raw, checked, method: method || 'copilot' },
    })
  }, [author, checked, famille, identity?.revisionId, method, prompt, raw])

  useEffect(() => {
    if (!author || !identity?.revisionId) return
    const record = readRecovery(window.localStorage, { user: author, revisionId: identity.revisionId, scope: 'extraction' })
    setRecoveryOffer(record && !saved ? record : null)
  }, [author, identity?.revisionId, saved])

  const interpretation = checked?.interpretation
  const products = interpretation?.produits || []
  const results = interpretation?.resultats || []
  const series = interpretation?.series || []
  const name = dossier?.revision?.nom_original || 'Document'
  const knownFamily = families.find((item) => item.code === famille)

  return (
    <DocumentWorkspace url={pdfUrl} fileName={name.endsWith('.pdf') ? name : `${name}.pdf`} fill={fillViewport} initialFit="page">
    <section className="flex flex-col gap-4">
      <RaLabLoader open={busy} blocking message={operation === 'extraction' ? "Enregistrement de l'extraction." : 'Traitement en cours.'} />
      {recoveryOffer ? (
        <div className="rounded border border-[#8a6a2f] bg-[#fff8e8] px-3 py-2 text-sm">
          <p>Récupération automatique du {new Date(recoveryOffer.enregistre_le).toLocaleString('fr-FR', { timeZone: 'Europe/Paris' })}. L’extraction n’est pas encore enregistrée.</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <Button size="sm" type="button" onClick={() => {
              setFamille(recoveryOffer.payload?.famille || famille)
              setPrompt(recoveryOffer.payload?.prompt || '')
              setRaw(recoveryOffer.payload?.raw || '')
              setChecked(recoveryOffer.payload?.checked || null)
              setMethod(recoveryOffer.payload?.method || 'copilot')
              setShowPrompt(Boolean(recoveryOffer.payload?.prompt))
              setRecoveryOffer(null)
            }}>Reprendre le travail en cours</Button>
            <Button size="sm" type="button" onClick={() => { clearRecovery(window.localStorage, { user: author, revisionId: identity.revisionId, scope: 'extraction' }); setRecoveryOffer(null) }}>Abandonner le travail récupéré</Button>
          </div>
        </div>
      ) : null}
      {notice ? <p className="text-sm text-[#003170]">{notice}</p> : null}
      {error ? <p className="whitespace-pre-line text-sm text-red-700">{error}</p> : null}
      <div className="rounded border border-border bg-surface p-3">
        <h2 className="text-sm font-medium">{name}</h2>
        <p className="mt-1 text-xs text-text-muted">
          Révision {dossier?.revision?.numero || '—'}
          {dossier?.revision?.indice_texte ? ` · indice ${dossier.revision.indice_texte}` : ''}
          {knownFamily ? ` · ${knownFamily.libelle}` : catalogueContext?.famille ? ` · famille du catalogue : ${catalogueContext.famille}` : ''}
          {' · '}empreinte {identity?.empreinte || '—'}
        </p>
        {previous.length ? (
          <p className="mt-1 text-xs text-text-muted">{previous.length} extraction(s) déjà enregistrée(s) pour cette révision. Aucun nouveau dépôt n’est nécessaire.</p>
        ) : (
          <p className="mt-1 text-xs text-text-muted">Aucune extraction enregistrée pour cette révision.</p>
        )}
        {!method ? (
          <div className="mt-3 flex flex-wrap gap-2">
            <Button type="button" onClick={() => setMethod('copilot')}>Extraction assistée par Copilot professionnel</Button>
            <Button type="button" disabled={!access.canUpdate || busy} onClick={startManual}>Saisie manuelle à partir du document original</Button>
          </div>
        ) : null}
        {catalogueContext ? (
          <p className="mt-1 text-xs text-text-muted">
            Contexte du catalogue, distinct du document
            {catalogueContext.code ? ` · code ${catalogueContext.code}` : ''}
            {catalogueContext.site ? ` · ${catalogueContext.site}` : ''}
            {catalogueContext.organisation ? ` · ${catalogueContext.organisation}` : ''}
            {catalogueContext.famille ? ` · ${catalogueContext.famille}` : ''}
            {catalogueContext.categorie ? ` · ${catalogueContext.categorie}` : ''}.
          </p>
        ) : null}
      </div>

      {pdfUrl ? null : <p className="text-sm text-text-muted">Ouverture du PDF original.</p>}

      {method === 'copilot' ? <>
      <div className="flex flex-col gap-3 rounded border border-border bg-surface p-3">
        <label className="flex flex-col gap-1 text-sm">
          Famille, si elle est connue
          <Select value={famille} onChange={(event) => setFamille(event.target.value)} aria-label="Famille" disabled={!identity || busy}>
            <option value="">Famille non précisée</option>
            {families.map((item) => <option key={item.code} value={item.code}>{item.libelle}</option>)}
          </Select>
        </label>
        <div className="flex flex-wrap gap-2">
          <Button type="button" onClick={generate} disabled={!identity || !access.canView || busy}>Préparer le prompt</Button>
          <Button type="button" onClick={copyPrompt} disabled={!prompt || busy}>Copier le prompt</Button>
          <Button type="button" onClick={() => setShowPrompt((value) => !value)} disabled={!prompt}>
            {showPrompt ? 'Masquer le prompt' : 'Afficher le prompt complet'}
          </Button>
        </div>
        {showPrompt ? (
          <textarea readOnly rows={12} value={prompt} aria-label="Prompt à copier" className="w-full rounded border border-border bg-bg px-3 py-2 text-xs" />
        ) : null}
      </div>

      <div className="flex flex-col gap-2 rounded border border-border bg-surface p-3">
        <p className="text-sm">Résultat Copilot</p>
        <textarea
          rows={8}
          value={raw}
          onChange={(event) => { setRaw(event.target.value); setNormalized(''); setChecked(null); setSaved(null) }}
          aria-label="Résultat JSON"
          placeholder="Collez le JSON ralab5.ftp.import.v2"
          disabled={!identity || busy}
          className="w-full rounded border border-border bg-bg px-3 py-2 text-xs"
        />
        <Button type="button" onClick={checkResult} disabled={!identity || !raw.trim() || busy}>Contrôler le résultat</Button>
        {normalized && normalized !== raw ? (
          <p className="text-xs text-text-muted">Le texte affiché reste le collage original. Le JSON normalisé est utilisé pour le contrôle et l’enregistrement.</p>
        ) : null}
      </div>

      {interpretation ? (
        <div className="flex flex-col gap-3 rounded border border-border bg-surface p-3">
          <h3 className="text-sm font-medium">Informations détectées</h3>
          {products.map((item) => (
            <article key={item.temp_id} className="rounded border border-border p-2 text-sm">
              <p className="font-medium">{item.designation}</p>
              <p className="text-xs text-text-muted">{item.reference || 'sans référence'} · {item.famille_code || 'famille non indiquée'}</p>
              <p className="text-xs">Formulations : {item.formulations.map((form) => form.designation).join(', ') || 'aucune'}</p>
            </article>
          ))}
          {(() => {
            const preview = groupSheet({
              resultats: results.map((item, index) => ({
                cle: `apercu-${index}`,
                resolution: item.resolution || 'connu',
                parametre_code: item.parametre_code || '',
                original: item,
              })),
              series: series.map((item, index) => ({
                cle: item.temp_id || `serie-${index}`,
                original: item,
                points: item.points || [],
              })),
            })
            const blocks = [
              ['Identification documentaire', preview.documentary],
              ['Identification du produit et classification', preview.classification],
              ['Organisations et provenance', preview.contacts],
              ['Composition et constituants', preview.constituentRows],
              ['Caractéristiques du liant', preview.binder],
              ['Caractéristiques du mélange', preview.mixture],
              ['Classification documentaire', preview.normative || []],
              ['Périodes documentaires', preview.periods || []],
              ['Informations non rattachées', preview.unassigned],
            ]
            return (
              <div className="flex flex-col gap-2">
                {blocks.filter(([, rows]) => rows?.length).map(([title, rows]) => (
                  <section key={title}>
                    <p className="text-xs font-medium">{title}</p>
                    {rows.map((item) => (
                      <p key={item.cle} className="text-xs">
                        {item.original?.libelle || item.parametre_code} · {item.original?.nature} · {valueText(item.original || {})}
                      </p>
                    ))}
                  </section>
                ))}
                {preview.performances.map((group) => (
                  <section key={group.id}>
                    <p className="text-xs font-medium">{group.label}</p>
                    {group.rows.map((item) => (
                      <p key={item.cle} className="text-xs">{item.original?.libelle} · {valueText(item.original || {})}</p>
                    ))}
                    {group.series.map((item) => (
                      <p key={item.cle} className="text-xs">Série {item.original?.libelle || item.original?.famille_serie} · {(item.points || []).length} point(s)</p>
                    ))}
                  </section>
                ))}
                {[
                  ['Composition', preview.constituents],
                  ['Granulométrie', preview.composition],
                  ['Fractions', preview.fractions || []],
                  ['Autres séries', preview.autres || []],
                ].flatMap(([title, items]) => (items || []).map((item) => (
                  <p key={`${title}-${item.cle}`} className="text-xs">
                    {title} · {item.original?.libelle || item.original?.famille_serie || 'Série'} · {(item.points || []).length} point(s)
                    {(item.original?.axes || []).length ? ` · ${(item.original.axes || []).map((axis) => axis.nom).join(' × ')}` : ''}
                  </p>
                )))}
              </div>
            )
          })()}
          {(interpretation.avertissements || []).map((item) => <p key={item} className="text-xs">{item}</p>)}
          {(interpretation.contradictions || []).map((item) => <p key={item.sujet} className="text-xs">{item.sujet} : {item.detail}</p>)}
          <Button type="button" variant="primary" onClick={save} disabled={!checked || !access.canUpdate || busy}>Enregistrer l’extraction</Button>
          <p className="text-xs text-text-muted">Les résultats restent candidats. Aucune publication n’est faite.</p>
        </div>
      ) : null}
      </> : null}

      {saved ? <p className="text-xs text-text-muted">Statut : {saved.statut}.</p> : null}
    </section>
    </DocumentWorkspace>
  )
}
