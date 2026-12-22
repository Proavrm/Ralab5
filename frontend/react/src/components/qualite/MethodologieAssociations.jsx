/**
 * Administration des associations méthodologie–normes et procédures.
 * Les identifiants viennent du référentiel de la base en cours.
 */
import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { qualiteApi } from '@/services/api'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'

export default function MethodologieAssociations() {
  const qc = useQueryClient()
  const [code, setCode] = useState('PMT')
  const [principalId, setPrincipalId] = useState('')
  const [complementaryIds, setComplementaryIds] = useState([])
  const [procedureIds, setProcedureIds] = useState([])
  const [justification, setJustification] = useState('')
  const [error, setError] = useState('')

  const methodologies = useQuery({
    queryKey: ['qualite-methodologies'],
    queryFn: () => qualiteApi.normes.methodologies(),
  })
  const normes = useQuery({
    queryKey: ['qualite-normes-associations'],
    queryFn: () => qualiteApi.normes.list(),
  })
  const procedures = useQuery({
    queryKey: ['qualite-procedures-associations'],
    queryFn: () => qualiteApi.procedures.list(),
  })

  const selected = useMemo(
    () => (methodologies.data || []).find((item) => item.essai_code === code) || null,
    [methodologies.data, code],
  )

  useEffect(() => {
    if (!selected) return
    setPrincipalId(selected.principal?.norme_id ? String(selected.principal.norme_id) : '')
    setComplementaryIds((selected.complementaires || []).map((item) => Number(item.norme_id)))
    setProcedureIds((selected.procedures || []).map((item) => Number(item.procedure_id)))
  }, [selected])

  function loadSelection(nextCode) {
    const row = (methodologies.data || []).find((item) => item.essai_code === nextCode)
    setCode(nextCode)
    setPrincipalId(row?.principal?.norme_id ? String(row.principal.norme_id) : '')
    setComplementaryIds((row?.complementaires || []).map((item) => Number(item.norme_id)))
    setProcedureIds((row?.procedures || []).map((item) => Number(item.procedure_id)))
    setJustification('')
    setError('')
  }

  const save = useMutation({
    mutationFn: () => qualiteApi.normes.saveMethodology(code, {
      principal_norme_id: principalId ? Number(principalId) : null,
      complementary_norme_ids: complementaryIds,
      procedure_ids: procedureIds,
      justification: justification.trim(),
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['qualite-methodologies'] })
      qc.invalidateQueries({ queryKey: ['qualite-norme-associations'] })
      setError('')
    },
    onError: (err) => setError(err.message || 'Enregistrement impossible'),
  })

  return (
    <div className="flex flex-1 flex-col overflow-auto p-6 gap-4">
      <p className="text-[13px] text-text-muted">
        Les associations utilisent les identifiants du référentiel. Une feuille déjà créée conserve ses références.
      </p>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 max-w-4xl">
        <label className="text-[12px]">
          Méthodologie
          <Select
            value={code}
            onChange={(event) => loadSelection(event.target.value)}
            className="mt-1 text-sm"
          >
            {(methodologies.data || []).map((item) => (
              <option key={item.essai_code} value={item.essai_code}>
                {item.essai_code} — {item.essai_label}
              </option>
            ))}
          </Select>
        </label>
        <div className="text-[12px]">
          Configuration actuelle
          <p className="mt-1 text-[13px] font-medium">
            {selected?.principal
              ? `${selected.principal.canonical_code}${selected.principal.reference_edition_label ? ` · ${selected.principal.reference_edition_label}` : ''}`
              : 'Référence normative à configurer'}
          </p>
        </div>
        <label className="text-[12px]">
          Norme principale
          <Select value={principalId} onChange={(event) => setPrincipalId(event.target.value)} className="mt-1 text-sm">
            <option value="">Aucune</option>
            {(normes.data || []).map((item) => (
              <option key={item.uid} value={item.uid}>{item.canonical_code} — {item.title}</option>
            ))}
          </Select>
        </label>
        <div className="text-[12px]">
          Normes complémentaires
          <div className="mt-1 max-h-40 overflow-auto border border-border rounded p-2">
            {(normes.data || []).map((item) => (
              <label key={item.uid} className="flex items-center gap-2 text-[12px]">
                <input
                  type="checkbox"
                  checked={complementaryIds.includes(Number(item.uid))}
                  onChange={(event) => {
                    const id = Number(item.uid)
                    setComplementaryIds((current) => (
                      event.target.checked ? [...current, id] : current.filter((value) => value !== id)
                    ))
                  }}
                />
                {item.canonical_code}
              </label>
            ))}
          </div>
        </div>
        <div className="text-[12px] md:col-span-2">
          Procédures applicables
          <div className="mt-1 max-h-40 overflow-auto border border-border rounded p-2">
            {(procedures.data || []).length === 0 && <p className="text-text-muted">Aucune procédure dans le référentiel.</p>}
            {(procedures.data || []).map((item) => (
              <label key={item.uid} className="flex items-center gap-2 text-[12px]">
                <input
                  type="checkbox"
                  checked={procedureIds.includes(Number(item.uid))}
                  onChange={(event) => {
                    const id = Number(item.uid)
                    setProcedureIds((current) => (
                      event.target.checked ? [...current, id] : current.filter((value) => value !== id)
                    ))
                  }}
                />
                {item.code} — {item.title}
              </label>
            ))}
          </div>
        </div>
        <label className="text-[12px] md:col-span-2">
          Justification
          <Input value={justification} onChange={(event) => setJustification(event.target.value)} className="mt-1" />
        </label>
      </div>
      {error && <p className="text-[12px] text-danger">{error}</p>}
      <div>
        <Button
          size="sm"
          variant="primary"
          disabled={save.isPending || !justification.trim()}
          onClick={() => {
            if (!window.confirm('Enregistrer les associations de cette méthodologie ?')) return
            save.mutate()
          }}
        >
          Enregistrer les associations
        </Button>
      </div>
    </div>
  )
}
