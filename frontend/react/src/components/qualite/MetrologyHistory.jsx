import { useState } from 'react'
import { useMutation, useQuery, useQueries, useQueryClient } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import { Select } from '@/components/ui/Input'
import { fetchAuthorizedStorageBlobUrl, qualiteApi } from '@/services/api'
import { formatDate } from '@/lib/utils'
import { DOCUMENT_KINDS, HISTORY_FILTERS, Pill, RESULT_CLS, formatDue } from './metrologyUi'
import MetrologyConstat from './MetrologyConstat'
import MetrologyOperationModal from './MetrologyOperationModal'
import Modal from '@/components/ui/Modal'

async function openStoredFile(storedPath, downloadName) {
  const url = await fetchAuthorizedStorageBlobUrl(storedPath)
  if (!url) return
  if (downloadName) {
    const link = document.createElement('a')
    link.href = url
    link.download = downloadName
    link.click()
  } else {
    window.open(url, '_blank', 'noopener')
  }
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000)
}

function OperationDocuments({ operationId }) {
  const qc = useQueryClient()
  const [kind, setKind] = useState('certificat')
  const { data: documents = [] } = useQuery({
    queryKey: ['qualite-metro-docs', operationId],
    queryFn: () => qualiteApi.metrology.documents(operationId),
  })

  const uploadMut = useMutation({
    mutationFn: (file) => qualiteApi.metrology.uploadDocument(operationId, file, kind),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['qualite-metro-docs', operationId] }),
  })
  const deleteMut = useMutation({
    mutationFn: (documentId) => qualiteApi.metrology.deleteDocument(documentId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['qualite-metro-docs', operationId] }),
  })

  return (
    <div className="mt-2 flex flex-col gap-1">
      {(documents || []).map((document) => (
        <div key={document.uid} className="flex items-center gap-2 text-[11px]">
          <span className="truncate flex-1">{document.file_name || 'Document'}</span>
          <button type="button" className="text-nge hover:underline" onClick={() => openStoredFile(document.stored_path)}>Voir</button>
          <button type="button" className="text-nge hover:underline" onClick={() => openStoredFile(document.stored_path, document.file_name || 'document')}>Télécharger</button>
          <button
            type="button"
            className="text-danger hover:underline"
            onClick={() => {
              if (window.confirm(`Retirer « ${document.file_name || 'ce document'} » ?`)) deleteMut.mutate(document.uid)
            }}
          >
            Supprimer
          </button>
        </div>
      ))}
      <div className="flex items-center gap-2 mt-1">
        <Select value={kind} onChange={(event) => setKind(event.target.value)} className="text-xs py-1">
          {DOCUMENT_KINDS.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
        </Select>
        <label className="text-[11px] text-nge cursor-pointer hover:underline">
          {uploadMut.isPending ? 'Envoi…' : '+ Ajouter un certificat'}
          <input
            type="file"
            accept=".pdf,.png,.jpg,.jpeg,.webp,application/pdf,image/*"
            className="hidden"
            onChange={(event) => {
              const file = event.target.files?.[0]
              event.target.value = ''
              if (file) uploadMut.mutate(file)
            }}
          />
        </label>
        {uploadMut.isError ? <span className="text-[11px] text-danger">{uploadMut.error.message}</span> : null}
      </div>
    </div>
  )
}

