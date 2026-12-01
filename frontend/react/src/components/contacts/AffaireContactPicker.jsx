import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import { affairesApi } from '@/services/api'
import {
  AFFAIRE_CONTACT_ROLE_OPTIONS,
  buildAffaireContactDisplayLabel,
  contactPickerPayloadFromContact,
  contactPickerPayloadFromDraft,
} from '@/lib/affaireContacts'

const EMPTY_DRAFT = {
  full_name: '',
  role_label: AFFAIRE_CONTACT_ROLE_OPTIONS[0],
  organisation: '',
  phone: '',
  email: '',
  notes: '',
}

export default function AffaireContactPicker({
  label = 'Contact chantier / accès',
  value = '',
  onChange,
  affaireUid,
  disabled = false,
  notesValue = '',
  onNotesChange,
  accessValue = '',
  onAccessChange,
}) {
  const [query, setQuery] = useState('')
  const [organisation, setOrganisation] = useState('')
  const [directoryOpen, setDirectoryOpen] = useState(false)
  const [showDraft, setShowDraft] = useState(false)
  const [draft, setDraft] = useState(EMPTY_DRAFT)
  const searchText = query.trim()
  const canSearch = Boolean(affaireUid) && directoryOpen && (searchText.length >= 2 || Boolean(organisation))

  const { data: organisations = [] } = useQuery({
    queryKey: ['affaire-contact-organisations', affaireUid],
    queryFn: () => affairesApi.listContactOrganisations(affaireUid),
    enabled: Boolean(affaireUid) && directoryOpen,
    retry: false,
  })

  const { data: contacts = [], isFetching } = useQuery({
    queryKey: ['affaire-contacts-picker', affaireUid, searchText, organisation],
    queryFn: () => affairesApi.listContacts(affaireUid, {
      q: searchText,
      organisation,
    }),
    enabled: canSearch,
    retry: false,
  })

  function applyContact(contact) {
    onChange?.(contactPickerPayloadFromContact(contact))
    setDirectoryOpen(false)
    setQuery('')
  }

  function applyFreeText(nextValue) {
    onChange?.({
      ...contactPickerPayloadFromContact(null),
      prep_contact_chantier: nextValue,
      prep_contact_notes: notesValue || '',
    })
  }

  function applyDraft() {
    if (!draft.full_name.trim() && !draft.phone.trim() && !draft.email.trim()) return
    onChange?.(contactPickerPayloadFromDraft(draft))
    setDraft(EMPTY_DRAFT)
    setShowDraft(false)
  }

  const previewLabel = buildAffaireContactDisplayLabel(draft)
  const directoryHref = affaireUid ? `/contacts?affaire_id=${encodeURIComponent(affaireUid)}` : '/contacts'

  if (!affaireUid) {
    return (
      <div className="flex flex-col gap-2">
        <Input
          value={value}
          onChange={(event) => applyFreeText(event.target.value)}
          placeholder="Nom, téléphone, horaires…"
          disabled={disabled}
        />
        <SiteDetails
          notesValue={notesValue}
          onNotesChange={onNotesChange}
          accessValue={accessValue}
          onAccessChange={onAccessChange}
          disabled={disabled}
        />
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-2">
      <Input
        value={value}
        onChange={(event) => applyFreeText(event.target.value)}
        placeholder={label}
        disabled={disabled}
        aria-label={label}
      />
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="secondary" type="button" disabled={disabled} onClick={() => setDirectoryOpen((current) => !current)}>
          {directoryOpen ? 'Masquer la recherche' : 'Rechercher un contact'}
        </Button>
        <Link to={directoryHref} className="inline-flex items-center rounded border border-border px-2.5 py-1 text-[12px] text-text hover:bg-bg">
          Annuaire complet
        </Link>
        <Button size="sm" variant="secondary" type="button" disabled={disabled} onClick={() => setShowDraft((current) => !current)}>
          {showDraft ? 'Masquer le formulaire' : 'Nouveau contact structuré'}
        </Button>
      </div>

      {directoryOpen ? (
        <div className="flex flex-col gap-2 rounded-lg border border-border bg-bg px-3 py-2">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-[1fr_180px]">
            <Input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Nom, rôle, téléphone, e-mail…"
              disabled={disabled}
            />
            <Select value={organisation} onChange={(event) => setOrganisation(event.target.value)} disabled={disabled}>
              <option value="">Toutes les organisations</option>
              {organisations.map((item) => (
                <option key={item} value={item}>{item}</option>
              ))}
            </Select>
          </div>
          {canSearch ? (
            <div className="flex max-h-40 flex-col gap-1 overflow-y-auto">
              {isFetching ? <p className="text-[12px] text-text-muted">Recherche…</p> : null}
              {!isFetching && contacts.length === 0 ? <p className="text-[12px] text-text-muted">Aucun contact ne correspond.</p> : null}
              {contacts.map((contact) => (
                <button
                  key={contact.id}
                  type="button"
                  disabled={disabled}
                  className="rounded px-2 py-1.5 text-left text-[12px] text-text hover:bg-white disabled:opacity-60"
                  onClick={() => applyContact(contact)}
                >
                  <span className="font-medium">{contact.full_name || 'Sans nom'}</span>
                  <span className="text-text-muted">
                    {[contact.role_label, contact.organisation, contact.phone].filter(Boolean).length
                      ? ` — ${[contact.role_label, contact.organisation, contact.phone].filter(Boolean).join(' · ')}`
                      : ''}
                  </span>
                </button>
              ))}
            </div>
          ) : (
            <p className="text-[12px] text-text-muted">Saisir au moins deux caractères, ou choisir une organisation.</p>
          )}
        </div>
      ) : null}

      {showDraft ? (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <Input
            value={draft.full_name}
            onChange={(event) => setDraft((current) => ({ ...current, full_name: event.target.value }))}
            placeholder="Nom"
            disabled={disabled}
          />
          <Select
            value={draft.role_label}
            onChange={(event) => setDraft((current) => ({ ...current, role_label: event.target.value }))}
            disabled={disabled}
          >
            {AFFAIRE_CONTACT_ROLE_OPTIONS.map((item) => (
              <option key={item} value={item}>{item}</option>
            ))}
          </Select>
          <Input
            value={draft.organisation}
            onChange={(event) => setDraft((current) => ({ ...current, organisation: event.target.value }))}
            placeholder="Entreprise / organisation"
            disabled={disabled}
          />
          <Input
            value={draft.phone}
            onChange={(event) => setDraft((current) => ({ ...current, phone: event.target.value }))}
            placeholder="Téléphone"
            disabled={disabled}
          />
          <Input
            value={draft.email}
            onChange={(event) => setDraft((current) => ({ ...current, email: event.target.value }))}
            placeholder="Email"
            disabled={disabled}
          />
          <Input
            value={draft.notes}
            onChange={(event) => setDraft((current) => ({ ...current, notes: event.target.value }))}
            placeholder="Horaires, consignes…"
            disabled={disabled}
          />
          <div className="rounded-[10px] border border-dashed border-[#cbd5e1] px-3 py-2 text-[11px] text-[#475569] sm:col-span-2">
            Aperçu feuille de mission : {previewLabel || '—'}
          </div>
          <div className="sm:col-span-2">
            <Button size="sm" type="button" onClick={applyDraft} disabled={disabled}>
              Utiliser ce contact
            </Button>
          </div>
        </div>
      ) : null}

      <SiteDetails
        notesValue={notesValue}
        onNotesChange={onNotesChange}
        accessValue={accessValue}
        onAccessChange={onAccessChange}
        disabled={disabled}
      />
    </div>
  )
}

function SiteDetails({ notesValue, onNotesChange, accessValue, onAccessChange, disabled }) {
  if (!onNotesChange && !onAccessChange) return null
  return (
    <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
      {onNotesChange ? (
        <Input
          value={notesValue || ''}
          onChange={(event) => onNotesChange(event.target.value)}
          placeholder="Horaires et consignes"
          disabled={disabled}
          aria-label="Horaires et consignes"
        />
      ) : null}
      {onAccessChange ? (
        <Input
          value={accessValue || ''}
          onChange={(event) => onAccessChange(event.target.value)}
          placeholder="Accès au chantier"
          disabled={disabled}
          aria-label="Accès au chantier"
        />
      ) : null}
    </div>
  )
}
