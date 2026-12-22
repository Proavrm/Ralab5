/**
 * Suivi des normes — consultation et gestion du référentiel importé.
 * Le statut déclaré du fichier reste distinct du statut normatif vérifié.
 */
import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { buildPathWithReturnTo } from '@/lib/detailNavigation'
import { buildDedicatedEssaiFeuillePath, isDedicatedEssaiFeuilleCode } from '@/lib/essaiFeuilleRoutes'
import { qualiteApi } from '@/services/api'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import Modal from '@/components/ui/Modal'

const LIFECYCLE_LABELS = {
  projet: 'Projet',
  publiee: 'Publiée',
  remplacee: 'Remplacée',
  annulee: 'Annulée',
  a_confirmer: 'Cycle de vie à confirmer',
}

const LIFECYCLE_CLASS = {
  publiee: 'bg-[#eaf3de] text-[#3b6d11]',
  projet: 'bg-[#e6f1fb] text-[#185fa5]',
  remplacee: 'bg-[#f1efe8] text-[#5f5e5a]',
  annulee: 'bg-[#f1efe8] text-[#5f5e5a]',
  a_confirmer: 'bg-[#faeeda] text-[#854f0b]',
}

const DECLARED_SHORT = {
  publiee: 'Déclarée publiée',
  annulee: 'Annulée',
  a_confirmer: 'À préciser',
}

const DECLARED_LONG = {
  publiee: 'Statut déclaré dans le fichier : publiée. Ce n\'est pas une vérification officielle.',
  annulee: 'Statut déclaré dans le fichier : annulée. Ce n\'est pas une vérification officielle.',
  a_confirmer: 'Statut déclaré dans le fichier : à préciser. Ce n\'est pas le cycle de vie.',
}

const ORIGIN_LABELS = {
  manuel: 'Saisie',
  import: 'Import',
  catalogue: 'Catalogue',
  autre: 'Autre',
}

const COLUMNS = [
  { key: 'en', label: 'Référence EN', width: 150 },
  { key: 'nf', label: 'Référence NF', width: 160 },
  { key: 'title', label: 'Désignation', width: 280 },
  { key: 'objet', label: 'Objet', width: 260 },
  { key: 'family', label: 'Famille', width: 200 },
  { key: 'version', label: 'Dernière édition', width: 130 },
  { key: 'date', label: 'Date de publication', width: 140 },
  { key: 'status', label: 'Statut officiel', width: 160 },
  { key: 'document', label: 'Document normatif', width: 280 },
  { key: 'procedure', label: 'Procédure', width: 150 },
  { key: 'feuille', label: 'Feuille d\'essai', width: 220 },
  { key: 'suivi', label: 'Suivi essai', width: 190 },
]
const COLUMN_WIDTHS_KEY = 'ralab5-normes-column-widths'
const NORMES_USER_TAIL = 'NGE\\Labo ARS - Documents\\20 - Rhône-Saône\\Technique\\Normes'
const COLUMN_MIN_WIDTH = 72

function defaultColumnWidths() {
  return Object.fromEntries(COLUMNS.map((column) => [column.key, column.width]))
}

function loadColumnWidths() {
  const widths = defaultColumnWidths()
  try {
    const saved = JSON.parse(window.localStorage.getItem(COLUMN_WIDTHS_KEY) || '{}')
    COLUMNS.forEach((column) => {
      const value = Number(saved[column.key])
      if (value >= COLUMN_MIN_WIDTH && value <= 900) widths[column.key] = value
    })
  } catch {
    return widths
  }
  return widths
}

const DOCUMENT_LABELS = {
  non_reference: 'Non référencé',
  reference_non_verifie: 'Référencé, non vérifié',
  verifie: 'Vérifié',
  adresse_incorrecte: 'Adresse incorrecte',
  indisponible: 'Indisponible',
  depot_disponible: 'PDF déposé',
}

function hasDepositedPdf(row) {
  if ((row?.documents || []).some((item) => item.origin === 'depot')) return true
  return Boolean(row?.document_depot_available) || (row?.document_depot_names || []).length > 0
}

function documentText(row) {
  const depot = row?.document_depot_names || []
  const historical = (row?.document_paths || []).filter((path) => !depot.includes(path))
  const parts = []
  if (depot.length) parts.push(`PDF déposé : ${depot.join(' · ')}`)
  if (historical.length) {
    let address = historical.join(' · ')
    if (row.document_state === 'verifie' || row.document_state === 'adresse_incorrecte') {
      address = `${address} · ${DOCUMENT_LABELS[row.document_state]}`
    }
    parts.push(address)
  }
  if (!parts.length) return DOCUMENT_LABELS[row?.document_state] || DOCUMENT_LABELS.non_reference
  return parts.join(' · ')
}

function officialStatusText(row) {
  const label = OFFICIAL_LABELS[row?.official_status] || OFFICIAL_LABELS.non_verifiee
  if (row?.official_status_source === 'manuel') return `Saisie · ${label}`
  return label
}

const COVERAGE_LABELS = {
  identifiee: 'Identifiée',
  non_identifiee: 'À identifier',
  sans_essai: '—',
  a_verifier: 'Référentiel à vérifier',
}

const TECHNICAL_LABELS = {
  reference_a_verifier: 'Référence à vérifier',
  edition_verifiee: 'Édition vérifiée',
  application_labo_a_valider: 'Application laboratoire à valider',
  methode_a_mettre_a_jour: 'Méthode à mettre à jour',
  methode_validee: 'Méthode validée',
  documents_a_mettre_a_jour: 'Documents à mettre à jour',
}

const TECHNICAL_CLASS = {
  reference_a_verifier: 'bg-[#faeeda] text-[#854f0b]',
  edition_verifiee: 'bg-[#e6f1fb] text-[#185fa5]',
  application_labo_a_valider: 'bg-[#faeeda] text-[#854f0b]',
  methode_a_mettre_a_jour: 'bg-[#fcebeb] text-[#a32d2d]',
  methode_validee: 'bg-[#eaf3de] text-[#3b6d11]',
  documents_a_mettre_a_jour: 'bg-[#faeeda] text-[#854f0b]',
}

const OFFICIAL_LABELS = {
  en_vigueur: 'En vigueur',
  remplacee: 'Remplacée',
  annulee: 'Annulée',
  non_verifiee: 'Non vérifié',
}

const VEILLE_FILTERS = [
  { id: 'a_verifier', label: 'Normes à vérifier' },
  { id: 'verifiee', label: 'Normes vérifiées' },
  { id: 'nouvelle', label: 'Nouvelles éditions à examiner' },
  { id: 'reference', label: 'Édition de référence entreprise à actualiser' },
]

function veilleMatch(row, filter) {
  if (filter === 'a_verifier') return (row?.suivi_state || 'a_verifier') === 'a_verifier'
  if (filter === 'verifiee') return row?.suivi_state === 'verifiee'
  if (filter === 'nouvelle') return Boolean(row?.newer_edition_pending)
  if (filter === 'reference') return Boolean(row?.reference_decision_needed)
  return true
}

function editionCaption(edition) {
  if (!edition) return 'Aucune'
  return publicationDate(edition) || editionYear(edition) || edition.version_label || 'Édition sans date'
}

const ROLE_LABELS = {
  norme: 'Norme',
  amendement: 'Amendement',
  annexe_nationale: 'Annexe nationale',
  consolidee: 'Présentation consolidée',
}

function procedureLabel(state) {
  if (state === 'identifiee') return 'Identifiée'
  if (state === 'sans_essai' || !state) return '—'
  return 'À créer'
}

const NORMES_RETURN = '/qualite/normes?tab=standards'
const TERRAIN_BLANK_PATHS = {
  PL: '/modeles/pl',
  PLD: '/modeles/pld',
  WES: '/modeles/wes',
  DF: '/modeles/df',
  DE: '/modeles/de/new',
  PMT: '/modeles/pmt?vierge=1',
}

function blankFeuillePath(code) {
  const normalized = String(code || '').trim().toUpperCase()
  if (!normalized) return ''
  if (isDedicatedEssaiFeuilleCode(normalized)) {
    return buildDedicatedEssaiFeuillePath({
      code: normalized,
      isNew: true,
      returnTo: NORMES_RETURN,
    }) || ''
  }
  const base = TERRAIN_BLANK_PATHS[normalized]
  return base ? buildPathWithReturnTo(base, NORMES_RETURN) : ''
}

function feuilleEntries(row) {
  return (row?.feuilles || []).map((label) => {
    const text = String(label || '').trim()
    const code = text.split(' — ')[0].trim()
    return { code, label: text, path: blankFeuillePath(code) }
  }).filter((item) => item.label)
}

function feuilleLabel(row) {
  const names = feuilleEntries(row).map((item) => item.label)
  if (names.length) return names.join(', ')
  const state = row?.feuille_state
  if (state === 'identifiee') return 'Disponible dans RaLab'
  if (state === 'sans_essai' || !state) return '—'
  return 'À identifier / créer'
}

function BlankFeuilleLink({ code, label, className }) {
  const navigate = useNavigate()
  const path = blankFeuillePath(code)
  if (!path) return <span className={className}>{label}</span>
  return (
    <button
      type="button"
      className={className}
      onClick={(event) => {
        event.stopPropagation()
        navigate(path)
      }}
    >
      {label}
    </button>
  )
}

function TechnicalBadge({ code }) {
  if (!code) return null
  return (
    <span className={`inline-flex rounded px-1.5 py-0.5 text-[10px] font-medium ${TECHNICAL_CLASS[code] || 'bg-bg text-text-muted'}`}>
      {TECHNICAL_LABELS[code] || code}
    </span>
  )
}

function isWorkNorm(row) {
  const editions = row?.editions || []
  if (!editions.length) return true
  return editions.some((edition) => edition.declared_lifecycle !== 'annulee')
}

function latestKnownEdition(row) {
  const editions = row?.editions || []
  if (!editions.length) return row?.latest_edition || null
  return editions.reduce((best, item) => {
    const left = item.issue_date || ''
    const right = best.issue_date || ''
    if (left !== right) return left > right ? item : best
    return item.uid > best.uid ? item : best
  })
}

function labEdition(row) {
  if (!row?.reference_confirmed) return null
  return (row.editions || []).find((edition) => edition.uid === row.reference_edition_id) || null
}

function shownEdition(row) {
  return latestKnownEdition(row)
}

function editionYear(edition) {
  const iso = String(edition?.issue_date || '')
  const fromIso = iso.match(/^(\d{4})/)
  if (fromIso) return fromIso[1]
  const fromRaw = String(edition?.issue_date_raw || '').match(/\d{4}/)
  return fromRaw ? fromRaw[0] : (edition?.version_label || '')
}

function familyText(row) {
  const labels = row?.family_labels || []
  return labels.length ? labels.join(', ') : 'À classer'
}

function editionDesignation(row, edition) {
  return edition?.designation || row?.title || ''
}

function lifecycleLabel(code) {
  return LIFECYCLE_LABELS[code] || code || '—'
}

function formatFrenchDate(value) {
  if (value == null) return ''
  const raw = String(value).trim()
  if (!raw || raw === '-') return ''
  if (/^\d{4,7}$/.test(raw)) return ''
  const iso = raw.match(/^(\d{4})-(\d{2})-(\d{2})(?:[T\s](\d{2}):(\d{2}))?/)
  if (iso) {
    const date = `${iso[3]}/${iso[2]}/${iso[1]}`
    return iso[4] ? `${date} ${iso[4]}:${iso[5]}` : date
  }
  return raw
}

function publicationDate(edition) {
  if (!edition) return ''
  if (edition.issue_date) return formatFrenchDate(edition.issue_date)
  return edition.issue_date_raw || ''
}

function roleLabel(row) {
  return ROLE_LABELS[row?.reference_role] || ROLE_LABELS.norme
}

function principalReference(row) {
  if (!row || row.reference_role === 'norme' || !row.parent_reference) return '—'
  return row.parent_reference
}

