import { useState } from 'react'
import { createPortal } from 'react-dom'
import { useMutation } from '@tanstack/react-query'
import { qualiteApi } from '@/services/api'

const EMPTY_CHOICE = ''
const REGISTERS = [
  ['fnc_register', 'Registre FNC'],
  ['casse_register', 'Casses réseaux'],
  ['pasd_register', 'PASD'],
  ['at_register', 'AT'],
  ['bp_register', 'BP'],
  ['fae_register', 'FAE'],
  ['suggestion_register', 'Suggestions'],
  ['tests_register', 'Tests alcool et stupéfiants'],
]
const FIELD_LABELS = {
  title: 'Titre',
  description: 'Description',
  cause: 'Cause',
  treatment: 'Traitement',
  corrective_action: 'Action corrective',
  date_event: 'Date du fait',
  date_saisie: 'Date de saisie',
  date_closed: 'Date de clôture',
  agency: 'Agence',
  site: 'Site',
  person: 'Personne',
  document_reference: 'Référence',
  status: 'Statut',
  severity: 'Gravité',
  theme: 'Thème',
  pilot: 'Pilote',
  entity: 'Entité',
  amount_text: 'Montant',
  amount_value: 'Montant',
  action_label: 'Action',
}

function choiceValue(itemId, identityId) {
  return `link:${itemId}:${identityId}`
}

function label(field) {
  return FIELD_LABELS[field] || field
}

function shorten(value, limit = 180) {
  const text = String(value || '').replace(/\s+/g, ' ').trim()
  if (!text) return 'vide'
  return text.length > limit ? `${text.slice(0, limit)}…` : text
}

function narrativeFields(item) {
  const fields = []
  for (const conflict of item.content_conflicts || []) {
    for (const field of conflict.fields || []) {
      if (!fields.some((entry) => entry.field === field.field)) fields.push(field)
    }
  }
  return fields
}

function narrativeChoiceMissing(item, selected, manuals) {
  return narrativeFields(item).some((field) => {
    const choice = selected?.[field.field]
    if (choice === 'database' || choice === 'excel') return false
    if (choice === 'manual') return !String(manuals?.[field.field] || '').trim()
    return true
  })
}

function choiceCaption(choice) {
  if (choice === 'database') return 'Conserver RaLab5'
  if (choice === 'excel') return 'Utiliser Excel'
  if (choice === 'manual') return 'Correction manuelle'
  return 'Non tranché'
}

function FieldDiffs({ item }) {
  const changes = item.field_changes || []
  const preserved = item.preserved_fields || []
  if (!changes.length && !preserved.length) return null
  return (
    <div>
      {changes.map((change) => (
        <small key={change.field}>
          {change.action === 'manual'
            ? `${label(change.field)} · correction manuelle : « ${shorten(change.current)} » → « ${shorten(change.incoming, 700)} »`
            : `${label(change.field)} : fiche « ${shorten(change.current)} » → classeur « ${shorten(change.incoming)} »`}
        </small>
      ))}
      {preserved.map((change) => (
        <small key={change.field}>
          {change.action === 'manual'
            ? `${label(change.field)} · correction manuelle : « ${shorten(change.incoming, 700)} »`
            : change.field === 'date_closed'
            ? `${label(change.field)} conservée : « ${shorten(change.current)} ». Le classeur ne contient pas cette date, elle n’est pas effacée.`
            : change.action === 'keep_database'
              ? `${label(change.field)} : la valeur de la fiche est conservée.`
              : `${label(change.field)} conservé : « ${shorten(change.current)} ». La cellule du classeur est vide, le texte n’est pas effacé.`}
        </small>
      ))}
    </div>
  )
}

