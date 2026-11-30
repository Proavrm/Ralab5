import { useState } from 'react'
import Button from '@/components/ui/Button'
import Input from '@/components/ui/Input'
import { copyTextToClipboard } from '@/lib/copilotPrompts'
import { useFtpAccess } from '@/lib/ftp/access'
import { prepareFtpCopilotPaste } from '@/lib/ftp/copilotPaste'
import { describeExtraction, documentaryIdentity } from '@/lib/ftp/documentDeposit'
import { ftpDocumentApi } from '@/services/api'

export default function FtpAnalysePanel({ revision }) {
  const access = useFtpAccess()
  const identity = documentaryIdentity(revision?.revision)
  const [famille, setFamille] = useState('')
  const [prompt, setPrompt] = useState('')
  const [raw, setRaw] = useState('')
  const [normalized, setNormalized] = useState('')
  const [checked, setChecked] = useState(null)
  const [saved, setSaved] = useState(null)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function generate() {
    if (!identity || !access.canView) return
    setBusy(true)
    setError('')
    setNotice('Préparation du prompt.')
    try {
      const response = await ftpDocumentApi.prompt(identity.revisionId, famille.trim())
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
      : 'Copie impossible depuis ce navigateur. Sélectionnez le prompt à la main.')
  }

  function parsedResult() {
    const prepared = prepareFtpCopilotPaste(raw)
    setNormalized(prepared.normalized)
    return prepared
  }

  async function checkResult() {
    if (!identity) return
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
    if (!identity || !checked || !access.canUpdate) return
    setBusy(true)
    setError('')
    try {
      const response = await ftpDocumentApi.saveExtraction(identity.revisionId, parsedResult().data)
      setSaved(response)
      setNotice(describeExtraction(response))
    } catch (reason) {
      setSaved(null)
      setError(reason?.message || 'L’enregistrement a échoué.')
    } finally {
      setBusy(false)
    }
  }

  const interpretation = checked?.interpretation
  const products = interpretation?.produits || []
  const results = interpretation?.resultats || []

  return (
    <section className="flex flex-col gap-3 rounded border border-border bg-surface p-3">
      <h2 className="text-sm font-medium">Analyse documentaire</h2>
      {!identity ? (
        <p className="text-sm">Aucun document actif. Déposez un PDF pour obtenir une révision et son empreinte.</p>
      ) : (
        <p className="text-xs text-text-muted">
          Document actif : révision {identity.revisionId} · empreinte {identity.empreinte}. Le nom du fichier n’identifie pas le document.
        </p>
      )}
      <ol className="flex flex-col gap-3 text-sm">
        <li>
          <p>1. Document actif. 2. Famille facultative.</p>
          <Input
            value={famille}
            onChange={(event) => setFamille(event.target.value)}
            placeholder="Code de famille, si elle est connue"
            aria-label="Famille présélectionnée"
            disabled={!identity || busy}
          />
        </li>
        <li className="flex flex-col gap-2">
          <p>3. Génération du prompt. 4. Copie.</p>
          <div className="flex flex-wrap gap-2">
            <Button type="button" onClick={generate} disabled={!identity || !access.canView || busy}>Préparer le prompt</Button>
            <Button type="button" onClick={copyPrompt} disabled={!prompt || busy}>Copier le prompt</Button>
          </div>
          <textarea readOnly rows={6} value={prompt} aria-label="Prompt à copier" className="w-full rounded border border-border bg-bg px-3 py-2 text-xs" />
        </li>
        <li className="flex flex-col gap-2">
          <p>5. Collage du résultat. 6. Contrôle de compatibilité.</p>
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
        </li>
        {interpretation ? (
          <li className="flex flex-col gap-2">
            <p>7. Produits détectés. 8. Résultats candidats.</p>
            {products.length === 0 ? <p className="text-xs text-text-muted">Aucun produit désigné.</p> : null}
            {products.map((item) => (
              <p key={item.temp_id} className="text-xs">
                {item.designation} · {item.reference || 'sans référence'} · formulations {item.formulations.map((form) => form.designation).join(', ') || 'aucune'}
              </p>
            ))}
            {results.map((item, index) => (
              <p key={`${item.produit_temp_id}-${index}`} className="text-xs text-text-muted">
                {item.libelle || item.parametre_code} · {item.nature} · {item.presence} · {item.resolution}
                {item.valeur != null ? ` · ${item.valeur} ${item.unite_originale}` : ''}
              </p>
            ))}
            {(interpretation.avertissements || []).map((item) => <p key={item} className="text-xs">{item}</p>)}
            {(interpretation.contradictions || []).map((item) => <p key={item.sujet} className="text-xs">{item.sujet} : {item.detail}</p>)}
          </li>
        ) : null}
        <li className="flex flex-col gap-2">
          <p>9. Enregistrement de l’extraction. 10. La vérification technique n’est pas ouverte.</p>
          <Button type="button" variant="primary" onClick={save} disabled={!checked || !access.canUpdate || busy}>Enregistrer l’extraction</Button>
          <p className="text-xs text-text-muted">Les résultats restent candidats. Aucune publication n’est faite.</p>
        </li>
      </ol>
      {notice ? <p className="text-sm">{notice}</p> : null}
      {error ? <p className="whitespace-pre-line text-sm text-red-700">{error}</p> : null}
      {saved ? <p className="text-xs text-text-muted">Statut : {saved.statut}. Extraction {saved.extraction_id}.</p> : null}
    </section>
  )
}