function labReferenceText(row) {
  const edition = labEdition(row)
  if (!edition) return 'Non définie'
  return publicationDate(edition) || editionYear(edition) || 'Non définie'
}

function connectedAccountName() {
  try {
    const stored = JSON.parse(window.localStorage.getItem('ralab_user') || 'null')
    const email = String(stored?.email || '').trim().toLowerCase()
    const account = email.split('@')[0].trim()
    if (!account || /[\\/:]/.test(account) || account.includes('..')) return ''
    return account
  } catch {
    return ''
  }
}

function unwrapQuotes(value) {
  let text = String(value || '').replace(/^\uFEFF/, '').replace(/[\r\n]+/g, ' ').trim()
  const pairs = [['"', '"'], ['“', '”'], ['«', '»']]
  let changed = true
  while (changed) {
    changed = false
    for (const [open, close] of pairs) {
      if (text.length > open.length + close.length && text.startsWith(open) && text.endsWith(close)) {
        text = text.slice(open.length, text.length - close.length).trim()
        changed = true
      }
    }
  }
  return text
}

function composedNormesPath(account, relative) {
  const user = String(account || '').trim()
  let rel = unwrapQuotes(relative).replace(/\//g, '\\').replace(/^\\+/, '')
  if (rel.toLowerCase().startsWith('normes\\')) rel = rel.slice('normes\\'.length)
  if (!rel) return { ok: false, message: "Ce document n'a pas de chemin." }
  if (!user) return { ok: false, message: "Aucun utilisateur n'est connecté." }
  return { ok: true, path: unwrapQuotes(`C:\\Users\\${user}\\${NORMES_USER_TAIL}\\${rel}`) }
}

async function writeClipboard(value) {
  const text = unwrapQuotes(value)
  if (navigator.clipboard?.write && typeof ClipboardItem !== 'undefined') {
    try {
      await navigator.clipboard.write([
        new ClipboardItem({ 'text/plain': new Blob([text], { type: 'text/plain' }) }),
      ])
      return
    } catch {
      // Le navigateur refuse ce format : on retente en texte simple.
    }
  }
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      return
    }
  } catch {
    // Le navigateur refuse l'accès : on retente avec la sélection.
  }
  const area = document.createElement('textarea')
  area.value = text
  area.setAttribute('readonly', '')
  area.style.position = 'fixed'
  area.style.left = '-9999px'
  document.body.appendChild(area)
  area.select()
  document.execCommand('copy')
  area.remove()
}

function versionText(edition) {
  return edition?.version_label?.trim() || ''
}

function editionTags(row, edition) {
  if (row?.reference_edition_id && edition.uid === row.reference_edition_id) return ' · référence entreprise'
  return ''
}

function numberTokens(value) {
  return String(value || '').match(/[0-9]+/g) || []
}

function letterTokens(value) {
  return String(value || '').toUpperCase().match(/[A-Z]+/g) || []
}

function containsNumberSequence(haystack, needle) {
  if (needle.length === 0) return true
  for (let index = 0; index <= haystack.length - needle.length; index += 1) {
    if (needle.every((token, offset) => haystack[index + offset] === token)) return true
  }
  return false
}

function sameReferenceTokens(haystack, query) {
  const neededNumbers = numberTokens(query)
  const neededLetters = letterTokens(query)
  if (neededNumbers.length === 0 && neededLetters.length === 0) return false
  const presentLetters = new Set(letterTokens(haystack))
  return neededLetters.every((token) => presentLetters.has(token))
    && containsNumberSequence(numberTokens(haystack), neededNumbers)
}

