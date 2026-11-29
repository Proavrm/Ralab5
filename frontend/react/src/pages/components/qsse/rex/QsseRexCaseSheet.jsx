import { useEffect, useState } from 'react'
import { displaySubject, documentHref, eventLabel, formatEuro, formatFrenchDate, statusLabel } from './rexFormat'

const EMPTY = {
  title: '',
  family: '',
  subfamily: '',
  nature: '',
  problem_description: '',
  common_cause: '',
  recurrence_notes: '',
  technical_consequences: '',
  financial_consequences: '',
  lessons: '',
  preventive_action: '',
}

function Field({ label, name, value, onChange, area = false, options = [] }) {
  const listId = options.length ? `rex-${name}` : undefined
  return (
    <label>
      {label}
      {area ? (
        <textarea className="field" value={value} onChange={(event) => onChange(name, event.target.value)} />
      ) : (
        <input className="field" list={listId} value={value} onChange={(event) => onChange(name, event.target.value)} />
      )}
      {listId ? (
        <datalist id={listId}>
          {options.map((option) => <option key={option} value={option} />)}
        </datalist>
      ) : null}
    </label>
  )
}

export default function QsseRexCaseSheet({
  rex,
  classifications = [],
  problems = [],
  onSave,
  onStatus,
  onDelete,
  onRemove,
  onAdd,
  sourceResults = [],
  sourceMeta = { total: 0, query: '' },
  onSearchSources,
  pending = false,
}) {
  const [draft, setDraft] = useState(EMPTY)
  const [query, setQuery] = useState('')
  const [extraIds, setExtraIds] = useState([])

  useEffect(() => {
    if (!rex) return
    const next = { ...EMPTY }
    Object.keys(EMPTY).forEach((key) => {
      next[key] = rex[key] || ''
    })
    setDraft(next)
    setExtraIds([])
  }, [rex])

  if (!rex) return null
  const setField = (name, value) => setDraft((current) => ({ ...current, [name]: value }))
  const families = [...new Set(classifications.map((item) => item.family).filter(Boolean))]
  const subfamilies = [...new Set(
    classifications
      .filter((item) => !draft.family || item.family === draft.family)
      .map((item) => item.subfamily)
      .filter(Boolean)
  )]
  const knownCost = Number(rex.observed_cost_count || 0)
  const costText = knownCost
    ? `${formatEuro(rex.observed_cost)} sur ${knownCost} fiche${knownCost > 1 ? 's' : ''} renseignée${knownCost > 1 ? 's' : ''}`
    : 'aucun montant renseigné'

  return (
    <div>
      <section className="qsse-rex-section">
        <h2>1. Identification et sujet</h2>
        <div className="qsse-rex-grid">
          <Field label="Sujet" name="title" value={draft.title} onChange={setField} />
          <Field label="Nature" name="nature" value={draft.nature} onChange={setField} options={problems} />
          <Field label="Famille" name="family" value={draft.family} onChange={setField} options={families} />
          <Field label="Sous-famille" name="subfamily" value={draft.subfamily} onChange={setField} options={subfamilies} />
        </div>
        <p className="qsse-rex-note">
          {`${statusLabel(rex.status)} · préparé par ${rex.prepared_by || '—'} · mis à jour ${formatFrenchDate(rex.updated_at)}`}
        </p>
      </section>

      <section className="qsse-rex-section">
        <h2>2. FNC sources</h2>
        <p className="qsse-rex-note">Les faits restent ceux des fiches. Ils ne sont pas recopiés dans le REX.</p>
        <table className="qsse-rex-compare">
          <thead>
            <tr>
              <th>FNC</th>
              <th>Date</th>
              <th>Agence</th>
              <th>Chantier</th>
              <th>Cause renseignée</th>
              <th>Coût</th>
              <th>PDF</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {(rex.members || []).map((member) => (
              <tr key={member.identity_id}>
                <td>
                  <strong>{member.reference || `Identité ${member.identity_id}`}</strong>
                  <div>{member.title || member.document_reference || ''}</div>
                </td>
                <td>{formatFrenchDate(member.date_event)}</td>
                <td>{member.agency || '—'}</td>
                <td>{member.site || '—'}</td>
                <td>{member.cause || '—'}</td>
                <td>{formatEuro(member.amount_value)}</td>
                <td>
                  {(member.documents || []).filter((document) => document.is_pdf && documentHref(document)).map((document) => (
                    <a key={document.id} href={documentHref(document)} target="_blank" rel="noreferrer">
                      {document.name || 'PDF'}
                    </a>
                  ))}
                  {!(member.documents || []).some((document) => document.is_pdf) ? '—' : null}
                </td>
                <td>
                  <button className="btn" type="button" onClick={() => onRemove(member.identity_id)}>Retirer</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="qsse-rex-actions">
          <input className="field search" value={query} placeholder="Personne, date, référence, cause" onChange={(event) => setQuery(event.target.value)} />
          <button className="btn" type="button" onClick={() => onSearchSources(query)}>Rechercher</button>
        </div>
        {sourceMeta.total > 0 ? (
          <p className="qsse-rex-note">{`${sourceResults.length} FNC affichées sur ${sourceMeta.total}.`}</p>
        ) : null}
        {sourceResults.map((item) => (
          <label key={item.record_id} className="qsse-rex-source">
            <span>{`${item.reference} · ${displaySubject(item.title, item.document_reference)}`}</span>
            <input
              type="checkbox"
              checked={extraIds.includes(item.record_id)}
              onChange={() => setExtraIds((current) => (
                current.includes(item.record_id)
                  ? current.filter((id) => id !== item.record_id)
                  : [...current, item.record_id]
              ))}
            />
          </label>
        ))}
        {sourceResults.length < sourceMeta.total ? (
          <button className="btn" type="button" onClick={() => onSearchSources(sourceMeta.query, sourceResults.length)}>
            {`Afficher la suite (${sourceResults.length} sur ${sourceMeta.total})`}
          </button>
        ) : null}
        {extraIds.length ? (
          <button className="btn" type="button" onClick={() => onAdd(extraIds)}>Associer la sélection</button>
        ) : null}
      </section>

      <section className="qsse-rex-section">
        <h2>3. Description du problème</h2>
        <div className="qsse-rex-conclusion">
          <Field label="Description retenue pour le REX" name="problem_description" value={draft.problem_description} onChange={setField} area />
        </div>
        <div className="qsse-rex-source-block">
          {(rex.members || []).filter((member) => member.description).map((member) => (
            <p key={`${member.identity_id}-description`} className="qsse-rex-note">{`Récit ${member.reference} : ${member.description}`}</p>
          ))}
        </div>
      </section>

      <section className="qsse-rex-section">
        <h2>4. Analyse des causes</h2>
        <p className="qsse-rex-note">Les causes du tableau sont celles des fiches. L'analyse ci-dessous est celle du REX.</p>
        <div className="qsse-rex-conclusion">
          <Field label="Analyse retenue" name="common_cause" value={draft.common_cause} onChange={setField} area />
        </div>
      </section>

      <section className="qsse-rex-section">
        <h2>5. Récurrences constatées</h2>
        <div className="qsse-rex-conclusion">
          <Field label="Constat retenu" name="recurrence_notes" value={draft.recurrence_notes} onChange={setField} area />
        </div>
      </section>

      <section className="qsse-rex-section">
        <h2>6. Conséquences techniques et financières</h2>
        <p className="qsse-rex-note">{`Coût observé sur les fiches : ${costText}. Ce total est lu, pas recopié.`}</p>
        <div className="qsse-rex-conclusion">
          <Field label="Conséquences techniques retenues" name="technical_consequences" value={draft.technical_consequences} onChange={setField} area />
          <Field label="Conséquences financières retenues" name="financial_consequences" value={draft.financial_consequences} onChange={setField} area />
        </div>
      </section>

      <section className="qsse-rex-section">
        <h2>7. Enseignements</h2>
        <div className="qsse-rex-conclusion">
          <Field label="Enseignement retenu" name="lessons" value={draft.lessons} onChange={setField} area />
        </div>
      </section>

      <section className="qsse-rex-section">
        <h2>8. Actions préventives</h2>
        <div className="qsse-rex-conclusion">
          <Field label="Action préventive retenue" name="preventive_action" value={draft.preventive_action} onChange={setField} area />
        </div>
      </section>

      <section className="qsse-rex-section">
        <h2>9. Documents associés</h2>
        {(rex.members || []).flatMap((member) => (member.documents || []).map((document) => ({ ...document, reference: member.reference }))).length
          ? (rex.members || []).flatMap((member) => (member.documents || []).map((document) => ({ ...document, reference: member.reference }))).map((document) => (
            <div key={document.id} className="qsse-rex-source">
              <span>{`${document.reference} · ${document.name}`}</span>
              {documentHref(document) ? (
                <a href={documentHref(document)} target="_blank" rel="noreferrer">{document.is_pdf ? 'Ouvrir le PDF' : 'Ouvrir'}</a>
              ) : null}
            </div>
          ))
          : <p className="qsse-rex-note">Aucun document sur les fiches sources.</p>}
      </section>

      <section className="qsse-rex-section">
        <h2>10. Validation et diffusion</h2>
        <p className="qsse-rex-note">
          Un texte généré automatiquement n'est pas une analyse validée. Modifier une fiche validée ou diffusée la renvoie en revue.
          La diffusion change l'état de la fiche. Elle n'envoie ni document ni message.
        </p>
        <div className="qsse-rex-actions">
          <button className="btn green" type="button" disabled={pending} onClick={() => onSave(draft)}>Enregistrer</button>
          <button className="btn" type="button" disabled={pending || rex.status !== 'draft'} onClick={() => onStatus('review')}>Revoir</button>
          <button className="btn" type="button" disabled={pending || rex.status !== 'review'} onClick={() => onStatus('validate')}>Valider</button>
          <button className="btn" type="button" disabled={pending || rex.status !== 'validated'} onClick={() => onStatus('diffuse')}>Marquer diffusé</button>
          <button
            className="btn danger"
            type="button"
            disabled={pending}
            onClick={() => {
              const title = rex.title || 'REX sans titre'
              if (window.confirm(`Supprimer la préparation « ${title} » ?\n\nLes FNC sources restent dans le registre.`)) onDelete()
            }}
          >
            Supprimer
          </button>
        </div>
        <p className="qsse-rex-note">
          {`Revue ${formatFrenchDate(rex.reviewed_at)} · Validation ${formatFrenchDate(rex.validated_at)} · Diffusion ${formatFrenchDate(rex.diffused_at)}`}
        </p>
        {(rex.history || []).length ? (
          <ul className="qsse-rex-history">
            {rex.history.map((item, index) => (
              <li key={`${item.kind}-${item.at}-${index}`}>
                {`${formatFrenchDate(item.at)} · ${eventLabel(item.kind)} · ${item.author || '—'} · ${item.summary}`}
              </li>
            ))}
          </ul>
        ) : null}
      </section>
    </div>
  )
}
