import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueries, useQueryClient } from '@tanstack/react-query'
import { useLaboratoireCatalog } from '@/hooks/useLaboratoireCatalog'
import { fetchAuthorizedBlobUrl, qualiteApi } from '@/services/api'
import { EQUIPMENT_STATUSES } from './metrologyUi'
import { DIFFERENT, shownText } from './equipmentBulk'

const SERVICE_LABELS = {
  sav: 'SAV',
  maintenance: 'Maintenance',
  reparation: 'Réparation',
}
const FOLLOWUPS = [
  ['aucun', 'Aucun'],
  ['verification', 'Vérification requise'],
  ['etalonnage', 'Étalonnage requis'],
  ['controle_interne', 'Contrôle interne requis'],
  ['a_determiner', 'À déterminer'],
]
const DOCUMENT_KINDS = [
  ['bon_de_pret', 'Bon de prêt'],
  ['devis', 'Devis'],
  ['facture', 'Facture'],
  ['rapport_sav', 'Rapport SAV'],
  ['bon_intervention', 'Bon d’intervention'],
  ['photo', 'Photo'],
  ['autre', 'Autre document'],
]
const SERVICE_DOCUMENT_KINDS = DOCUMENT_KINDS.filter(([value]) => value !== 'bon_de_pret')
const MOVEMENTS = new Set(['Prêt', 'Retour de prêt', 'Transfert'])
const SERVICES = new Set(['SAV', 'Retour SAV', 'Maintenance', 'Réparation'])

export function refreshEquipmentLife(qc, equipmentId) {
  qc.invalidateQueries({ queryKey: ['equipment-life-sheet', equipmentId] })
  qc.invalidateQueries({ queryKey: ['equipment-life-documents'] })
  qc.invalidateQueries({ queryKey: ['equipment-loan-proposal', equipmentId] })
  qc.invalidateQueries({ queryKey: ['qualite-equipment'] })
  qc.invalidateQueries({ queryKey: ['equipment-usability', equipmentId] })
  qc.invalidateQueries({ queryKey: ['qualite-metrology-status'] })
  qc.invalidateQueries({ queryKey: ['qualite-stats'] })
}

export function useEquipmentLife(equipmentId) {
  return useQuery({
    queryKey: ['equipment-life-sheet', equipmentId],
    queryFn: () => qualiteApi.equipment.lifeSheet(equipmentId),
    enabled: !!equipmentId,
  })
}

function today() {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}

export function frenchDate(value) {
  const text = String(value || '').slice(0, 10)
  const match = text.match(/^(\d{4})-(\d{2})-(\d{2})$/)
  return match ? `${match[3]}/${match[2]}/${match[1]}` : (text || '—')
}

function Field({ label, children }) {
  return (
    <label className="flex flex-col gap-0.5 text-[11px] text-text-muted">
      {label}
      {children}
    </label>
  )
}

function TextInput(props) {
  return <input {...props} className="rounded border border-border bg-surface px-2 py-1 text-[13px] text-text" />
}

function MiniSelect(props) {
  return <select {...props} className="rounded border border-border bg-surface px-2 py-1 text-[13px] text-text" />
}

function Fact({ label, value }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-[10px] text-text-muted">{label}</span>
      <span className="text-[13px] font-medium">{value || '—'}</span>
    </div>
  )
}

function FoldedSection({ title, summary, children }) {
  const [open, setOpen] = useState(false)
  return (
    <section className="border-t border-border pt-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted">{title}</h3>
        <button type="button" className="text-[11px] text-nge hover:underline" onClick={() => setOpen((value) => !value)}>
          {open ? 'Replier' : 'Consulter'}
        </button>
      </div>
      {open ? children : <p className="text-xs text-text-muted mt-1">{summary}</p>}
    </section>
  )
}