function NarrativeChoices({ item, selected, manuals, onChoose, onManual }) {
  const conflicts = item.content_conflicts || []
  if (!conflicts.length) return null
  const recordId = conflicts[0]?.record_id || item.record_id
  return (
    <div>
      {conflicts.map((conflict) => (
        <div key={conflict.summary}>
          <small>
            {String(item.register_code || 'FNC').toUpperCase()}-{conflict.record_id || item.record_id} · {conflict.summary} Ce choix ne modifie aucune autre fiche. Le classeur Excel n’est pas modifié.
          </small>
          {(conflict.fields || []).map((field) => (
            <div key={field.field}>
              <strong>{label(field.field)}</strong>
              <small>RaLab5 : « {shorten(field.database_value, 700)} »</small>
              <small>Excel : « {shorten(field.excel_value, 700)} »</small>
              <label>
                <input
                  type="radio"
                  name={`field-${item.review_item_id}-${field.field}`}
                  checked={selected?.[field.field] === 'database'}
                  onChange={() => onChoose(field.field, 'database')}
                />
                Conserver RaLab5
              </label>
              <label>
                <input
                  type="radio"
                  name={`field-${item.review_item_id}-${field.field}`}
                  checked={selected?.[field.field] === 'excel'}
                  onChange={() => onChoose(field.field, 'excel')}
                />
                Utiliser Excel
              </label>
              <label>
                <input
                  type="radio"
                  name={`field-${item.review_item_id}-${field.field}`}
                  checked={selected?.[field.field] === 'manual'}
                  onChange={() => onChoose(field.field, 'manual')}
                />
                Corriger manuellement
              </label>
              {selected?.[field.field] === 'manual' && (
                <textarea
                  className="qsse-sync-manual"
                  aria-label={`Correction manuelle · ${label(field.field)} · FNC-${recordId}`}
                  value={manuals?.[field.field] || ''}
                  onChange={(event) => onManual(field.field, event.target.value)}
                />
              )}
            </div>
          ))}
        </div>
      ))}
    </div>
  )
}

function Discriminators({ item }) {
  const fields = item.discriminators || []
  if (!fields.length) return null
  return (
    <div>
      {fields.slice(0, 4).map((field) => (
        <small key={field.field}>{label(field.field)} : {shorten(field.value)}</small>
      ))}
    </div>
  )
}

