import { useEffect, useMemo, useState } from 'react'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import Modal from '@/components/ui/Modal'
import { copyTextToClipboard } from '@/lib/copilotPrompts'
import FtpDepotPanel from '@/components/ftp/FtpDepotPanel'
import { useFtpAccess } from '@/lib/ftp/access'
import {
  categoryLabel,
  familyLabel,
  FAMILIES,
  parameterByCode,
  statusLabel,
} from '@/lib/ftp/demoData'
import { illustrationHash, useFtpDemo } from '@/lib/ftp/FtpDemoProvider'
import { illustrationPasteFor, parseFtpImport } from '@/lib/ftp/parseImport'
import { associationRefusal, knownDocumentResume, NO_ACTIVE_DOCUMENT } from '@/lib/ftp/pickerFlow'
import { buildFtpPrompt } from '@/lib/ftp/prompts'

const STEPS = [
  { id: 'recherche', label: 'Recherche' },
  { id: 'depot', label: 'Dépôt' },
  { id: 'prompt', label: 'Prompt' },
  { id: 'resultat', label: 'Résultat' },
  { id: 'verification', label: 'Vérification' },
]

function selectionPayload(demo, product, version, formulation, capturedValues) {
  return {
    product_id: product.id,
    formulation_id: formulation?.id || version?.formulationId || null,
    technical_version_id: version?.id || '',
    document_revision_id: demo.documents.find((item) => item.productIds?.includes(product.id))?.id
      || product.documentIds?.[0]
      || '',
    designation: product.designation,
    family_code: product.familyCode,
    status: product.status,
    captured_values: capturedValues || demo.capture(product.id, version?.id, formulation?.id),
  }
}