function EventDocuments({ eventId, kinds = DOCUMENT_KINDS }) {
  const qc = useQueryClient()
  const [kind, setKind] = useState(kinds[0][0])
  const [error, setError] = useState('')
  const documents = useQuery({
    queryKey: ['equipment-life-documents', eventId],
    queryFn: () => qualiteApi.equipment.lifeDocuments(eventId),
    enabled: !!eventId,
  })
  const upload = useMutation({
    mutationFn: (file) => qualiteApi.equipment.uploadLifeDocument(eventId, file, kind),
    onSuccess: () => {
      setError('')
      qc.invalidateQueries({ queryKey: ['equipment-life-documents', eventId] })
      qc.invalidateQueries({ queryKey: ['equipment-life-sheet'] })
    },
    onError: (reason) => setError(reason.message || 'Document impossible'),
  })
  const remove = useMutation({
    mutationFn: (documentId) => qualiteApi.equipment.deleteLifeDocument(documentId),
    onSuccess: () => {
      setError('')
      qc.invalidateQueries({ queryKey: ['equipment-life-documents', eventId] })
      qc.invalidateQueries({ queryKey: ['equipment-life-sheet'] })
    },
    onError: (reason) => setError(reason.message || 'Suppression impossible'),
  })
  async function consult(document) {
    setError('')
    try {
      const url = await fetchAuthorizedBlobUrl(`/api/qualite/equipment/life/documents/${document.id}/fichier`)
      window.open(url, '_blank', 'noopener,noreferrer')
      window.setTimeout(() => URL.revokeObjectURL(url), 60000)
    } catch (reason) {
      setError(reason.message || 'Consultation impossible')
    }
  }
  const rows = documents.data || []
  const selected = kinds.some(([value]) => value === kind) ? kind : kinds[0][0]
  return (
    <div className="mt-2 flex flex-col gap-1 rounded border border-border px-2 py-2">
      <div className="text-[11px] font-bold uppercase tracking-wide text-text-muted">Documents</div>
      {rows.map((document) => (
        <div key={document.id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-xs">
          <span>
            {DOCUMENT_KINDS.find(([value]) => value === document.document_kind)?.[1] || document.document_kind}
            {' · '}{document.file_name}
            {' · '}{frenchDate(document.created_at)}
            {' · '}{document.created_by || '—'}
          </span>
          <span className="flex gap-2">
            <button type="button" className="text-[11px] text-nge hover:underline" onClick={() => consult(document)}>Consulter</button>
            <button type="button" className="text-[11px] text-danger hover:underline" onClick={() => remove.mutate(document.id)}>Supprimer</button>
          </span>
        </div>
      ))}
      {!rows.length ? <p className="text-[11px] text-text-muted">Aucun document.</p> : null}
      <div className="flex flex-wrap items-center gap-2">
        <MiniSelect value={selected} onChange={(event) => setKind(event.target.value)}>
          {kinds.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </MiniSelect>
        <label className="text-[11px] text-nge hover:underline cursor-pointer">
          {upload.isPending ? 'Ajout…' : 'Ajouter'}
          <input
            type="file"
            accept=".pdf,.png,.jpg,.jpeg,.webp,application/pdf,image/*"
            className="hidden"
            disabled={upload.isPending}
            onChange={(event) => {
              const file = event.target.files?.[0]
              event.target.value = ''
              if (file) upload.mutate(file)
            }}
          />
        </label>
      </div>
      {error ? <p className="text-[11px] text-danger">{error}</p> : null}
    </div>
  )
}

function HistoryLines({ events, documentKinds }) {
  const [documentsFor, setDocumentsFor] = useState(null)
  if (!events.length) return <p className="text-xs text-text-muted mt-2">Aucune ligne enregistrée.</p>
  const seen = new Set()
  return (
    <div className="mt-2 flex flex-col gap-1">
      {events.map((event) => {
        const folder = event.event_id && !seen.has(event.event_id)
        if (event.event_id) seen.add(event.event_id)
        return (
          <div key={`${event.event_id || 'row'}-${event.date}-${event.intervention}`} className="text-xs">
            <span className="font-medium">{frenchDate(event.date)}</span>
            {' · '}{event.intervention}
            {' · '}{event.etat || '—'}
            {' · '}{event.statut || '—'}
            {' · '}{event.intervenant || '—'}
            {event.document ? ` · ${event.document}` : ''}
            {folder ? (
              <button type="button" className="ml-2 text-[11px] text-nge hover:underline" onClick={() => setDocumentsFor(documentsFor === event.event_id ? null : event.event_id)}>
                Documents
              </button>
            ) : null}
            {folder && documentsFor === event.event_id ? <EventDocuments eventId={event.event_id} kinds={documentKinds} /> : null}
          </div>
        )
      })}
    </div>
  )
}

export default function EquipmentLifeSections({ equipmentId, labLine }) {
  const life = useEquipmentLife(equipmentId)
  const sheet = life.data
  const situation = sheet?.situation || {}
  const owner = situation.labo_code ? labLine(situation.labo_code) : ''
  const userCode = situation.user_labo_code || situation.effective_labo_code
  const user = userCode ? labLine(userCode) : ''
  const loan = situation.open_loan
  const service = situation.open_service
  return (
    <section className="border-t border-border pt-4">
      <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted mb-2">Situation</h3>
      <div className="grid grid-cols-2 gap-3">
        <Fact label="Laboratoire propriétaire" value={owner} />
        <Fact label="Laboratoire utilisateur" value={user} />
        <Fact label="Localisation actuelle" value={situation.display_location} />
        <Fact label="Affectation" value={situation.affectation} />
        <Fact label="État matériel" value={situation.status} />
        <Fact label="Prêt éventuel" value={loan ? 'Prêt en cours' : ''} />
        <Fact label="SAV éventuel" value={service ? SERVICE_LABELS[service.event_type] || service.event_type : ''} />
      </div>
    </section>
  )
}

export function EquipmentLifeFolded({ equipmentId }) {
  const qc = useQueryClient()
  const { activeLabs, labLine } = useLaboratoireCatalog()
  const life = useEquipmentLife(equipmentId)
  const sheet = life.data
  const situation = sheet?.situation || {}
  const loan = situation.open_loan
  const service = situation.open_service
  const [action, setAction] = useState('')
  const [error, setError] = useState('')
  const history = sheet?.history || []
  const movements = history.filter((line) => MOVEMENTS.has(line.intervention))
  const services = history.filter((line) => SERVICES.has(line.intervention))

  useEffect(() => {
    setAction('')
    setError('')
  }, [equipmentId])

  function done() {
    setAction('')
    setError('')
    refreshEquipmentLife(qc, equipmentId)
  }

  const movementSummary = loan
    ? `Prêt en cours · ${labLine(situation.effective_labo_code) || '—'} · départ ${frenchDate(loan.start_date)}`
    : 'Aucun prêt en cours.'
  const serviceSummary = service
    ? `${SERVICE_LABELS[service.event_type] || service.event_type} en cours · départ ${frenchDate(service.start_date)}`
    : 'Aucun SAV, aucune maintenance, aucune réparation en cours.'

  return (
    <>
      <FoldedSection title="Prêts / Mouvements" summary={movementSummary}>
        {loan ? (
          <div className="rounded border border-border px-3 py-2 mt-2">
            <div className="text-sm font-semibold">Prêt en cours</div>
            <div className="text-xs mt-1">Destination : {labLine(situation.effective_labo_code) || '—'}</div>
            <div className="text-xs">Localisation : {situation.display_location || '—'}</div>
            <div className="text-xs">Date de départ : {frenchDate(loan.start_date)}</div>
            <div className="text-xs">Retour prévu : {frenchDate(loan.expected_end_date)}</div>
            <EventDocuments eventId={loan.id} />
          </div>
        ) : (
          <p className="text-xs text-text-muted mt-2">Aucun prêt en cours.</p>
        )}
        <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1">
          {!loan ? <button type="button" className="text-[11px] text-nge hover:underline" onClick={() => setAction('loan')}>Prêter</button> : null}
          {loan ? <button type="button" className="text-[11px] text-nge hover:underline" onClick={() => setAction('return')}>Enregistrer un retour</button> : null}
          <button type="button" className="text-[11px] text-nge hover:underline" onClick={() => setAction('transfer')}>Transférer</button>
          {!sheet?.au ? <button type="button" className="text-[11px] text-nge hover:underline" onClick={() => setAction('end')}>Fin de vie</button> : null}
        </div>
        {action === 'loan' ? <LoanForm equipmentId={equipmentId} situation={situation} labs={activeLabs} labLine={labLine} onCancel={() => setAction('')} onDone={done} /> : null}
        {action === 'return' && loan ? <ReturnForm equipmentId={equipmentId} loan={loan} labs={activeLabs} labLine={labLine} onCancel={() => setAction('')} onDone={done} /> : null}
        {action === 'transfer' ? <TransferForm equipmentId={equipmentId} situation={situation} labs={activeLabs} labLine={labLine} onCancel={() => setAction('')} onDone={done} /> : null}
        {action === 'end' ? <EndForm equipmentId={equipmentId} situation={situation} code={sheet?.identification?.code} onCancel={() => setAction('')} onDone={done} /> : null}
        {error ? <p className="text-[11px] text-danger mt-1">{error}</p> : null}
        <div className="mt-3">
          <span className="text-[11px] font-bold uppercase tracking-wide text-text-muted">Historique des mouvements</span>
          <HistoryLines events={movements} />
        </div>
      </FoldedSection>

      <FoldedSection title="SAV / Maintenance" summary={serviceSummary}>
        {service ? (
          <div className="rounded border border-border px-3 py-2 mt-2">
            <div className="text-sm font-semibold">{SERVICE_LABELS[service.event_type] || service.event_type} en cours</div>
            <div className="text-xs mt-1">Prestataire : {service.intervener || '—'}</div>
            <div className="text-xs">Départ : {frenchDate(service.start_date)} · Retour prévu : {frenchDate(service.expected_end_date)}</div>
            <div className="text-xs">Référence : {service.reference || '—'}</div>
            <EventDocuments eventId={service.id} kinds={SERVICE_DOCUMENT_KINDS} />
          </div>
        ) : (
          <p className="text-xs text-text-muted mt-2">Aucun processus ouvert.</p>
        )}
        <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1">
          {!service ? (
            <>
              <button type="button" className="text-[11px] text-nge hover:underline" onClick={() => setAction('sav')}>Envoyer en SAV</button>
              <button type="button" className="text-[11px] text-nge hover:underline" onClick={() => setAction('maintenance')}>Maintenance</button>
              <button type="button" className="text-[11px] text-nge hover:underline" onClick={() => setAction('reparation')}>Réparation</button>
            </>
          ) : (
            <button type="button" className="text-[11px] text-nge hover:underline" onClick={() => setAction('close-service')}>Clôturer</button>
          )}
        </div>
        {['sav', 'maintenance', 'reparation'].includes(action) ? (
          <ServiceOpenForm equipmentId={equipmentId} eventType={action} onCancel={() => setAction('')} onDone={done} />
        ) : null}
        {action === 'close-service' && service ? (
          <ServiceCloseForm equipmentId={equipmentId} service={service} onCancel={() => setAction('')} onDone={done} />
        ) : null}
        <div className="mt-3">
          <span className="text-[11px] font-bold uppercase tracking-wide text-text-muted">Historique SAV / maintenance</span>
          <HistoryLines events={services} documentKinds={SERVICE_DOCUMENT_KINDS} />
        </div>
      </FoldedSection>
    </>
  )
}

export function EquipmentLifeCollective({ ids, labLine, part = 'all' }) {
  const queries = useQueries({
    queries: (ids || []).map((id) => ({
      queryKey: ['equipment-life-sheet', id],
      queryFn: () => qualiteApi.equipment.lifeSheet(id),
      enabled: !!id,
    })),
  })
  const ready = queries.length > 0 && queries.every((query) => query.isSuccess) && queries.length === (ids || []).length
  const sheets = ready ? queries.map((query) => query.data).filter(Boolean) : []
  function picked(selector) {
    if (!ready || sheets.length !== (ids || []).length) return ''
    const value = shownText(sheets.map(selector))
    return value && value !== DIFFERENT ? value : ''
  }
  function compared(selector) {
    if (!ready || sheets.length !== (ids || []).length) return ''
    return shownText(sheets.map(selector))
  }
  const owner = picked((sheet) => (sheet.situation?.labo_code ? labLine(sheet.situation.labo_code) : ''))
  const user = picked((sheet) => {
    const code = sheet.situation?.user_labo_code || sheet.situation?.effective_labo_code
    return code ? labLine(code) : ''
  })
  const movementSummaries = sheets.map((sheet) => {
    const situation = sheet.situation || {}
    const loan = situation.open_loan
    return loan
      ? `Prêt en cours · ${labLine(situation.effective_labo_code) || '—'} · départ ${frenchDate(loan.start_date)}`
      : 'Aucun prêt en cours.'
  })
  const serviceSummaries = sheets.map((sheet) => {
    const service = sheet.situation?.open_service
    return service
      ? `${SERVICE_LABELS[service.event_type] || service.event_type} en cours · départ ${frenchDate(service.start_date)}`
      : 'Aucun SAV, aucune maintenance, aucune réparation en cours.'
  })
  const facts = [
    ['Laboratoire propriétaire', owner],
    ['Laboratoire utilisateur', user],
    ['Localisation actuelle', picked((sheet) => sheet.situation?.display_location)],
    ['Affectation', picked((sheet) => sheet.situation?.affectation)],
    ['État matériel', picked((sheet) => sheet.situation?.status)],
    ['Prêt éventuel', picked((sheet) => (sheet.situation?.open_loan ? 'Prêt en cours' : ''))],
    ['SAV éventuel', picked((sheet) => {
      const service = sheet.situation?.open_service
      return service ? (SERVICE_LABELS[service.event_type] || service.event_type) : ''
    })],
  ]
  const movementText = ready ? shownText(movementSummaries) : ''
  const serviceText = ready ? shownText(serviceSummaries) : ''
  const loanState = compared((sheet) => (sheet.situation?.open_loan ? 'oui' : 'non'))
  const serviceState = compared((sheet) => (sheet.situation?.open_service ? 'oui' : 'non'))
  const auText = compared((sheet) => sheet.au || '')
  const quiet = 'text-[11px] text-text-muted cursor-not-allowed'
  const situation = part === 'all' || part === 'situation' ? (
      <section className="border-t border-border pt-4">
        <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted mb-2">Situation</h3>
        <div className="grid grid-cols-2 gap-3">
          {facts.map(([label, value]) => <Fact key={label} label={label} value={value} />)}
        </div>
      </section>
  ) : null
  const folded = part === 'all' || part === 'folded' ? (
    <>
      <FoldedSection title="Prêts / Mouvements" summary={movementText && movementText !== DIFFERENT ? movementText : ''}>
        {movementText && movementText !== DIFFERENT ? <p className="text-xs text-text-muted mt-2">{movementText}</p> : null}
        <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1">
          {loanState !== 'oui' ? <button type="button" className={quiet} disabled>Prêter</button> : null}
          {loanState !== 'non' ? <button type="button" className={quiet} disabled>Enregistrer un retour</button> : null}
          <button type="button" className={quiet} disabled>Transférer</button>
          {auText === '' || auText === DIFFERENT ? <button type="button" className={quiet} disabled>Fin de vie</button> : null}
        </div>
        <div className="mt-3">
          <span className="text-[11px] font-bold uppercase tracking-wide text-text-muted">Historique des mouvements</span>
          <p className="text-xs text-text-muted mt-2">Aucune ligne enregistrée.</p>
        </div>
      </FoldedSection>
      <FoldedSection title="SAV / Maintenance" summary={serviceText && serviceText !== DIFFERENT ? serviceText : ''}>
        {serviceText && serviceText !== DIFFERENT ? <p className="text-xs text-text-muted mt-2">{serviceText}</p> : null}
        <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1">
          {serviceState !== 'oui' ? (
            <>
              <button type="button" className={quiet} disabled>Envoyer en SAV</button>
              <button type="button" className={quiet} disabled>Maintenance</button>
              <button type="button" className={quiet} disabled>Réparation</button>
            </>
          ) : (
            <button type="button" className={quiet} disabled>Clôturer</button>
          )}
          {serviceState === DIFFERENT ? <button type="button" className={quiet} disabled>Clôturer</button> : null}
        </div>
        <div className="mt-3">
          <span className="text-[11px] font-bold uppercase tracking-wide text-text-muted">Historique SAV / maintenance</span>
          <p className="text-xs text-text-muted mt-2">Aucune ligne enregistrée.</p>
        </div>
      </FoldedSection>
    </>
  ) : null
  return (
    <>
      {situation}
      {folded}
    </>
  )
}

function FormShell({ title, children, onSubmit, onCancel, pending }) {
  return (
    <form className="mt-2 rounded border border-border px-3 py-2 flex flex-col gap-2" onSubmit={(event) => { event.preventDefault(); onSubmit() }}>
      <div className="text-sm font-semibold">{title}</div>
      {children}
      <div className="flex gap-3">
        <button type="submit" disabled={pending} className="text-[11px] text-nge hover:underline">{pending ? '…' : 'Valider'}</button>
        <button type="button" className="text-[11px] text-text-muted hover:underline" onClick={onCancel}>Annuler</button>
      </div>
    </form>
  )
}

function LabSelect({ value, onChange, labs, labLine, allowEmpty = false }) {
  return (
    <MiniSelect value={value} onChange={(event) => onChange(event.target.value)} required={!allowEmpty}>
      <option value="">{allowEmpty ? 'Aucun utilisateur distinct' : '—'}</option>
      {labs.map((lab) => (
        <option key={lab.code} value={String(lab.code || '').toUpperCase()}>{labLine(lab.code)}</option>
      ))}
    </MiniSelect>
  )
}

function LoanForm({ equipmentId, situation, labs, labLine, onCancel, onDone }) {
  const [user, setUser] = useState('')
  const [start, setStart] = useState(today())
  const [expected, setExpected] = useState('')
  const [location, setLocation] = useState('')
  const [reason, setReason] = useState('')
  const [reference, setReference] = useState('')
  const [error, setError] = useState('')
  const mutation = useMutation({
    mutationFn: () => qualiteApi.equipment.openLoan(equipmentId, {
      start_date: start,
      user_labo_code: user,
      ...(expected ? { expected_end_date: expected } : {}),
      ...(location ? { current_location: location } : {}),
      reason: reason || null,
      reference: reference || null,
    }),
    onSuccess: onDone,
    onError: (reasonError) => setError(reasonError.message || 'Prêt impossible'),
  })
  return (
    <FormShell title="Prêter" pending={mutation.isPending} onCancel={onCancel} onSubmit={() => mutation.mutate()}>
      <p className="text-xs">Propriétaire : {labLine(situation.labo_code) || '—'} · Utilisateur : {labLine(situation.user_labo_code || situation.labo_code) || '—'} · Localisation : {situation.display_location || '—'}</p>
      <Field label="Laboratoire utilisateur destinataire">
        <LabSelect value={user} onChange={setUser} labs={labs} labLine={labLine} />
      </Field>
      <Field label="Date de départ"><TextInput type="date" value={start} onChange={(event) => setStart(event.target.value)} required /></Field>
      <Field label="Retour prévu"><TextInput type="date" value={expected} onChange={(event) => setExpected(event.target.value)} /></Field>
      <Field label="Localisation pendant le prêt"><TextInput value={location} onChange={(event) => setLocation(event.target.value)} /></Field>
      <Field label="Motif"><TextInput value={reason} onChange={(event) => setReason(event.target.value)} /></Field>
      <Field label="Référence"><TextInput value={reference} onChange={(event) => setReference(event.target.value)} /></Field>
      {error ? <p className="text-[11px] text-danger">{error}</p> : null}
    </FormShell>
  )
}

function ReturnForm({ equipmentId, loan, labs, labLine, onCancel, onDone }) {
  const proposal = useQuery({
    queryKey: ['equipment-loan-proposal', equipmentId, loan.id],
    queryFn: () => qualiteApi.equipment.loanProposal(equipmentId, loan.id),
  })
  const [user, setUser] = useState('')
  const [location, setLocation] = useState('')
  const [end, setEnd] = useState(today())
  const [details, setDetails] = useState('')
  const [ready, setReady] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!proposal.data || ready) return
    setUser(proposal.data.user_labo_code || '')
    setLocation(proposal.data.current_location || '')
    setReady(true)
  }, [proposal.data, ready])
  const mutation = useMutation({
    mutationFn: () => qualiteApi.equipment.closeLoan(equipmentId, loan.id, {
      end_date: end,
      user_labo_code: user,
      current_location: location,
      details: details || null,
    }),
    onSuccess: onDone,
    onError: (reasonError) => setError(reasonError.message || 'Retour impossible'),
  })
  return (
    <FormShell title="Enregistrer un retour" pending={mutation.isPending || proposal.isLoading} onCancel={onCancel} onSubmit={() => mutation.mutate()}>
      <p className="text-xs text-text-muted">Les valeurs proposées viennent d’avant le prêt. Elles restent modifiables.</p>
      <Field label="Date réelle de retour"><TextInput type="date" value={end} onChange={(event) => setEnd(event.target.value)} required /></Field>
      <Field label="Utilisateur final">
        <LabSelect value={user} onChange={setUser} labs={labs} labLine={labLine} allowEmpty />
      </Field>
      <Field label="Localisation finale"><TextInput value={location} onChange={(event) => setLocation(event.target.value)} /></Field>
      <Field label="Observation"><TextInput value={details} onChange={(event) => setDetails(event.target.value)} /></Field>
      {error ? <p className="text-[11px] text-danger">{error}</p> : null}
    </FormShell>
  )
}