function sourceLines(edition) {
  if (!edition?.source_rows) return []
  try {
    const parsed = JSON.parse(edition.source_rows)
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

function revueText(revue) {
  if (!revue?.detail) return ''
  try {
    const detail = JSON.parse(revue.detail)
    return detail.status || detail.reason || detail.objet || ''
  } catch {
    return revue.detail
  }
}

function sortValue(row, key) {
  const edition = shownEdition(row)
  if (key === 'en') return edition?.european_index || ''
  if (key === 'nf') return edition?.french_index || ''
  if (key === 'title') return editionDesignation(row, edition)
  if (key === 'objet') return edition?.objet || ''
  if (key === 'family') return familyText(row)
  if (key === 'version') return editionYear(edition)
  if (key === 'date') return edition?.issue_date || edition?.issue_date_raw || ''
  if (key === 'status') return officialStatusText(row)
  if (key === 'document') return documentText(row)
  if (key === 'procedure') return procedureLabel(row.procedure_state)
  if (key === 'feuille') return feuilleLabel(row)
  if (key === 'suivi') return (row.technical_states || []).map((code) => TECHNICAL_LABELS[code] || code).join(', ')
  return ''
}

function matchesSearch(row, search) {
  const needle = search.trim()
  if (!needle) return true
  const folded = needle.toLocaleLowerCase('fr')
  const referenceQuery = /[0-9]/.test(needle)
  const chunks = [
    row.canonical_code,
    row.title,
    row.issuer,
    row.technical_family,
    ...(row.aliases || []).map((alias) => alias.reference),
    ...(row.editions || []).flatMap((edition) => [
      edition.designation,
      edition.objet,
      edition.notes,
      edition.european_index,
      edition.french_index,
      edition.classification_code,
      edition.documentary_class,
      edition.replacement_note,
      edition.replacement_reference,
      edition.issue_date_raw,
    ]),
  ]
  return chunks.some((value) => {
    const text = String(value || '')
    if (referenceQuery) return sameReferenceTokens(text, needle)
    return text.toLocaleLowerCase('fr').includes(folded)
  })
}

function LifecycleBadge({ code }) {
  if (!code) return <span className="text-text-muted">—</span>
  return (
    <span className={`inline-block px-2 py-0.5 rounded-full text-[11px] font-semibold ${LIFECYCLE_CLASS[code] || 'bg-[#f1efe8] text-[#5f5e5a]'}`}>
      {lifecycleLabel(code)}
    </span>
  )
}

function DeclaredBadge({ code }) {
  if (!code) return <span className="text-text-muted">—</span>
  return (
    <span className="inline-block px-2 py-0.5 rounded-full text-[11px] font-semibold border border-border text-text" title="Statut lu dans le fichier d'origine. Il n'est pas vérifié.">
      {DECLARED_SHORT[code] || code}
    </span>
  )
}

function Field({ label, value }) {
  const shown = value == null || value === '' ? '' : value
  return (
    <div className="flex flex-col gap-0.5 mb-2 last:mb-0 min-w-0">
      <span className="text-[10px] text-text-muted">{label}</span>
      <span className={`text-[13px] break-words ${shown ? 'font-medium' : 'text-text-muted italic font-normal'}`}>{shown || '—'}</span>
    </div>
  )
}

function Section({ title, children, action }) {
  return (
    <section className="border-t border-border pt-3">
      <div className="flex items-center justify-between gap-2 mb-2">
        <h3 className="text-[11px] font-medium text-text-muted uppercase tracking-wide">{title}</h3>
        {action}
      </div>
      {children}
    </section>
  )
}

function Fold({ title, action, children }) {
  const [open, setOpen] = useState(false)
  return (
    <section className="border-t border-border pt-3">
      <div className="flex items-center justify-between gap-2">
        <button type="button" className="text-left text-[11px] font-medium text-text-muted uppercase tracking-wide" onClick={() => setOpen((value) => !value)}>
          {open ? '▾' : '▸'} {title}
        </button>
        {open ? action : null}
      </div>
      {open && <div className="mt-2">{children}</div>}
    </section>
  )
}

const SUIVI_LABELS = {
  a_verifier: 'À vérifier',
  verifiee: 'Vérifiée',
}

function sameText(left, right) {
  return String(left || '').trim().localeCompare(String(right || '').trim(), 'fr', { sensitivity: 'accent' }) === 0
}

function uniqueTexts(values) {
  const seen = new Set()
  const result = []
  values.forEach((value) => {
    const text = String(value ?? '').replace(/\s+/g, ' ').trim()
    if (!text) return
    const key = text.toLocaleLowerCase('fr')
    if (seen.has(key)) return
    seen.add(key)
    result.push(text)
  })
  result.sort((left, right) => left.localeCompare(right, 'fr', { sensitivity: 'base' }))
  return result
}

function latestConfirmedVerification(row) {
  const items = (row?.suivi_journal || []).filter((item) => item.operation === 'Vérification')
  return items.length ? items[items.length - 1] : null
}

function editionOfficialLabel(row, edition) {
  const found = (row?.verifications || []).filter((item) => (
    item.edition_id === edition?.uid && item.follow_up !== 'en_cours' && item.source_url !== 'manuel'
  ))
  const last = found[found.length - 1]
  if (!last) return ''
  return last.official_label || OFFICIAL_LABELS[last.official_status] || ''
}

function FormGroup({ label, children, full }) {
  return (
    <div className={full ? 'col-span-2 flex flex-col gap-1' : 'flex flex-col gap-1'}>
      <label className="text-[11px] font-medium text-text-muted">{label}</label>
      {children}
    </div>
  )
}

function SuggestInput({ value, onChange, options = [], className, placeholder, type }) {
  const anchor = useRef(null)
  const [open, setOpen] = useState(false)
  const [box, setBox] = useState(null)
  const query = String(value ?? '').trim().toLocaleLowerCase('fr')
  const matches = (query
    ? options.filter((item) => {
      const key = item.toLocaleLowerCase('fr')
      return key.includes(query) && key !== query
    })
    : options
  ).slice(0, 8)

  function place() {
    const rect = anchor.current?.getBoundingClientRect()
    if (!rect) return
    setBox({ left: rect.left, top: rect.bottom + 4, width: Math.max(rect.width, 180) })
  }

  return (
    <div ref={anchor} className={className}>
      <Input
        type={type}
        value={value}
        placeholder={placeholder}
        autoComplete="off"
        onFocus={() => { place(); setOpen(true) }}
        onChange={(event) => { onChange(event); place(); setOpen(true) }}
        onBlur={() => window.setTimeout(() => setOpen(false), 160)}
      />
      {open && matches.length > 0 && box && createPortal(
        <ul
          className="fixed z-[80] max-h-48 overflow-auto rounded border border-border bg-surface shadow-lg"
          style={{ left: box.left, top: box.top, width: box.width }}
        >
          {matches.map((item) => (
            <li key={item}>
              <button
                type="button"
                className="block w-full truncate px-2 py-1 text-left text-sm hover:bg-bg"
                onMouseDown={(event) => {
                  event.preventDefault()
                  onChange({ target: { value: item } })
                  setOpen(false)
                }}
              >
                {item}
              </button>
            </li>
          ))}
        </ul>,
        document.body,
      )}
    </div>
  )
}

function NormeFiche({ normeId, onClose, onOpen, showList = false }) {
  const qc = useQueryClient()
  const [search, setSearch] = useState('')
  const [includeHistory, setIncludeHistory] = useState(false)
  const [familyCode, setFamilyCode] = useState('')
  const [subfamilyCode, setSubfamilyCode] = useState('')
  const [declared, setDeclared] = useState('')
  const [verification, setVerification] = useState('')
  const [referenceFilter, setReferenceFilter] = useState('')
  const [veilleFilter, setVeilleFilter] = useState('')
  const [verifyEditionId, setVerifyEditionId] = useState('')
  const [verifyStatus, setVerifyStatus] = useState('en_vigueur')
  const [verifySource, setVerifySource] = useState('')
  const [verifyLink, setVerifyLink] = useState('')
  const [verifyNotes, setVerifyNotes] = useState('')
  const [verifyReplacement, setVerifyReplacement] = useState('')
  const [verifyFormOpen, setVerifyFormOpen] = useState(false)
  const [depositFormOpen, setDepositFormOpen] = useState(false)
  const [aliasFormOpen, setAliasFormOpen] = useState(false)
  const [decisionFor, setDecisionFor] = useState(null)
  const [decisionEditionId, setDecisionEditionId] = useState('')
  const [decisionBy, setDecisionBy] = useState('')
  const [decisionNote, setDecisionNote] = useState('')
  const [decisionDate, setDecisionDate] = useState('')
  const [documentFilter, setDocumentFilter] = useState('')
  const [cobazFilter, setCobazFilter] = useState('')
  const [procedureFilter, setProcedureFilter] = useState('')
  const [feuilleFilter, setFeuilleFilter] = useState('')
  const [essaiFilter, setEssaiFilter] = useState('')
  const [interventionFilter, setInterventionFilter] = useState('')
  const [sort, setSort] = useState({ key: 'nf', direction: 'asc' })
  const [columnWidths, setColumnWidths] = useState(loadColumnWidths)
  const columnResizeRef = useRef(null)
  const [selectedId, setSelectedId] = useState(normeId)
  useEffect(() => { setSelectedId(normeId) }, [normeId])
  const [familiesOpen, setFamiliesOpen] = useState(false)
  const [editionId, setEditionId] = useState(null)
  const [normModal, setNormModal] = useState(null)
  const [editionModal, setEditionModal] = useState(null)
  const [aliasReference, setAliasReference] = useState('')
  const [aliasOrigin, setAliasOrigin] = useState('manuel')
  const [formError, setFormError] = useState('')
  const [copyNotice, setCopyNotice] = useState('')
  const [depositFile, setDepositFile] = useState(null)
  const [depositInputKey, setDepositInputKey] = useState(0)
  const [depositDragOver, setDepositDragOver] = useState(false)
  const [documentEditionId, setDocumentEditionId] = useState('')
  const [showDuplicates, setShowDuplicates] = useState(false)

  const normesQuery = useQuery({
    queryKey: ['qualite-normes'],
    queryFn: () => qualiteApi.normes.list(),
  })
  const detailQuery = useQuery({
    queryKey: ['qualite-norme', selectedId],
    queryFn: () => qualiteApi.normes.get(selectedId),
    enabled: selectedId != null,
  })
  const { data: selectedAssociations } = useQuery({
    queryKey: ['qualite-norme-associations', selectedId],
    queryFn: () => qualiteApi.normes.associations(selectedId),
    enabled: selectedId != null,
  })
  const duplicatesQuery = useQuery({
    queryKey: ['qualite-normes-doublons'],
    queryFn: () => qualiteApi.normes.doublons(),
  })
  const famillesQuery = useQuery({
    queryKey: ['qualite-norme-familles'],
    queryFn: () => qualiteApi.normes.familles(),
  })
  async function copyDocumentPath(relative) {
    const joined = composedNormesPath(connectedAccountName(), relative)
    if (!joined.ok) {
      setCopyNotice(joined.message)
      return
    }
    try {
      await writeClipboard(joined.path)
      setCopyNotice('Chemin copié. Collez-le dans la barre d\'adresse de l\'Explorateur.')
    } catch {
      setCopyNotice(joined.path)
    }
  }

  const rows = Array.isArray(normesQuery.data) ? normesQuery.data : []
  const duplicates = Array.isArray(duplicatesQuery.data) ? duplicatesQuery.data : []
  const selected = detailQuery.data || rows.find((row) => row.uid === selectedId) || null
  const editions = selected?.editions || []
  const referenceEdition = selected ? shownEdition(selected) : null
  const selectedEdition = editions.find((edition) => edition.uid === editionId) || referenceEdition

  function chooseDepositFile(file) {
    if (!file) {
      setDepositFile(null)
      return
    }
    const name = String(file.name || '').toLowerCase()
    if (!name.endsWith('.pdf')) {
      setDepositFile(null)
      setFormError('Format non supporté. Déposez un PDF.')
      return
    }
    setFormError('')
    setDepositFile(file)
  }

  async function openDepositedDocument(item) {
    if (!selected?.uid) return
    const token = window.localStorage.getItem('ralab_token')
    const response = await fetch(`/api/qualite/normes/${selected.uid}/documents/${item.uid}/fichier?telechargement=1`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      credentials: 'same-origin',
    })
    if (!response.ok) {
      const body = await response.json().catch(() => ({}))
      setFormError(body.detail || 'Document indisponible')
      return
    }
    const blob = await response.blob()
    const url = URL.createObjectURL(blob)
    const link = window.document.createElement('a')
    link.href = url
    link.download = item.file_name || 'norme.pdf'
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 60000)
  }

  useEffect(() => {
    setEditionId(null)
    setAliasReference('')
    setFamiliesOpen(false)
    setDepositFile(null)
    setDocumentEditionId('')
    setDepositDragOver(false)
    setVerifyEditionId('')
    setVerifyStatus('en_vigueur')
    setVerifySource('')
    setVerifyLink('')
    setVerifyDate(new Date().toISOString().slice(0, 10))
    setVerifyBy('')
    setVerifyNotes('')
    setVerifyReplacement('')
    setVerifyFormOpen(false)
    setDepositFormOpen(false)
    setAliasFormOpen(false)
    setDecisionFor(null)
    setDecisionEditionId('')
    setDecisionBy('')
    setDecisionNote('')
    setDecisionDate(new Date().toISOString().slice(0, 10))
  }, [selectedId])

  const familles = Array.isArray(famillesQuery.data) ? famillesQuery.data : []
  const parentFamilies = familles.filter((item) => !item.parent_code)
  const subfamilies = familles.filter((item) => item.parent_code && (!familyCode || item.parent_code === familyCode))
  const known = useMemo(() => {
    const editions = rows.flatMap((row) => row.editions || [])
    const journal = selected?.suivi_journal || []
    const verifications = selected?.verifications || []
    return {
      search: uniqueTexts(rows.flatMap((row) => [row.canonical_code, row.title])),
      references: uniqueTexts([
        ...rows.map((row) => row.canonical_code),
        ...rows.flatMap((row) => (row.aliases || []).map((alias) => alias.reference)),
        ...editions.map((edition) => edition.replacement_reference),
      ]),
      titles: uniqueTexts([
        ...rows.map((row) => row.title),
        ...editions.map((edition) => edition.designation),
      ]),
      issuers: uniqueTexts(rows.map((row) => row.issuer)),
      categories: uniqueTexts([
        ...rows.map((row) => row.technical_family),
        ...editions.map((edition) => edition.category),
      ]),
      classes: uniqueTexts(editions.map((edition) => edition.classification_code)),
      documentary: uniqueTexts(editions.map((edition) => edition.documentary_class)),
      versions: uniqueTexts(editions.map((edition) => edition.version_label)),
      indexes: uniqueTexts(editions.flatMap((edition) => [edition.european_index, edition.french_index])),
      sources: uniqueTexts([
        ...journal.map((item) => item.source),
        ...verifications.map((item) => item.source_name),
      ]),
      people: uniqueTexts([
        ...journal.map((item) => item.actor),
        ...verifications.map((item) => item.verified_by),
      ]),
      links: uniqueTexts([
        ...journal.map((item) => item.source_link),
        ...verifications
          .map((item) => item.source_url)
          .filter((url) => url && url !== 'manuel' && !String(url).startsWith('suivi:')),
      ]),
    }
  }, [rows, selected])

  const visibleRows = useMemo(() => {
    const filtered = rows.filter((row) => {
      if (!includeHistory && !isWorkNorm(row)) return false
      if (!matchesSearch(row, search)) return false
      const codes = new Set(row.family_codes || [])
      if (familyCode === '__none__' && codes.size) return false
      if (familyCode && familyCode !== '__none__' && !codes.has(familyCode)) return false
      if (subfamilyCode && !codes.has(subfamilyCode)) return false
      const edition = shownEdition(row)
      if (declared && (edition?.declared_lifecycle || '') !== declared) return false
      if (verification && (row.official_status || 'non_verifiee') !== verification) return false
      if (referenceFilter === 'definie' && !row.reference_confirmed) return false
      if (referenceFilter === 'a_definir' && row.reference_confirmed) return false
      if (documentFilter && (row.document_state || 'non_reference') !== documentFilter) return false
      if (cobazFilter === 'oui' && !row.cobaz_listed) return false
      if (cobazFilter === 'non' && row.cobaz_listed) return false
      if (procedureFilter && (row.procedure_state || 'sans_essai') !== procedureFilter) return false
      if (feuilleFilter && (row.feuille_state || 'sans_essai') !== feuilleFilter) return false
      if (essaiFilter === 'oui' && !(row.essai_count > 0)) return false
      if (essaiFilter === 'non' && row.essai_count > 0) return false
      if (interventionFilter === 'oui' && !row.intervention) return false
      if (interventionFilter === 'non' && row.intervention) return false
      if (veilleFilter && !veilleMatch(row, veilleFilter)) return false
      return true
    })
    const direction = sort.direction === 'desc' ? -1 : 1
    return filtered.sort((left, right) => {
      const a = sortValue(left, sort.key)
      const b = sortValue(right, sort.key)
      if (!a && b) return 1
      if (a && !b) return -1
      return String(a).localeCompare(String(b), 'fr', { numeric: true, sensitivity: 'base' }) * direction || left.uid - right.uid
    })
  }, [rows, search, includeHistory, familyCode, subfamilyCode, declared, verification, referenceFilter, documentFilter, cobazFilter, procedureFilter, feuilleFilter, essaiFilter, interventionFilter, veilleFilter, sort, familles])

  function refresh() {
    qc.invalidateQueries({ queryKey: ['qualite-normes'] })
    qc.invalidateQueries({ queryKey: ['qualite-normes-doublons'] })
    if (selectedId) qc.invalidateQueries({ queryKey: ['qualite-norme', selectedId] })
  }

  function toggleSort(key) {
    setSort((current) => (
      current.key === key
        ? { key, direction: current.direction === 'asc' ? 'desc' : 'asc' }
        : { key, direction: 'asc' }
    ))
  }

  function startColumnResize(key, event) {
    event.preventDefault()
    event.stopPropagation()
    const startWidth = columnWidths[key] || COLUMN_MIN_WIDTH
    columnResizeRef.current = { key, startX: event.clientX, startWidth }
    const previousCursor = document.body.style.cursor
    const previousSelect = document.body.style.userSelect
    document.body.style.cursor = 'col-resize'
    document.body.style.userSelect = 'none'

    function onMouseMove(moveEvent) {
      const drag = columnResizeRef.current
      if (!drag) return
      const nextWidth = Math.min(900, Math.max(COLUMN_MIN_WIDTH, drag.startWidth + moveEvent.clientX - drag.startX))
      setColumnWidths((current) => (current[drag.key] === nextWidth ? current : { ...current, [drag.key]: nextWidth }))
    }

    function onMouseUp() {
      columnResizeRef.current = null
      document.body.style.cursor = previousCursor
      document.body.style.userSelect = previousSelect
      document.removeEventListener('mousemove', onMouseMove)
      document.removeEventListener('mouseup', onMouseUp)
      setColumnWidths((current) => {
        window.localStorage.setItem(COLUMN_WIDTHS_KEY, JSON.stringify(current))
        return current
      })
    }

    document.addEventListener('mousemove', onMouseMove)
    document.addEventListener('mouseup', onMouseUp)
  }

  const tableWidth = COLUMNS.reduce((sum, column) => sum + (columnWidths[column.key] || column.width), 0)

  const saveNorm = useMutation({
    mutationFn: async (payload) => {
      const saved = normModal?.uid
        ? await qualiteApi.normes.update(normModal.uid, payload)
        : await qualiteApi.normes.create(payload)
      const file = normModal?.deposit_file || null
      if (file && saved?.uid) {
        try {
          await qualiteApi.normes.deposit(saved.uid, file, null)
        } catch (error) {
          return { saved, pathError: error.message || 'PDF non déposé' }
        }
      }
      return { saved }
    },
    onSuccess: (result) => {
      refresh()
      setNormModal(null)
      setFormError(result.pathError || '')
      if (result.saved?.uid) {
        setSelectedId(result.saved.uid)
        onOpen?.(result.saved.uid)
      }
    },
    onError: (error) => setFormError(error.message || 'Enregistrement impossible'),
  })

  const saveEdition = useMutation({
    mutationFn: async (payload) => {
      const saved = editionModal?.uid
        ? await qualiteApi.normes.updateEdition(selected.uid, editionModal.uid, payload)
        : await qualiteApi.normes.createEdition(selected.uid, payload)
      const file = editionModal?.deposit_file || null
      if (file && saved?.uid) {
        try {
          await qualiteApi.normes.deposit(selected.uid, file, saved.uid)
        } catch (error) {
          return { saved, pathError: error.message || 'PDF non déposé' }
        }
      }
      return { saved }
    },
    onSuccess: (result) => {
      refresh()
      setEditionModal(null)
      setFormError(result.pathError || '')
      if (result.saved?.uid) setEditionId(result.saved.uid)
    },
    onError: (error) => setFormError(error.message || 'Enregistrement impossible'),
  })

  const depositDocument = useMutation({
    mutationFn: ({ file, editionId }) => qualiteApi.normes.deposit(selected.uid, file, editionId),
    onSuccess: () => {
      refresh()
      setDepositFormOpen(false)
      setDepositFile(null)
      setDepositInputKey((current) => current + 1)
      setDocumentEditionId('')
      setCopyNotice('PDF déposé.')
      setFormError('')
    },
    onError: (error) => setFormError(error.message || 'Dépôt impossible'),
  })

  const saveAlias = useMutation({
    mutationFn: (payload) => qualiteApi.normes.createAlias(selected.uid, payload),
    onSuccess: () => {
      refresh()
      setAliasReference('')
      setFormError('')
    },
    onError: (error) => setFormError(error.message || 'Alias impossible'),
  })

  const deleteAlias = useMutation({
    mutationFn: (aliasId) => qualiteApi.normes.deleteAlias(selected.uid, aliasId),
    onSuccess: () => refresh(),
  })

  const deleteDocument = useMutation({
    mutationFn: (documentId) => qualiteApi.normes.removeDocument(selected.uid, documentId),
    onSuccess: () => {
      refresh()
      setFormError('')
    },
    onError: (error) => setFormError(error.message || 'Suppression du document impossible'),
  })

  function askDeleteDocument(item) {
    const name = item.file_name || item.label || 'ce PDF'
    if (!window.confirm(`Supprimer le document ${name} ?\n\nLa norme reste dans le registre.`)) return
    deleteDocument.mutate(item.uid)
  }

  const deleteNorm = useMutation({
    mutationFn: () => qualiteApi.normes.remove(selected.uid),
    onSuccess: () => {
      onClose?.()
      refresh()
      setFormError('')
    },
    onError: (error) => setFormError(error.message || 'Suppression impossible'),
  })

  function askDeleteNorm() {
    if (!selected?.uid) return
    const code = selected.canonical_code || 'cette norme'
    const accepted = window.confirm(
      `Supprimer la norme ${code} ?\n\nSes éditions et les PDF déposés pour cette norme seront retirés. Les essais ne sont pas supprimés.`
    )
    if (!accepted) return
    deleteNorm.mutate()
  }

  const saveFamilles = useMutation({
    mutationFn: (codes) => qualiteApi.normes.setFamilles(selected.uid, codes),
    onSuccess: () => refresh(),
    onError: (error) => setFormError(error.message || 'Famille impossible'),
  })

  const saveReference = useMutation({
    mutationFn: (payload) => qualiteApi.normes.decideReference(selected.uid, payload),
    onSuccess: () => {
      refresh()
      setDecisionFor(null)
      setDecisionNote('')
      setFormError('')
    },
    onError: (error) => setFormError(error.message || 'Référence impossible'),
  })

  const saveVerification = useMutation({
    mutationFn: (payload) => qualiteApi.normes.recordVerification(selected.uid, payload),
    onSuccess: () => {
      refresh()
      setVerifyNotes('')
      setVerifyReplacement('')
      setFormError('')
    },
    onError: (error) => setFormError(error.message || 'Vérification impossible'),
  })

  const saveOfficialStatus = useMutation({
    mutationFn: (officialStatus) => qualiteApi.normes.setStatus(selected.uid, officialStatus),
    onSuccess: () => refresh(),
    onError: (error) => setFormError(error.message || 'Statut non enregistré'),
  })

  const saveDocumentStatus = useMutation({
    mutationFn: ({ documentId, verificationStatus }) => qualiteApi.normes.setDocumentStatus(selected.uid, documentId, verificationStatus),
    onSuccess: () => refresh(),
    onError: (error) => setFormError(error.message || 'Adresse non confirmée'),
  })

  function openCreateNorm() {
    setFormError('')
    setNormModal({ canonical_code: '', title: '', issuer: '', technical_family: '', cobaz_listed: false, deposit_file: null })
  }

  function openEditNorm() {
    if (!selected) return
    setFormError('')
    setNormModal({
      uid: selected.uid,
      canonical_code: selected.canonical_code || '',
      title: selected.title || '',
      issuer: selected.issuer || '',
      technical_family: selected.technical_family || '',
      cobaz_listed: Boolean(selected.cobaz_listed),
      deposit_file: null,
    })
  }

  function openCreateEdition() {
    setFormError('')
    setEditionModal({
      version_label: '',
      issue_date: '',
      lifecycle: 'a_confirmer',
      declared_lifecycle: '',
      supersedes_edition_id: '',
      notes: '',
      designation: '',
      category: '',
      objet: '',
      european_index: selectedEdition?.european_index || '',
      french_index: selectedEdition?.french_index || '',
      classification_code: selectedEdition?.classification_code || '',
      documentary_class: selectedEdition?.documentary_class || '',
      review_project_date: '',
      cancellation_date_text: '',
      replacement_date_text: '',
      replacement_reference: '',
      replacement_note: '',
      deposit_file: null,
    })
  }

  function openEditEdition(edition) {
    setFormError('')
    setEditionModal({
      uid: edition.uid,
      version_label: edition.version_label || '',
      issue_date: edition.issue_date || '',
      issue_date_raw: edition.issue_date_raw || '',
      lifecycle: edition.lifecycle || 'a_confirmer',
      declared_lifecycle: edition.declared_lifecycle || '',
      supersedes_edition_id: edition.supersedes_edition_id ? String(edition.supersedes_edition_id) : '',
      notes: edition.notes || '',
      designation: edition.designation || '',
      category: edition.category || '',
      objet: edition.objet || '',
      european_index: edition.european_index || '',
      french_index: edition.french_index || '',
      classification_code: edition.classification_code || '',
      documentary_class: edition.documentary_class || '',
      review_project_date: edition.review_project_date || '',
      cancellation_date_text: edition.cancellation_date_text || '',
      replacement_date_text: edition.replacement_date_text || '',
      replacement_reference: edition.replacement_reference || '',
      replacement_note: edition.replacement_note || '',
      source_file: edition.source_file || '',
      source_sheet: edition.source_sheet || '',
      source_row: edition.source_row || '',
      deposit_file: null,
    })
  }

  function submitNorm() {
    saveNorm.mutate({
      canonical_code: normModal.canonical_code,
      title: normModal.title,
      issuer: normModal.issuer || null,
      technical_family: normModal.technical_family || null,
      cobaz_listed: Boolean(normModal.cobaz_listed),
    })
  }

  function submitEdition() {
    saveEdition.mutate({
      version_label: editionModal.version_label || '',
      issue_date: editionModal.issue_date || null,
      lifecycle: editionModal.lifecycle,
      declared_lifecycle: editionModal.declared_lifecycle || null,
      supersedes_edition_id: editionModal.supersedes_edition_id ? Number(editionModal.supersedes_edition_id) : null,
      notes: editionModal.notes || null,
      designation: editionModal.designation || null,
      category: editionModal.category || null,
      objet: editionModal.objet || null,
      european_index: editionModal.european_index || null,
      french_index: editionModal.french_index || null,
      classification_code: editionModal.classification_code || null,
      documentary_class: editionModal.documentary_class || null,
      review_project_date: editionModal.review_project_date || null,
      cancellation_date_text: editionModal.cancellation_date_text || null,
      replacement_date_text: editionModal.replacement_date_text || null,
      replacement_reference: editionModal.replacement_reference || null,
      replacement_note: editionModal.replacement_note || null,
    })
  }

  const history = [...editions].sort((left, right) => {
    const a = left.issue_date || ''
    const b = right.issue_date || ''
    if (!a && b) return 1
    if (a && !b) return -1
    return a.localeCompare(b) || left.uid - right.uid
  })
  const lines = sourceLines(selectedEdition)

  function chooseNorm(uid) {
    if (onOpen) onOpen(uid)
    else setSelectedId(uid)
  }

  return (
    <div className={showList ? 'flex flex-1 overflow-hidden min-h-0 flex-col xl:flex-row' : 'flex h-full min-h-0 w-full flex-col'}>
      {showList && <div className="flex-1 min-h-0 min-w-0 flex flex-col overflow-hidden">
        <div className="flex items-center gap-2 px-4 py-2.5 bg-surface border-b border-border shrink-0 flex-wrap">
          <SuggestInput
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="EN, NF, désignation, classement…"
            options={known.search}
            className="w-[240px] max-w-full"
          />
          <Select value={familyCode} onChange={(event) => { setFamilyCode(event.target.value); setSubfamilyCode('') }} className="text-sm max-w-[200px]">
            <option value="">Famille</option>
            <option value="__none__">À classer</option>
            {parentFamilies.map((item) => <option key={item.code} value={item.code}>{item.label}</option>)}
          </Select>
          {subfamilies.length > 0 && (
            <Select value={subfamilyCode} onChange={(event) => setSubfamilyCode(event.target.value)} className="text-sm max-w-[180px]">
              <option value="">Sous-famille</option>
              {subfamilies.map((item) => <option key={item.code} value={item.code}>{item.label}</option>)}
            </Select>
          )}
          <Select value={declared} onChange={(event) => setDeclared(event.target.value)} className="text-sm">
            <option value="">Statut déclaré</option>
            <option value="publiee">Déclarée publiée</option>
            <option value="annulee">Annulée</option>
            <option value="a_confirmer">À préciser</option>
          </Select>
          <Select value={verification} onChange={(event) => setVerification(event.target.value)} className="text-sm">
            <option value="">Statut officiel</option>
            <option value="non_verifiee">Non vérifié</option>
            <option value="en_vigueur">En vigueur</option>
            <option value="annulee">Annulée</option>
            <option value="remplacee">Remplacée</option>
          </Select>
          <Select value={referenceFilter} onChange={(event) => setReferenceFilter(event.target.value)} className="text-sm">
            <option value="">Édition de référence</option>
            <option value="definie">Définie</option>
            <option value="a_definir">À définir</option>
          </Select>
          <Select value={documentFilter} onChange={(event) => setDocumentFilter(event.target.value)} className="text-sm">
            <option value="">Document</option>
            <option value="reference_non_verifie">Référencé, non vérifié</option>
            <option value="verifie">Vérifié</option>
            <option value="indisponible">Indisponible</option>
            <option value="adresse_incorrecte">Adresse incorrecte</option>
            <option value="non_reference">Non référencé</option>
          </Select>
          <Select value={cobazFilter} onChange={(event) => setCobazFilter(event.target.value)} className="text-sm">
            <option value="">COBAZ</option>
            <option value="oui">Liste COBAZ</option>
            <option value="non">Hors liste</option>
          </Select>
          <Select value={procedureFilter} onChange={(event) => setProcedureFilter(event.target.value)} className="text-sm">
            <option value="">Procédure</option>
            <option value="non_identifiee">À créer</option>
            <option value="sans_essai">—</option>
          </Select>
          <Select value={feuilleFilter} onChange={(event) => setFeuilleFilter(event.target.value)} className="text-sm">
            <option value="">Feuille d&apos;essai</option>
            <option value="identifiee">Disponible dans RaLab</option>
            <option value="non_identifiee">À identifier / créer</option>
            <option value="sans_essai">—</option>
          </Select>
          <Select value={essaiFilter} onChange={(event) => setEssaiFilter(event.target.value)} className="text-sm">
            <option value="">Essai associé</option>
            <option value="oui">Avec essai</option>
            <option value="non">Sans essai</option>
          </Select>
          <Select value={interventionFilter} onChange={(event) => setInterventionFilter(event.target.value)} className="text-sm">
            <option value="">Intervention technique</option>
            <option value="oui">À traiter</option>
            <option value="non">Sans intervention</option>
          </Select>
          <label className="flex items-center gap-1 text-[12px] text-text">
            <input type="checkbox" checked={includeHistory} onChange={(event) => setIncludeHistory(event.target.checked)} />
            Inclure l&apos;historique
          </label>
          <span className="text-xs text-text-muted">{visibleRows.length} / {rows.length}</span>
          <span className="text-[11px] text-[#1f7a4d]">Ligne verte : PDF déposé</span>
          <Button size="sm" variant="primary" className="ml-auto" onClick={openCreateNorm}>+ Norme</Button>
        </div>

        <div className="px-4 py-2 border-b border-border bg-surface">
          <div className="flex items-baseline justify-between gap-3 flex-wrap">
            <h2 className="text-[13px] font-semibold">Veille normative</h2>
            <p className="text-[11px] text-text-muted">Le cycle de vie importé « À confirmer » n&apos;est pas une non-conformité. Une norme en vigueur peut encore attendre une décision d&apos;entreprise.</p>
          </div>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {VEILLE_FILTERS.map((item) => {
              const count = rows.filter((row) => veilleMatch(row, item.id)).length
              const active = veilleFilter === item.id
              return (
                <button
                  key={item.id}
                  type="button"
                  className={`px-2 py-1 rounded-full border text-[12px] ${active ? 'border-text bg-background font-semibold' : 'border-border text-text'}`}
                  onClick={() => setVeilleFilter(active ? '' : item.id)}
                >
                  {item.label} · {count}
                </button>
              )
            })}
          </div>
        </div>

        {duplicates.length > 0 && (
          <div className="px-4 py-2 border-b border-border bg-[#faeeda]/40 text-[12px]">
            <button type="button" className="text-[#854f0b] font-medium" onClick={() => setShowDuplicates((open) => !open)}>
              {duplicates.length} groupe{duplicates.length > 1 ? 's' : ''} de références proches — aucune fusion automatique
            </button>
            {showDuplicates && (
              <ul className="mt-2 flex flex-col gap-1 text-text">
                {duplicates.map((group) => (
                  <li key={group.normalized_key}>{group.normes.map((item) => `${item.canonical_code} — ${item.title}`).join(' · ')}</li>
                ))}
              </ul>
            )}
          </div>
        )}

        <div className="flex-1 min-h-0 overflow-auto border-l border-border pl-4">
          <table className="border-collapse text-sm" style={{ width: tableWidth, minWidth: tableWidth, tableLayout: 'fixed' }}>
            <colgroup>
              {COLUMNS.map((column) => (
                <col key={column.key} style={{ width: columnWidths[column.key] || column.width }} />
              ))}
            </colgroup>
            <thead>
              <tr>
                {COLUMNS.map((column) => (
                  <th key={column.key} className="relative bg-bg px-2 py-2 text-left text-[11px] font-medium text-text-muted border-b border-border sticky top-0 z-10">
                    <button
                      type="button"
                      className="flex w-full items-center gap-1 pr-2 text-left hover:text-text"
                      title="Trier"
                      onClick={() => toggleSort(column.key)}
                    >
                      <span className="truncate">{column.label}</span>
                      <span className="shrink-0" aria-hidden="true">{sort.key === column.key ? (sort.direction === 'asc' ? '↑' : '↓') : '↕'}</span>
                    </button>
                    <button
                      type="button"
                      aria-label={`Élargir ${column.label}`}
                      title="Glisser pour élargir. Double-clic pour la largeur d'origine."
                      className="absolute right-0 top-0 z-20 h-full w-2 cursor-col-resize border-r border-border bg-transparent p-0 hover:border-nge"
                      onMouseDown={(event) => startColumnResize(column.key, event)}
                      onClick={(event) => event.preventDefault()}
                      onDoubleClick={(event) => {
                        event.preventDefault()
                        event.stopPropagation()
                        setColumnWidths((current) => {
                          const next = { ...current, [column.key]: column.width }
                          window.localStorage.setItem(COLUMN_WIDTHS_KEY, JSON.stringify(next))
                          return next
                        })
                      }}
                    />
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {normesQuery.isError ? (
                <tr><td colSpan={COLUMNS.length} className="text-center py-12 text-danger text-xs">Impossible de charger le référentiel.</td></tr>
              ) : visibleRows.length === 0 ? (
                <tr><td colSpan={COLUMNS.length} className="text-center py-12 text-text-muted text-xs">{normesQuery.isLoading ? 'Chargement…' : 'Aucune norme'}</td></tr>
              ) : visibleRows.map((row) => {
                const edition = shownEdition(row)
                const hasPdf = hasDepositedPdf(row)
                return (
                <tr
                  key={row.uid}
                  onClick={() => chooseNorm(row.uid)}
                  role="button"
                  tabIndex={0}
                  aria-label={row.canonical_code}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') chooseNorm(row.uid)
                  }}
                  title={hasPdf ? 'PDF déposé dans RaLab5' : undefined}
                  className={`border-b border-border cursor-pointer transition-colors ${hasPdf ? 'shadow-[inset_3px_0_0_#1f7a4d]' : ''} ${selectedId === row.uid ? 'bg-[#eeeffe]' : hasPdf ? 'bg-[#e7f6ee] hover:bg-[#d9f0e3]' : 'hover:bg-bg'}`}
                >
                  <td className="px-2 py-2 text-[12px]"><div className="truncate" title={edition?.european_index || ''}>{edition?.european_index || '—'}</div></td>
                  <td className="px-2 py-2 text-[12px]"><div className="truncate" title={edition?.french_index || ''}>{edition?.french_index || '—'}</div></td>
                  <td className="px-2 py-2"><div className="truncate" title={editionDesignation(row, edition)}>{editionDesignation(row, edition) || '—'}</div></td>
                  <td className="px-2 py-2 text-xs"><div className="max-h-16 overflow-auto whitespace-pre-wrap break-words" title={edition?.objet || ''}>{edition?.objet || '—'}</div></td>
                  <td className="px-2 py-2 text-xs"><div className="truncate" title={row.excel_class || familyText(row)}>{familyText(row)}</div></td>
                  <td className="px-2 py-2 text-xs">
                    <div className="truncate">{editionYear(edition) || 'Date non renseignée'}</div>
                    {row.edition_alignment === 'differente' && (
                      <div className="truncate text-[10px] text-text-muted" title="Édition de référence différente de la dernière édition connue">Édition de référence différente de la dernière édition connue</div>
                    )}
                  </td>
                  <td className="px-2 py-2 text-xs"><div className="truncate">{publicationDate(edition) || '—'}</div></td>
                  <td className="px-2 py-2 text-xs"><div className="truncate" title={officialStatusText(row)}>{officialStatusText(row)}</div></td>
                  <td className="px-2 py-2 text-xs"><div className="truncate" title={documentText(row)}>{documentText(row)}</div></td>
                  <td className="px-2 py-2 text-xs"><div className="truncate">{procedureLabel(row.procedure_state)}</div></td>
                  <td className="px-2 py-2 text-xs">
                    {feuilleEntries(row).length > 0 ? (
                      <div className="truncate" title={feuilleLabel(row)}>
                        {feuilleEntries(row).map((entry, index) => (
                          <span key={`${entry.code}-${index}`}>
                            {index > 0 ? ', ' : ''}
                            <BlankFeuilleLink code={entry.code} label={entry.label} className="underline underline-offset-2" />
                          </span>
                        ))}
                      </div>
                    ) : (
                      <div className="truncate">{feuilleLabel(row)}</div>
                    )}
                  </td>
                  <td className="px-2 py-2 text-xs">
                    <div className="flex flex-wrap gap-1">
                      {row.essai_count > 0
                        ? (row.technical_states || []).map((code) => <TechnicalBadge key={code} code={code} />)
                        : '—'}
                    </div>
                  </td>
                </tr>
              )})}
            </tbody>
          </table>
        </div>
      </div>}

      {selected && (
        <div className="xl:w-[440px] xl:min-w-[380px] min-h-0 max-h-[40vh] xl:max-h-none border-t xl:border-t-0 xl:border-l border-border bg-surface flex flex-col overflow-y-auto shrink-0">
          <div className="shrink-0 sticky top-0 bg-surface z-10 border-b border-border">
            <div className="flex items-center justify-between px-4 pt-3">
              <span className="text-xs font-medium text-text-muted uppercase tracking-wide">Fiche norme</span>
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={askDeleteNorm}
                  disabled={deleteNorm.isPending}
                  className="text-xs text-text-muted hover:text-danger disabled:opacity-50"
                >
                  Supprimer
                </button>
                <button type="button" onClick={() => onClose?.()} className="text-text-muted hover:text-text text-lg leading-none">×</button>
              </div>
            </div>
            <div className="px-4 pt-1 pb-3">
              <div className="text-nge text-[16px] font-bold leading-tight">{selected.canonical_code}</div>
              {shownEdition(selected)?.european_index && shownEdition(selected)?.french_index && !sameText(shownEdition(selected).european_index, shownEdition(selected).french_index) && (
                <p className="text-[12px] text-text-muted mt-1">EN {shownEdition(selected).european_index} · NF {shownEdition(selected).french_index}</p>
              )}
              <div className="text-[14px] font-semibold mt-1">{editionDesignation(selected, shownEdition(selected))}</div>
            </div>
          </div>
          <div key={selected.uid} className="p-4 flex flex-col gap-3">
            {shownEdition(selected)?.objet && (
              <p className="text-[12px] text-text whitespace-pre-wrap break-words">{shownEdition(selected).objet}</p>
            )}

            <Section title="Identification" action={<Button size="sm" onClick={openEditNorm}>Modifier</Button>}>
              {selected.reference_role && selected.reference_role !== 'norme' && (
                <>
                  <Field label="Type de référence" value={roleLabel(selected)} />
                  <Field label="Référence principale" value={principalReference(selected)} />
                </>
              )}
              <span className="text-[10px] text-text-muted">Famille(s) normative(s)</span>
              {shownEdition(selected)?.classification_code && (
                <Field label="Classement normatif" value={shownEdition(selected).classification_code} />
              )}
              {(() => {
                const chosen = parentFamilies.filter((family) => (
                  (selected.familles || []).some((item) => item.code === family.code || item.parent_code === family.code)
                ))
                if (!familiesOpen) {
                  return (
                    <div className="mt-1 flex items-baseline justify-between gap-2">
                      <span className="text-[13px] font-medium">{chosen.length ? chosen.map((family) => family.label).join(', ') : '—'}</span>
                      <button type="button" className="shrink-0 text-[11px] text-text-muted underline underline-offset-2" onClick={() => setFamiliesOpen(true)}>
                        {chosen.length ? 'Modifier' : 'Choisir'}
                      </button>
                    </div>
                  )
                }
                return (
                  <div className="mt-2 flex flex-col gap-1">
                    {parentFamilies.map((family) => (
                      <label key={family.code} className="flex items-center gap-2 text-[12px]">
                        <input
                          type="checkbox"
                          checked={(selected.familles || []).some((item) => item.code === family.code || item.parent_code === family.code)}
                          onChange={(event) => {
                            const current = new Set((selected.familles || []).map((item) => item.code))
                            const children = familles.filter((item) => item.parent_code === family.code).map((item) => item.code)
                            if (event.target.checked) current.add(family.code)
                            else {
                              current.delete(family.code)
                              children.forEach((code) => current.delete(code))
                            }
                            saveFamilles.mutate([...current])
                          }}
                        />
                        {family.label}
                      </label>
                    ))}
                    <button type="button" className="mt-1 self-start text-[11px] text-text-muted underline underline-offset-2" onClick={() => setFamiliesOpen(false)}>
                      Fermer
                    </button>
                  </div>
                )
              })()}
            </Section>

            <Section title="Veille normative">
              {!latestConfirmedVerification(selected) && (
                <p className="text-[12px] text-text-muted mb-2">Aucune vérification enregistrée</p>
              )}
              <Field label="Suivi" value={SUIVI_LABELS[selected.suivi_state] || SUIVI_LABELS.a_verifier} />
              <p className="text-[11px] text-text-muted mb-2">La vérification constate un statut. Elle ne change pas la référence entreprise.</p>
              {!verifyFormOpen ? (
                <Button size="sm" onClick={() => setVerifyFormOpen(true)}>Nouvelle vérification</Button>
              ) : (
              <>
              <div className="grid grid-cols-2 gap-2">
                <FormGroup label="Édition vérifiée">
                  <Select value={verifyEditionId} onChange={(event) => setVerifyEditionId(event.target.value)} className="text-sm">
                    <option value="">Choisir</option>
                    {(selected.editions || []).map((edition) => (
                      <option key={edition.uid} value={edition.uid}>{editionCaption(edition)}</option>
                    ))}
                  </Select>
                </FormGroup>
                <FormGroup label="Statut officiel constaté">
                  <Select value={verifyStatus} onChange={(event) => setVerifyStatus(event.target.value)} className="text-sm">
                    <option value="en_vigueur">En vigueur</option>
                    <option value="annulee">Annulée</option>
                    <option value="remplacee">Remplacée</option>
                    <option value="non_verifiee">Non vérifiée</option>
                  </Select>
                </FormGroup>
                <FormGroup label="Source de vérification">
                  <SuggestInput value={verifySource} options={known.sources} onChange={(event) => setVerifySource(event.target.value)} />
                </FormGroup>
                <FormGroup label="Lien de la source">
                  <SuggestInput value={verifyLink} options={known.links} onChange={(event) => setVerifyLink(event.target.value)} />
                </FormGroup>
                {verifyStatus === 'remplacee' && (
                  <FormGroup label="Référence de remplacement" full>
                    <SuggestInput value={verifyReplacement} options={known.references} onChange={(event) => setVerifyReplacement(event.target.value)} />
                  </FormGroup>
                )}
                <FormGroup label="Observations" full>
                  <Input value={verifyNotes} onChange={(event) => setVerifyNotes(event.target.value)} />
                </FormGroup>
              </div>
              <div className="flex flex-wrap gap-2 mt-2">
                <Button size="sm" onClick={() => setVerifyFormOpen(false)}>Annuler</Button>
                <Button
                  size="sm"
                  variant="primary"
                  disabled={saveVerification.isPending || !verifySource.trim() || !verifyEditionId || (verifyStatus === 'remplacee' && !verifyReplacement.trim())}
                  onClick={() => {
                    const edition = (selected.editions || []).find((item) => item.uid === Number(verifyEditionId))
                    const label = OFFICIAL_LABELS[verifyStatus] || verifyStatus
                    if (!window.confirm(`Enregistrer la vérification de ${editionCaption(edition)} : ${label} ?`)) return
                    saveVerification.mutate({
                      edition_id: Number(verifyEditionId),
                      official_status: verifyStatus,
                      source_name: verifySource.trim(),
                      source_url: verifyLink.trim() || null,
                      observations: verifyNotes.trim() || null,
                      replacement_reference: verifyStatus === 'remplacee' ? verifyReplacement.trim() : null,
                      follow_up: 'confirmee',
                    })
                  }}
                >
                  Enregistrer la vérification
                </Button>
              </div>
              </>
              )}
              {(selected.suivi_journal || []).length > 0 && (
                <details className="mt-3">
                  <summary className="cursor-pointer text-[12px] text-text-muted">Historique des vérifications et décisions ({selected.suivi_journal.length})</summary>
                  <ul className="mt-2 flex flex-col gap-2">
                    {selected.suivi_journal.map((item) => (
                      <li key={item.uid} className="text-[12px] border-t border-border pt-1">
                        <div className="font-medium">{item.date || '—'} — {item.operation}</div>
                        <div>{selected.canonical_code}{item.edition ? ` · ${item.edition}` : ''}</div>
                        {item.official_status && <div>État constaté : {OFFICIAL_LABELS[item.official_status] || item.official_status}</div>}
                        {item.operation === 'Décision de référence entreprise' && (
                          <div>Référence : {item.previous_edition || 'Aucune'} → {item.new_edition || '—'}</div>
                        )}
                        {item.actor && <div>Responsable : {item.actor}</div>}
                        {item.source && <div>Source : {item.source}</div>}
                        {item.source_link && <div className="break-all">Lien : {item.source_link}</div>}
                        {item.observations && <div>Observations : {item.observations}</div>}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </Section>

            <Section title="Situation normative">
              <div className="grid grid-cols-1 gap-1 mb-2">
                <Field label="Dernière édition connue" value={editionCaption(latestKnownEdition(selected))} />
                <Field label="Statut officiel vérifié" value={officialStatusText(selected)} />
                <Field label="Dernière vérification" value={latestConfirmedVerification(selected) ? (formatFrenchDate(latestConfirmedVerification(selected).date) || latestConfirmedVerification(selected).date) : 'Aucune'} />
                <Field label="Édition de référence entreprise" value={labEdition(selected) ? editionCaption(labEdition(selected)) : 'Non définie'} />
              </div>
              {selected.edition_alignment === 'differente' && (
                <p className="text-[12px] mb-2">Édition de référence différente de la dernière édition connue</p>
              )}
              {selected.edition_alignment === 'reference_absente' && (
                <p className="text-[11px] text-text-muted mb-2">Édition de référence entreprise non définie. La dernière édition connue reste affichée.</p>
              )}
              {selected.edition_alignment === 'derniere_absente' && (
                <p className="text-[11px] text-text-muted mb-2">Dernière édition connue non renseignée. Ce n&apos;est pas une différence entre éditions.</p>
              )}
              {selected.edition_alignment === 'absente' && (
                <p className="text-[11px] text-text-muted mb-2">Dernière édition connue et édition de référence entreprise non renseignées.</p>
              )}
              {selected.reference_decision_needed && (
                <p className="text-[12px] font-medium mb-2">Mise à jour de la référence entreprise à examiner</p>
              )}
              {decisionFor === 'situation' ? (
                <div className="flex flex-col gap-2">
                  <FormGroup label="Nouvelle édition">
                    <Select value={decisionEditionId} onChange={(event) => setDecisionEditionId(event.target.value)} className="text-sm">
                      <option value="">Choisir</option>
                      {(selected.editions || []).map((edition) => (
                        <option key={edition.uid} value={edition.uid}>{editionCaption(edition)}</option>
                      ))}
                    </Select>
                  </FormGroup>
                  <Field label="Édition précédente" value={labEdition(selected) ? editionCaption(labEdition(selected)) : 'Non définie'} />
                  <FormGroup label="Date de la décision">
                    <Input type="date" value={decisionDate} onChange={(event) => setDecisionDate(event.target.value)} />
                  </FormGroup>
                  <FormGroup label="Responsable">
                    <SuggestInput value={decisionBy} options={known.people} onChange={(event) => setDecisionBy(event.target.value)} />
                  </FormGroup>
                  <FormGroup label="Motif ou observations">
                    <Input value={decisionNote} onChange={(event) => setDecisionNote(event.target.value)} />
                  </FormGroup>
                  <div className="flex gap-2">
                    <Button size="sm" onClick={() => setDecisionFor(null)}>Annuler</Button>
                    <Button
                      size="sm"
                      variant="primary"
                      disabled={saveReference.isPending || !decisionBy.trim() || !decisionDate || !decisionEditionId}
                      onClick={() => {
                        if (!window.confirm('Enregistrer cette édition comme référence entreprise ?')) return
                        saveReference.mutate({
                          edition_id: Number(decisionEditionId),
                          decided_by: decisionBy.trim(),
                          observations: decisionNote.trim() || null,
                          decided_at: decisionDate,
                        })
                      }}
                    >
                      Enregistrer la décision
                    </Button>
                  </div>
                </div>
              ) : (
                <Button size="sm" onClick={() => {
                  setDecisionFor('situation')
                  setDecisionEditionId(String(selected.proposed_edition_id || labEdition(selected)?.uid || latestKnownEdition(selected)?.uid || ''))
                }}>
                  Définir comme édition de référence entreprise
                </Button>
              )}
            </Section>

            <Section title="Documents associés">
              {(() => {
                const documents = selected.documents || []
                const deposited = documents.filter((item) => item.origin === 'depot')
                const depositedNames = new Set(deposited.map((item) => String(item.file_name || '').trim().toLocaleLowerCase('fr')).filter(Boolean))
                const historical = documents.filter((item) => item.origin !== 'depot')
                const matchesDepositedName = (item) => depositedNames.has(String(item.file_name || '').trim().toLocaleLowerCase('fr'))
                const historicalAside = deposited.length ? historical.filter(matchesDepositedName) : []
                const historicalPrimary = historical.filter((item) => !historicalAside.includes(item))
                const editionText = (item) => {
                  const edition = (selected.editions || []).find((candidate) => candidate.uid === item.edition_id)
                  if (!edition) return ''
                  return publicationDate(edition) || editionYear(edition) || ''
                }
                return (
                  <>
                    {deposited.length === 0 && historicalPrimary.length === 0 && (
                      <p className="text-[12px] text-text-muted mb-2">Aucun document référencé.</p>
                    )}
                    {deposited.length > 0 && (
                      <p className="text-[11px] text-text-muted mb-2">PDF déposé dans RaLab5. Consulter et Télécharger enregistrent le fichier PDF, sans ouvrir une page du navigateur. Le dépôt ne confirme pas la validité officielle de l&apos;édition.</p>
                    )}
                    <ul className="flex flex-col gap-2">
                      {deposited.map((item) => (
                        <li key={item.uid} className="text-[12px] break-all">
                          <div className="font-medium">{item.file_name || item.label || 'PDF'}</div>
                          {editionText(item) && <div className="text-text-muted">Édition {editionText(item)}</div>}
                          <div className="text-text-muted">{DOCUMENT_LABELS[item.verification_status] || 'PDF déposé'}</div>
                          <div className="mt-1 flex flex-wrap gap-1">
                            <Button size="sm" onClick={() => openDepositedDocument(item)}>Consulter</Button>
                            <Button size="sm" onClick={() => openDepositedDocument(item)}>Télécharger</Button>
                            <Button size="sm" disabled={deleteDocument.isPending} onClick={() => askDeleteDocument(item)}>Supprimer</Button>
                          </div>
                        </li>
                      ))}
                      {historicalPrimary.map((item) => (
                        <li key={item.uid} className="text-[12px] break-all">
                          <div>{item.relative_path || item.location || item.file_name || 'Référence documentaire'}</div>
                          <p className="text-text-muted">Référence documentaire historique. Le fichier n&apos;est pas déposé sur le serveur.</p>
                          {item.verification_status && <div>{DOCUMENT_LABELS[item.verification_status] || item.verification_status}</div>}
                          <div className="mt-1 flex flex-wrap gap-1">
                            <Button size="sm" onClick={() => copyDocumentPath(item.relative_path || item.location)}>Copier le chemin</Button>
                            <Button size="sm" disabled={saveDocumentStatus.isPending} onClick={() => saveDocumentStatus.mutate({ documentId: item.uid, verificationStatus: 'verifie' })}>Adresse correcte</Button>
                            <Button size="sm" disabled={saveDocumentStatus.isPending} onClick={() => saveDocumentStatus.mutate({ documentId: item.uid, verificationStatus: 'adresse_incorrecte' })}>Adresse incorrecte</Button>
                          </div>
                        </li>
                      ))}
                    </ul>
                    {historicalAside.length > 0 && (
                      <details className="mt-2">
                        <summary className="cursor-pointer text-[12px] text-text-muted">Chemins historiques ({historicalAside.length})</summary>
                        <ul className="mt-2 flex flex-col gap-2">
                          {historicalAside.map((item) => (
                            <li key={item.uid} className="text-[12px] break-all">
                              <div>{item.relative_path || item.location || item.file_name}</div>
                              <p className="text-text-muted">Conservé comme référence d&apos;origine. Le PDF déposé est le document consultable.</p>
                              <Button size="sm" className="mt-1" onClick={() => copyDocumentPath(item.relative_path || item.location)}>Copier le chemin</Button>
                            </li>
                          ))}
                        </ul>
                      </details>
                    )}
                  </>
                )
              })()}
              {copyNotice && <p className="mt-2 text-[12px] break-all">{copyNotice}</p>}
              {hasDepositedPdf(selected) ? null : !depositFormOpen ? (
                <Button size="sm" className="mt-2" onClick={() => setDepositFormOpen(true)}>Déposer un PDF</Button>
              ) : (
              <div className="mt-3 flex flex-col gap-2">
                <Button size="sm" onClick={() => { setDepositFormOpen(false); setDepositFile(null) }}>Annuler</Button>
                <label
                  className={`flex flex-col gap-1 rounded border border-dashed px-3 py-3 text-[12px] ${depositDragOver ? 'border-nge bg-[#eeeffe]' : 'border-border'}`}
                  onDragOver={(event) => {
                    event.preventDefault()
                    setDepositDragOver(true)
                  }}
                  onDragLeave={() => setDepositDragOver(false)}
                  onDrop={(event) => {
                    event.preventDefault()
                    setDepositDragOver(false)
                    chooseDepositFile(event.dataTransfer.files?.[0] || null)
                  }}
                >
                  <span>Déposer un PDF, ou le sélectionner</span>
                  <input
                    key={depositInputKey}
                    type="file"
                    accept="application/pdf,.pdf"
                    className="text-[12px]"
                    onChange={(event) => chooseDepositFile(event.target.files?.[0] || null)}
                  />
                  {depositFile && <span className="text-text-muted">{depositFile.name}</span>}
                </label>
                <Select value={documentEditionId} onChange={(event) => setDocumentEditionId(event.target.value)} className="text-sm">
                  <option value="">Édition non associée</option>
                  {(selected.editions || []).map((edition) => (
                    <option key={edition.uid} value={edition.uid}>{publicationDate(edition) || editionYear(edition) || `Édition ${edition.uid}`}</option>
                  ))}
                </Select>
                <Button
                  size="sm"
                  disabled={!depositFile || depositDocument.isPending || ((selected.editions || []).length > 0 && !documentEditionId)}
                  onClick={() => depositDocument.mutate({
                    file: depositFile,
                    editionId: documentEditionId ? Number(documentEditionId) : null,
                  })}
                >
                  Déposer le PDF
                </Button>
              </div>
              )}
            </Section>

            <Fold title={`Historique des éditions (${history.length})`} action={<Button size="sm" onClick={openCreateEdition}>+ Édition</Button>}>
              {history.length === 0 && <p className="text-[12px] text-text-muted">Aucune édition enregistrée.</p>}
              <ul className="flex flex-col gap-1">
                {history.map((edition) => (
                  <li key={edition.uid}>
                    <button
                      type="button"
                      onClick={() => setEditionId(edition.uid)}
                      className={`w-full text-left rounded border px-2 py-2 ${selectedEdition?.uid === edition.uid ? 'border-nge bg-[#eeeffe]' : 'border-border hover:bg-bg'}`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <span className="text-[13px] font-medium">{publicationDate(edition) || 'Date non renseignée'}{editionTags(selected, edition)}</span>
                        <DeclaredBadge code={edition.declared_lifecycle} />
                      </div>
                      <p className="text-[11px] text-text-muted mt-1">
                        {edition.designation || 'Désignation non distinguée'}
                        {edition.objet ? ` · ${edition.objet}` : ''}
                      </p>
                      {editionOfficialLabel(selected, edition) && (
                        <p className="text-[11px] text-text-muted">Statut officiel : {editionOfficialLabel(selected, edition)}</p>
                      )}
                      {edition.replacement_reference && (
                        <p className="text-[11px] text-text-muted">Remplacée par {edition.replacement_reference}</p>
                      )}
                      {edition.cancellation_date_text && (
                        <p className="text-[11px] text-text-muted">Annulation : {edition.cancellation_date_text}</p>
                      )}
                    </button>
                    {selectedEdition?.uid === edition.uid && (
                      <div className="px-2 py-2 text-[12px]">
                        {edition.european_index && !sameText(edition.european_index, edition.french_index) && (
                          <Field label="Référence EN" value={edition.european_index} />
                        )}
                        {edition.french_index && !sameText(edition.european_index, edition.french_index) && (
                          <Field label="Référence NF" value={edition.french_index} />
                        )}
                        {selected.reference_edition_id === edition.uid && (
                          <p className="text-[12px] font-medium">Édition de référence entreprise</p>
                        )}
                        <Button size="sm" onClick={() => openEditEdition(edition)}>Modifier cette édition</Button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </Fold>

            <Fold title="Historique des décisions">
              {(selected.suivi_journal || []).filter((item) => item.operation === 'Décision de référence entreprise').length === 0 ? (
                <p className="text-[12px] text-text-muted">Aucune décision enregistrée.</p>
              ) : (
                <ul className="flex flex-col gap-2">
                  {(selected.suivi_journal || []).filter((item) => item.operation === 'Décision de référence entreprise').map((item) => (
                    <li key={item.uid} className="text-[12px]">
                      <div className="font-medium">{item.date || '—'} — {item.previous_edition || 'Aucune'} → {item.new_edition || '—'}</div>
                      {item.actor && <div>Responsable : {item.actor}</div>}
                      {item.observations && <div>Observations : {item.observations}</div>}
                    </li>
                  ))}
                </ul>
              )}
            </Fold>

            <Fold title="Méthodologies associées">
              {(selectedAssociations?.methodologies || []).length === 0 ? (
                <p className="text-[12px] text-text-muted">Aucune méthodologie associée.</p>
              ) : (
                <ul className="flex flex-col gap-1">
                  {(selectedAssociations?.methodologies || []).map((item) => (
                    <li key={`${item.essai_code}-${item.role}`} className="text-[12px]">
                      {item.essai_code} — {item.essai_label} ({item.role === 'principale' ? 'norme principale' : 'norme complémentaire'})
                    </li>
                  ))}
                </ul>
              )}
            </Fold>

            <Fold title="Procédures associées">
              {(selectedAssociations?.procedures || []).length === 0 ? (
                <p className="text-[12px] text-text-muted">Aucune procédure associée.</p>
              ) : (
                <ul className="flex flex-col gap-1">
                  {(selectedAssociations?.procedures || []).map((item) => (
                    <li key={item.procedure_id} className="text-[12px]">
                      {item.code} — {item.title}{item.version ? ` · version ${item.version}` : ''}
                    </li>
                  ))}
                </ul>
              )}
            </Fold>

            <Fold title="Informations complémentaires">
              {selected.technical_family && <Field label="Catégorie technique d'origine" value={selected.technical_family} />}
              {selected.excel_class && <Field label="Classement documentaire d'origine" value={selected.excel_class} />}
              {(selected.aliases || []).length > 0 && (
                <div className="mb-2">
                  <span className="text-[10px] text-text-muted">Références alternatives</span>
                  <ul className="mt-1 flex flex-col gap-1">
                    {selected.aliases.map((alias) => (
                      <li key={alias.uid} className="flex items-center justify-between gap-2 text-[12px]">
                        <span>{alias.reference} <span className="text-text-muted">({ORIGIN_LABELS[alias.origin] || alias.origin})</span></span>
                        <button type="button" className="text-text-muted hover:text-danger" onClick={() => { if (window.confirm(`Retirer la référence ${alias.reference} ?`)) deleteAlias.mutate(alias.uid) }}>Retirer</button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {!aliasFormOpen ? (
                <Button size="sm" onClick={() => setAliasFormOpen(true)}>Ajouter une référence</Button>
              ) : (
                <div className="mt-2">
                  <div className="flex gap-1">
                    <SuggestInput value={aliasReference} options={known.references} onChange={(event) => setAliasReference(event.target.value)} placeholder="Autre graphie" className="flex-1" />
                    <Select value={aliasOrigin} onChange={(event) => setAliasOrigin(event.target.value)} className="text-sm">
                      <option value="manuel">Saisie</option>
                      <option value="autre">Autre</option>
                    </Select>
                  </div>
                  <div className="flex gap-2 mt-2">
                    <Button size="sm" onClick={() => setAliasFormOpen(false)}>Annuler</Button>
                    <Button size="sm" disabled={!aliasReference.trim() || saveAlias.isPending} onClick={() => saveAlias.mutate({ reference: aliasReference.trim(), origin: aliasOrigin })}>
                      Ajouter la référence
                    </Button>
                  </div>
                </div>
              )}
              <Field label="Liste COBAZ" value={selected.cobaz_listed ? 'Oui' : 'Non'} />
              {referenceEdition?.declared_lifecycle && (
                <div className="mb-2">
                  <span className="text-[10px] text-text-muted">Statut déclaré dans le fichier</span>
                  <div className="mt-1"><DeclaredBadge code={referenceEdition.declared_lifecycle} /></div>
                  <p className="text-[11px] text-text-muted mt-1">{DECLARED_LONG[referenceEdition.declared_lifecycle]}</p>
                </div>
              )}
              <div className="mb-2">
                <span className="text-[10px] text-text-muted">Saisie de statut</span>
                <Select
                  value={selected.official_status || 'non_verifiee'}
                  onChange={(event) => saveOfficialStatus.mutate(event.target.value)}
                  disabled={saveOfficialStatus.isPending}
                  className="mt-1 w-full text-sm"
                >
                  <option value="non_verifiee">Non vérifié (saisie)</option>
                  <option value="en_vigueur">En vigueur (saisie)</option>
                  <option value="annulee">Annulée (saisie)</option>
                  <option value="remplacee">Remplacée (saisie)</option>
                </Select>
                {selected.official_status_source === 'manuel' && (
                  <p className="text-[11px] text-text-muted mt-1">Saisie sur la fiche. Ce n&apos;est pas une vérification officielle.</p>
                )}
              </div>
              {referenceEdition?.issue_date_raw && !referenceEdition?.issue_date && (
                <p className="text-[11px] text-[#854f0b] mb-2">Date d&apos;origine non interprétée : {referenceEdition.issue_date_raw}</p>
              )}
              {referenceEdition?.review_project_date && <Field label="Date de révision prévue" value={formatFrenchDate(referenceEdition.review_project_date)} />}
              {referenceEdition?.cancellation_date_text && <Field label="Annulation" value={referenceEdition.cancellation_date_text} />}
              {(referenceEdition?.replacement_reference || referenceEdition?.replacement_date_text) && (
                <Field label="Remplacement" value={[referenceEdition?.replacement_reference, referenceEdition?.replacement_date_text].filter(Boolean).join(' — ')} />
              )}
              {shownEdition(selected)?.notes && <Field label="Observations" value={shownEdition(selected).notes} />}
              {selected.reference_source && <p className="text-[11px] text-text-muted mb-2">{selected.reference_source}</p>}
              {(selected.revues || []).length > 0 && (
                <div className="mb-2">
                  <span className="text-[10px] text-text-muted">Observations conservées pour revue</span>
                  <ul className="mt-1 flex flex-col gap-1">
                    {selected.revues.map((revue) => (
                      <li key={revue.uid} className="text-[12px]">{revueText(revue) || revue.kind}</li>
                    ))}
                  </ul>
                </div>
              )}
              {(selected.applications || []).length > 0 && (
                <div className="mb-2">
                  <span className="text-[10px] text-text-muted">Essais associés</span>
                  {(selected.applications || []).map((item) => (
                    <div key={item.essai_code} className="mt-2 border-t border-border pt-2">
                      <div className="text-[13px] font-medium">{item.essai_code} — {item.essai_label}</div>
                      <Field label="Méthode" value={item.methode} />
                      <Field label="Procédure" value={item.procedure_state === 'identifiee' ? (item.procedure_ref || 'Identifiée') : 'À créer'} />
                      <div className="mb-1">
                        <span className="text-[10px] text-text-muted">Feuille d&apos;essai</span>
                        {item.feuille_state === 'identifiee' ? (
                          <BlankFeuilleLink code={item.essai_code} label={item.feuille_ref || item.essai_code} className="block text-left text-[13px] font-medium underline underline-offset-2" />
                        ) : (
                          <span className="block text-[13px] font-medium">À identifier / créer</span>
                        )}
                      </div>
                      {item.reference_gap && <p className="text-[12px]">Application technique à vérifier</p>}
                    </div>
                  ))}
                </div>
              )}
              {selectedEdition?.source_file && <Field label="Fichier d'origine" value={selectedEdition.source_file} />}
              {selectedEdition?.source_sheet && <Field label="Feuille" value={selectedEdition.source_sheet} />}
              {selectedEdition?.source_row && <Field label="Ligne" value={selectedEdition.source_row} />}
              {lines.length > 1 && (
                <Field label="Lignes regroupées" value={lines.map((line) => `${line.sheet} ${line.row}`).join(' · ')} />
              )}
              {selectedEdition?.created_at && <Field label="Importé le" value={formatFrenchDate(selectedEdition.created_at)} />}
              {selected.created_at && <Field label="Création du registre" value={formatFrenchDate(selected.created_at)} />}
              {selected.updated_at && <Field label="Dernière modification du registre" value={formatFrenchDate(selected.updated_at)} />}
              {selectedEdition?.updated_at && <Field label="Dernière modification de l'édition" value={formatFrenchDate(selectedEdition.updated_at)} />}
              <p className="text-[11px] text-text-muted">La date de publication reste celle de l&apos;édition. Elle n&apos;est pas remplacée par une date de modification.</p>
            </Fold>
            {formError && !normModal && !editionModal && <p className="text-[12px] text-danger">{formError}</p>}
          </div>
        </div>
      )}

      <Modal open={!!normModal} onClose={() => setNormModal(null)} title={normModal?.uid ? 'Identité de la norme' : 'Nouvelle norme'} size="xl">
        {normModal && (
          <>
            <div className="grid grid-cols-2 gap-3">
              <FormGroup label="Référence principale *">
                <SuggestInput value={normModal.canonical_code} options={known.references} onChange={(event) => setNormModal({ ...normModal, canonical_code: event.target.value })} />
              </FormGroup>
              <FormGroup label="Catégorie">
                <SuggestInput value={normModal.technical_family} options={known.categories} onChange={(event) => setNormModal({ ...normModal, technical_family: event.target.value })} />
              </FormGroup>
              <FormGroup label="Désignation *" full>
                <SuggestInput value={normModal.title} options={known.titles} onChange={(event) => setNormModal({ ...normModal, title: event.target.value })} />
              </FormGroup>
              <FormGroup label="Organisme, si connu">
                <SuggestInput value={normModal.issuer} options={known.issuers} onChange={(event) => setNormModal({ ...normModal, issuer: event.target.value })} placeholder="Non renseigné" />
              </FormGroup>
              <FormGroup label="Liste COBAZ">
                <label className="flex items-center gap-2 text-sm mt-2">
                  <input type="checkbox" checked={Boolean(normModal.cobaz_listed)} onChange={(event) => setNormModal({ ...normModal, cobaz_listed: event.target.checked })} />
                  Présente dans la liste COBAZ
                </label>
              </FormGroup>
              {(!normModal.uid || !hasDepositedPdf(selected)) && (
                <FormGroup label="PDF, si disponible" full>
                  <input type="file" accept="application/pdf,.pdf" className="text-[12px]" onChange={(event) => setNormModal({ ...normModal, deposit_file: event.target.files?.[0] || null })} />
                  {normModal.deposit_file && <span className="text-[11px] text-text-muted">{normModal.deposit_file.name}</span>}
                </FormGroup>
              )}
            </div>
            {formError && <p className="text-[12px] text-danger pt-2">{formError}</p>}
            <div className="flex justify-end gap-2 pt-3">
              <Button onClick={() => setNormModal(null)}>Annuler</Button>
              <Button variant="primary" onClick={submitNorm} disabled={!normModal.canonical_code.trim() || !normModal.title.trim() || saveNorm.isPending}>Enregistrer</Button>
            </div>
          </>
        )}
      </Modal>

      <Modal open={!!editionModal && !!selected} onClose={() => setEditionModal(null)} title={editionModal?.uid ? 'Édition' : 'Nouvelle édition'} size="xl">
        {editionModal && selected && (
          <>
            <div className="grid grid-cols-2 gap-3">
              <FormGroup label="Version / Édition">
                <SuggestInput value={editionModal.version_label} options={known.versions} onChange={(event) => setEditionModal({ ...editionModal, version_label: event.target.value })} placeholder="Laisser vide si inconnue" />
              </FormGroup>
              <FormGroup label="Date de publication">
                <Input type="date" value={editionModal.issue_date || ''} onChange={(event) => setEditionModal({ ...editionModal, issue_date: event.target.value })} />
                {editionModal.issue_date_raw && !editionModal.issue_date && (
                  <span className="text-[11px] text-[#854f0b]">Date d&apos;origine conservée : {editionModal.issue_date_raw}</span>
                )}
              </FormGroup>
              <FormGroup label="Statut déclaré dans le fichier">
                <Select value={editionModal.declared_lifecycle} onChange={(event) => setEditionModal({ ...editionModal, declared_lifecycle: event.target.value })} className="w-full">
                  <option value="">—</option>
                  <option value="publiee">Déclarée publiée</option>
                  <option value="annulee">Annulée</option>
                  <option value="a_confirmer">À préciser</option>
                </Select>
              </FormGroup>
              <FormGroup label="Indice européen">
                <SuggestInput value={editionModal.european_index} options={known.indexes} onChange={(event) => setEditionModal({ ...editionModal, european_index: event.target.value })} />
              </FormGroup>
              <FormGroup label="Indice français">
                <SuggestInput value={editionModal.french_index} options={known.indexes} onChange={(event) => setEditionModal({ ...editionModal, french_index: event.target.value })} />
              </FormGroup>
              <FormGroup label="Classement normatif">
                <SuggestInput value={editionModal.classification_code} options={known.classes} onChange={(event) => setEditionModal({ ...editionModal, classification_code: event.target.value })} />
              </FormGroup>
              <FormGroup label="Classement documentaire">
                <SuggestInput value={editionModal.documentary_class} options={known.documentary} onChange={(event) => setEditionModal({ ...editionModal, documentary_class: event.target.value })} />
              </FormGroup>
              <FormGroup label="Date de révision prévue">
                <Input value={editionModal.review_project_date} onChange={(event) => setEditionModal({ ...editionModal, review_project_date: event.target.value })} placeholder="Texte ou date d'origine" />
              </FormGroup>
              <FormGroup label="Date d'annulation">
                <Input value={editionModal.cancellation_date_text} onChange={(event) => setEditionModal({ ...editionModal, cancellation_date_text: event.target.value })} placeholder="Texte d'origine" />
              </FormGroup>
              <FormGroup label="Référence de remplacement">
                <SuggestInput value={editionModal.replacement_reference} options={known.references} onChange={(event) => setEditionModal({ ...editionModal, replacement_reference: event.target.value })} />
              </FormGroup>
              <FormGroup label="Date de remplacement">
                <Input value={editionModal.replacement_date_text} onChange={(event) => setEditionModal({ ...editionModal, replacement_date_text: event.target.value })} placeholder="Texte d'origine" />
              </FormGroup>
              <FormGroup label="Remplace l'édition">
                <Select value={editionModal.supersedes_edition_id} onChange={(event) => setEditionModal({ ...editionModal, supersedes_edition_id: event.target.value })} className="w-full">
                  <option value="">— aucune —</option>
                  {editions.filter((edition) => edition.uid !== editionModal.uid).map((edition) => (
                    <option key={edition.uid} value={edition.uid}>{publicationDate(edition) || versionText(edition) || `Édition ${edition.uid}`}</option>
                  ))}
                </Select>
              </FormGroup>
              <FormGroup label="Désignation de l'édition" full>
                <SuggestInput value={editionModal.designation} options={known.titles} onChange={(event) => setEditionModal({ ...editionModal, designation: event.target.value })} />
              </FormGroup>
              <FormGroup label="Catégorie d'origine">
                <SuggestInput value={editionModal.category} options={known.categories} onChange={(event) => setEditionModal({ ...editionModal, category: event.target.value })} />
              </FormGroup>
              <FormGroup label="Objet" full>
                <textarea value={editionModal.objet} onChange={(event) => setEditionModal({ ...editionModal, objet: event.target.value })} rows={2} className="w-full px-3 py-2 border border-border rounded text-sm bg-bg outline-none focus:border-nge resize-y" />
              </FormGroup>
              <FormGroup label="Observations" full>
                <textarea value={editionModal.notes} onChange={(event) => setEditionModal({ ...editionModal, notes: event.target.value })} rows={2} className="w-full px-3 py-2 border border-border rounded text-sm bg-bg outline-none focus:border-nge resize-y" />
              </FormGroup>
              {!hasDepositedPdf(selected) && (
                <FormGroup label="PDF de cette édition, si disponible" full>
                  <input type="file" accept="application/pdf,.pdf" className="text-[12px]" onChange={(event) => setEditionModal({ ...editionModal, deposit_file: event.target.files?.[0] || null })} />
                  {editionModal.deposit_file && <span className="text-[11px] text-text-muted">{editionModal.deposit_file.name}</span>}
                </FormGroup>
              )}
              <FormGroup label="Texte d'origine (à jour / remplacement)" full>
                <textarea value={editionModal.replacement_note} onChange={(event) => setEditionModal({ ...editionModal, replacement_note: event.target.value })} rows={2} className="w-full px-3 py-2 border border-border rounded text-sm bg-bg outline-none focus:border-nge resize-y" />
              </FormGroup>
            </div>
            {editionModal.source_sheet && (
              <p className="text-[11px] text-text-muted pt-2">
                Origine conservée : {editionModal.source_file || 'fichier'} · {editionModal.source_sheet} · ligne {editionModal.source_row}. Cette origine n&apos;est pas modifiée.
              </p>
            )}
            <p className="text-[11px] text-text-muted pt-1">Enregistrer cette édition ne modifie pas les autres éditions. Le statut déclaré ne devient pas automatiquement un statut vérifié.</p>
            {formError && <p className="text-[12px] text-danger pt-2">{formError}</p>}
            <div className="flex justify-end gap-2 pt-3">
              <Button onClick={() => setEditionModal(null)}>Annuler</Button>
              <Button variant="primary" onClick={submitEdition} disabled={saveEdition.isPending}>Enregistrer</Button>
            </div>
          </>
        )}
      </Modal>
    </div>
  )
}

export default function NormesReferentiel() {
  const [selectedId, setSelectedId] = useState(null)

  return (
    <NormeFiche
      showList
      normeId={selectedId}
      onOpen={setSelectedId}
      onClose={() => setSelectedId(null)}
    />
  )
}
