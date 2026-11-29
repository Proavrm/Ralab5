import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { qualiteApi } from '@/services/api'
import QsseSpaceNav from '../QsseSpaceNav'
import QsseRexList from './QsseRexList'
import QsseRexCaseSheet from './QsseRexCaseSheet'
import QsseRexRecurrence from './QsseRexRecurrence'
import QsseRexSourcePicker from './QsseRexSourcePicker'

export default function QsseRexWorkspace() {
  const queryClient = useQueryClient()
  const [view, setView] = useState('prepare')
  const [selectedId, setSelectedId] = useState(null)
  const [search, setSearch] = useState('')
  const [family, setFamily] = useState('')
  const [notice, setNotice] = useState('')
  const [sourceResults, setSourceResults] = useState([])
  const [sourceMeta, setSourceMeta] = useState({ total: 0, query: '' })
  const [pickedIds, setPickedIds] = useState([])
  const [openedProposal, setOpenedProposal] = useState('')

  const listQuery = useQuery({
    queryKey: ['qsse-rex-cases', view, search, family],
    placeholderData: (previous) => previous,
    queryFn: () => qualiteApi.qsse.rexCases({
      library: view === 'library' ? 'true' : 'false',
      search,
      family,
    }),
  })
  const caseQuery = useQuery({
    queryKey: ['qsse-rex-case', selectedId],
    enabled: Boolean(selectedId),
    queryFn: () => qualiteApi.qsse.rexCase(selectedId),
  })
  const recurrenceQuery = useQuery({
    queryKey: ['qsse-rex-recurrences'],
    enabled: view === 'recurrence',
    queryFn: () => qualiteApi.qsse.rexRecurrences(),
  })

  const refresh = async (caseId) => {
    await queryClient.invalidateQueries({ queryKey: ['qsse-rex-cases'] })
    if (caseId) {
      setSelectedId(caseId)
      await queryClient.invalidateQueries({ queryKey: ['qsse-rex-case', caseId] })
    }
  }

  const fail = (error) => setNotice(error?.message || 'Action REX impossible.')

  const createMutation = useMutation({
    mutationFn: (payload) => qualiteApi.qsse.createRexCase(payload),
    onSuccess: async (created) => {
      setNotice(created.reused ? 'Cette préparation existait déjà. Elle est rouverte, sans second REX.' : '')
      setPickedIds([])
      setView('prepare')
      await refresh(created.id)
    },
    onError: fail,
  })
  const saveMutation = useMutation({
    mutationFn: (fields) => qualiteApi.qsse.updateRexCase(selectedId, fields),
    onSuccess: async () => refresh(selectedId),
    onError: fail,
  })
  const statusMutation = useMutation({
    mutationFn: (action) => qualiteApi.qsse.rexStatus(selectedId, action),
    onSuccess: async (updated) => {
      if (updated.status === 'validated' || updated.status === 'diffused') setView('library')
      await refresh(selectedId)
    },
    onError: fail,
  })
  const addMutation = useMutation({
    mutationFn: (recordIds) => qualiteApi.qsse.addRexMembers(selectedId, recordIds),
    onSuccess: async () => {
      setSourceResults([])
      await refresh(selectedId)
    },
    onError: fail,
  })
  const removeMutation = useMutation({
    mutationFn: (identityId) => qualiteApi.qsse.removeRexMember(selectedId, identityId),
    onSuccess: async () => refresh(selectedId),
    onError: fail,
  })

  const searchSources = async (query, offset = 0) => {
    const response = await qualiteApi.qsse.rexSources({
      search: query || '',
      limit: '30',
      offset: String(offset),
    })
    const items = response.items || []
    setSourceResults((current) => (offset > 0 ? [...current, ...items] : items))
    setSourceMeta({ total: Number(response.total || 0), query: query || '' })
  }

  const toggle = (recordId) => {
    setPickedIds((current) => (
      current.includes(recordId) ? current.filter((id) => id !== recordId) : [...current, recordId]
    ))
  }

  const selectAll = (recordIds, selected) => {
    setPickedIds((current) => {
      const next = new Set(current)
      recordIds.forEach((id) => {
        if (selected) next.add(id)
        else next.delete(id)
      })
      return [...next]
    })
  }

  const selectMatching = async (query) => {
    try {
      const response = await qualiteApi.qsse.rexSources({
        search: query || '',
        ids: '1',
      })
      selectAll(response.record_ids || [], true)
    } catch (error) {
      fail(error)
    }
  }

  const data = listQuery.data || { ready: false, items: [], drafts: [] }
  const deleteMutation = useMutation({
    mutationFn: () => qualiteApi.qsse.deleteRexCase(selectedId),
    onSuccess: async () => {
      setSelectedId(null)
      setNotice('')
      await refresh()
    },
    onError: fail,
  })
  const pending = createMutation.isPending || saveMutation.isPending || statusMutation.isPending || addMutation.isPending || removeMutation.isPending || deleteMutation.isPending
  const showSide = view !== 'recurrence'

  return (
    <div className="qsse-page">
      <section className="qsse-left">
        <QsseSpaceNav current="rex" registerHref="/qualite/qsse" />
        <div className="qsse-rex-tabs">
          <button type="button" className={view === 'prepare' ? 'active' : ''} onClick={() => setView('prepare')}>Préparation</button>
          <button type="button" className={view === 'library' ? 'active' : ''} onClick={() => setView('library')}>Bibliothèque</button>
          <button type="button" className={view === 'recurrence' ? 'active' : ''} onClick={() => setView('recurrence')}>Récurrences</button>
        </div>
        {view === 'library' ? (
          <div className="qsse-filters">
            <label>
              Recherche des REX
              <input className="field search" value={search} onChange={(event) => setSearch(event.target.value)} />
            </label>
            <label>
              Famille
              <input className="field" value={family} onChange={(event) => setFamily(event.target.value)} />
            </label>
          </div>
        ) : null}
        {notice ? <div className="fnc-upload-error">{notice}</div> : null}
        <div className={`qsse-rex${showSide ? '' : ' single'}`}>
          {showSide ? (
          <aside className="qsse-rex-side">
            {listQuery.isLoading && !listQuery.data ? <div className="empty">Chargement des REX…</div> : (
              <QsseRexList
                items={data.items || []}
                drafts={data.drafts || []}
                ready={data.ready !== false}
                selectedId={selectedId}
                onSelect={setSelectedId}
              />
            )}
          </aside>
          ) : null}
          <main className="qsse-rex-main">
            {view !== 'recurrence' && selectedId ? (
              <div className="detail-head">
                <span>Fiche REX<small>Fermer pour retrouver le tableau</small></span>
                <button type="button" title="Fermer" onClick={() => setSelectedId(null)}>×</button>
              </div>
            ) : null}
            {view === 'recurrence' ? (
              <QsseRexRecurrence
                proposals={recurrenceQuery.data?.proposals || []}
                examined={recurrenceQuery.data?.examined || 0}
                loading={recurrenceQuery.isLoading}
                error={recurrenceQuery.error?.message || ''}
                openedKey={openedProposal}
                onOpen={setOpenedProposal}
                selectedIds={pickedIds}
                onToggle={toggle}
                onSelectAll={selectAll}
                onCreate={(recordIds, proposal) => createMutation.mutate({
                  record_ids: recordIds,
                  title: proposal.label,
                  family: proposal.dimension === 'family' ? proposal.label : '',
                  nature: proposal.dimension === 'nature' ? proposal.label : '',
                })}
              />
            ) : selectedId ? (
              caseQuery.isLoading ? <div className="empty">Chargement de la fiche…</div> : (
                <QsseRexCaseSheet
                  rex={caseQuery.data}
                  classifications={data.classifications || []}
                  problems={data.problems || []}
                  pending={pending}
                  sourceResults={sourceResults}
                  sourceMeta={sourceMeta}
                  onSearchSources={searchSources}
                  onSave={(fields) => saveMutation.mutate(fields)}
                  onStatus={(action) => statusMutation.mutate(action)}
                  onRemove={(identityId) => removeMutation.mutate(identityId)}
                  onAdd={(recordIds) => addMutation.mutate(recordIds)}
                  onDelete={() => deleteMutation.mutate()}
                />
              )
            ) : (
              <QsseRexSourcePicker
                results={sourceResults}
                sourceMeta={sourceMeta}
                selectedIds={pickedIds}
                onToggle={toggle}
                onSelectVisible={selectAll}
                onSelectMatching={selectMatching}
                onClearSelection={() => setPickedIds([])}
                onSearch={searchSources}
                pending={pending}
                classifications={data.classifications || []}
                problems={data.problems || []}
                onCreate={(payload) => createMutation.mutate(payload)}
              />
            )}
          </main>
        </div>
      </section>
    </div>
  )
}
