import { useState } from 'react'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import { SectionCard } from '@/components/layout/FicheLayout'
import { distinctFormulation, documentaryNumber, joinFilled } from '@/lib/ftp/designation'
import { PROVENANCE_LABEL, missingPrompts, siteSuggestion, stamp } from '@/lib/ftp/complement'
import { siteChoiceLabel } from '@/lib/ftp/siteChoices'
import { ftpDocumentApi } from '@/services/api'

const LIST_KEYS = new Set(['fabricants', 'fournisseurs', 'sites', 'laboratoires'])

export default function FtpComplementPanel({ contenu, patch, author, organisations = [], sites = [], embedded = false, readOnly = false, quiet = false }) {
  const complement = contenu?.identification_complementaire || {}
  const family = contenu?.famille?.famille_code || ''
  const prompts = missingPrompts(family, complement).filter((prompt) => !knownAlready(complement, prompt.key))
  const [catalogues, setCatalogues] = useState([])
  const [tools, setTools] = useState(false)
  const knownSites = (complement.sites || []).filter((item) => item.entite_id)

  function write(recipe) {
    patch((current) => {
      const base = current.identification_complementaire || {}
      return { ...current, identification_complementaire: recipe(base) }
    })
  }

  function addList(key, entry) {
    write((base) => ({ ...base, [key]: [...(base[key] || []), entry] }))
  }

  function setValue(key, entry) {
    write((base) => ({ ...base, [key]: entry }))
  }

  async function chooseSite(site) {
    addList('sites', stamp(author, 'referentiel', { valeur: site.nom, entite_id: site.id, type_site: site.type_site }))
    const loaded = await ftpDocumentApi.siteCatalogues(site.id)
    setCatalogues(loaded.catalogues || [])
  }

  function chooseReference(catalogue, reference) {
    setValue('reference_catalogue', stamp(author, 'catalogue', {
      valeur: reference.code,
      reference_id: reference.id,
      entite_id: reference.id,
      source: catalogue.titre,
    }))
  }

  const body = (
    <>
      {quiet ? null : <p className="mb-2 text-xs text-text-muted">Les informations déjà connues ne sont pas redemandées. Le laboratoire vient de la FTP et n’est pas déduit de la centrale. L’exploitant n’est pas déclaré fabricant ou fournisseur sans indication du document.</p>}
      <KnownLines title="Fabricants extraits ou retenus" items={complement.fabricants} />
      <KnownLines title="Fournisseurs" items={complement.fournisseurs} />
      <KnownLines title="Sites" items={complement.sites} />
      <KnownLines title="Laboratoires identifiés dans la FTP" items={complement.laboratoires} />
      {quiet || !distinctFormulation(complement.formulation?.valeur, complement.code_production?.valeur, complement.reference_catalogue?.valeur, contenu?.produit?.nom) ? null : <KnownValue label="Formulation" entry={complement.formulation} />}
      {quiet ? null : <KnownValue label="Désignation commerciale" entry={complement.designation_commerciale} />}
      {quiet ? null : <KnownValue label="Code de production" entry={complement.code_production} />}
      {quiet ? null : <KnownValue label="Référence de catalogue" entry={complement.reference_catalogue} />}
      {readOnly || !tools ? null : prompts.map((prompt) => (
        <Prompt
          key={prompt.key}
          prompt={prompt}
          family={family}
          author={author}
          organisations={organisations}
          sites={sites}
          onList={addList}
          onValue={setValue}
          onSite={chooseSite}
        />
      ))}
      {readOnly ? null : <div className="mt-2"><Button size="sm" onClick={() => setTools((value) => !value)}>{tools ? 'Masquer les outils' : 'Compléter ou corriger'}</Button></div>}
      {!readOnly && tools && (complement.fabricants || []).length ? <ExtraList label="Ajouter un autre fabricant" kind="organisation" role="fabricant" organisations={organisations} author={author} onAdd={(entry) => addList('fabricants', entry)} /> : null}
      {!readOnly && tools && (complement.fournisseurs || []).length ? <ExtraList label="Ajouter un autre fournisseur" kind="organisation" role="fournisseur" organisations={organisations} author={author} onAdd={(entry) => addList('fournisseurs', entry)} /> : null}
      {!readOnly && tools && (complement.sites || []).length ? <ExtraList label="Ajouter un autre site" kind="site" sites={sites} author={author} onAdd={(entry) => addList('sites', entry)} onSite={chooseSite} /> : null}
      {knownSites.length && catalogues.length ? (
        <div className="mt-3">
          <p className="text-xs text-text-muted">Catalogues du site sélectionné</p>
          {catalogues.map((catalogue) => (
            <div key={catalogue.id} className="mt-1">
              <p className="text-sm">{catalogue.titre}{catalogue.disponible ? '' : ' · non confirmé comme disponible'}</p>
              {(catalogue.references || []).map((reference) => (
                <button key={reference.id} type="button" className="block text-left text-sm text-nge" onClick={() => chooseReference(catalogue, reference)}>
                  {joinFilled([reference.code, reference.appellation_francaise || 'sans appellation', documentaryNumber(reference.identifiant), reference.version_id ? '' : 'formule cataloguée'])}
                </button>
              ))}
            </div>
          ))}
        </div>
      ) : null}
    </>
  )
  if (embedded) return body
  return <SectionCard title="Organisations et provenance">{body}</SectionCard>
}

function knownAlready(complement, key) {
  if (key === 'laboratoires') return (complement.laboratoires || []).some((item) => item.valeur)
  return false
}