export default function FtpPicker({
  open,
  mode = 'single',
  familyCode = '',
  onSelect,
  onClose,
}) {
  const demo = useFtpDemo()
  const access = useFtpAccess()
  const [step, setStep] = useState('recherche')
  const [query, setQuery] = useState('')
  const [family, setFamily] = useState(familyCode || '')
  const [productId, setProductId] = useState('')
  const [versionId, setVersionId] = useState('')
  const [formulationId, setFormulationId] = useState('')
  const [checked, setChecked] = useState([])
  const [fileName, setFileName] = useState('')
  const [depositFamily, setDepositFamily] = useState(familyCode || 'inconnue')
  const [documentId, setDocumentId] = useState('')
  const [promptNote, setPromptNote] = useState('')
  const [raw, setRaw] = useState('')
  const [parsed, setParsed] = useState(null)
  const [parseError, setParseError] = useState('')
  const [selectedTempIds, setSelectedTempIds] = useState([])
  const [draftValues, setDraftValues] = useState([])
  const [depositNotice, setDepositNotice] = useState('')
  const [flowError, setFlowError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!open) return
    setStep('recherche')
    setQuery('')
    setFamily(familyCode || '')
    setProductId('')
    setVersionId('')
    setFormulationId('')
    setChecked([])
    setFileName('')
    setDepositFamily(familyCode || 'inconnue')
    setDocumentId('')
    setPromptNote('')
    setRaw('')
    setParsed(null)
    setParseError('')
    setSelectedTempIds([])
    setDraftValues([])
    setDepositNotice('')
    setFlowError('')
    setBusy(false)
  }, [open, familyCode])

  const results = useMemo(() => {
    const needle = query.trim().toLowerCase()
    return demo.products.filter((product) => {
      if (family && product.familyCode !== family) return false
      if (!needle) return true
      return `${product.designation} ${product.reference}`.toLowerCase().includes(needle)
    })
  }, [demo.products, family, query])

  const product = demo.products.find((item) => item.id === productId) || null
  const version = product?.versions.find((item) => item.id === versionId) || product?.versions[0] || null
  const formulation = product?.formulations.find((item) => item.id === (formulationId || version?.formulationId)) || null
  const productValues = demo.values.filter((item) => item.productId === product?.id && (!version || item.versionId === version.id))
  const document = demo.documents.find((item) => item.id === documentId)
    || demo.documents.find((item) => item.productIds?.includes(product?.id))
    || null
  const activeDocument = demo.documents.find((item) => item.id === documentId) || null

  function toggleChecked(id) {
    setChecked((current) => (
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id]
    ))
  }

  function confirmExisting() {
    const chosenIds = mode === 'multiple' ? checked : [productId]
    const selection = mode === 'multiple'
      ? demo.products
        .filter((item) => chosenIds.includes(item.id))
        .map((item) => selectionPayload(demo, item, item.versions[0], item.formulations[0]))
      : [selectionPayload(demo, product, version, formulation)]
    if (!selection.length) return
    onSelect?.({ selection })
    onClose?.()
  }

  function onFile(file) {
    setFlowError('')
    if (!file || !access.canCreate) {
      setDepositNotice('Le dépôt demande le droit Créer.')
      return
    }
    const name = String(file.name || '').trim()
    if (!name) {
      setDepositNotice('Indiquez le nom du fichier d’illustration.')
      return
    }
    setFileName(name)
    setParsed(null)
    setDraftValues([])
    setRaw('')
    setPromptNote('')
    const hash = illustrationHash(name)
    const known = demo.findDocumentByHash(hash)
    if (known) {
      const resume = knownDocumentResume(known)
      setDocumentId(known.id)
      setDepositNotice(resume.message)
      if (known.detected?.length) setSelectedTempIds(known.detected.map((item) => item.tempId))
      setStep(resume.step)
      return
    }
    const created = demo.registerDeposit({ fileName: name, familyCode: depositFamily })
    setDocumentId(created.document.id)
    setDepositNotice(`Document actif : ${created.document.fileName} · empreinte ${created.document.hash} · en attente. Aucun fichier n’est écrit sur le disque.`)
    setStep('prompt')
  }

  function depositNamed() {
    onFile({ name: fileName })
  }

  async function copyPrompt() {
    if (!activeDocument) {
      setPromptNote(NO_ACTIVE_DOCUMENT)
      return
    }
    const prompt = buildFtpPrompt({
      familyCode: activeDocument.familyCode || depositFamily,
      fileName: activeDocument.fileName,
      hash: activeDocument.hash,
    })
    const ok = await copyTextToClipboard(prompt)
    setPromptNote(ok ? 'Prompt copié. Joignez le fichier vous-même dans Copilot. Aucun envoi n’est fait depuis RaLab5.' : 'Copie impossible depuis ce navigateur. Le prompt reste affiché : sélectionnez-le à la main.')
  }

  function insertIllustration() {
    if (!activeDocument) {
      setParseError(NO_ACTIVE_DOCUMENT)
      return
    }
    setRaw(illustrationPasteFor(activeDocument.fileName))
    setParseError('')
  }

  function readPasted() {
    setParseError('')
    setFlowError('')
    if (!activeDocument) {
      setParseError(NO_ACTIVE_DOCUMENT)
      return
    }
    try {
      const next = parseFtpImport(raw)
      const refusal = associationRefusal(activeDocument.fileName, next.document.fileName)
      if (refusal) {
        setParsed(null)
        setDraftValues([])
        setParseError(refusal)
        return
      }
      if (!next.products.length) {
        setParsed(null)
        setParseError('Le résultat ne contient aucun produit désigné. Rien n’est intégré.')
        return
      }
      setParsed(next)
      setDraftValues(next.values)
      setSelectedTempIds(next.products.map((item) => item.tempId))
      setStep('verification')
    } catch (error) {
      setParsed(null)
      setDraftValues([])
      setParseError(error?.message || 'Lecture impossible. Corrigez le collage pour reprendre.')
    }
  }

  function updateDraft(index, value) {
    setDraftValues((current) => current.map((item, itemIndex) => (
      itemIndex === index
        ? {
            ...item,
            value: value === '' ? null : value,
            originalValue: value,
            status: value === '' ? 'absent' : 'a_verifier',
          }
        : item
    )))
  }

  function integrateAndSelect() {
    if (busy) return
    setFlowError('')
    if (!activeDocument) {
      setFlowError(NO_ACTIVE_DOCUMENT)
      return
    }
    if (!parsed) {
      setFlowError('Aucun résultat lu. Collez un JSON au format ralab5.ftp.import.v1 avant de valider.')
      return
    }
    const refusal = associationRefusal(activeDocument.fileName, parsed.document.fileName)
    if (refusal) {
      setFlowError(refusal)
      return
    }
    if (!selectedTempIds.length) {
      setFlowError('Cochez au moins un produit détecté. Rien n’est intégré.')
      return
    }
    if (!access.canCreate || !access.canValidate) {
      setFlowError('La validation et l’intégration demandent les droits Créer et Valider.')
      return
    }
    if (parsed.contradictions?.length) {
      setFlowError('Une contradiction est encore signalée. Rien n’est intégré. Reprenez le résultat avant de valider.')
      return
    }
    setBusy(true)
    const created = demo.integrateParsed({
      documentId: activeDocument.id,
      parsed: { ...parsed, values: draftValues },
      selectedTempIds,
    })
    if (!created.products.length) {
      setBusy(false)
      setFlowError('Aucun produit coché n’a été intégré.')
      return
    }
    const blocked = created.products.some((item) => demo.validateProduct(item.id).ok === false)
    if (blocked) {
      setBusy(false)
      setFlowError('Le produit est intégré dans la session, mais une contradiction empêche la publication. Le sélecteur reste ouvert.')
      return
    }
    const selection = created.products.map((item) => selectionPayload(
      demo,
      { ...item, status: 'publiee' },
      item.versions[0],
      item.formulations[0],
      created.values
        .filter((value) => value.productId === item.id)
        .map((value) => ({ ...value, status: value.status === 'a_verifier' ? 'publiee' : value.status })),
    ))
    onSelect?.({ selection: mode === 'multiple' ? selection : selection.slice(0, 1) })
    onClose?.()
  }

  return (
    <Modal open={open} onClose={onClose} title="Choisir une fiche technique produit" size="4xl">
      <div className="flex flex-col gap-4">
        <p className="text-xs text-text-muted">Jeu d’illustration. Le sélecteur ne lit pas la page qui l’a ouvert.</p>
        <div className="flex flex-wrap gap-2">
          {STEPS.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-pressed={step === item.id}
              className={`rounded border px-2 py-1 text-xs ${step === item.id ? 'border-nge bg-nge text-white' : 'border-border text-text-muted'}`}
              onClick={() => setStep(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>

        {step === 'recherche' ? (
          <div className="flex flex-col gap-3">
            <div className="grid gap-2 sm:grid-cols-[1fr_180px]">
              <Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Désignation ou référence" aria-label="Recherche FTP" />
              <Select value={family} onChange={(event) => setFamily(event.target.value)} aria-label="Famille">
                <option value="">Toutes les familles</option>
                {FAMILIES.filter((item) => item.code !== 'inconnue').map((item) => (
                  <option key={item.code} value={item.code}>{item.label}</option>
                ))}
              </Select>
            </div>
            <div className="overflow-hidden rounded border border-border">
              {results.map((item) => (
                <label key={item.id} className="flex items-center gap-3 border-b border-border px-3 py-2 text-sm last:border-0">
                  {mode === 'multiple' ? (
                    <input type="checkbox" checked={checked.includes(item.id)} onChange={() => toggleChecked(item.id)} />
                  ) : (
                    <input type="radio" name="ftp-product" checked={productId === item.id} onChange={() => setProductId(item.id)} />
                  )}
                  <span className="min-w-0 flex-1">
                    <span className="font-medium text-text">{item.designation}</span>
                    <span className="mt-0.5 block text-xs text-text-muted">{item.reference} · {familyLabel(item.familyCode)} · {statusLabel(item.status)}</span>
                  </span>
                </label>
              ))}
              {results.length === 0 ? <p className="px-3 py-6 text-sm text-text-muted">Aucun produit ne correspond.</p> : null}
            </div>
            {product ? (
              <div className="grid gap-3 border-t border-border pt-3 md:grid-cols-2">
                <div className="flex flex-col gap-2">
                  <Select value={version?.id || ''} onChange={(event) => setVersionId(event.target.value)} aria-label="Version technique">
                    {product.versions.map((item) => (
                      <option key={item.id} value={item.id}>{item.label} · {item.formulationId ? 'avec formulation' : 'sans formulation'}</option>
                    ))}
                  </Select>
                  <Select value={formulation?.id || ''} onChange={(event) => setFormulationId(event.target.value)} aria-label="Formulation">
                    <option value="">Sans formulation</option>
                    {product.formulations.map((item) => (
                      <option key={item.id} value={item.id}>{item.label}</option>
                    ))}
                  </Select>
                  <p className="text-xs text-text-muted">
                    {document ? `${document.fileName} · ${document.excerpt}` : 'Aucun document original'}
                  </p>
                </div>
                <table className="w-full text-xs">
                  <tbody>
                    {productValues.map((item) => (
                      <tr key={item.id} className="border-b border-border">
                        <td className="py-1 pr-2">{parameterByCode(item.parameterCode)?.label || item.label || item.parameterCode}</td>
                        <td className="py-1">{item.value == null ? 'Absent' : `${item.originalValue || item.value} ${item.originalUnit}`}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
            <div className="flex flex-wrap justify-end gap-2">
              <Button onClick={() => setStep('depot')} disabled={!access.canCreate}>Déposer</Button>
              <Button variant="primary" onClick={confirmExisting} disabled={mode === 'multiple' ? checked.length === 0 : !product}>Sélectionner</Button>
            </div>
            {!access.canCreate ? <p className="text-xs text-text-muted">Le dépôt demande le droit Créer.</p> : null}
          </div>
        ) : null}

        {step === 'depot' ? (
          <div className="flex flex-col gap-3">
            <Select value={depositFamily} onChange={(event) => setDepositFamily(event.target.value)} aria-label="Famille du document">
              {FAMILIES.map((item) => <option key={item.code} value={item.code}>{item.label}</option>)}
            </Select>
            <label className="flex flex-col gap-1 text-xs text-text-muted">
              Nom du fichier d’illustration
              <Input
                value={fileName}
                onChange={(event) => setFileName(event.target.value)}
                placeholder="bitume-session-exemple.pdf"
                aria-label="Nom du fichier d’illustration"
              />
            </label>
            <div className="flex flex-wrap gap-2">
              <Button variant="primary" onClick={depositNamed} disabled={!access.canCreate || !fileName.trim()}>Enregistrer ce dépôt</Button>
            </div>
            <label className="flex cursor-pointer flex-col items-center gap-2 rounded border border-dashed border-border px-4 py-6 text-sm text-text-muted">
              Ou choisir un fichier local d’illustration
              <input
                type="file"
                className="text-xs"
                onChange={(event) => onFile(event.target.files?.[0])}
                disabled={!access.canCreate}
              />
            </label>
            {depositNotice ? <p className="text-sm text-text">{depositNotice}</p> : null}
            <p className="text-xs text-text-muted">La répétition par nom reste dans cette session et n’écrit rien. Essayez liant-exemple.pdf, couple-exemple.pdf ou gb014-exemple-revc.pdf. Le formulaire suivant dépose le PDF réel, avec les mêmes règles, sans modifier le chantier de la page appelante.</p>
            <FtpDepotPanel />
          </div>
        ) : null}

        {step === 'prompt' ? (
          <div className="flex flex-col gap-3">
            {activeDocument ? (
              <>
                <p className="text-sm">
                  {activeDocument.status === 'en_attente'
                    ? 'Document actif identifié. Aucun envoi vers Copilot. Le prompt se copie ici, puis vous joignez le fichier vous-même.'
                    : 'Document actif identifié. Le traitement déjà commencé n’est pas recopié.'}
                </p>
                <p className="text-xs text-text-muted">
                  {activeDocument.fileName} · empreinte {activeDocument.hash} · {statusLabel(activeDocument.status)} · {familyLabel(activeDocument.familyCode)}
                </p>
                {depositNotice ? <p className="text-xs text-text">{depositNotice}</p> : null}
                <textarea
                  readOnly
                  rows={6}
                  className="w-full rounded border border-border bg-bg px-3 py-2 text-xs"
                  aria-label="Prompt à copier"
                  value={buildFtpPrompt({
                    familyCode: activeDocument.familyCode || depositFamily,
                    fileName: activeDocument.fileName,
                    hash: activeDocument.hash,
                  })}
                />
                <div className="flex flex-wrap gap-2">
                  <Button onClick={copyPrompt}>Copier le prompt</Button>
                  <Button variant="primary" onClick={() => setStep('resultat')}>Coller le résultat</Button>
                </div>
                {promptNote ? <p className="text-xs text-text">{promptNote}</p> : null}
              </>
            ) : (
              <>
                <p className="text-sm">{NO_ACTIVE_DOCUMENT}</p>
                <Button onClick={() => setStep('depot')}>Revenir au dépôt</Button>
              </>
            )}
          </div>
        ) : null}

        {step === 'resultat' ? (
          <div className="flex flex-col gap-3">
            {activeDocument ? (
              <p className="text-xs text-text-muted">Document actif : {activeDocument.fileName} · empreinte {activeDocument.hash}. Le JSON doit citer ce même fichier.</p>
            ) : (
              <p className="text-sm">{NO_ACTIVE_DOCUMENT}</p>
            )}
            <textarea
              value={raw}
              onChange={(event) => { setRaw(event.target.value); setParseError('') }}
              rows={8}
              className="w-full rounded border border-border bg-bg px-3 py-2 text-sm"
              aria-label="Résultat Copilot"
              placeholder="Collez ici le JSON ralab5.ftp.import.v1"
              disabled={!activeDocument}
            />
            {parseError ? <p className="text-sm text-danger">{parseError}</p> : null}
            <div className="flex flex-wrap gap-2">
              <Button onClick={insertIllustration} disabled={!activeDocument}>Insérer le résultat d’illustration</Button>
              <Button variant="primary" onClick={readPasted} disabled={!activeDocument}>Lire le résultat</Button>
              {!activeDocument ? <Button onClick={() => setStep('depot')}>Revenir au dépôt</Button> : null}
            </div>
          </div>
        ) : null}

        {step === 'verification' ? (
          <div className="flex flex-col gap-3">
            {parsed ? (
              <>
                <p className="text-sm">Produits détectés. Cochez ceux à intégrer. La confiance affichée ne valide rien.</p>
                <p className="text-xs text-text-muted">Document actif : {activeDocument?.fileName} · empreinte {activeDocument?.hash}</p>
                {parsed.products.map((item) => (
                  <label key={item.tempId} className="flex items-start gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={selectedTempIds.includes(item.tempId)}
                      onChange={() => setSelectedTempIds((current) => (
                        current.includes(item.tempId)
                          ? current.filter((id) => id !== item.tempId)
                          : [...current, item.tempId]
                      ))}
                    />
                    <span>
                      {item.designation} · {item.reference} · formulation {item.formulationLabel || 'aucune'} · version {item.versionLabel || '—'} · confiance {item.confidence ?? '—'}
                    </span>
                  </label>
                ))}
                <div className="overflow-hidden rounded border border-border">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-border text-left text-text-muted">
                        <th className="px-2 py-1">Paramètre</th>
                        <th className="px-2 py-1">Valeur corrigée</th>
                        <th className="px-2 py-1">Unité</th>
                        <th className="px-2 py-1">Conditions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {draftValues.map((item, index) => (
                        <tr key={`${item.productTempId}-${item.parameterCode}-${index}`} className="border-b border-border">
                          <td className="px-2 py-1">{item.label || item.parameterCode}</td>
                          <td className="px-2 py-1">
                            <Input
                              value={item.value ?? ''}
                              onChange={(event) => updateDraft(index, event.target.value)}
                              aria-label={`Corriger ${item.label || item.parameterCode}`}
                            />
                          </td>
                          <td className="px-2 py-1">{item.originalUnit || item.normalizedUnit || '—'}</td>
                          <td className="px-2 py-1">{item.conditions || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {parsed.missing?.length ? <p className="text-xs text-text-muted">Valeurs absentes : {parsed.missing.join(', ')}</p> : null}
                {parsed.warnings?.map((item) => (
                  <p key={item} className="text-xs text-text-muted">{item}</p>
                ))}
                {flowError ? <p className="text-sm text-danger">{flowError}</p> : null}
                {!access.canValidate ? <p className="text-xs text-text-muted">La publication demande le droit Valider.</p> : null}
                <Button variant="primary" onClick={integrateAndSelect} disabled={busy || !selectedTempIds.length || !access.canCreate || !access.canValidate}>
                  Valider, intégrer et sélectionner
                </Button>
              </>
            ) : !activeDocument ? (
              <>
                <p className="text-sm">{NO_ACTIVE_DOCUMENT}</p>
                <Button onClick={() => setStep('depot')}>Revenir au dépôt</Button>
              </>
            ) : activeDocument.detected?.length ? (
              <>
                <p className="text-sm">{depositNotice || `${activeDocument.fileName} contient plusieurs produits. Le fichier d’origine n’est pas recopié.`}</p>
                {activeDocument.detected.map((item) => (
                  <label key={item.tempId} className="flex items-start gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={selectedTempIds.includes(item.tempId)}
                      onChange={() => setSelectedTempIds((current) => (
                        current.includes(item.tempId)
                          ? current.filter((id) => id !== item.tempId)
                          : [...current, item.tempId]
                      ))}
                    />
                    <span>{item.designation} · {categoryLabel(item.categoryCode)} · formulation {item.formulationLabel || 'aucune'} · {familyLabel(item.familyCode)}</span>
                  </label>
                ))}
                {flowError ? <p className="text-sm text-danger">{flowError}</p> : null}
                <Button
                  variant="primary"
                  disabled={busy || !selectedTempIds.length || !access.canCreate || !access.canValidate}
                  onClick={() => {
                    if (busy) return
                    setFlowError('')
                    if (!access.canCreate || !access.canValidate) {
                      setFlowError('La validation et l’intégration demandent les droits Créer et Valider.')
                      return
                    }
                    setBusy(true)
                    const created = demo.integrateDetected({ documentId: activeDocument.id, tempIds: selectedTempIds })
                    if (!created?.products?.length) {
                      setBusy(false)
                      setFlowError('Aucun produit coché n’a été intégré. Le fichier d’origine reste unique.')
                      return
                    }
                    const blocked = created.products.some((item) => demo.validateProduct(item.id).ok === false)
                    if (blocked) {
                      setBusy(false)
                      setFlowError('Une contradiction empêche la publication. Le sélecteur reste ouvert.')
                      return
                    }
                    const selection = created.products.map((item) => selectionPayload(
                      demo,
                      { ...item, status: 'publiee' },
                      item.versions[0],
                      item.formulations[0],
                      [],
                    ))
                    onSelect?.({ selection: mode === 'multiple' ? selection : selection.slice(0, 1) })
                    onClose?.()
                  }}
                >
                  Valider, intégrer et sélectionner
                </Button>
              </>
            ) : (
              <div className="flex flex-col gap-2">
                <p className="text-sm">{depositNotice || `${activeDocument.fileName} · ${statusLabel(activeDocument.status)}`}</p>
                <p className="text-xs text-text-muted">{activeDocument.fileName} · empreinte {activeDocument.hash}</p>
                <p className="text-xs text-text-muted">{activeDocument.excerpt}</p>
                <p className="text-xs text-text-muted">Ce dialogue ne quitte pas la page appelante. Fermer ici n’intègre aucun produit.</p>
              </div>
            )}
          </div>
        ) : null}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3">
          <p className="text-xs text-text-muted">Annuler ou fermer n’intègre rien et laisse la page appelante inchangée.</p>
          <Button onClick={onClose}>Annuler</Button>
        </div>
      </div>
    </Modal>
  )
}