function TransferForm({ equipmentId, situation, labs, labLine, onCancel, onDone }) {
  const [date, setDate] = useState(today())
  const [owner, setOwner] = useState(situation.labo_code || '')
  const [userMode, setUserMode] = useState('unchanged')
  const [user, setUser] = useState('')
  const [decision, setDecision] = useState('')
  const [locationOn, setLocationOn] = useState(false)
  const [location, setLocation] = useState(situation.current_location || '')
  const [affectationOn, setAffectationOn] = useState(false)
  const [affectation, setAffectation] = useState(situation.affectation || '')
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const ownerChanges = owner && owner !== (situation.labo_code || '')
  const implicitUser = ownerChanges && !situation.user_labo_code
  const nextUser = implicitUser
    ? (decision === 'keep' ? situation.labo_code : decision === 'set' ? user : decision === 'follow' ? '' : situation.user_labo_code)
    : (userMode === 'set' ? user : userMode === 'clear' ? '' : situation.user_labo_code)
  const mutation = useMutation({
    mutationFn: () => {
      const payload = { on_date: date, reason: reason || null }
      if (ownerChanges) payload.labo_code = owner
      if (locationOn) payload.current_location = location
      if (affectationOn) payload.affectation = affectation
      if (implicitUser) {
        if (!decision) throw new Error('Choisissez ce que devient l’utilisateur.')
        if (decision === 'set') payload.user_labo_code = user
        else payload.user_decision = decision
      } else if (userMode === 'set') payload.user_labo_code = user
      else if (userMode === 'clear') payload.user_labo_code = ''
      return qualiteApi.equipment.transfer(equipmentId, payload)
    },
    onSuccess: onDone,
    onError: (reasonError) => setError(reasonError.message || 'Transfert impossible'),
  })
  return (
    <FormShell title="Transférer" pending={mutation.isPending} onCancel={onCancel} onSubmit={() => mutation.mutate()}>
      <Field label="Date"><TextInput type="date" value={date} onChange={(event) => setDate(event.target.value)} required /></Field>
      <Field label="Propriétaire">
        <LabSelect value={owner} onChange={setOwner} labs={labs} labLine={labLine} />
      </Field>
      {implicitUser ? (
        <fieldset className="flex flex-col gap-1 text-xs">
          <legend className="text-[11px] text-text-muted">L’utilisateur suit-il le nouveau propriétaire ?</legend>
          <label><input type="radio" name="user-decision" checked={decision === 'follow'} onChange={() => setDecision('follow')} /> L’utilisateur suit le nouveau propriétaire</label>
          <label><input type="radio" name="user-decision" checked={decision === 'keep'} onChange={() => setDecision('keep')} /> Le matériel reste utilisé par l’ancien laboratoire</label>
          <label><input type="radio" name="user-decision" checked={decision === 'set'} onChange={() => setDecision('set')} /> Autre laboratoire utilisateur</label>
          {decision === 'set' ? <LabSelect value={user} onChange={setUser} labs={labs} labLine={labLine} /> : null}
        </fieldset>
      ) : (
        <Field label="Utilisateur">
          <MiniSelect value={userMode} onChange={(event) => setUserMode(event.target.value)}>
            <option value="unchanged">Ne pas changer</option>
            <option value="clear">Aucun utilisateur distinct</option>
            <option value="set">Autre laboratoire</option>
          </MiniSelect>
          {userMode === 'set' ? <LabSelect value={user} onChange={setUser} labs={labs} labLine={labLine} /> : null}
        </Field>
      )}
      <label className="text-xs"><input type="checkbox" checked={locationOn} onChange={(event) => setLocationOn(event.target.checked)} /> Modifier la localisation</label>
      {locationOn ? <TextInput value={location} onChange={(event) => setLocation(event.target.value)} /> : null}
      <label className="text-xs"><input type="checkbox" checked={affectationOn} onChange={(event) => setAffectationOn(event.target.checked)} /> Modifier l’affectation</label>
      {affectationOn ? <TextInput value={affectation} onChange={(event) => setAffectation(event.target.value)} /> : null}
      <Field label="Motif"><TextInput value={reason} onChange={(event) => setReason(event.target.value)} /></Field>
      <p className="text-xs">
        Avant : {labLine(situation.labo_code) || '—'} · {labLine(situation.user_labo_code) || 'utilisateur implicite'} · {situation.display_location || '—'} · {situation.affectation || '—'}
        <br />
        Après : {labLine(owner) || '—'} · {nextUser ? labLine(nextUser) : 'utilisateur implicite'} · {locationOn ? (location || '—') : (situation.display_location || '—')} · {affectationOn ? (affectation || '—') : (situation.affectation || '—')}
      </p>
      {error ? <p className="text-[11px] text-danger">{error}</p> : null}
    </FormShell>
  )
}

