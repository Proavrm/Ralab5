import { useEffect, useMemo, useState } from 'react'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import Modal from '@/components/ui/Modal'
import FtpAnalysePanel from '@/components/ftp/FtpAnalysePanel'
import FtpDepotPanel from '@/components/ftp/FtpDepotPanel'
import { useFtpAccess } from '@/lib/ftp/access'
import {
  categoryLabel,
  familyLabel,
  FAMILIES,
  parameterByCode,
  statusLabel,
} from '@/lib/ftp/demoData'
import { useFtpDemo } from '@/lib/ftp/FtpDemoProvider'
import { ftpDocumentApi } from '@/services/api'

const STEPS = [
  { id: 'recherche', label: 'Recherche' },
  { id: 'depot', label: 'Dépôt' },
]

function selectionPayload(demo, product, version, formulation, capturedValues) {
  return {
    product_id: product.id,
    formulation_id: formulation?.id || version?.formulationId || null,
    technical_version_id: version?.id || '',
    document_revision_id: '',
    designation: product.designation,
    family_code: product.familyCode,
    status: product.status,
    captured_values: capturedValues || demo.capture(product.id, version?.id, formulation?.id),
    illustration: true,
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
  const [revision, setRevision] = useState(null)
  const [live, setLive] = useState([])
  const [liveId, setLiveId] = useState('')

  useEffect(() => {
    if (!open) return
    setStep('recherche')
    setQuery('')
    setFamily(familyCode || '')
    setProductId('')
    setVersionId('')
    setFormulationId('')
    setChecked([])
    setRevision(null)
    setLiveId('')
  }, [open, familyCode])

  useEffect(() => {
    if (!open) return undefined
    let cancelled = false
    const handle = setTimeout(() => {
      ftpDocumentApi.searchFiches({ q: query, famille: family }).then((result) => {
        if (!cancelled) setLive((result.resultats || []).filter((item) => item.kind === 'version_publiee'))
      }).catch(() => { if (!cancelled) setLive([]) })
    }, 200)
    return () => { cancelled = true; clearTimeout(handle) }
  }, [open, query, family])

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

  function toggleChecked(id) {
    setChecked((current) => (
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id]
    ))
  }

  function confirmExisting() {
    const chosenLive = live.find((item) => String(item.version_id) === liveId)
    if (chosenLive && mode !== 'multiple') {
      onSelect?.({
        selection: [{
          product_id: chosenLive.produit_id,
          formulation_id: null,
          technical_version_id: chosenLive.version_id,
          document_revision_id: '',
          designation: chosenLive.nom,
          identifiant: chosenLive.identifiant,
          family_code: chosenLive.famille_code,
          status: 'publiee',
          captured_values: [],
        }],
      })
      onClose?.()
      return
    }
    const chosenIds = mode === 'multiple' ? checked : [productId]
    const selection = mode === 'multiple'
      ? demo.products
        .filter((item) => chosenIds.includes(item.id))
        .map((item) => selectionPayload(demo, item, item.versions[0], item.formulations[0]))
      : [selectionPayload(demo, product, version, formulation)]
    if (!selection.length || selection.some((item) => !item.product_id)) return
    onSelect?.({ selection })
    onClose?.()
  }

  return (
    <Modal open={open} onClose={onClose} title="Choisir une fiche technique produit" size="4xl">
      <div className="flex flex-col gap-4">
        <p className="text-xs text-text-muted">Les produits de cette liste restent un jeu d’illustration. Le dépôt et l’analyse utilisent l’identifiant de révision et l’empreinte calculés par le serveur.</p>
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
              {live.map((item) => (
                <label key={`live-${item.version_id}`} className="flex items-center gap-3 border-b border-border px-3 py-2 text-sm last:border-0">
                  <input type="radio" name="ftp-product" checked={liveId === String(item.version_id)} onChange={() => { setLiveId(String(item.version_id)); setProductId('') }} />
                  <span className="min-w-0 flex-1">
                    <span className="font-medium text-text">{item.identifiant}</span>
                    <span className="mt-0.5 block text-xs text-text-muted">{item.nom} · {item.famille} · dernière révision publiée</span>
                  </span>
                </label>
              ))}
              {results.map((item) => (
                <label key={item.id} className="flex items-center gap-3 border-b border-border px-3 py-2 text-sm last:border-0">
                  {mode === 'multiple' ? (
                    <input type="checkbox" checked={checked.includes(item.id)} onChange={() => toggleChecked(item.id)} />
                  ) : (
                    <input type="radio" name="ftp-product" checked={productId === item.id} onChange={() => { setProductId(item.id); setLiveId('') }} />
                  )}
                  <span className="min-w-0 flex-1">
                    <span className="font-medium text-text">{item.designation}</span>
                    <span className="mt-0.5 block text-xs text-text-muted">{item.reference} · {familyLabel(item.familyCode)} · {statusLabel(item.status)}</span>
                  </span>
                </label>
              ))}
              {results.length === 0 && live.length === 0 ? <p className="px-3 py-6 text-sm text-text-muted">Aucun produit ne correspond.</p> : null}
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
                    Illustration de session. {categoryLabel(product.categoryCode)}. Ce produit n’est pas un document PostgreSQL.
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
              <Button variant="primary" onClick={confirmExisting} disabled={mode === 'multiple' ? checked.length === 0 : !product && !liveId}>Sélectionner</Button>
            </div>
            {!access.canCreate ? <p className="text-xs text-text-muted">Le dépôt demande le droit Créer.</p> : null}
          </div>
        ) : null}

        {step === 'depot' ? (
          <div className="flex flex-col gap-3">
            <p className="text-xs text-text-muted">Le document actif est la révision renvoyée par le dépôt. Le nom du fichier ne sert pas d’identifiant.</p>
            <FtpDepotPanel onDeposited={setRevision} />
            <FtpAnalysePanel revision={revision} />
          </div>
        ) : null}
      </div>
    </Modal>
  )
}