function SharedOperationDocuments({ shared }) {
  const qc = useQueryClient()
  const [kind, setKind] = useState('certificat')
  const uploadMut = useMutation({
    mutationFn: (file) => {
      const form = new FormData()
      form.append('file', file)
      form.append('ids', shared.equipmentIds.join(','))
      form.append('operation_ids', shared.operationIds.join(','))
      form.append('mode', 'attach')
      form.append('control_type', shared.controlType)
      form.append('document_kind', kind)
      return qualiteApi.equipment.shareDocument(form)
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['qualite-shared-documents'] })
      qc.invalidateQueries({ queryKey: ['qualite-metro-docs'] })
    },
  })
  const removeMut = useMutation({
    mutationFn: (shareToken) => qualiteApi.equipment.removeSharedDocument({
      ids: shared.equipmentIds,
      share_token: shareToken,
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['qualite-shared-documents'] })
      qc.invalidateQueries({ queryKey: ['qualite-metro-docs'] })
    },
  })
  const canAttach = Boolean(shared.controlType && shared.operationIds?.length)
  return (
    <div className="mt-2 flex flex-col gap-1">
      {(shared.documents || []).map((document) => (
        <div key={document.share_token} className="flex items-center gap-2 text-[11px]">
          <span className="truncate flex-1">{document.file_name || 'Document'}</span>
          <button type="button" className="text-nge hover:underline" onClick={() => openStoredFile(document.stored_path)}>Voir</button>
          <button type="button" className="text-nge hover:underline" onClick={() => openStoredFile(document.stored_path, document.file_name || 'document')}>Télécharger</button>
          <button
            type="button"
            className="text-danger hover:underline"
            disabled={removeMut.isPending}
            onClick={() => {
              if (window.confirm(`Retirer « ${document.file_name || 'ce document'} » des matériels sélectionnés ? Les opérations et les autres copies restent.`)) {
                removeMut.mutate(document.share_token)
              }
            }}
          >
            Supprimer
          </button>
        </div>
      ))}
      <div className="flex items-center gap-2 mt-1">
        <Select value={kind} onChange={(event) => setKind(event.target.value)} className="text-xs py-1" disabled={!canAttach}>
          {DOCUMENT_KINDS.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
        </Select>
        <label className={`text-[11px] ${canAttach ? 'text-nge cursor-pointer hover:underline' : 'text-text-muted cursor-not-allowed'}`}>
          {uploadMut.isPending ? 'Envoi…' : '+ Ajouter un certificat'}
          <input
            type="file"
            accept=".pdf,.png,.jpg,.jpeg,.webp,application/pdf,image/*"
            className="hidden"
            disabled={!canAttach || uploadMut.isPending}
            onChange={(event) => {
              const file = event.target.files?.[0]
              event.target.value = ''
              if (file) uploadMut.mutate(file)
            }}
          />
        </label>
        {uploadMut.isError ? <span className="text-[11px] text-danger">{uploadMut.error.message}</span> : null}
        {removeMut.isError ? <span className="text-[11px] text-danger">{removeMut.error.message}</span> : null}
      </div>
    </div>
  )
}

function collectiveHistoryRows(documents, equipmentIds) {
  const groups = new Map()
  for (const document of documents || []) {
    const operationIds = (document.operation_ids || []).map((id) => Number(id)).filter((id) => id > 0)
    const key = operationIds.slice().sort((left, right) => left - right).join(',')
    if (!groups.has(key)) {
      groups.set(key, {
        uid: key || document.share_token,
        control_type: document.control_type || '',
        performed_on: document.performed_on || '',
        status: document.status || '',
        valid_until: document.valid_until || '',
        reference: document.reference || '',
        provider: document.provider || '',
        notes: document.notes || '',
        shared: {
          equipmentIds,
          operationIds,
          controlType: document.control_type || '',
          documents: [],
        },
      })
    }
    groups.get(key).shared.documents.push(document)
  }
  return [...groups.values()]
}