export default function QsseSyncDialog({ file, year, onClose, onApplied }) {
  const [scope, setScope] = useState('')
  const [choices, setChoices] = useState({})
  const [fieldChoices, setFieldChoices] = useState({})
  const [manualValues, setManualValues] = useState({})
  const [excluded, setExcluded] = useState({})
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  const registerLabel = REGISTERS.find(([id]) => id === scope)?.[1] || 'Registre'

  const preview = useMutation({
    mutationFn: (chosen) => qualiteApi.qsse.syncPreview(file, year, chosen),
    onSuccess: (payload) => {
      setReport(payload)
      setError('')
    },
    onError: (reason) => setError(reason.message || 'Prévisualisation impossible.'),
  })

  const apply = useMutation({
    mutationFn: async () => {
      const current = report
      const pending = (current?.items || []).filter((item) => item.requires_confirmation)
      const decisions = pending.map((item) => {
        const choice = choices[item.review_item_id] || EMPTY_CHOICE
        const selected = fieldChoices[item.review_item_id] || {}
        const typed = manualValues[item.review_item_id] || {}
        if (choice.startsWith('link:')) {
          const decision = {
            item_id: item.review_item_id,
            resolution: 'linked',
            identity_id: Number(choice.split(':')[2]),
          }
          if (narrativeFields(item).length) {
            decision.field_choices = selected
            const manuals = {}
            narrativeFields(item).forEach((field) => {
              if (selected[field.field] === 'manual') manuals[field.field] = typed[field.field] || ''
            })
            if (Object.keys(manuals).length) decision.manual_values = manuals
          }
          return decision
        }
        if (choice.startsWith('ignore:')) return { item_id: item.review_item_id, resolution: 'ignored' }
        if (choice.startsWith('postpone:')) return { item_id: item.review_item_id, resolution: 'postponed' }
        if (choice.startsWith('create:')) return { item_id: item.review_item_id, resolution: 'created' }
        return null
      }).filter(Boolean)
      if (pending.some((item) => !choices[item.review_item_id])) {
        throw new Error('Application bloquée : chaque ligne à rapprocher ou à confirmer doit recevoir une décision.')
      }
      if (decisions.some((item) => item.resolution === 'linked' && !item.identity_id)) {
        throw new Error('Application bloquée : choisissez la fiche existante à associer.')
      }
      if (decisions.length) {
        await qualiteApi.qsse.syncDecisions(current.batch_id, decisions)
      }
      if (decisions.some((item) => item.resolution === 'postponed')) {
        throw new Error('Application bloquée : une décision est reportée. La ligne reste non résolue.')
      }
      return qualiteApi.qsse.syncApply(current.batch_id)
    },
    onSuccess: (payload) => {
      if (payload?.status !== 'applied') {
        setError(payload?.block_reasons?.join(' ') || 'La synchronisation n’est pas terminée.')
        setReport(payload)
        return
      }
      setReport(payload)
      setError('')
      onApplied(payload)
    },
    onError: (reason) => setError(reason.message || 'Synchronisation interrompue.'),
  })

  function chooseRegister(chosen) {
    setScope(chosen)
    setReport(null)
    setError('')
    setChoices({})
    preview.mutate(chosen)
  }

  const data = report || preview.data
  const items = data?.items || []
  const recognized = items.filter((item) => item.kind === 'matched' && !item.changed && !(item.preserved_fields || []).length)
  const modified = items.filter((item) => item.kind === 'matched' && (item.changed || (item.preserved_fields || []).length))
  const reconcile = items.filter((item) => item.requires_confirmation && item.reason !== 'missing_reference')
  const created = items.filter((item) => item.kind === 'new' || item.reason === 'missing_reference')
  const missing = items.filter((item) => item.kind === 'missing')
  const conflicts = items.filter((item) => (item.conflict_details || []).length || (item.content_conflicts || []).length)
  const columnConflicts = items.filter((item) => (item.content_conflicts || []).length)
  const verified = reconcile.filter((item) => item.verified_group && !excluded[item.review_item_id])
  const confirmed = data?.status === 'applied'
  const blocked = items.some((item) => {
    if (!item.requires_confirmation) return false
    const choice = choices[item.review_item_id] || ''
    if (!choice || choice.startsWith('postpone:')) return true
    if (choice.startsWith('ignore:')) return false
    return narrativeChoiceMissing(item, fieldChoices[item.review_item_id], manualValues[item.review_item_id])
  })

  function chooseManual(item, field, value) {
    setManualValues((current) => ({
      ...current,
      [item.review_item_id]: {
        ...(current[item.review_item_id] || {}),
        [field]: value,
      },
    }))
  }

  function chooseField(item, field, value) {
    setFieldChoices((current) => ({
      ...current,
      [item.review_item_id]: {
        ...(current[item.review_item_id] || {}),
        [field]: value,
      },
    }))
  }

  function confirmVerified() {
    setChoices((current) => {
      const next = { ...current }
      verified.forEach((item) => {
        const candidate = item.candidates?.[0]
        if (candidate?.identity_id) next[item.review_item_id] = choiceValue(item.review_item_id, candidate.identity_id)
      })
      return next
    })
  }

  function toggleExcluded(item) {
    setExcluded((current) => ({ ...current, [item.review_item_id]: !current[item.review_item_id] }))
    setChoices((current) => {
      const next = { ...current }
      delete next[item.review_item_id]
      return next
    })
  }

  return createPortal(
    <div className="qsse-sync-backdrop" role="presentation">
      <section className="qsse-sync-dialog" role="dialog" aria-modal="true" aria-labelledby="qsse-sync-title">
        <header>
          <h2 id="qsse-sync-title">Synchronisation {scope ? `— ${registerLabel}` : 'd’un registre'}</h2>
          <p>{file?.name} · classeur {year}. Seul le registre choisi est comparé. Les FNC déjà validées, le plan d’actions et les feuilles d’indicateurs restent en dehors.</p>
        </header>

        {!scope && (
          <div className="qsse-sync-choices">
            {REGISTERS.map(([id, label]) => (
              <button key={id} type="button" className="btn" onClick={() => chooseRegister(id)}>
                {label}
              </button>
            ))}
          </div>
        )}

        {preview.isPending && !data && <p>Lecture de {registerLabel} et comparaison avec les fiches existantes…</p>}
        {error && <p className="qsse-sync-error">{error}</p>}

        {data && (
          <>
            <div className="qsse-sync-counts">
              <span>Déjà reconnues {recognized.length}</span>
              <span>Modifiées {modified.length}</span>
              <span>À rapprocher {reconcile.length}</span>
              <span>Nouvelles {created.length}</span>
              <span>Absentes du classeur {missing.length}</span>
              <span>Conflits {conflicts.length}</span>
            </div>

            {columnConflicts.length > 0 && !confirmed && (
              <div className="qsse-sync-list">
                <h3>Conflits métier</h3>
                <p>
                  Chaque écart se tranche sur la fiche concernée.
                  Tant que le choix n’est pas fait, la valeur déjà enregistrée reste en place.
                </p>
                {columnConflicts.map((item) => (
                  <article key={`conflict-${item.review_item_id || item.identity_id}`}>
                    <NarrativeChoices
                      item={item}
                      selected={fieldChoices[item.review_item_id]}
                      manuals={manualValues[item.review_item_id]}
                      onChoose={(field, value) => chooseField(item, field, value)}
                      onManual={(field, value) => chooseManual(item, field, value)}
                    />
                  </article>
                ))}
              </div>
            )}

            {modified.length > 0 && (
              <div className="qsse-sync-list">
                <h3>Modifiées</h3>
                {modified.map((item) => (
                  <article key={item.identity_id || `${item.sheet_name}-${item.row_index}`}>
                    <strong>FNC-{item.record_id} · {item.title || 'FNC'}</strong>
                    <small>{item.document_reference || 'sans référence'} · ligne {item.row_index}</small>
                    <FieldDiffs item={item} />
                  </article>
                ))}
              </div>
            )}

            {reconcile.length > 0 && !confirmed && (
              <div className="qsse-sync-list">
                <h3>À rapprocher</h3>
                <p>
                  {verified.length} correspondance{verified.length > 1 ? 's' : ''} vérifiée{verified.length > 1 ? 's' : ''} peuvent être confirmées ensemble.
                  Une ligne exclue reste à décider une par une.
                </p>
                {verified.length > 0 && (
                  <button type="button" className="btn" onClick={confirmVerified}>
                    Confirmer les correspondances vérifiées
                  </button>
                )}
                {reconcile.map((item) => {
                  const candidate = item.candidates?.[0]
                  return (
                    <article key={item.review_item_id || `${item.sheet_name}-${item.row_index}`}>
                      <strong>{item.title || 'Ligne sans titre'}</strong>
                      <small>
                        Ligne {item.row_index}
                        {item.verified_group ? ' · correspondance vérifiée' : ' · décision manuelle'}
                        {item.indistinguishable ? ' · événements encore indiscernables' : ''}
                      </small>
                      <Discriminators item={item} />
                      {item.uncertain && <small>Correspondance incertaine : ignorer la ligne conserve les valeurs déjà enregistrées.</small>}
                      <FieldDiffs item={item} />
                      {(item.content_conflicts || []).length > 0 && (
                        <small>Conflit de colonnes : choisissez les valeurs dans Conflits métier. Cette décision reste sur cette fiche.</small>
                      )}
                      {!item.verified_group && (item.candidates || []).map((entry) => (
                        <small key={entry.identity_id}>
                          FNC-{entry.record_id} · {shorten(entry.description || entry.cause || entry.title)}
                        </small>
                      ))}
                      {item.verified_group && (
                        <label>
                          <input
                            type="checkbox"
                            checked={!excluded[item.review_item_id]}
                            onChange={() => toggleExcluded(item)}
                          />
                          Inclure FNC-{candidate?.record_id} dans la confirmation groupée
                        </label>
                      )}
                      {item.verified_group && excluded[item.review_item_id] && (
                        <select
                          value={choices[item.review_item_id] || EMPTY_CHOICE}
                          onChange={(event) => setChoices((current) => ({ ...current, [item.review_item_id]: event.target.value }))}
                        >
                          <option value={EMPTY_CHOICE}>Décider cette ligne exclue</option>
                          {candidate?.identity_id && (
                            <option value={choiceValue(item.review_item_id, candidate.identity_id)}>
                              Associer à FNC-{candidate.record_id}
                            </option>
                          )}
                          <option value={`ignore:${item.review_item_id}`}>Ignorer la ligne</option>
                          <option value={`postpone:${item.review_item_id}`}>Reporter la décision</option>
                        </select>
                      )}
                      {!item.verified_group && (
                        <select
                          value={choices[item.review_item_id] || EMPTY_CHOICE}
                          onChange={(event) => setChoices((current) => ({ ...current, [item.review_item_id]: event.target.value }))}
                        >
                          <option value={EMPTY_CHOICE}>Choisir la fiche</option>
                          {(item.candidates || []).map((entry) => (
                            <option key={entry.identity_id} value={choiceValue(item.review_item_id, entry.identity_id)}>
                              Associer à FNC-{entry.record_id} · {shorten(entry.description || entry.title)}
                            </option>
                          ))}
                          <option value={`ignore:${item.review_item_id}`}>Ignorer la ligne</option>
                          <option value={`postpone:${item.review_item_id}`}>Reporter la décision</option>
                        </select>
                      )}
                    </article>
                  )
                })}
              </div>
            )}

            {created.length > 0 && (
              <div className="qsse-sync-list">
                <h3>Nouvelles</h3>
                {created.map((item) => (
                  <article key={item.review_item_id || `${item.sheet_name}-${item.row_index}`}>
                    <strong>{item.title || 'Nouvelle FNC'}</strong>
                    <small>
                      {item.document_reference || 'sans référence'} · ligne {item.row_index}
                      {item.reason === 'missing_reference' ? ' · confirmation explicite' : ' · référence nouvelle'}
                    </small>
                    {item.reason === 'missing_reference' && !confirmed && (
                      <button
                        type="button"
                        className="btn"
                        onClick={() => setChoices((current) => ({ ...current, [item.review_item_id]: `create:${item.review_item_id}` }))}
                      >
                        {choices[item.review_item_id] ? 'Création confirmée' : 'Confirmer cette nouvelle FNC'}
                      </button>
                    )}
                  </article>
                ))}
              </div>
            )}

            {missing.length > 0 && (
              <div className="qsse-sync-list">
                <h3>Absentes du classeur</h3>
                {missing.map((item) => (
                  <article key={item.identity_id}>
                    <strong>FNC-{item.record_id} · {item.title || 'FNC'}</strong>
                    <small>{item.document_reference || 'sans référence'} · fiche conservée, non remplacée</small>
                    {item.review_note && <small>{item.review_note}</small>}
                  </article>
                ))}
              </div>
            )}

            {items.some((item) => (item.conflict_details || []).length) && (
              <div className="qsse-sync-list">
                <h3>Conflits</h3>
                {items.filter((item) => (item.conflict_details || []).length).flatMap((item) => (item.conflict_details || []).map((conflict) => (
                  <p key={`${item.identity_id || item.record_id}-${conflict.field}`}>
                    <strong>FNC-{item.record_id} · {label(conflict.field)}</strong>
                    <small>Fiche existante : « {shorten(conflict.local_value)} ». Classeur : « {shorten(conflict.excel_value)} ».</small>
                  </p>
                )))}
              </div>
            )}

            {recognized.length > 0 && (
              <p>{recognized.length} FNC déjà reconnues, sans confirmation demandée.</p>
            )}
            {(data.unrecognized_sheets || []).length > 0 && (
              <p>
                Feuilles non reconnues à cause de leur intitulé : {data.unrecognized_sheets.join(', ')}. Aucune correspondance n’est inventée et elles ne sont pas synchronisées.
              </p>
            )}
            {confirmed && (
              <p className="qsse-sync-ok">
                Synchronisation de {registerLabel} appliquée. {data.new} créée(s), {data.changed} modifiée(s), {data.unchanged} inchangée(s), {data.ignored} ignorée(s), {data.missing} absente(s).
              </p>
            )}
          </>
        )}

        {data && !confirmed && columnConflicts.length > 0 && (
          <div className="qsse-sync-list" aria-label="Récapitulatif avant importation">
            <h3>Récapitulatif avant importation</h3>
            <p>Le classeur Excel n’est pas modifié. Une ligne non tranchée bloque ce lot.</p>
            {columnConflicts.flatMap((item) => narrativeFields(item).map((field) => {
              const choice = fieldChoices[item.review_item_id]?.[field.field]
              const typed = String(manualValues[item.review_item_id]?.[field.field] || '').trim()
              const recordId = item.content_conflicts?.[0]?.record_id || item.record_id
              const unresolved = !choice || (choice === 'manual' && !typed)
              return (
                <small key={`${item.review_item_id}-${field.field}`}>
                  FNC-{recordId} · {label(field.field)} · {unresolved ? 'Non tranché. L’importation reste bloquée.' : choiceCaption(choice)}
                  {choice === 'manual' && typed ? ` : « ${shorten(typed, 700)} »` : ''}
                </small>
              )
            }))}
          </div>
        )}

        <footer>
          <button type="button" className="btn" onClick={onClose}>Fermer</button>
          {data && !confirmed && (
            <button
              type="button"
              className="btn primary"
              disabled={apply.isPending || blocked || !data.batch_id}
              onClick={() => apply.mutate()}
            >
              {apply.isPending ? 'Importation…' : `Importer ${registerLabel}`}
            </button>
          )}
        </footer>
      </section>
    </div>,
    document.body,
  )
}
