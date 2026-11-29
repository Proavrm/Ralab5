import { useEffect, useState } from 'react'
import { qualiteApi } from '@/services/api'
import QsseAttachmentSection from './QsseAttachmentSection'
import QsseRexSection from './QsseRexSection'

function toDateInputValue(value) {
  const raw = String(value || '').trim()
  const iso = raw.match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (iso) return `${iso[1]}-${iso[2]}-${iso[3]}`
  const french = raw.match(/^(\d{2})\/(\d{2})\/(\d{4})/)
  if (french) return `${french[3]}-${french[2]}-${french[1]}`
  return ''
}

function formatDateShort(value) {
  const iso = toDateInputValue(value)
  if (!iso) return String(value || '').trim()
  const [year, month, day] = iso.split('-')
  return `${day}/${month}/${year}`
}

function factYear(value) {
  const iso = toDateInputValue(value)
  return iso ? iso.slice(0, 4) : ''
}

function CorrectionNote({ correction }) {
  if (!correction) return null
  if (correction.conflict) {
    return (
      <p className="qsse-conflict">
        {`Conflit. RaLab5 conserve « ${correction.local_value || '—'} ». Excel apporte « ${correction.excel_value || '—'} ».`}
      </p>
    )
  }
  return (
    <p className="qsse-local-correction">
      {`Correction enregistrée dans RaLab5. Valeur Excel au moment de cette correction : « ${correction.excel_value_at_edit || '—'} ».`}
    </p>
  )
}

function TextControl({ label, field, value, input = 'text', correction, onCommit }) {
  const shown = input === 'date' ? toDateInputValue(value) : (value ?? '')
  const [draft, setDraft] = useState(shown)
  useEffect(() => setDraft(shown), [shown])
  return (
    <label className="qsse-fnc-field">
      <span>{label}</span>
      {input === 'textarea' ? (
        <textarea
          value={draft}
          rows={4}
          onChange={(event) => setDraft(event.target.value)}
          onBlur={() => onCommit?.(field, draft, shown)}
        />
      ) : (
        <input
          type={input === 'number' ? 'number' : input === 'date' ? 'date' : 'text'}
          step={input === 'number' ? 'any' : undefined}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onBlur={() => onCommit?.(field, draft, shown)}
        />
      )}
      <CorrectionNote correction={correction} />
    </label>
  )
}

function exerciseLabel(row) {
  const retained = Number(row?.statistical_year)
  const fact = factYear(row?.event_date)
  if (!Number.isFinite(retained) || retained < 2000) return fact
  if (String(retained) !== fact) return `${retained} · trimestre non déterminé`
  return String(retained)
}

function StatisticalYearControl({ row, onSaved }) {
  const [year, setYear] = useState(row?.statistical_year ? String(row.statistical_year) : '')
  const [justification, setJustification] = useState('')
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  useEffect(() => {
    setYear(row?.statistical_year ? String(row.statistical_year) : '')
    setJustification('')
    setError('')
  }, [row?.uid, row?.statistical_year])
  if (row?.sheet_name === 'Casses réseaux') return null
  const save = async () => {
    setError('')
    const exercise = Number(year)
    if (!Number.isFinite(exercise) || exercise < 2000 || exercise > 2100) {
      setError("Indiquez un exercice entre 2000 et 2100.")
      return
    }
    if (!justification.trim()) {
      setError("La justification est requise.")
      return
    }
    setPending(true)
    try {
      await qualiteApi.qsse.attachStatisticalYear({
        record_ids: [Number(row.uid)],
        statistical_year: exercise,
        justification: justification.trim(),
      })
      setJustification('')
      onSaved?.()
    } catch (exc) {
      setError(exc?.message || "Le rattachement n'a pas été enregistré.")
    } finally {
      setPending(false)
    }
  }
  return (
    <div className="qsse-fnc-field">
      <span>Retenir un exercice</span>
      <input
        type="number"
        min="2000"
        max="2100"
        value={year}
        aria-label="Exercice statistique à retenir"
        onChange={(event) => setYear(event.target.value)}
      />
      <textarea
        rows={2}
        value={justification}
        aria-label="Justification du rattachement"
        placeholder="Justification"
        onChange={(event) => setJustification(event.target.value)}
      />
      <button type="button" onClick={save} disabled={pending}>
        {pending ? 'Enregistrement…' : 'Retenir cet exercice'}
      </button>
      {error ? <p className="qsse-conflict">{error}</p> : null}
    </div>
  )
}

function ReadLine({ label, value }) {
  if (value == null || String(value).trim() === '') return null
  return (
    <div className="df">
      <label>{label}</label>
      <span>{value}</span>
    </div>
  )
}