function KnownLines({ title, items = [] }) {
  if (!items.length) return null
  return (
    <div className="mb-2">
      <p className="text-xs text-text-muted">{title}</p>
      {items.map((item, index) => (
        <p key={`${item.valeur}-${index}`} className="text-sm">{item.valeur} · {PROVENANCE_LABEL[item.provenance] || item.provenance}</p>
      ))}
    </div>
  )
}

function KnownValue({ label, entry }) {
  if (!entry) return null
  return <p className="text-sm">{label} : {entry.valeur || '—'} · {PROVENANCE_LABEL[entry.provenance] || entry.provenance}</p>
}

function Prompt({ prompt, family, author, organisations, sites, onList, onValue, onSite }) {
  if (prompt.kind === 'value') {
    return (
      <ValuePrompt label={prompt.label} onChange={(entry) => onValue(prompt.key, entry)} author={author} />
    )
  }
  if (prompt.kind === 'laboratory') {
    return <LaboratoryPrompt author={author} onAdd={(entry) => onList('laboratoires', entry)} />
  }
  return (
    <ExtraList
      label={prompt.label}
      kind={prompt.kind === 'site' ? 'site' : 'organisation'}
      role={prompt.key === 'fournisseurs' ? 'fournisseur' : 'fabricant'}
      typeSite={siteSuggestion(family).type}
      organisations={organisations}
      sites={sites}
      author={author}
      onAdd={(entry) => onList(prompt.key, entry)}
      onSite={onSite}
      onSkip={(provenance) => onList(prompt.key, stamp(author, provenance, { valeur: '' }))}
    />
  )
}

function ExtraList({ label, kind, role, typeSite, organisations = [], sites = [], author, onAdd, onSite, onSkip }) {
  const [name, setName] = useState('')
  const [choice, setChoice] = useState('')
  const options = kind === 'site' ? sites : organisations.filter((item) => !role || item.roles?.includes(role) || true)
  return (
    <div className="mt-2 grid gap-2 md:grid-cols-[1fr_auto_auto]">
      <Select aria-label={label} value={choice} onChange={(event) => setChoice(event.target.value)}>
        <option value="">{label}</option>
        {options.map((item) => <option key={item.id} value={item.id}>{kind === 'site' ? siteChoiceLabel(item) : (item.libelle || item.nom)}</option>)}
      </Select>
      <Button size="sm" onClick={() => {
        const selected = options.find((item) => String(item.id) === choice)
        if (!selected) return
        if (kind === 'site' && onSite) onSite(selected)
        else onAdd(stamp(author, 'referentiel', { valeur: selected.nom, entite_id: selected.id, role }))
      }}>Retenir</Button>
      <Button size="sm" onClick={async () => {
        if (!name.trim()) return
        if (kind === 'site') {
          const created = await ftpDocumentApi.createSite({ nom: name.trim(), type_site: typeSite || 'autre' })
          if (onSite) onSite(created)
          else onAdd(stamp(author, 'manuelle', { valeur: created.nom, entite_id: created.id }))
        } else {
          const created = await ftpDocumentApi.createOrganisation({ nom: name.trim(), role })
          onAdd(stamp(author, 'manuelle', { valeur: created.nom, entite_id: created.id, role }))
        }
        setName('')
      }}>Créer</Button>
      <Input aria-label={`Nouveau ${label}`} value={name} placeholder={`Créer : ${label}`} onChange={(event) => setName(event.target.value)} />
      {onSkip ? <Button size="sm" onClick={() => onSkip('inconnue')}>Non connue</Button> : null}
      {onSkip ? <Button size="sm" onClick={() => onSkip('non_applicable')}>Non applicable</Button> : null}
    </div>
  )
}

function ValuePrompt({ label, author, onChange }) {
  const [value, setValue] = useState('')
  return (
    <div className="mt-2 flex flex-wrap items-center gap-2">
      <Input aria-label={label} value={value} placeholder={label} onChange={(event) => setValue(event.target.value)} />
      <Button size="sm" onClick={() => value.trim() && onChange(stamp(author, 'manuelle', { valeur: value.trim() }))}>Retenir</Button>
      <Button size="sm" onClick={() => onChange(stamp(author, 'inconnue', { valeur: '' }))}>Non connue</Button>
      <Button size="sm" onClick={() => onChange(stamp(author, 'non_applicable', { valeur: '' }))}>Non applicable</Button>
    </div>
  )
}

function LaboratoryPrompt({ author, onAdd }) {
  const [name, setName] = useState('')
  return (
    <div className="mt-2 flex flex-wrap items-center gap-2">
      <Input aria-label="Laboratoire intervenant" value={name} placeholder="Laboratoire intervenant" onChange={(event) => setName(event.target.value)} />
      <Button size="sm" onClick={async () => {
        if (!name.trim()) return
        const created = await ftpDocumentApi.createLaboratory({ nom: name.trim() })
        onAdd(stamp(author, 'manuelle', {
          valeur: created.nom,
          laboratoire_externe_id: created.id,
          role: 'laboratoire_essais',
          source: 'ftp',
        }))
        setName('')
      }}>Créer le laboratoire externe</Button>
      <Button size="sm" onClick={() => onAdd(stamp(author, 'inconnue', { valeur: '' }))}>Non connu</Button>
      <Button size="sm" onClick={() => onAdd(stamp(author, 'non_applicable', { valeur: '' }))}>Non applicable</Button>
    </div>
  )
}
