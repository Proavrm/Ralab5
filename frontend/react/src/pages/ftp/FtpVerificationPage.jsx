import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import Button from '@/components/ui/Button'
import Input from '@/components/ui/Input'
import { FicheMain, FichePageShell, FicheTopbar, SectionCard } from '@/components/layout/FicheLayout'
import { useFtpAccess } from '@/lib/ftp/access'
import { familyLabel, parameterByCode, statusLabel } from '@/lib/ftp/demoData'
import { useFtpDemo } from '@/lib/ftp/FtpDemoProvider'

export default function FtpVerificationPage() {
  const { documentId } = useParams()
  const navigate = useNavigate()
  const demo = useFtpDemo()
  const access = useFtpAccess()
  const document = demo.documents.find((item) => item.id === documentId) || null
  const [selected, setSelected] = useState(() => document?.detected?.map((item) => item.tempId) || [])
  const [message, setMessage] = useState('')
  const [drafts, setDrafts] = useState({})
  const values = demo.values.filter((item) => item.documentId === documentId)
  const products = demo.products.filter((item) => document?.productIds?.includes(item.id))

  if (!document) {
    return (
      <FichePageShell>
        <FicheTopbar eyebrow="Référentiels techniques" title="Document introuvable" backLabel="Retour" onBack={() => navigate('/ftp')} />
      </FichePageShell>
    )
  }

  const contradictions = values.filter((item) => item.status === 'contredit')
  const missing = values.filter((item) => item.status === 'absent' || item.value == null)

  function saveCorrection(valueId) {
    const draft = drafts[valueId]
    if (!draft || !access.canUpdate) return
    demo.correctValue(valueId, {
      value: draft.value === '' ? null : Number(draft.value.replace(',', '.')),
      originalValue: draft.value,
      status: 'a_verifier',
    })
    setMessage('Correction enregistrée dans la session. Le document original n’est pas modifié.')
  }

  function publish(productId) {
    const result = demo.validateProduct(productId)
    setMessage(result.message)
  }

  return (
    <FichePageShell>
      <FicheTopbar eyebrow="Vérification documentaire" title={document.fileName} backLabel="Référentiel FTP" onBack={() => navigate('/ftp')}>
        <span className="text-xs text-text-muted">{statusLabel(document.status)} · {document.hash}</span>
      </FicheTopbar>
      <FicheMain>
        <p className="text-xs text-text-muted">Jeu d’illustration. Aucun fichier réel n’est stocké. La confiance Copilot ne constitue pas une validation.</p>
        {document.status === 'en_attente' ? (
          <p className="text-sm">Ce document est connu par son empreinte et n’est pas encore traité. Reprendre le traitement ne crée pas un second fichier.</p>
        ) : null}
        <div className="grid gap-4 lg:grid-cols-[0.8fr_1.2fr]">
          <SectionCard title="Document original">
            <p className="text-sm">Révision {document.revision || '—'} · {document.documentDate || 'date absente'}</p>
            <p className="mt-2 whitespace-pre-wrap text-sm">{document.excerpt}</p>
            <p className="mt-2 text-xs text-text-muted">Prompt {document.promptVersion || 'non généré'} · famille {familyLabel(document.familyCode)}</p>
          </SectionCard>
          <div className="flex flex-col gap-4">
            {document.detected?.length ? (
              <SectionCard title="Produits détectés" subtitle="Sélectionnez les produits à intégrer. Les autres restent hors référentiel.">
                {document.detected.map((item) => (
                  <label key={item.tempId} className="flex items-start gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={selected.includes(item.tempId)}
                      onChange={() => setSelected((current) => (
                        current.includes(item.tempId)
                          ? current.filter((id) => id !== item.tempId)
                          : [...current, item.tempId]
                      ))}
                    />
                    <span>{item.designation} · {item.reference} · confiance {item.confidence ?? '—'}</span>
                  </label>
                ))}
                <Button
                  className="mt-3"
                  variant="primary"
                  disabled={!access.canCreate || !selected.length}
                  onClick={() => {
                    const created = demo.integrateDetected({ documentId: document.id, tempIds: selected })
                    setMessage(created.products.length ? `${created.products.length} produit(s) intégré(s) à vérifier.` : 'Aucun produit sélectionné.')
                  }}
                >
                  Intégrer la sélection
                </Button>
              </SectionCard>
            ) : null}

            <SectionCard title="Valeurs extraites">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border text-left text-xs text-text-muted">
                    <th className="py-1 pr-2 font-medium">Paramètre</th>
                    <th className="py-1 pr-2 font-medium">Original</th>
                    <th className="py-1 pr-2 font-medium">Normalisé</th>
                    <th className="py-1 pr-2 font-medium">Conditions</th>
                    <th className="py-1 font-medium">Contrôle</th>
                  </tr>
                </thead>
                <tbody>
                  {values.map((item) => {
                    const draft = drafts[item.id] || { value: item.originalValue || '' }
                    return (
                      <tr key={item.id} className="border-b border-border align-top">
                        <td className="py-2 pr-2">{parameterByCode(item.parameterCode)?.label || item.parameterCode}</td>
                        <td className="py-2 pr-2">{item.value == null ? 'Absent' : `${item.originalValue || item.value} ${item.originalUnit}`}</td>
                        <td className="py-2 pr-2">{item.value == null ? '—' : `${item.value} ${item.normalizedUnit}`}</td>
                        <td className="py-2 pr-2">{item.conditions || '—'} · {item.method || '—'} · p. {item.page ?? '—'} · {item.location || '—'}</td>
                        <td className="py-2">
                          <div className="flex flex-col gap-1">
                            <span>{statusLabel(item.status)} · confiance {item.confidence ?? '—'}</span>
                            <Input
                              value={draft.value}
                              aria-label={`Correction ${item.parameterCode}`}
                              onChange={(event) => setDrafts((current) => ({ ...current, [item.id]: { value: event.target.value } }))}
                            />
                            <Button size="sm" disabled={!access.canUpdate} onClick={() => saveCorrection(item.id)}>Corriger</Button>
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
              {missing.length ? <p className="mt-2 text-xs text-text-muted">Valeurs absentes : {missing.map((item) => item.parameterCode).join(', ') || 'voir les lignes vides'}.</p> : null}
              {contradictions.length ? <p className="mt-1 text-xs text-danger">Contradiction : {contradictions.map((item) => `${item.parameterCode} p. ${item.page}`).join(', ')}.</p> : null}
            </SectionCard>

            <SectionCard title="Produits liés">
              {products.length === 0 ? <p className="text-sm text-text-muted">Aucun produit intégré pour ce document.</p> : null}
              {products.map((product) => (
                <div key={product.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-border py-2 text-sm last:border-0">
                  <button type="button" className="text-left text-nge" onClick={() => navigate(`/ftp/produits/${product.id}`)}>{product.designation}</button>
                  <Button size="sm" variant="primary" disabled={!access.canValidate} onClick={() => publish(product.id)}>Publier</Button>
                </div>
              ))}
              {!access.canValidate ? <p className="text-xs text-text-muted">La publication demande le droit Valider.</p> : null}
              {message ? <p className="text-sm">{message}</p> : null}
            </SectionCard>
          </div>
        </div>
      </FicheMain>
    </FichePageShell>
  )
}