export default function MetrologyHistory({ equipmentId, equipment = null, operations = [], entries = null, sharedDocuments = null, equipmentIds = null }) {
  const qc = useQueryClient()
  const [open, setOpen] = useState(false)
  const [constatSession, setConstatSession] = useState(null)
  const [editing, setEditing] = useState(null)
  const [editError, setEditError] = useState('')
  const [filter, setFilter] = useState('Tous')
  const collective = Array.isArray(sharedDocuments)
  const listed = collective
    ? collectiveHistoryRows(sharedDocuments, equipmentIds || [])
    : Array.isArray(entries)
    ? entries.map((entry) => ({
      ...entry.operation,
      equipmentCode: entry.code,
      sourceEquipmentId: entry.equipmentId,
      sourceStatus: entry.status || '',
    }))
    : operations
  const { data: sessions = [] } = useQuery({
    queryKey: ['metrology-checks', equipmentId],
    queryFn: () => qualiteApi.metrologyChecks.list(equipmentId),
    enabled: open && !!equipmentId && !Array.isArray(entries),
  })
  const selectionSessionQueries = useQueries({
    queries: (Array.isArray(entries) ? [...new Set(entries.map((entry) => entry.equipmentId).filter(Boolean))] : []).map((id) => ({
      queryKey: ['metrology-checks', id],
      queryFn: () => qualiteApi.metrologyChecks.list(id),
      enabled: open,
    })),
  })
  const sessionByOperation = new Map()
  for (const item of [...sessions, ...selectionSessionQueries.flatMap((query) => query.data || [])]) {
    if (item.operation_id) sessionByOperation.set(Number(item.operation_id), item)
  }
  const visible = filter === 'Tous' ? listed : listed.filter((row) => row.control_type === filter)
  const targetEquipmentId = editing?.sourceEquipmentId || equipmentId
  const targetStatus = editing?.sourceStatus || equipment?.status
  const updateMut = useMutation({
    mutationFn: async (payload) => {
      const nextStatus = payload.equipment_status
      const operation = { ...payload }
      delete operation.equipment_status
      if (nextStatus && nextStatus !== targetStatus) {
        const now = new Date()
        const onDate = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
        await qualiteApi.equipment.changeState(targetEquipmentId, { on_date: onDate, status: nextStatus })
      }
      return qualiteApi.metrology.update(editing.uid, operation)
    },
    onSuccess: () => {
      setEditing(null)
      setEditError('')
      qc.invalidateQueries({ queryKey: ['qualite-metro-eq', targetEquipmentId] })
      qc.invalidateQueries({ queryKey: ['qualite-metrology-status'] })
      qc.invalidateQueries({ queryKey: ['qualite-equipment'] })
      qc.invalidateQueries({ queryKey: ['qualite-stats'] })
    },
    onError: (error) => setEditError(error.message || 'Modification impossible'),
  })
  const deleteMut = useMutation({
    mutationFn: (operationId) => qualiteApi.metrology.delete(operationId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['qualite-metro-eq'] })
      qc.invalidateQueries({ queryKey: ['qualite-metrology-status'] })
      qc.invalidateQueries({ queryKey: ['qualite-equipment'] })
    },
  })

  return (
    <section id="fiche-historique" className="border-t border-border pt-4">
      <div className="flex items-center justify-between gap-2 mb-2">
        <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted">Historique métrologique</h3>
        <button type="button" className="text-[11px] text-nge hover:underline" onClick={() => setOpen((value) => !value)}>
          {open ? 'Replier' : `Consulter (${listed.length})`}
        </button>
      </div>
      {!open ? (
        <p className="text-xs text-text-muted">
          {listed.length ? `${listed.length} opération(s). Le détail reste disponible.` : 'Aucune opération enregistrée.'}
        </p>
      ) : null}
      {open ? (<>
      <div className="flex flex-wrap gap-1 mb-3">
        {HISTORY_FILTERS.map((item) => (
          <button
            key={item}
            type="button"
            onClick={() => setFilter(item)}
            className={`px-2 py-1 rounded text-[11px] border ${filter === item ? 'bg-nge text-white border-nge' : 'bg-bg border-border text-text-muted'}`}
          >
            {item}
          </button>
        ))}
      </div>
      {visible.length === 0 ? (
        <p className="text-xs text-text-muted italic">Aucune opération pour ce filtre.</p>
      ) : (
        <div className="flex flex-col gap-2">
          {visible.map((row) => (
            <article key={row.uid} className="rounded border border-border px-3 py-2">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-sm font-medium">{row.equipmentCode ? `${row.equipmentCode} · ` : ''}{formatDate(row.performed_on)} · {row.control_type}</div>
                  <div className="text-[11px] text-text-muted mt-0.5">
                    Échéance {formatDue(row.valid_until)}
                    {row.due_origin === 'source' || row.import_batch ? ' · échéance source' : row.due_date_overridden ? ' · échéance forcée' : ''}
                  </div>
                </div>
                <Pill className={RESULT_CLS[row.status] || ''}>{row.status}</Pill>
              </div>
              {(row.due_origin === 'source' || row.import_batch) && !row.provider && !row.reference ? (
                <div className="text-xs mt-1">Certificat non disponible</div>
              ) : (
                <>
                  <div className="text-xs mt-1">{row.provider || 'Prestataire non indiqué'}</div>
                  <div className="text-xs text-text-muted">{row.reference || 'Sans référence'}</div>
                </>
              )}
              {row.notes ? <div className="text-xs mt-1 whitespace-pre-wrap">{row.notes}</div> : null}
              {row.import_batch ? (
                <div className="text-[11px] text-text-muted mt-1">
                  {[row.source_file, row.source_sheet, row.source_row ? `ligne ${row.source_row}` : '', row.import_batch].filter(Boolean).join(' · ')}
                </div>
              ) : null}
              {row.shared ? <SharedOperationDocuments shared={row.shared} /> : <OperationDocuments operationId={row.uid} />}
              {sessionByOperation.get(Number(row.uid)) ? (
                <div className="mt-1 flex gap-3">
                  <button
                    type="button"
                    className="text-[11px] text-nge hover:underline"
                    onClick={() => setConstatSession(sessionByOperation.get(Number(row.uid)))}
                  >
                    Voir le constat, les mesures et les moyens
                  </button>
                  {sessionByOperation.get(Number(row.uid)).status === 'completed' ? (
                    <button
                      type="button"
                      className="text-[11px] text-nge hover:underline"
                      onClick={async () => {
                        const done = await qualiteApi.metrologyChecks.validate(sessionByOperation.get(Number(row.uid)).uid)
                        setConstatSession(done)
                        qc.invalidateQueries({ queryKey: ['metrology-checks', row.sourceEquipmentId || equipmentId] })
                        qc.invalidateQueries({ queryKey: ['qualite-metro-eq', targetEquipmentId] })
                        qc.invalidateQueries({ queryKey: ['qualite-metrology-status'] })
                      }}
                    >
                      Valider
                    </button>
                  ) : null}
                  {sessionByOperation.get(Number(row.uid)).status === 'validated' ? (
                    <button
                      type="button"
                      className="text-[11px] text-nge hover:underline"
                      onClick={async () => {
                        await qualiteApi.metrologyChecks.newConstatVersion(sessionByOperation.get(Number(row.uid)).uid)
                        qc.invalidateQueries({ queryKey: ['metrology-checks', row.sourceEquipmentId || equipmentId] })
                        qc.invalidateQueries({ queryKey: ['qualite-metro-eq', targetEquipmentId] })
                      }}
                    >
                      Nouvelle version du PDF
                    </button>
                  ) : null}
                </div>
              ) : null}
              <div className="mt-2 flex gap-3">
                {row.control_type === 'Étalonnage' ? (
                  <button
                    type="button"
                    className={`text-[11px] ${row.shared ? 'text-text-muted cursor-not-allowed' : 'text-nge hover:underline'}`}
                    disabled={Boolean(row.shared)}
                    onClick={() => {
                      if (row.shared) return
                      setEditError('')
                      setEditing(row)
                    }}
                  >
                    Modifier
                  </button>
                ) : null}
                <button
                  type="button"
                  className={`text-[11px] ${row.shared ? 'text-text-muted cursor-not-allowed' : 'text-danger hover:underline'}`}
                  disabled={Boolean(row.shared)}
                  onClick={() => {
                    if (row.shared) return
                    if (window.confirm('Supprimer cette ligne d\'historique ? Cette action retire aussi ses certificats. Les autres opérations restent.')) {
                      deleteMut.mutate(row.uid)
                    }
                  }}
                >
                  Supprimer cette ligne
                </button>
              </div>
            </article>
          ))}
        </div>
      )}
      </>) : null}
      <MetrologyOperationModal
        open={!!editing}
        operation={editing}
        equipmentStatus={editing?.sourceStatus || equipment?.status || ''}
        pending={updateMut.isPending}
        error={editError}
        onClose={() => { setEditing(null); setEditError('') }}
        onSubmit={(payload) => updateMut.mutate(payload)}
      />
      <Modal open={!!constatSession} onClose={() => setConstatSession(null)} title="Constat de vérification" size="lg">
        <MetrologyConstat session={constatSession} equipment={equipment} />
        <div className="flex justify-end mt-3">
          <button type="button" className="text-xs text-nge hover:underline" onClick={() => window.print()}>Imprimer / PDF</button>
        </div>
      </Modal>
    </section>
  )
}
