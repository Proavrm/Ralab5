import { useEffect, useRef, useState } from 'react'
import { displaySubject, formatFrenchDate } from './rexFormat'

export default function QsseRexSourcePicker({
  onSearch,
  results = [],
  sourceMeta = { total: 0, query: '' },
  selectedIds,
  onToggle,
  onSelectVisible,
  onSelectMatching,
  onClearSelection,
  onCreate,
  pending = false,
  classifications = [],
  problems = [],
}) {
  const [query, setQuery] = useState('')
  const [title, setTitle] = useState('')
  const [family, setFamily] = useState('')
  const [subfamily, setSubfamily] = useState('')
  const [nature, setNature] = useState('')
  const started = useRef(false)
  const families = [...new Set(classifications.map((item) => item.family).filter(Boolean))]
  const subfamilies = [...new Set(
    classifications
      .filter((item) => !family || item.family === family)
      .map((item) => item.subfamily)
      .filter(Boolean)
  )]

  useEffect(() => {
    if (started.current) return
    started.current = true
    onSearch('')
  }, [onSearch])

  const searched = sourceMeta.total > 0 || sourceMeta.query !== '' || results.length > 0
  const visibleIds = results.map((item) => item.record_id)
  const allVisible = visibleIds.length > 0 && visibleIds.every((id) => selectedIds.includes(id))

  return (
    <section className="qsse-rex-section">
      <h2>FNC sources</h2>
      <p className="qsse-rex-note">
        Choisissez les fiches à rapprocher. Créer le REX reste une décision explicite, rien n’est enregistré avant ce bouton.
      </p>
      <form
        className="qsse-rex-actions"
        onSubmit={(event) => {
          event.preventDefault()
          onSearch(query)
        }}
      >
        <label>
          Recherche
          <input
            className="field search"
            value={query}
            placeholder="Référence, personne, date, cause, agence, chantier"
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <button className="btn primary" type="submit">Rechercher</button>
        <button
          className="btn"
          type="button"
          disabled={!sourceMeta.total}
          onClick={() => onSelectMatching(sourceMeta.query)}
        >
          {`Tout sélectionner (${sourceMeta.total || 0})`}
        </button>
        {selectedIds.length > 0 ? (
          <button className="btn" type="button" onClick={onClearSelection}>Retirer la sélection</button>
        ) : null}
      </form>
      {sourceMeta.total > 0 ? (
        <p className="qsse-rex-note">{`${results.length} FNC affichées sur ${sourceMeta.total}.`}</p>
      ) : searched ? (
        <p className="qsse-rex-note">Aucune FNC ne correspond à cette recherche.</p>
      ) : null}
      {results.length > 0 ? (
        <table className="qsse-rex-compare">
          <thead>
              <tr>
              <th>
                <input
                  type="checkbox"
                  aria-label="Sélectionner les FNC affichées"
                  checked={allVisible}
                  onChange={() => onSelectVisible(visibleIds, !allVisible)}
                />
              </th>
              <th>FNC</th>
              <th>Sujet</th>
              <th>Date</th>
              <th>Personne</th>
              <th>Agence</th>
              <th>Chantier</th>
            </tr>
          </thead>
          <tbody>
            {results.map((item) => (
              <tr key={item.record_id}>
                <td>
                  <input
                    type="checkbox"
                    aria-label={`Sélectionner ${item.reference}`}
                    checked={selectedIds.includes(item.record_id)}
                    onChange={() => onToggle(item.record_id)}
                  />
                </td>
                <td>{item.reference}</td>
                <td>{displaySubject(item.title, item.document_reference)}</td>
                <td>{formatFrenchDate(item.date_event)}</td>
                <td>{item.person || item.pilot || '—'}</td>
                <td>{item.agency || '—'}</td>
                <td>{item.site || '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
      {results.length < sourceMeta.total ? (
        <button className="btn" type="button" onClick={() => onSearch(sourceMeta.query, results.length)}>
          {`Afficher la suite (${results.length} sur ${sourceMeta.total})`}
        </button>
      ) : null}
      <h2>Préparation</h2>
      <div className="qsse-rex-grid">
        <label>Sujet<input className="field" value={title} onChange={(event) => setTitle(event.target.value)} /></label>
        <label>Nature<input className="field" list="rex-new-nature" value={nature} onChange={(event) => setNature(event.target.value)} /></label>
        <label>Famille<input className="field" list="rex-new-family" value={family} onChange={(event) => setFamily(event.target.value)} /></label>
        <label>Sous-famille<input className="field" list="rex-new-subfamily" value={subfamily} onChange={(event) => setSubfamily(event.target.value)} /></label>
      </div>
      <datalist id="rex-new-nature">{problems.map((item) => <option key={item} value={item} />)}</datalist>
      <datalist id="rex-new-family">{families.map((item) => <option key={item} value={item} />)}</datalist>
      <datalist id="rex-new-subfamily">{subfamilies.map((item) => <option key={item} value={item} />)}</datalist>
      <div className="qsse-rex-actions">
        <button
          className="btn green"
          type="button"
          disabled={pending || selectedIds.length === 0}
          onClick={() => onCreate({ title, family, subfamily, nature, record_ids: selectedIds })}
        >
          {`Créer le REX (${selectedIds.length})`}
        </button>
      </div>
    </section>
  )
}
