import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueries, useQueryClient } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import { useLaboratoireCatalog } from '@/hooks/useLaboratoireCatalog'
import { qualiteApi } from '@/services/api'
import { formatDate } from '@/lib/utils'
import EquipmentLifeSections, { EquipmentLifeCollective, EquipmentLifeFolded, refreshEquipmentLife, useEquipmentLife } from './EquipmentLifePanel'
import EquipmentLifeSheet from './EquipmentLifeSheet'
import MetrologyHistory from './MetrologyHistory'
import MetrologyOperationModal from './MetrologyOperationModal'
import MetrologyPlan from './MetrologyPlan'
import { stagedFrequencyLines } from './stagedFrequency'
import { DIFFERENT, collectiveSituations, operationTrace, operationTraceText, selectionTitle, sharedOperationPlans, shownText } from './equipmentBulk'
import {
  EQUIPMENT_STATUSES,
  EquipmentStatusBadge,
  SituationBadge,
  formatDays,
  formatDue,
  sharedTechnicalFields,
  technicalFieldsFor,
  worstStatusRow,
} from './metrologyUi'

function OperationDates({ trace }) {
  const text = operationTraceText(trace)
  if (!text) return null
  return <div className="text-[11px] text-text-muted mt-1">{text}</div>
}

function Line({ label, value }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-[10px] text-text-muted">{label}</span>
      <span className={`text-[13px] ${value ? 'font-medium' : 'text-text-muted italic font-normal'}`}>{value || '—'}</span>
    </div>
  )
}