function ServiceOpenForm({ equipmentId, eventType, onCancel, onDone }) {
  const [start, setStart] = useState(today())
  const [expected, setExpected] = useState('')
  const [intervener, setIntervener] = useState('')
  const [reference, setReference] = useState('')
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const mutation = useMutation({
    mutationFn: () => qualiteApi.equipment.openService(equipmentId, {
      event_type: eventType,
      start_date: start,
      expected_end_date: expected || null,
      intervener: intervener || null,
      reference: reference || null,
      reason: reason || null,
    }),
    onSuccess: onDone,
    onError: (reasonError) => setError(reasonError.message || 'Ouverture impossible'),
  })
  return (
    <FormShell title={SERVICE_LABELS[eventType]} pending={mutation.isPending} onCancel={onCancel} onSubmit={() => mutation.mutate()}>
      <p className="text-xs text-text-muted">L’ouverture ne change pas l’état du matériel.</p>
      <Field label="Date de début"><TextInput type="date" value={start} onChange={(event) => setStart(event.target.value)} required /></Field>
      <Field label="Prestataire"><TextInput value={intervener} onChange={(event) => setIntervener(event.target.value)} /></Field>
      <Field label="Référence"><TextInput value={reference} onChange={(event) => setReference(event.target.value)} /></Field>
      <Field label="Retour prévu"><TextInput type="date" value={expected} onChange={(event) => setExpected(event.target.value)} /></Field>
      <Field label="Détails"><TextInput value={reason} onChange={(event) => setReason(event.target.value)} /></Field>
      {error ? <p className="text-[11px] text-danger">{error}</p> : null}
    </FormShell>
  )
}

