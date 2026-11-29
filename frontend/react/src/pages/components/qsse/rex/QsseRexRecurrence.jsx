import { useEffect, useState } from 'react'
import { formatEuro, formatFrenchDate } from './rexFormat'

const DIMENSIONS = {
  family: 'Famille déjà retenue',
  problem: 'Type de NC identique',
  cause: 'Texte de cause identique',
  agency: 'Agence',
  site: 'Chantier',
  period: 'Période',
  cost: 'Coût connu',
}

const GROUP_PAGE = 12
const EVENT_PAGE = 25

function Line({ label, values, omitted = 0 }) {
  if (!values?.length) return null
  const extra = omitted > 0 ? ` · et ${omitted} autre${omitted > 1 ? 's' : ''}, visibles dans le tableau` : ''
  return <p className="qsse-rex-note">{`${label} : ${values.join(' · ')}${extra}`}</p>
}

function Pager({ start, end, total, onPrev, onNext }) {
  if (total <= end - start + 1 && start === 1) return null
  return (
    <div className="qsse-rex-actions">
      <span className="qsse-rex-note">{`${start}–${end} sur ${total}`}</span>
      <button className="btn" type="button" disabled={start <= 1} onClick={onPrev}>Précédent</button>
      <button className="btn" type="button" disabled={end >= total} onClick={onNext}>Suivant</button>
    </div>
  )
}

