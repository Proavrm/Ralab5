import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import Modal from '@/components/ui/Modal'
import { fetchAuthorizedStorageBlobUrl, qualiteApi } from '@/services/api'
import { useLaboratoireCatalog } from '@/hooks/useLaboratoireCatalog'
import MetrologyConstat from './MetrologyConstat'
import { normalizeEquipmentStatus, worstStatusRow } from './metrologyUi'

const STATUS = {
  draft: 'Brouillon',
  in_progress: 'En cours',
  completed: 'Terminé',
  validated: 'Validé',
}
const CONCLUSION = {
  conforme: 'Conforme',
  non_conforme: 'Non conforme',
  a_completer: 'À compléter',
}

function blankMeasures(count) {
  return Array.from({ length: Math.max(count || 1, 1) }, (_, index) => ({
    position: index + 1,
    numeric_value: '',
  }))
}

function numbersOf(row) {
  return (row.measures || []).flatMap((measure) => {
    const raw = String(measure.numeric_value ?? '').trim().replace(',', '.')
    if (!raw) return []
    const value = Number(raw)
    return Number.isFinite(value) ? [value] : []
  })
}

function liveValue(row) {
  const numbers = numbersOf(row)
  if (!numbers.length) return null
  const method = row.calculation_method
  if (!method || method === 'average') return numbers.reduce((sum, value) => sum + value, 0) / numbers.length
  if (method === 'sum') return numbers.reduce((sum, value) => sum + value, 0)
  if (method === 'min') return Math.min(...numbers)
  if (method === 'max') return Math.max(...numbers)
  if (numbers.length === 1) return numbers[0]
  return null
}

function liveConformity(row, value) {
  if (!row.auto_conform || value == null) return null
  const low = row.tolerance_min
  const high = row.tolerance_max
  if (low == null && high == null) return null
  if (low != null && value < Number(low)) return 'non_conforme'
  if (high != null && value > Number(high)) return 'non_conforme'
  return 'conforme'
}

function focusNextField(event) {
  if (event.key !== 'Enter' || event.target.tagName === 'TEXTAREA') return
  const form = event.currentTarget
  const fields = [...form.querySelectorAll('input, select, textarea')].filter((field) => !field.disabled)
  const index = fields.indexOf(event.target)
  if (index < 0 || !fields[index + 1]) return
  event.preventDefault()
  fields[index + 1].focus()
}

const INVALID_SITUATIONS = new Set(['Dépassé', 'Non conforme', 'Sans contrôle', 'Résultat non renseigné', 'Plan à configurer'])