export default function EquipmentDrawer({ equipmentId = null, equipmentIds = null, focus = 'identite', sessionId = null, hiddenCount = 0, onClose, onEdit }) {
  const ids = (Array.isArray(equipmentIds) && equipmentIds.length ? equipmentIds : (equipmentId ? [equipmentId] : []))
    .map((id) => Number(id))
    .filter((id) => Number.isFinite(id) && id > 0)
  const multiple = ids.length > 1
  const soleId = ids.length === 1 ? ids[0] : null
  const idKey = ids.join(',')
  const qc = useQueryClient()
  const { labLine } = useLaboratoireCatalog()
  const [operationOpen, setOperationOpen] = useState(false)
  const [operationError, setOperationError] = useState('')
  const [actionError, setActionError] = useState('')
  const [lifeOpen, setLifeOpen] = useState(false)
  const lifeQuery = useEquipmentLife(soleId)
  const equipmentQueries = useQueries({
    queries: ids.map((id) => ({
      queryKey: ['qualite-equipment', 'fiche', id],
      queryFn: () => qualiteApi.equipment.get(id),
      enabled: ids.length > 0,
    })),
  })
  const sharedDocumentsQuery = useQuery({
    queryKey: ['qualite-shared-documents', idKey],
    queryFn: () => qualiteApi.equipment.sharedDocuments(ids),
    enabled: multiple,
  })
  const historyQueries = useQueries({
    queries: ids.map((id) => ({
      queryKey: ['qualite-metro-eq', id],
      queryFn: () => qualiteApi.metrology.forEquipment(id),
      enabled: !multiple && ids.length > 0,
    })),
  })
  const planQueries = useQueries({
    queries: ids.map((id) => ({
      queryKey: ['qualite-metro-plans', id],
      queryFn: () => qualiteApi.metrologyPlans.list(id),
      enabled: ids.length > 0,
    })),
  })
  const statusQueries = useQueries({
    queries: ids.map((id) => ({
      queryKey: ['qualite-metrology-status', 'fiche', id],
      queryFn: () => qualiteApi.metrology.status({
        equipment_id: id,
        include_inactive: true,
        include_not_applicable: true,
      }),
      enabled: ids.length > 0,
    })),
  })
  const situationQueries = useQueries({
    queries: ids.map((id) => ({
      queryKey: ['qualite-metrology-status', 'situation', id],
      queryFn: () => qualiteApi.metrology.situation({ equipment_id: id }),
      enabled: ids.length > 0,
    })),
  })
  const equipments = equipmentQueries.map((query) => query.data).filter(Boolean)
  const equipment = multiple ? null : equipmentQueries[0]?.data
  const history = multiple ? [] : (historyQueries[0]?.data || [])
  const historyReady = !multiple && Boolean(historyQueries[0]?.isSuccess)
  const plans = multiple ? [] : (planQueries[0]?.data || [])
  const statusRows = multiple ? [] : (statusQueries[0]?.data || []).filter((row) => Number(row.equipment_id) === Number(soleId))
  const situationRows = multiple ? [] : (situationQueries[0]?.data || []).filter((row) => Number(row.equipment_id) === Number(soleId))
  const statusLoading = situationQueries.some((query) => query.isLoading)
  const loaded = ids.map((id, index) => ({
    id,
    code: equipments.find((item) => Number(item.uid) === Number(id))?.code || '',
    required: Boolean(equipments.find((item) => Number(item.uid) === Number(id))?.metrology_required),
    rows: (situationQueries[index]?.data || []).filter((row) => Number(row.equipment_id) === Number(id)),
    plans: planQueries[index]?.data || [],
    history: historyQueries[index]?.data || [],
    equipment: equipments.find((item) => Number(item.uid) === Number(id)) || null,
  }))
  const situationView = multiple ? collectiveSituations(loaded) : null
  const operationPlans = multiple ? sharedOperationPlans(loaded) : plans
  const historyEntries = null

  const { data: suggestions = [] } = useQuery({
    queryKey: ['qualite-equipment-type-suggestions'],
    queryFn: () => qualiteApi.equipment.typeSuggestions(),
    enabled: !!soleId,
    staleTime: 60_000,
  })
  const suggestion = suggestions.find((item) => Number(item.equipment_id) === Number(soleId))?.suggested_type || ''

  useEffect(() => {
    setLifeOpen(false)
  }, [idKey])

  useEffect(() => {
    if (!ids.length || focus !== 'metrologie') return
    const node = document.getElementById('fiche-metrologie')
    const scroller = node?.closest('[data-fiche-scroll]')
    if (!node || !scroller) return
    const top = node.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop
    scroller.scrollTop = Math.max(0, top - 8)
  }, [idKey, focus, equipment, equipments.length, statusRows.length, plans.length, ids.length])

  function display(pick, { date = false, lab = false } = {}) {
    const source = multiple ? equipments : [equipment].filter(Boolean)
    if (!source.length || (multiple && source.length !== ids.length)) return multiple ? null : ''
    const text = shownText(source.map(pick))
    if (text === DIFFERENT) return null
    if (!text) return ''
    if (date) return formatDate(text)
    if (lab) return labLine(text)
    return text
  }

  function planFor(row) {
    if (!row) return null
    if (!multiple) return plans.find((plan) => plan.uid === row.plan_id) || null
    for (const item of loaded) {
      const plan = item.plans.find((candidate) => candidate.uid === row.plan_id)
      if (plan) return plan
    }
    return null
  }

  const createOp = useMutation({
    mutationFn: async (payload) => {
      const file = payload.certificateFile || null
      const nextStatus = payload.equipment_status
      const operation = { ...payload }
      const planSignature = operation.plan_signature || ''
      delete operation.equipment_status
      delete operation.certificateFile
      delete operation.plan_signature
      delete operation.metrology_plan_id
      if (!file) throw new Error('Le document justificatif est obligatoire.')
      const form = new FormData()
      form.append('file', file)
      form.append('ids', (multiple ? ids : [soleId]).join(','))
      form.append('mode', 'create')
      form.append('control_type', operation.control_type || '')
      form.append('document_kind', operation.document_kind || 'certificat')
      form.append('status', operation.status || '')
      form.append('performed_on', operation.performed_on || '')
      form.append('reference', operation.reference || '')
      form.append('provider', operation.provider || '')
      form.append('notes', operation.notes || '')
      form.append('plan_signature', planSignature)
      if (operation.valid_until) form.append('valid_until', operation.valid_until)
      if (operation.override_reason) form.append('override_reason', operation.override_reason)
      const created = await qualiteApi.equipment.shareDocument(form)
      if (!multiple && nextStatus && nextStatus !== equipment?.status) {
        const now = new Date()
        const onDate = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
        await qualiteApi.equipment.changeState(soleId, { on_date: onDate, status: nextStatus })
      }
      return created
    },
    onSuccess: () => {
      setOperationOpen(false)
      setOperationError('')
      qc.invalidateQueries({ queryKey: ['qualite-metro-eq'] })
      qc.invalidateQueries({ queryKey: ['qualite-metro-docs'] })
      qc.invalidateQueries({ queryKey: ['qualite-shared-documents'] })
      qc.invalidateQueries({ queryKey: ['qualite-metrology-status'] })
      qc.invalidateQueries({ queryKey: ['qualite-equipment'] })
      qc.invalidateQueries({ queryKey: ['qualite-stats'] })
      ids.forEach((id) => refreshEquipmentLife(qc, id))
    },
    onError: (error) => setOperationError(error.message || 'Enregistrement impossible'),
  })

  const deleteEquipment = useMutation({
    mutationFn: () => qualiteApi.equipment.delete(soleId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['qualite-equipment'] })
      qc.invalidateQueries({ queryKey: ['qualite-metrology-status'] })
      qc.invalidateQueries({ queryKey: ['qualite-stats'] })
      onClose()
    },
    onError: (error) => setActionError(error.message || 'Suppression impossible'),
  })

  function refreshEquipment() {
    qc.invalidateQueries({ queryKey: ['qualite-equipment'] })
    qc.invalidateQueries({ queryKey: ['qualite-equipment-type-suggestions'] })
    qc.invalidateQueries({ queryKey: ['qualite-equipment-type-catalog'] })
    qc.invalidateQueries({ queryKey: ['qualite-metrology-status'] })
    qc.invalidateQueries({ queryKey: ['qualite-stats'] })
  }

  const changeState = useMutation({
    mutationFn: (status) => {
      if (!status || status === equipment?.status) return null
      const now = new Date()
      const onDate = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
      return qualiteApi.equipment.changeState(soleId, { on_date: onDate, status })
    },
    onSuccess: () => {
      setActionError('')
      refreshEquipment()
      refreshEquipmentLife(qc, soleId)
    },
    onError: (error) => setActionError(error.message || 'Changement d’état impossible'),
  })
  const applySuggestion = useMutation({
    mutationFn: () => qualiteApi.equipment.applyTypeSuggestions([soleId]),
    onSuccess: () => {
      setActionError('')
      refreshEquipment()
    },
    onError: (error) => setActionError(error.message || 'Application impossible'),
  })

  if (!ids.length) return null

  const activeRules = (multiple && situationView?.aligned ? (loaded[0]?.rows || []) : situationRows).filter((row) => row.last_operation_id)
  const headline = worstStatusRow(multiple ? (situationView?.aligned ? (loaded[0]?.rows || []) : []) : situationRows)
  const headlineSituation = multiple ? (situationView?.aligned ? headline?.metrology_situation : '') : headline?.metrology_situation
  const statusText = multiple ? display((item) => item?.status) : equipment?.status
  const followUp = multiple ? situationView?.required : (equipment?.metrology_required ? 'oui' : 'non')
  const needsPlanRows = multiple
    ? ids.map((id, index) => (statusQueries[index]?.data || []).filter((row) => Number(row.equipment_id) === Number(id)))
    : [statusRows]
  const { data: usability } = useQuery({
    queryKey: ['equipment-usability', soleId],
    queryFn: () => qualiteApi.equipment.usability(soleId),
    enabled: !!soleId,
  })
  const needsPlan = needsPlanRows.some((rows) => rows.some((row) => row.metrology_situation === 'Plan à configurer') && rows.every((row) => !row.plan_id))
  const technical = multiple ? sharedTechnicalFields(equipments) : (equipment ? technicalFieldsFor(equipment) : [])
  const typeValue = display((item) => item?.equipment_type)
  const labValue = display((item) => item?.labo_code, { lab: true })
  const notesValue = multiple ? display((item) => item?.notes) : (equipment?.notes || '')
  const visibleRules = multiple && situationView && !situationView.aligned ? [] : activeRules
  const technicalLines = (multiple && equipments.length !== ids.length ? [] : technical).map(([key, label]) => {
    const value = multiple
      ? (display((item) => (item?.[key] != null && item[key] !== '' ? String(item[key]) : '')) || '')
      : (equipment?.[key] != null && equipment[key] !== '' ? String(equipment[key]) : '')
    return [key, label, value]
  })
  const labelValue = multiple ? (display((item) => item?.label) || '') : (equipment?.label || '')

  function removeEquipment() {
    const ok = window.confirm(
      `Supprimer ${equipment?.code || 'cet équipement'} ? Cette action n'est possible que s'il n'a aucune donnée liée.`,
    )
    if (ok) deleteEquipment.mutate()
  }

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <button type="button" className="absolute inset-0 bg-black/30" aria-label="Fermer la fiche" onClick={onClose} />
      <aside className="relative h-full w-[min(640px,100vw)] bg-surface border-l border-border shadow-xl flex flex-col">
        <div className="flex items-start justify-between gap-3 px-5 py-4 border-b border-border shrink-0">
          <div>
            {multiple ? (
              <>
                <div className="font-mono font-bold text-nge">{selectionTitle(ids.length)}</div>
                {labelValue ? <div className="text-base font-semibold">{labelValue}</div> : <div className="text-base font-semibold text-text-muted italic font-normal">—</div>}
                {hiddenCount > 0 ? (
                  <p className="mt-1 text-[11px] text-text-muted">{hiddenCount} matériel{hiddenCount > 1 ? 's' : ''} masqué{hiddenCount > 1 ? 's' : ''} par les filtres, exclu{hiddenCount > 1 ? 's' : ''}.</p>
                ) : null}
              </>
            ) : (
              <>
                <div className="font-mono font-bold text-nge">{equipment?.code || '…'}</div>
                <div className="text-base font-semibold">{equipment?.label}</div>
              </>
            )}
            <div className="flex flex-wrap gap-1.5 mt-2">
              {statusText ? <EquipmentStatusBadge status={statusText} /> : null}
              {headlineSituation ? <SituationBadge situation={headlineSituation} /> : null}
              {!multiple && usability?.verdict ? (
                <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium ${usability.verdict === 'Non utilisable' ? 'bg-[#fdecec] text-danger' : usability.verdict === 'Utilisable avec avertissement' ? 'bg-[#fff6e8] text-[#854f0b]' : 'bg-[#e7f6ee] text-[#0f6b3c]'}`}>
                  {usability.verdict}
                </span>
              ) : null}
            </div>
            <button
              type="button"
              className={`mt-2 text-[11px] ${multiple ? 'text-text-muted cursor-not-allowed' : 'text-nge hover:underline'}`}
              disabled={multiple}
              onClick={() => { if (!multiple) setLifeOpen(true) }}
            >
              Voir la fiche de vie
            </button>
            {!multiple && (usability?.blocking_reasons || []).length ? (
              <div className="mt-1 flex flex-col gap-0.5">
                {usability.blocking_reasons.map((reason) => (
                  <div key={reason} className="text-[11px] text-text-muted">{reason}</div>
                ))}
              </div>
            ) : !multiple && usability?.warnings?.[0] ? (
              <div className="text-[11px] mt-1 text-text-muted">{usability.warnings[0]}</div>
            ) : null}
          </div>
          <button type="button" onClick={onClose} className="text-text-muted hover:text-text text-xl leading-none">×</button>
        </div>

        <div data-fiche-scroll className="flex-1 overflow-y-auto px-5 py-4 flex flex-col gap-4">
          <section>
            <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted mb-2">Identité</h3>
            <div className="grid grid-cols-2 gap-3">
              <Line label="Code" value={multiple ? (display((item) => item?.code) || '') : equipment?.code} />
              <Line label="Désignation" value={labelValue} />
              <div className="flex flex-col gap-0.5">
                <span className="text-[10px] text-text-muted">Type matériel</span>
                {!multiple && !equipment?.equipment_type ? (
                  <div>
                    <span className="text-[13px] font-medium text-text-muted">Type à qualifier</span>
                    {suggestion ? (
                      <button
                        type="button"
                        className="block text-[11px] text-nge hover:underline text-left"
                        onClick={() => applySuggestion.mutate()}
                      >
                        Suggestion : {suggestion} — Appliquer
                      </button>
                    ) : null}
                  </div>
                ) : typeValue ? (
                  <span className="text-[13px] font-medium">{typeValue}</span>
                ) : multiple && typeValue === null ? (
                  <span className="text-[13px] text-text-muted italic font-normal">—</span>
                ) : (
                  <span className="text-[13px] font-medium text-text-muted">Type à qualifier</span>
                )}
              </div>
              <Line label="Usage" value={multiple ? (display((item) => item?.usage_scope) || '') : equipment?.usage_scope} />
              <div className="flex flex-col gap-0.5">
                <span className="text-[10px] text-text-muted">Laboratoire</span>
                {labValue ? (
                  <span className="text-[13px] font-medium">{multiple ? labValue : labLine(equipment.labo_code)}</span>
                ) : multiple && labValue === null ? (
                  <span className="text-[13px] text-text-muted italic font-normal">—</span>
                ) : (
                  <span className="text-[13px] font-medium text-[#854f0b]">Laboratoire à renseigner</span>
                )}
              </div>
              <Line label="Lieu" value={multiple ? (display((item) => item?.lieu) || '') : equipment?.lieu} />
              <Line label="N° série" value={multiple ? (display((item) => item?.serial_number) || '') : equipment?.serial_number} />
              <Line label="Fournisseur" value={multiple ? (display((item) => item?.supplier) || '') : equipment?.supplier} />
              <Line label="Date d'achat" value={multiple ? (display((item) => item?.purchase_date, { date: true }) || '') : formatDate(equipment?.purchase_date)} />
              <Line label="État matériel" value={multiple ? (statusText || '') : equipment?.status} />
            </div>
          </section>

          {technicalLines.length > 0 && (
            <section className="border-t border-border pt-4">
              <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted mb-2">Caractéristiques techniques</h3>
              <div className="grid grid-cols-2 gap-3">
                {technicalLines.map(([key, label, value]) => (
                  <Line key={key} label={label} value={value} />
                ))}
              </div>
            </section>
          )}

          <section id="fiche-metrologie" className="border-t border-border pt-4">
            <div className="flex items-center justify-between gap-2 mb-2">
              <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted">Situation métrologique</h3>
              {multiple || followUp === 'oui' ? (
                <Button
                  size="sm"
                  variant="primary"
                  disabled={multiple && (followUp !== 'oui' || equipments.length !== ids.length)}
                  onClick={() => { setOperationError(''); setOperationOpen(true) }}
                >
                  + Nouvelle opération
                </Button>
              ) : null}
            </div>
            {!statusLoading && followUp === 'non' && visibleRules.length === 0 && !needsPlan ? (
              <p className="text-sm text-text-muted">Suivi métrologique non demandé.</p>
            ) : null}
            {needsPlan && (
              <div className="rounded border border-[#f0d9a6] bg-[#faeeda] px-3 py-3">
                <div className="text-sm font-semibold text-[#854f0b]">Plan métrologique à configurer</div>
                <p className="text-xs text-[#854f0b] mt-1">Cet équipement est soumis au suivi, sans règle active. Il n'est pas conforme.</p>
                <Button size="sm" className="mt-2" onClick={() => document.getElementById('fiche-plan')?.scrollIntoView({ block: 'start' })}>
                  Configurer le plan
                </Button>
              </div>
            )}
            {visibleRules.length > 0 && (
              <div className="flex flex-col gap-2">
                {visibleRules.map((row) => {
                  const plan = planFor(row)
                  return (
                  <div key={row.last_operation_id} className="rounded border border-border px-3 py-2">
                    <div className="flex items-center justify-between gap-2">
                      <div className="text-sm font-semibold">{row.control_type}</div>
                      <SituationBadge situation={row.metrology_situation} />
                    </div>
                    <div className="text-xs mt-1">Dernier : {formatDue(row.last_performed_on)}</div>
                    <div className="text-xs">Prochain : {formatDue(row.last_valid_until)}{row.due_origin === 'source' ? ' · échéance source' : ''}</div>
                    <div className="text-xs text-text-muted">
                      {stagedFrequencyLines(plan) ? (
                        <span>
                          {stagedFrequencyLines(plan).cadence}
                          {' · '}
                          {stagedFrequencyLines(plan).source}
                          {' · '}
                          {stagedFrequencyLines(plan).phase}
                          {stagedFrequencyLines(plan).hint ? ` · ${stagedFrequencyLines(plan).hint}` : ''}
                        </span>
                      ) : (
                        <span>
                          {row.periodicity_months ? `Périodicité : ${row.periodicity_months} mois` : 'Périodicité non définie'}
                        </span>
                      )}
                      {row.mode ? ` · ${row.mode}` : ''}
                      {` · ${formatDays(row.days_until_due)}`}
                    </div>
                    <div className="text-xs text-text-muted">
                      {row.operation_provider || plan?.default_provider || 'Prestataire habituel non indiqué'}
                      {(row.operation_reference || row.plan_reference) ? ` · ${row.operation_reference || row.plan_reference}` : ''}
                    </div>
                    <OperationDates trace={multiple
                      ? situationView?.cards?.find((card) => card.type === row.control_type)?.trace
                      : operationTrace(row)} />
                  </div>
                  )
                })}
              </div>
            )}
          </section>

          <MetrologyPlan
            equipmentId={multiple ? null : soleId}
            equipmentIds={multiple ? ids : null}
            equipmentCodes={multiple ? loaded.map((item) => item.code) : null}
            equipmentType={multiple ? (typeValue || '') : (equipment?.equipment_type || '')}
            suggestedType={suggestion}
            history={history}
            initialSessionId={multiple ? null : sessionId}
          />
          <MetrologyHistory
            equipmentId={soleId}
            equipment={equipment}
            operations={history}
            entries={historyEntries}
            sharedDocuments={multiple ? (sharedDocumentsQuery.data?.documents || []) : null}
            equipmentIds={multiple ? ids : null}
          />
          {multiple ? <EquipmentLifeCollective ids={ids} labLine={labLine} part="situation" /> : <EquipmentLifeSections equipmentId={soleId} labLine={labLine} />}
          {notesValue ? (
            <section className="border-t border-border pt-4">
              <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted mb-1">Notes</h3>
              <p className="text-sm whitespace-pre-wrap">{notesValue}</p>
            </section>
          ) : null}
          {multiple ? <EquipmentLifeCollective ids={ids} labLine={labLine} part="folded" /> : <EquipmentLifeFolded equipmentId={soleId} />}
        </div>

        <div className="px-5 py-3 border-t border-border shrink-0 flex flex-col gap-2">
          {actionError ? <p className="text-xs text-danger">{actionError}</p> : null}
          <div className="flex gap-2 flex-wrap">
            <Button size="sm" disabled={multiple && equipments.length !== ids.length} onClick={() => onEdit(multiple ? equipments : equipment)}>Modifier</Button>
            {multiple ? (
              <>
                {EQUIPMENT_STATUSES.filter((status) => ['Hors service', 'Réformé', 'Non utilisé', 'Archivé'].includes(status)).map((status) => (
                  <Button key={status} size="sm" disabled>{status === 'Archivé' ? 'Archiver le matériel' : status}</Button>
                ))}
                <Button size="sm" variant="danger" disabled>Supprimer</Button>
              </>
            ) : null}
            {!multiple && historyReady && history.length > 0 ? (
              EQUIPMENT_STATUSES.filter((status) => status === 'Archivé').map((status) => (
                <Button
                  key={status}
                  size="sm"
                  disabled={changeState.isPending || status === equipment?.status}
                  onClick={() => changeState.mutate(status)}
                >
                  {status === 'Archivé' ? 'Archiver le matériel' : status}
                </Button>
              ))
            ) : !multiple && historyReady ? (
              <Button size="sm" variant="danger" onClick={removeEquipment}>Supprimer</Button>
            ) : null}
          </div>
          {!multiple && history.length > 0 ? (
            <p className="text-[11px] text-text-muted">
              Historique conservé. La suppression physique est refusée tant que des opérations, certificats ou règles utilisées existent.
            </p>
          ) : null}
        </div>
      </aside>
      {!multiple && lifeOpen ? (
        <EquipmentLifeSheet
          equipment={equipment}
          sheet={lifeQuery.data}
          ownerLabel={equipment?.labo_code ? labLine(equipment.labo_code) : ''}
          plans={plans}
          labLine={labLine}
          onClose={() => setLifeOpen(false)}
        />
      ) : null}
      <MetrologyOperationModal
        open={operationOpen}
        plans={operationPlans}
        allowEquipmentStatus={!multiple}
        certificateShared={multiple}
        equipmentStatus={equipment?.status || ''}
        pending={createOp.isPending}
        error={operationError}
        onClose={() => setOperationOpen(false)}
        onSubmit={(payload) => createOp.mutate(payload)}
      />
    </div>
  )
}