export default function QsseRexRecurrence({
  proposals = [],
  examined = 0,
  loading = false,
  error = '',
  openedKey,
  onOpen,
  selectedIds,
  onToggle,
  onSelectAll,
  onCreate,
}) {
  const [groupPage, setGroupPage] = useState(0)
  const [eventPage, setEventPage] = useState(0)
  const [dimension, setDimension] = useState('')
  const [filter, setFilter] = useState('')
  useEffect(() => { setEventPage(0) }, [openedKey])
  useEffect(() => { setGroupPage(0) }, [dimension, filter])

  const needle = filter.trim().toLowerCase()
  const filtered = proposals.filter((proposal) => {
    if (dimension && proposal.dimension !== dimension) return false
    if (!needle) return true
    return `${DIMENSIONS[proposal.dimension] || proposal.dimension} ${proposal.label}`.toLowerCase().includes(needle)
  })
  const groupStart = groupPage * GROUP_PAGE
  const visibleGroups = filtered.slice(groupStart, groupStart + GROUP_PAGE)
  const groupEnd = groupStart + visibleGroups.length

  return (
    <section className="qsse-rex-section">
      <h2>Récurrences constatées</h2>
      {loading ? <p className="qsse-rex-note">Examen des FNC en cours.</p> : null}
      {error ? <div className="fnc-upload-error">{error}</div> : null}
      {!loading && !error ? (
        <p className="qsse-rex-note">
          {`${examined} FNC examinées. ${filtered.length} groupes sur ${proposals.length}. Un texte identique n'est pas une cause commune démontrée. Aucune FNC n'est associée tant que vous ne la cochez pas.`}
        </p>
      ) : null}
      <div className="qsse-rex-actions">
        <label>
          Rapprochement
          <select className="select" value={dimension} onChange={(event) => setDimension(event.target.value)}>
            <option value="">Tous</option>
            {Object.entries(DIMENSIONS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </label>
        <label>
          Filtrer
          <input className="field search" value={filter} placeholder="Libellé du groupe" onChange={(event) => setFilter(event.target.value)} />
        </label>
      </div>
      {!loading && !filtered.length ? <div className="empty">Aucun groupe ne correspond à ce filtre.</div> : null}
      <Pager
        start={filtered.length ? groupStart + 1 : 0}
        end={groupEnd}
        total={filtered.length}
        onPrev={() => setGroupPage((page) => Math.max(0, page - 1))}
        onNext={() => setGroupPage((page) => page + 1)}
      />
      {visibleGroups.map((proposal) => {
        const key = `${proposal.dimension}:${proposal.label}`
        const open = openedKey === key
        const events = proposal.events || []
        const complete = events.length === proposal.count
        const eventStart = eventPage * EVENT_PAGE
        const visibleEvents = events.slice(eventStart, eventStart + EVENT_PAGE)
        const eventEnd = eventStart + visibleEvents.length
        const groupIds = events.map((event) => event.record_id)
        const allSelected = complete && groupIds.length > 0 && groupIds.every((id) => selectedIds.includes(id))
        return (
          <div key={key} className="qsse-rex-source">
            <div style={{ width: '100%' }}>
              <button className="btn" type="button" onClick={() => onOpen(open ? '' : key)}>
                {`${open ? 'Masquer' : 'Voir'} · ${DIMENSIONS[proposal.dimension] || proposal.dimension} · ${proposal.label} · ${proposal.count} FNC`}
              </button>
              {open ? (
                <div className="qsse-rex-detail">
                  <p className="qsse-rex-note">{`${proposal.count} FNC concernées.`}</p>
                  <Line label="Famille" values={proposal.families} omitted={proposal.families_omitted} />
                  <Line label="Sous-famille" values={proposal.subfamilies} omitted={proposal.subfamilies_omitted} />
                  {!proposal.families?.length ? <p className="qsse-rex-note">Famille : pas encore classée sur un REX.</p> : null}
                  <Line label="Problèmes renseignés" values={proposal.problems} omitted={proposal.problems_omitted} />
                  <Line label="Causes renseignées" values={proposal.causes} omitted={proposal.causes_omitted} />
                  <Line label="Agences" values={proposal.agencies} omitted={proposal.agencies_omitted} />
                  <Line label="Chantiers" values={proposal.sites} omitted={proposal.sites_omitted} />
                  <Line label="Période" values={proposal.periods} omitted={proposal.periods_omitted} />
                  <p className="qsse-rex-note">
                    {proposal.known_cost_count
                      ? `Coût total connu : ${formatEuro(proposal.known_cost)} sur ${proposal.known_cost_count} FNC.`
                      : 'Coût total connu : aucun montant renseigné.'}
                  </p>
                  {proposal.same_text_only ? (
                    <p className="qsse-rex-note">Ce rapprochement reprend un champ identique. Il ne démontre pas une cause commune.</p>
                  ) : null}
                  {complete ? null : (
                    <p className="qsse-rex-note">
                      {`Le détail reçu couvre ${events.length} FNC sur ${proposal.count}. La sélection de ce groupe est suspendue tant que la liste n'est pas complète.`}
                    </p>
                  )}
                  <Pager
                    start={events.length ? eventStart + 1 : 0}
                    end={eventEnd}
                    total={events.length}
                    onPrev={() => setEventPage((page) => Math.max(0, page - 1))}
                    onNext={() => setEventPage((page) => page + 1)}
                  />
                  <table className="qsse-rex-compare">
                    <thead>
                      <tr>
                        <th />
                        <th>FNC</th>
                        <th>Date</th>
                        <th>Agence</th>
                        <th>Chantier</th>
                        <th>Cause renseignée</th>
                        <th>Coût</th>
                      </tr>
                    </thead>
                    <tbody>
                      {visibleEvents.map((event) => (
                        <tr key={event.record_id}>
                          <td>
                            <input
                              type="checkbox"
                              checked={selectedIds.includes(event.record_id)}
                              onChange={() => onToggle(event.record_id)}
                              disabled={!complete}
                            />
                          </td>
                          <td>{event.reference}</td>
                          <td>{formatFrenchDate(event.date_event)}</td>
                          <td>{event.agency || '—'}</td>
                          <td>{event.site || '—'}</td>
                          <td>{event.cause || '—'}</td>
                          <td>{formatEuro(event.amount_value)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <div className="qsse-rex-actions">
                    <button
                      className="btn"
                      type="button"
                      disabled={!complete || !groupIds.length}
                      onClick={() => onSelectAll(groupIds, !allSelected)}
                    >
                      {allSelected ? `Retirer les ${proposal.count} FNC` : `Sélectionner les ${proposal.count} FNC`}
                    </button>
                    <button
                      className="btn green"
                      type="button"
                      disabled={!complete || !selectedIds.length}
                      onClick={() => onCreate(selectedIds, proposal)}
                    >
                      Associer la sélection
                    </button>
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        )
      })}
    </section>
  )
}