export default function MetrologyCheckDialog({ open, onClose, equipmentId, plan, sessionId = null }) {
  const qc = useQueryClient()
  const [templateId, setTemplateId] = useState(plan?.check_template_id ? String(plan.check_template_id) : '')
  const [session, setSession] = useState(null)
  const [showConstat, setShowConstat] = useState(false)
  const [conditions, setConditions] = useState({})
  const [rows, setRows] = useState([])
  const [meanCode, setMeanCode] = useState('')
  const [means, setMeans] = useState([])
  const [error, setError] = useState('')
  const [issuingLab, setIssuingLab] = useState('')
  const [profiles, setProfiles] = useState({})
  const { laboratoires = [], activeLabs = [] } = useLaboratoireCatalog()

  const { data: compatible = [] } = useQuery({
    queryKey: ['metrology-compatible', equipmentId, plan?.uid || null],
    queryFn: () => qualiteApi.metrologyChecks.compatible(equipmentId, plan?.uid || null),
    enabled: open && !!equipmentId && !sessionId,
  })

  const { data: equipment } = useQuery({
    queryKey: ['qualite-equipment', 'fiche', equipmentId],
    queryFn: () => qualiteApi.equipment.get(equipmentId),
    enabled: open && !!equipmentId,
  })

  useEffect(() => {
    if (!open) {
      setSession(null)
      setShowConstat(false)
      setError('')
      setIssuingLab('')
      setProfiles({})
      setTemplateId('')
      return
    }
    if (!sessionId) return
    let cancelled = false
    qualiteApi.metrologyChecks.get(sessionId)
      .then((payload) => {
        if (!cancelled) loadSession(payload)
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || 'Reprise impossible')
      })
    return () => {
      cancelled = true
    }
  }, [open, sessionId])

  useEffect(() => {
    if (plan?.check_template_id) {
      setTemplateId(String(plan.check_template_id))
      return
    }
    if (compatible.length === 1) setTemplateId(String(compatible[0].uid))
  }, [compatible, plan?.check_template_id])

  useEffect(() => {
    const code = String(equipment?.labo_code || '').toUpperCase()
    if (!code || issuingLab) return
    if (laboratoires.some((lab) => String(lab.code || '').toUpperCase() === code)) setIssuingLab(code)
  }, [equipment, laboratoires, issuingLab])

  const selected = compatible.find((item) => String(item.uid) === String(templateId))
  const requiredChoices = (selected?.parameter_definitions || []).filter((item) => item.kind === 'choice')
  const missingChoice = requiredChoices.some((item) => !profiles[item.key])
  const finished = session && (session.status === 'completed' || session.status === 'validated')
  const frozen = finished

  function loadSession(payload) {
    setSession(payload)
    setConditions({
      performed_on: payload.performed_on || '',
      operator_name: payload.operator_name || '',
      temperature_start: payload.temperature_start ?? '',
      temperature_end: payload.temperature_end ?? '',
      place: payload.place || '',
      observations: payload.observations || '',
      issuing_lab_code: payload.issuing_lab_code || '',
    })
    const byKey = Object.fromEntries((payload.results || []).map((row) => [row.item_key, row]))
    setRows((payload.template_snapshot?.items || []).map((item) => {
      const current = byKey[item.item_key]
      const measures = current?.measures?.length
        ? current.measures.map((measure) => ({ ...measure, numeric_value: measure.numeric_value ?? '' }))
        : blankMeasures(item.measurement_count)
      return {
        ...item,
        measures,
        choice_value: current?.choice_value || '',
        text_value: current?.text_value || '',
        observation: current?.observation || '',
        conform_status: current?.declared_conformity || '',
        computed_conformity: current?.computed_conformity || '',
        declared_conformity: current?.declared_conformity || '',
        conformity_conflict: Boolean(current?.conformity_conflict),
        override_reason: current?.override_reason || '',
        conformity_override: current?.conformity_override || '',
        numeric_value: current?.numeric_value,
      }
    }))
    setMeans(payload.means || [])
  }

  const startMut = useMutation({
    mutationFn: () => qualiteApi.metrologyChecks.start(equipmentId, {
      template_id: Number(templateId),
      plan_id: plan?.uid || null,
      issuing_lab_code: issuingLab || null,
      parameters: requiredChoices
        .filter((item) => profiles[item.key])
        .map((item) => ({ parameter_key: item.key, text_value: profiles[item.key] })),
    }),
    onSuccess: (payload) => {
      setError('')
      loadSession(payload)
    },
    onError: (err) => setError(err.message || 'Ouverture impossible'),
  })

  function payloadFromState(status) {
    return {
      status,
      performed_on: conditions.performed_on || null,
      operator_name: conditions.operator_name || null,
      temperature_start: conditions.temperature_start === '' ? null : Number(conditions.temperature_start),
      temperature_end: conditions.temperature_end === '' ? null : Number(conditions.temperature_end),
      place: conditions.place || null,
      observations: conditions.observations || null,
      issuing_lab_code: conditions.issuing_lab_code || null,
      means: means.map((mean) => ({ equipment_id: mean.equipment_id })),
      results: rows.map((row) => ({
        item_key: row.item_key,
        choice_value: row.choice_value || null,
        text_value: row.text_value || null,
        observation: row.observation || null,
        declared_conformity: row.declared_conformity || null,
        conformity_override: row.conformity_override || null,
        override_reason: row.override_reason || null,
        measures: row.measures
          .filter((measure) => measure.numeric_value !== '' && measure.numeric_value != null)
          .map((measure) => ({
            position: measure.position,
            numeric_value: Number(String(measure.numeric_value).replace(',', '.')),
          })),
      })),
    }
  }

  const saveMut = useMutation({
    mutationFn: (status) => qualiteApi.metrologyChecks.save(session.uid, payloadFromState(status)),
    onSuccess: (payload) => {
      setError('')
      loadSession(payload)
      qc.invalidateQueries({ queryKey: ['qualite-metro-plans', equipmentId] })
      qc.invalidateQueries({ queryKey: ['metrology-checks-open'] })
      qc.invalidateQueries({ queryKey: ['metrology-checks', equipmentId] })
    },
    onError: (err) => setError(err.message || 'Enregistrement impossible'),
  })

  const closeMut = useMutation({
    mutationFn: (mode) => (
      mode === 'validate'
        ? qualiteApi.metrologyChecks.validate(session.uid)
        : qualiteApi.metrologyChecks.finalize(session.uid)
    ),
    onSuccess: async (payload) => {
      if (payload.status === 'draft' || payload.conclusion === 'a_completer') {
        loadSession(payload)
        return
      }
      await saveMut.mutationFn?.(undefined)
      const fresh = await (modeFresh(payload))
      loadSession(fresh || payload)
      qc.invalidateQueries({ queryKey: ['qualite-metrology', equipmentId] })
      qc.invalidateQueries({ queryKey: ['qualite-metrology-status'] })
    },
    onError: (err) => setError(err.message || 'Finalisation impossible'),
  })

  async function modeFresh(payload) {
    return payload
  }

  async function addMean() {
    const code = meanCode.trim()
    if (!code) return
    const found = await qualiteApi.equipment.list({ search: code })
    const rowsFound = Array.isArray(found) ? found : []
    const match = rowsFound.find((item) => String(item.code).toUpperCase() === code.toUpperCase()) || rowsFound[0]
    if (!match) {
      setError('Moyen introuvable dans le parc.')
      return
    }
    const statusRows = await qualiteApi.metrology.status({
      equipment_id: match.uid,
      include_inactive: true,
      include_not_applicable: true,
    })
    const current = worstStatusRow(Array.isArray(statusRows) ? statusRows : [])
    const situation = current?.metrology_situation || ''
    const physical = normalizeEquipmentStatus(match.status)
    let verdict = ''
    try {
      const use = await qualiteApi.equipment.usability(match.uid)
      const reason = [...(use.blocking_reasons || []), ...(use.warnings || [])][0] || ''
      verdict = reason ? `${use.verdict}. ${reason}` : (use.verdict === 'Utilisable' ? '' : use.verdict)
    } catch {
      const blockedPhysical = ['Hors service', 'Réformé', 'Archivé'].includes(physical)
      const invalid = blockedPhysical || INVALID_SITUATIONS.has(situation)
      verdict = invalid ? `Ce moyen n'est pas métrologiquement valide (${[physical, situation].filter(Boolean).join(' · ') || 'situation inconnue'}).` : ''
    }
    setMeans((existing) => existing.some((item) => item.equipment_id === match.uid) ? existing : [...existing, {
      equipment_id: match.uid,
      code: match.code,
      label: match.label,
      equipment_type: match.equipment_type || '',
      equipment_status: physical,
      situation,
      last_calibration_on: current?.last_performed_on || '',
      valid_until: current?.last_valid_until || '',
      warning: verdict ? `${verdict} Le choix reste possible.` : '',
    }])
    setMeanCode('')
    setError('')
  }

  const context = new Set(session?.template_snapshot?.context_fields || [])

  return (
    <Modal open={open} onClose={onClose} title="Réaliser la vérification" size="lg">
      {!session ? (
        <div className="flex flex-col gap-3">
          <p className="text-xs text-text-muted">
            {plan?.control_type || 'Vérification'}{plan?.mode ? ` · ${plan.mode}` : ''} — seuls les modèles validés compatibles avec ce matériel sont proposés.
          </p>
          <label className="text-xs">Laboratoire d'émission
            <Select value={issuingLab} onChange={(event) => setIssuingLab(event.target.value)} className="w-full">
              <option value="">Choisir le laboratoire…</option>
              {(activeLabs.length ? activeLabs : laboratoires).map((lab) => (
                <option key={lab.code} value={String(lab.code || '').toUpperCase()}>{lab.code} — {lab.nom}</option>
              ))}
            </Select>
          </label>
          {plan?.check_template_id ? (
            selected ? (
              <p className="text-sm">Modèle : {selected.name} - Version {selected.version}</p>
            ) : compatible.length === 0 ? (
              <p className="text-sm font-medium text-danger">Aucun modèle de vérification validé compatible</p>
            ) : (
              <p className="text-xs text-text-muted">Modèle de la règle</p>
            )
          ) : compatible.length === 0 ? (
            <p className="text-sm font-medium text-danger">Aucun modèle de vérification validé compatible</p>
          ) : (
            <Select value={templateId} onChange={(event) => setTemplateId(event.target.value)} className="w-full">
              <option value="">Choisir un modèle…</option>
              {compatible.map((item) => (
                <option key={item.uid} value={item.uid}>{item.name} - Version {item.version}</option>
              ))}
            </Select>
          )}
          {requiredChoices.map((item) => (
            <label key={item.key} className="text-xs">Paramètre nécessaire à la vérification — {item.label || item.key}
              <Select value={profiles[item.key] || ''} onChange={(event) => setProfiles({ ...profiles, [item.key]: event.target.value })} className="w-full">
                <option value="">Choisir…</option>
                {(item.options || []).map((option) => <option key={option} value={option}>{option}</option>)}
              </Select>
            </label>
          ))}
          {missingChoice ? <p className="text-xs text-danger">Paramètre nécessaire à la vérification</p> : null}
          {error ? <p className="text-xs text-danger">{error}</p> : null}
          <div className="flex justify-end">
            <Button variant="primary" disabled={!selected || !issuingLab || missingChoice || startMut.isPending} onClick={() => startMut.mutate()}>
              Commencer
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-col gap-3 max-h-[70vh] overflow-auto text-sm" data-check-form onKeyDown={focusNextField}>
          <div className="flex justify-between text-xs text-text-muted">
            <span>{session.template_snapshot?.name} · v{session.template_version}</span>
            <span>{STATUS[session.status] || session.status} · {CONCLUSION[session.conclusion] || 'À compléter'}</span>
          </div>
          {session.template_snapshot?.normative_reference ? (
            <p className="text-xs">{session.template_snapshot.normative_reference}</p>
          ) : null}
          <label className="text-xs">Laboratoire d'émission
            <Select value={conditions.issuing_lab_code || ''} disabled={frozen} onChange={(event) => setConditions({ ...conditions, issuing_lab_code: event.target.value })} className="w-full">
              <option value="">Choisir le laboratoire…</option>
              {(activeLabs.length ? activeLabs : laboratoires).map((lab) => (
                <option key={lab.code} value={String(lab.code || '').toUpperCase()}>{lab.code} — {lab.nom}</option>
              ))}
            </Select>
          </label>
          <div className="grid grid-cols-2 gap-2">
            {context.has('performed_on') ? <label className="text-xs">Date<Input type="date" value={conditions.performed_on || ''} onChange={(event) => setConditions({ ...conditions, performed_on: event.target.value })} /></label> : null}
            {context.has('operator_name') ? <label className="text-xs">Opérateur<Input placeholder="Nom" value={conditions.operator_name || ''} onChange={(event) => setConditions({ ...conditions, operator_name: event.target.value })} /></label> : null}
            {context.has('temperature_start') ? <label className="text-xs">Température début<Input value={conditions.temperature_start} onChange={(event) => setConditions({ ...conditions, temperature_start: event.target.value })} /></label> : null}
            {context.has('temperature_end') ? <label className="text-xs">Température fin<Input value={conditions.temperature_end} onChange={(event) => setConditions({ ...conditions, temperature_end: event.target.value })} /></label> : null}
            {context.has('place') ? <label className="text-xs">Lieu<Input value={conditions.place || ''} onChange={(event) => setConditions({ ...conditions, place: event.target.value })} /></label> : null}
          </div>
          <div className="flex gap-2">
            <Input placeholder="Code du moyen utilisé" value={meanCode} onChange={(event) => setMeanCode(event.target.value)} />
            <Button onClick={addMean} disabled={frozen}>Ajouter le moyen</Button>
          </div>
          {means.map((mean) => (
            <div key={mean.equipment_id} className={`rounded border px-2 py-1.5 text-xs ${mean.warning ? 'border-danger bg-[#fdecec]' : 'border-border'}`}>
              <div className="font-medium">{mean.code} — {mean.label}</div>
              <div className="text-text-muted">
                {[mean.equipment_type, mean.equipment_status, mean.situation].filter(Boolean).join(' · ') || 'Situation non lue'}
                {mean.last_calibration_on ? ` · dernier contrôle ${mean.last_calibration_on}` : ''}
                {mean.valid_until ? ` · échéance ${mean.valid_until}` : ''}
              </div>
              {mean.warning ? <div className="text-danger font-medium mt-1">{mean.warning}</div> : null}
            </div>
          ))}
          <div className="overflow-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-text-muted">
                  <th className="py-1">Contrôle</th>
                  <th>Nominal</th>
                  <th>Tolérance</th>
                  <th>Mesure(s)</th>
                  <th>Résultat</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row, rowIndex) => (
                  <tr key={row.item_key} className="border-t border-border align-top">
                    <td className="py-1 pr-2">{row.label}{row.unit ? ` (${row.unit})` : ''}</td>
                    <td>{row.nominal_value || '—'}</td>
                    <td>{[row.tolerance_min, row.tolerance_max].filter((value) => value != null).join(' – ') || row.emt || '—'}</td>
                    <td>
                      {row.result_kind === 'choice' ? (
                        <Select
                          value={row.choice_value || ''}
                          disabled={frozen}
                          className="w-full"
                          onChange={(event) => {
                            const next = rows.slice()
                            next[rowIndex] = { ...row, choice_value: event.target.value }
                            setRows(next)
                          }}
                        >
                          <option value="">—</option>
                          {(row.choice_options || []).map((option) => <option key={option}>{option}</option>)}
                        </Select>
                      ) : row.result_kind === 'numeric' || row.result_kind === 'calculated' ? row.measures.map((measure, measureIndex) => (
                        <span key={measure.position} className="inline-flex items-center gap-1 mr-1 mb-1">
                          <Input
                            className="w-20"
                            aria-label={`${row.label} mesure ${measure.position}`}
                            value={measure.numeric_value}
                            disabled={frozen || row.result_kind === 'calculated' && row.calculation_method && row.calculation_method !== 'average'}
                            onChange={(event) => {
                              const next = rows.slice()
                              const measures = next[rowIndex].measures.slice()
                              measures[measureIndex] = { ...measure, numeric_value: event.target.value }
                              next[rowIndex] = { ...next[rowIndex], measures }
                              setRows(next)
                            }}
                          />
                          {row.unit ? <span className="text-text-muted">{row.unit}</span> : null}
                        </span>
                      )) : (
                        <Input
                          value={row.text_value || row.choice_value}
                          disabled={frozen}
                          onChange={(event) => {
                            const next = rows.slice()
                            next[rowIndex] = { ...row, text_value: event.target.value, choice_value: event.target.value }
                            setRows(next)
                          }}
                        />
                      )}
                    </td>
                    <td>
                      {(() => {
                        const preview = liveValue(row)
                        const previewConform = liveConformity(row, preview)
                        const shown = previewConform || row.computed_conformity
                        const missing = row.required && (row.result_kind === 'numeric' || row.result_kind === 'calculated')
                          && numbersOf(row).length < (row.measures || []).length
                        const conflict = row.declared_conformity && shown && row.declared_conformity !== shown
                        return (
                          <>
                            <div className={missing || shown === 'non_conforme' ? 'text-danger font-medium' : ''}>
                              {preview != null ? `${Number(preview.toFixed(4))} ` : ''}
                              {missing ? 'Mesure manquante' : (CONCLUSION[shown] || '—')}
                            </div>
                            {!frozen ? (
                              <Select
                                className="mt-1 w-full"
                                aria-label={`Conclusion saisie ${row.label}`}
                                value={row.declared_conformity || ''}
                                onChange={(event) => {
                                  const next = rows.slice()
                                  next[rowIndex] = { ...next[rowIndex], declared_conformity: event.target.value }
                                  setRows(next)
                                }}
                              >
                                <option value="">Conclusion saisie</option>
                                <option value="conforme">Conforme</option>
                                <option value="non_conforme">Non conforme</option>
                              </Select>
                            ) : null}
                            {conflict ? (
                              <div className="mt-1">
                                <p className="text-xs text-danger">Écart entre conformité calculée et conformité saisie</p>
                                <Input
                                  className="mt-1"
                                  placeholder="Justification"
                                  value={row.override_reason || ''}
                                  disabled={frozen}
                                  onChange={(event) => {
                                    const next = rows.slice()
                                    next[rowIndex] = {
                                      ...next[rowIndex],
                                      override_reason: event.target.value,
                                      conformity_override: next[rowIndex].declared_conformity || 'non_conforme',
                                    }
                                    setRows(next)
                                  }}
                                />
                              </div>
                            ) : null}
                          </>
                        )
                      })()}
                      {row.conformity_conflict && !row.declared_conformity ? (
                        <div className="mt-1">
                          <p className="text-xs text-danger">Écart entre conformité calculée et conformité déclarée</p>
                          <Input
                            className="mt-1"
                            placeholder="Justification pour retenir une conformité"
                            value={row.override_reason || ''}
                            disabled={frozen}
                            onChange={(event) => {
                              const next = rows.slice()
                              next[rowIndex] = {
                                ...next[rowIndex],
                                override_reason: event.target.value,
                                conformity_override: next[rowIndex].conformity_override || next[rowIndex].declared_conformity || 'non_conforme',
                              }
                              setRows(next)
                            }}
                          />
                        </div>
                      ) : null}
                      {row.declared_conformity ? <div className="text-xs">Déclarée : {CONCLUSION[row.declared_conformity]}</div> : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {context.has('observations') ? (
            <Input placeholder="Observations" value={conditions.observations || ''} onChange={(event) => setConditions({ ...conditions, observations: event.target.value })} />
          ) : null}
          {session.report_number ? <p className="text-xs">Constat {session.report_number}</p> : null}
          {showConstat ? <MetrologyConstat session={{ ...session, results: rows }} equipment={equipment} /> : null}
          {error ? <p className="text-xs text-danger">{error}</p> : null}
          <div className="flex justify-end gap-2 flex-wrap">
            {frozen ? (
              <Button onClick={() => {
                setShowConstat(true)
                window.setTimeout(() => window.print(), 50)
              }}
              >
                Imprimer / PDF
              </Button>
            ) : null}
            {frozen ? <Button onClick={() => setShowConstat((value) => !value)}>Voir le constat</Button> : null}
            {session.status === 'validated' && session.operation_id ? (
              <Button onClick={async () => {
                const documents = await qualiteApi.metrology.documents(session.operation_id)
                const document = (documents || []).find((item) => item.uid === session.constat_document_id)
                  || (documents || []).find((item) => item.document_kind === 'constat')
                if (!document) return
                const url = await fetchAuthorizedStorageBlobUrl(document.stored_path)
                if (!url) return
                window.open(url, '_blank', 'noopener')
              }}
              >
                Télécharger le PDF
              </Button>
            ) : null}
            {session.status === 'validated' ? (
              <Button onClick={async () => {
                const next = await qualiteApi.metrologyChecks.newConstatVersion(session.uid)
                loadSession(next)
                qc.invalidateQueries({ queryKey: ['qualite-metro-eq', equipmentId] })
              }}
              >
                Nouvelle version du PDF
              </Button>
            ) : null}
            <Button disabled={frozen || saveMut.isPending} onClick={() => saveMut.mutate('draft')}>Brouillon</Button>
            <Button disabled={frozen || saveMut.isPending} onClick={() => saveMut.mutate('in_progress')}>En cours</Button>
            <Button disabled={frozen || closeMut.isPending} onClick={async () => {
              try {
                const saved = await qualiteApi.metrologyChecks.save(session.uid, payloadFromState('in_progress'))
                loadSession(saved)
                const done = await qualiteApi.metrologyChecks.finalize(saved.uid)
                loadSession(done)
                qc.invalidateQueries({ queryKey: ['qualite-metro-eq', equipmentId] })
                qc.invalidateQueries({ queryKey: ['qualite-metrology-status'] })
                qc.invalidateQueries({ queryKey: ['metrology-checks', equipmentId] })
                qc.invalidateQueries({ queryKey: ['metrology-checks-open'] })
              } catch (err) {
                setError(err.message || 'Finalisation impossible')
              }
            }}
            >
              Terminer
            </Button>
            <Button variant="primary" disabled={session.status === 'validated' || closeMut.isPending} onClick={async () => {
              try {
                let current = session
                if (session.status !== 'completed') {
                  current = await qualiteApi.metrologyChecks.save(session.uid, payloadFromState('in_progress'))
                  loadSession(current)
                }
                const done = await qualiteApi.metrologyChecks.validate(current.uid)
                loadSession(done)
                qc.invalidateQueries({ queryKey: ['qualite-metro-eq', equipmentId] })
                qc.invalidateQueries({ queryKey: ['qualite-metrology-status'] })
                qc.invalidateQueries({ queryKey: ['metrology-checks', equipmentId] })
                qc.invalidateQueries({ queryKey: ['metrology-checks-open'] })
              } catch (err) {
                setError(err.message || 'Validation impossible')
              }
            }}
            >
              Valider
            </Button>
          </div>
        </div>
      )}
    </Modal>
  )
}