function ServiceCloseForm({ equipmentId, service, onCancel, onDone }) {
  const [end, setEnd] = useState(today())
  const [followup, setFollowup] = useState('aucun')
  const [status, setStatus] = useState('')
  const [details, setDetails] = useState('')
  const [error, setError] = useState('')
  const mutation = useMutation({
    mutationFn: () => qualiteApi.equipment.closeService(equipmentId, service.id, {
      end_date: end,
      metrology_followup: followup,
      details: details || null,
      ...(status ? { status } : {}),
    }),
    onSuccess: onDone,
    onError: (reasonError) => setError(reasonError.message || 'Clôture impossible'),
  })
  return (
    <FormShell title={`Clôturer ${SERVICE_LABELS[service.event_type] || ''}`} pending={mutation.isPending} onCancel={onCancel} onSubmit={() => mutation.mutate()}>
      <Field label="Date réelle de retour"><TextInput type="date" value={end} onChange={(event) => setEnd(event.target.value)} required /></Field>
      <Field label="Suite métrologique">
        <MiniSelect value={followup} onChange={(event) => setFollowup(event.target.value)}>
          {FOLLOWUPS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </MiniSelect>
      </Field>
      <Field label="Changement d’état explicite">
        <MiniSelect value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="">Ne pas changer l’état</option>
          {EQUIPMENT_STATUSES.map((item) => <option key={item}>{item}</option>)}
        </MiniSelect>
      </Field>
      <Field label="Détails"><TextInput value={details} onChange={(event) => setDetails(event.target.value)} /></Field>
      <p className="text-[11px] text-text-muted">Aucune opération de métrologie n’est créée ici.</p>
      {error ? <p className="text-[11px] text-danger">{error}</p> : null}
    </FormShell>
  )
}

function CommissionForm({ equipmentId, onCancel, onDone }) {
  const [start, setStart] = useState(today())
  const [intervener, setIntervener] = useState('')
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const mutation = useMutation({
    mutationFn: () => qualiteApi.equipment.commission(equipmentId, {
      start_date: start,
      details: [intervener ? `Intervenant : ${intervener}` : '', reason].filter(Boolean).join('. ') || null,
    }),
    onSuccess: onDone,
    onError: (reasonError) => setError(reasonError.message || 'Mise en service impossible'),
  })
  return (
    <FormShell title="Mise en service" pending={mutation.isPending} onCancel={onCancel} onSubmit={() => mutation.mutate()}>
      <Field label="Date réelle"><TextInput type="date" value={start} onChange={(event) => setStart(event.target.value)} required /></Field>
      <Field label="Intervenant"><TextInput value={intervener} onChange={(event) => setIntervener(event.target.value)} /></Field>
      <Field label="Motif"><TextInput value={reason} onChange={(event) => setReason(event.target.value)} /></Field>
      {error ? <p className="text-[11px] text-danger">{error}</p> : null}
    </FormShell>
  )
}

function EndForm({ equipmentId, situation, code, onCancel, onDone }) {
  const [date, setDate] = useState(today())
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const mutation = useMutation({
    mutationFn: () => qualiteApi.equipment.endLife(equipmentId, { on_date: date, reason: reason || null }),
    onSuccess: onDone,
    onError: (reasonError) => setError(reasonError.message || 'Fin de vie impossible'),
  })
  return (
    <FormShell title="Fin de vie" pending={mutation.isPending} onCancel={onCancel} onSubmit={() => mutation.mutate()}>
      <p className="text-xs">
        Matériel : {code || '—'}
        <br />
        État actuel : {situation.status || '—'}
        <br />
        Date de fin de vie : {frenchDate(date)}
        <br />
        Conséquence : l’état devient Réformé. Le matériel n’est pas archivé.
      </p>
      <Field label="Date"><TextInput type="date" value={date} onChange={(event) => setDate(event.target.value)} required /></Field>
      <Field label="Motif"><TextInput value={reason} onChange={(event) => setReason(event.target.value)} /></Field>
      {error ? <p className="text-[11px] text-danger">{error}</p> : null}
    </FormShell>
  )
}