export default function QsseFncSheet({
  row,
  corrections = [],
  identityReady = false,
  stableKey = '',
  typeNc = '',
  internalExternal = '',
  documents,
  documentsLoading,
  attachmentError,
  attachmentDrag,
  uploadPending,
  deletePending,
  attachmentInputRef,
  onAttachmentFile,
  onDeleteDocument,
  onDragChange,
  rexEntry,
  rexData,
  rexLoading,
  rexError,
  rexPending,
  onGenerateRex,
  onCommit,
  onStatisticalYearSaved,
  focus = '',
}) {
  const byField = Object.fromEntries(corrections.map((item) => [item.field, item]))
  useEffect(() => {
    if (focus !== 'rex') return
    document.getElementById('qsse-rex-section')?.scrollIntoView({ block: 'start' })
  }, [focus, row?.uid])

  return (
    <div className="qsse-fnc-sheet">
      <div className="detail-summary-card">
        <div className="detail-title">
          <span className="ref fnc">{row.reference}</span>
          <h3>{row.title || 'Fiche FNC'}</h3>
        </div>
        {identityReady ? (
          <p className="qsse-fnc-lead">{`Identité permanente${stableKey ? ` ${stableKey}` : ''}.`}</p>
        ) : null}
      </div>

      <section className="detail-card" id="qsse-fnc-general">
        <div className="detail-card-title">1. Informations générales</div>
        <ReadLine label="Registre" value="FNC" />
        <ReadLine label="Année du fait" value={factYear(row.event_date)} />
        <ReadLine label="Exercice statistique" value={exerciseLabel(row)} />
        <ReadLine label="Année du classeur" value={row.source_year ? String(row.source_year) : ''} />
        {identityReady ? <StatisticalYearControl row={row} onSaved={onStatisticalYearSaved} /> : null}
        <ReadLine label="Entité" value={row.entity} />
        <TextControl label="Référence document" field="document_reference" value={row.document_reference} correction={byField.document_reference} onCommit={onCommit} />
        <TextControl label="Agence" field="agency" value={row.agency} correction={byField.agency} onCommit={onCommit} />
        <TextControl label="Chantier" field="site" value={row.site} correction={byField.site} onCommit={onCommit} />
        <TextControl label="Rédacteur" field="person" value={row.person} correction={byField.person} onCommit={onCommit} />
      </section>

      <section className="detail-card">
        <div className="detail-card-title">2. Description des faits</div>
        <TextControl label="Sujet" field="title" value={row.title} correction={byField.title} onCommit={onCommit} />
        <ReadLine label="Description" value={row.description} />
        <TextControl label="Date du fait" field="date_event" input="date" value={row.event_date} correction={byField.date_event} onCommit={onCommit} />
        <TextControl label="Date de saisie" field="date_saisie" input="date" value={row.saisie_date} correction={byField.date_saisie} onCommit={onCommit} />
        <p className="qsse-fnc-hint">L’exercice statistique retenu place la fiche dans les indicateurs. La date du fait reste celle du classeur. La date de saisie est la date d’enregistrement dans le classeur.</p>
      </section>

      <section className="detail-card">
        <div className="detail-card-title">3. Analyse et causes</div>
        <TextControl label="Causes" field="cause" input="textarea" value={row.cause} correction={byField.cause} onCommit={onCommit} />
        <TextControl label="Type de NC" field="type de nc" value={typeNc} onCommit={(field, draft, current) => onCommit?.(field, draft, current, 'metric')} />
        <TextControl label="Interne / externe" field="interne externe" value={internalExternal} onCommit={(field, draft, current) => onCommit?.(field, draft, current, 'metric')} />
      </section>

      <section className="detail-card">
        <div className="detail-card-title">4. Traitement et actions</div>
        <TextControl label="Traitement" field="treatment" input="textarea" value={row.treatment} correction={byField.treatment} onCommit={onCommit} />
        <ReadLine label="Action corrective" value={row.corrective_action} />
        <ReadLine label="Action définie" value={row.action_label} />
        <TextControl label="Coût" field="amount_value" input="number" value={row.cost ? String(row.cost) : ''} correction={byField.amount_value} onCommit={onCommit} />
      </section>

      <section className="detail-card">
        <div className="detail-card-title">5. Suivi et clôture</div>
        <TextControl label="Statut" field="status" value={row.status} correction={byField.status} onCommit={onCommit} />
        <TextControl label="Pilote" field="pilot" value={row.pilot} correction={byField.pilot} onCommit={onCommit} />
        <TextControl label="Date de clôture" field="date_closed" input="date" value={row.closed_date} correction={byField.date_closed} onCommit={onCommit} />
        {row.severity ? <TextControl label="Gravité" field="severity" value={row.severity} correction={byField.severity} onCommit={onCommit} /> : null}
        {row.closed_date ? <ReadLine label="Clôture affichée" value={formatDateShort(row.closed_date)} /> : null}
      </section>

      <QsseAttachmentSection
        label="FNC"
        documentReference={row.document_reference}
        documents={documents}
        loading={documentsLoading}
        error={attachmentError}
        drag={attachmentDrag}
        uploadPending={uploadPending}
        deletePending={deletePending}
        inputRef={attachmentInputRef}
        onFile={onAttachmentFile}
        onDelete={onDeleteDocument}
        onDragChange={onDragChange}
      />

      <QsseRexSection
        entry={rexEntry}
        data={rexData}
        loading={rexLoading}
        error={rexError}
        pending={rexPending}
        onGenerate={onGenerateRex}
      />
    </div>
  )
}
