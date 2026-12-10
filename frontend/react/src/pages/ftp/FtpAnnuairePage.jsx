import { useEffect, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import Modal from '@/components/ui/Modal'
import CatalogueImportPanel from '@/components/ftp/CatalogueImportPanel'
import CatalogueReferences from '@/components/ftp/CatalogueReferences'
import { catalogueCounters } from '@/lib/ftp/catalogueColumns'
import { FicheMain, FichePageShell, FicheTopbar, SectionCard } from '@/components/layout/FicheLayout'
import RaLabLoader from '@/components/common/RaLabLoader'
import { organisationLabel } from '@/lib/ftp/organisationLabel'
import { compatibleSite, siteChoiceLabel, siteSearch, sitesForOrganisation } from '@/lib/ftp/siteChoices'
import { ftpDocumentApi } from '@/services/api'

const SITE_LABELS = {
  centrale_enrobage: "Centrale d'enrobage",
  centrale_beton: 'Centrale à béton',
  carriere: 'Carrière',
  usine: 'Usine',
  recyclage: 'Installation de recyclage',
  autre: 'Autre installation',
}

const ROLE_LABELS = {
  exploitant: 'Exploitant',
  fournisseur: 'Fournisseur',
  distributeur: 'Distributeur',
  rattachement: 'Rattachement',
  fabricant: 'Fabricant',
  producteur: 'Producteur',
  emetteur: 'Émetteur',
}

const FACT_LABELS = {
  constructeur: 'Constructeur',
  type_installation: "Type d'installation",
  mise_en_service: 'Mise en service',
  capacite: 'Capacité',
}

const NATURES = [
  ['manuel_maitrise', 'Manuel de maîtrise de la production'],
  ['manuel_enrobes', 'Manuel de production des enrobés'],
  ['certificat_ce', 'Certificat CE'],
  ['certificat_aqp', 'Certificat AQP'],
  ['declaration_performances', 'Déclaration de performances'],
  ['plan_controle', 'Plan de contrôle'],
  ['liste_fournisseurs', 'Liste des fournisseurs'],
  ['catalogue_production', 'Catalogue de production'],
  ['technique', 'Document technique'],
  ['autre', 'Autre justificatif'],
]

const PROVENANCE = {
  documentaire: 'Information documentaire',
  verifiee: 'Information vérifiée',
}

const HIDDEN_FACTS = new Set(['telephone', 'courriel'])

export function FtpOrganisationPage() {
  return <AnnuaireFiche load={ftpDocumentApi.organisation} title="Organisation" render={(item, reload, report) => <OrganisationBody item={item} reload={reload} report={report} />} />
}

export function FtpSitePage() {
  return <AnnuaireFiche load={ftpDocumentApi.site} title="Site de production" render={(item, reload, report) => <SiteBody item={item} reload={reload} report={report} />} />
}

function catalogueOrigin(params) {
  if (params.get('origine') === 'site' && params.get('site')) {
    return { href: `/ftp/sites/${params.get('site')}`, label: 'Site de production' }
  }
  return { href: '/ftp?vue=catalogues', label: 'Catalogues' }
}

export function FtpCataloguePage() {
  return <AnnuaireFiche load={ftpDocumentApi.catalogue} title="Catalogue de production" origin={catalogueOrigin} render={(item, reload, report) => <CatalogueBody item={item} reload={reload} report={report} />} />
}

function heading(item) {
  if (item.titre) return item.titre
  if (item.type_site) return item.nom
  return organisationLabel(item) || item.nom
}

function AnnuaireFiche({ load, title, render, origin }) {
  const { id } = useParams()
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const back = origin ? origin(searchParams) : { href: '/ftp', label: 'Référentiel FTP' }
  const [item, setItem] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let cancelled = false
    load(id).then((loaded) => { if (!cancelled) setItem(loaded) }).catch((reason) => { if (!cancelled) setError(reason?.message || 'Fiche indisponible.') })
    return () => { cancelled = true }
  }, [id, load])
  if (!item) {
    return (
      <FichePageShell>
        <FicheTopbar eyebrow="Référentiels techniques" title={title} backLabel={back.label} onBack={() => navigate(back.href)} />
        <FicheMain>{error ? <p className="text-sm text-red-700">{error}</p> : <div className="relative min-h-[50vh]"><RaLabLoader open blocking message="Ouverture de la fiche." /></div>}</FicheMain>
      </FichePageShell>
    )
  }
  return (
    <FichePageShell>
      <FicheTopbar eyebrow="Référentiels techniques" title={heading(item)} subtitle={item.type_site ? SITE_LABELS[item.type_site] : item.indice || ''} backLabel={back.label} onBack={() => navigate(back.href)} />
      <FicheMain>
        {error ? <p className="text-sm text-red-700">{error}</p> : null}
        {render(item, (loaded) => setItem(loaded), (message) => setError(message || ''))}
      </FicheMain>
    </FichePageShell>
  )
}

function useEditor(item, reload, report) {
  const [editing, setEditing] = useState(false)
  async function commit(action) {
    report('')
    try {
      const loaded = await action()
      if (loaded) reload(loaded)
      return loaded
    } catch (reason) {
      report(reason?.message || 'Enregistrement impossible.')
      return null
    }
  }
  return { editing, setEditing, commit, item }
}

function EditSwitch({ editing, onClick }) {
  return <Button size="sm" type="button" onClick={onClick}>{editing ? 'Terminer' : 'Modifier'}</Button>
}

function OrganisationBody({ item, reload, report = () => {} }) {
  const navigate = useNavigate()
  const { editing, setEditing, commit } = useEditor(item, reload, report)
  const [form, setForm] = useState(null)
  const [contact, setContact] = useState({ nom: '', fonction: '', telephone: '', courriel: '' })
  const [role, setRole] = useState('exploitant')
  const [nature, setNature] = useState('autre')
  function openEdit() {
    setForm({
      sigle: item.sigle || '',
      raison_sociale: item.raison_sociale || '',
      nom_commercial: item.nom_commercial || '',
      code: item.code || '',
      adresse: item.adresse || '',
      telephone: item.telephone || '',
      courriel: item.courriel || '',
      actif: item.actif !== false,
    })
    setEditing(true)
  }
  return (
    <>
      <div className="flex justify-end"><EditSwitch editing={editing} onClick={() => (editing ? setEditing(false) : openEdit())} /></div>
      <div className="grid items-start gap-3 lg:grid-cols-2">
        <SectionCard title="Identification">
          {editing && form ? (
            <form className="grid gap-2" onSubmit={(event) => {
              event.preventDefault()
              commit(() => ftpDocumentApi.updateOrganisation(item.id, form))
            }}>
              <Input aria-label="Sigle" value={form.sigle} placeholder="Sigle" onChange={(event) => setForm({ ...form, sigle: event.target.value })} />
              <Input aria-label="Raison sociale" value={form.raison_sociale} placeholder="Raison sociale" onChange={(event) => setForm({ ...form, raison_sociale: event.target.value })} />
              <Input aria-label="Nom commercial" value={form.nom_commercial} placeholder="Nom commercial" onChange={(event) => setForm({ ...form, nom_commercial: event.target.value })} />
              <Input aria-label="Code" value={form.code} placeholder="Code" onChange={(event) => setForm({ ...form, code: event.target.value })} />
              <Input aria-label="Adresse" value={form.adresse} placeholder="Adresse" onChange={(event) => setForm({ ...form, adresse: event.target.value })} />
              <Input aria-label="Téléphone" value={form.telephone} placeholder="Téléphone" onChange={(event) => setForm({ ...form, telephone: event.target.value })} />
              <Input aria-label="Courriel" value={form.courriel} placeholder="Courriel" onChange={(event) => setForm({ ...form, courriel: event.target.value })} />
              <Select aria-label="Statut de l'organisation" value={form.actif ? 'actif' : 'inactif'} onChange={(event) => setForm({ ...form, actif: event.target.value === 'actif' })}>
                <option value="actif">Actif</option>
                <option value="inactif">Inactif</option>
              </Select>
              <Button size="sm" type="submit">Enregistrer l'identification</Button>
            </form>
          ) : (
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div><dt className="text-xs text-text-muted">Sigle</dt><dd>{item.sigle || '—'}</dd></div>
              <div><dt className="text-xs text-text-muted">Raison sociale</dt><dd>{item.raison_sociale || '—'}</dd></div>
              <div><dt className="text-xs text-text-muted">Nom commercial</dt><dd>{item.nom_commercial || '—'}</dd></div>
              <div><dt className="text-xs text-text-muted">Code</dt><dd>{item.code || '—'}</dd></div>
              <div><dt className="text-xs text-text-muted">Adresse</dt><dd>{item.adresse || '—'}</dd></div>
              <div><dt className="text-xs text-text-muted">Coordonnées</dt><dd>{[item.telephone, item.courriel].filter(Boolean).join(' · ') || '—'}</dd></div>
              <div><dt className="text-xs text-text-muted">Rôles</dt><dd>{item.roles?.map((entry) => ROLE_LABELS[entry] || entry).join(', ') || '—'}</dd></div>
              <div><dt className="text-xs text-text-muted">Statut</dt><dd>{item.actif ? 'Actif' : 'Inactif'}</dd></div>
            </dl>
          )}
        </SectionCard>
        <SectionCard title="Sites associés">
          {item.sites?.map((site) => (
            <button key={`${site.id}-${site.role}`} type="button" className="block text-sm text-nge" onClick={() => navigate(`/ftp/sites/${site.id}`)}>{site.nom} · {ROLE_LABELS[site.role] || site.role}</button>
          ))}
          {!item.sites?.length ? <p className="text-sm text-text-muted">Aucun site associé.</p> : null}
          {editing ? (
            <form className="mt-2 flex flex-wrap gap-2" onSubmit={(event) => {
              event.preventDefault()
              commit(() => ftpDocumentApi.updateOrganisation(item.id, { role }))
            }}>
              <Select aria-label="Rôle à ajouter" value={role} onChange={(event) => setRole(event.target.value)}>
                {Object.entries(ROLE_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </Select>
              <Button size="sm" type="submit">Ajouter le rôle</Button>
            </form>
          ) : null}
        </SectionCard>
        <SectionCard title="Contacts">
          {item.contacts?.map((entry) => <p key={entry.id} className="text-sm">{entry.nom}{entry.fonction ? ` · ${entry.fonction}` : ''}{[entry.telephone, entry.courriel].filter(Boolean).length ? ` · ${[entry.telephone, entry.courriel].filter(Boolean).join(' · ')}` : ''}</p>)}
          {!item.contacts?.length ? <p className="text-sm text-text-muted">Aucun contact.</p> : null}
          {editing ? (
            <form className="mt-2 grid gap-2" onSubmit={(event) => {
              event.preventDefault()
              commit(async () => {
                const loaded = await ftpDocumentApi.addContact(item.id, contact)
                setContact({ nom: '', fonction: '', telephone: '', courriel: '' })
                return loaded
              })
            }}>
              <Input aria-label="Nom du contact" value={contact.nom} placeholder="Nom" onChange={(event) => setContact({ ...contact, nom: event.target.value })} />
              <Input aria-label="Fonction du contact" value={contact.fonction} placeholder="Fonction" onChange={(event) => setContact({ ...contact, fonction: event.target.value })} />
              <Button size="sm" type="submit" disabled={!contact.nom.trim()}>Ajouter le contact</Button>
            </form>
          ) : null}
        </SectionCard>
        <div className="lg:col-span-2">
          <DocumentActions kind="organisations" ownerId={item.id} items={item.documents} editing={editing} nature={nature} setNature={setNature} commit={commit} reloadTarget={() => ftpDocumentApi.organisation(item.id)} />
        </div>
      </div>
      <History items={item.historique} />
    </>
  )
}

function SiteBody({ item, reload, report = () => {} }) {
  const navigate = useNavigate()
  const { editing, setEditing, commit } = useEditor(item, reload, report)
  const [form, setForm] = useState(null)
  const [organisations, setOrganisations] = useState([])
  const [products, setProducts] = useState([])
  const [organisationId, setOrganisationId] = useState('')
  const [role, setRole] = useState('exploitant')
  const [supplierId, setSupplierId] = useState('')
  const [fact, setFact] = useState({ code: '', valeur: '', unite: '', portee: 'verifiee' })
  const [catalogue, setCatalogue] = useState({ titre: '', indice: '', date_edition: '' })
  const [manualOpen, setManualOpen] = useState(false)
  const [importOpen, setImportOpen] = useState(false)
  const [productId, setProductId] = useState('')
  const [nature, setNature] = useState('autre')
  useEffect(() => {
    if (!editing) return
    ftpDocumentApi.directory().then((loaded) => setOrganisations(loaded.organisations || []))
    ftpDocumentApi.products().then((loaded) => setProducts(loaded.produits || []))
  }, [editing])
  const characteristics = (item.informations || []).filter((entry) => !String(entry.code).startsWith('laboratoire_') && !HIDDEN_FACTS.has(entry.code))
  const others = (item.organisations || []).filter((entry) => entry.role !== 'fournisseur')
  const suppliers = (item.organisations || []).filter((entry) => entry.role === 'fournisseur')
  function openEdit() {
    setForm({
      nom: item.nom || '',
      type_site: item.type_site || 'autre',
      adresse: item.adresse || '',
      localisation: item.localisation || '',
      telephone: item.telephone || '',
      courriel: item.courriel || '',
      actif: item.actif !== false,
    })
    setEditing(true)
  }
  return (
    <>
      <div className="flex justify-end"><EditSwitch editing={editing} onClick={() => (editing ? setEditing(false) : openEdit())} /></div>
      <div className="grid items-start gap-3 lg:grid-cols-2">
        <SectionCard title="Identification">
          {editing && form ? (
            <form className="grid gap-2" onSubmit={(event) => {
              event.preventDefault()
              commit(() => ftpDocumentApi.updateSite(item.id, form))
            }}>
              <Input aria-label="Nom du site" value={form.nom} onChange={(event) => setForm({ ...form, nom: event.target.value })} />
              <Select aria-label="Type de site" value={form.type_site} onChange={(event) => setForm({ ...form, type_site: event.target.value })}>
                {Object.entries(SITE_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </Select>
              <Input aria-label="Adresse" value={form.adresse} placeholder="Adresse" onChange={(event) => setForm({ ...form, adresse: event.target.value })} />
              <Input aria-label="Localisation" value={form.localisation} placeholder="Localisation" onChange={(event) => setForm({ ...form, localisation: event.target.value })} />
              <Input aria-label="Téléphone" value={form.telephone} placeholder="Téléphone" onChange={(event) => setForm({ ...form, telephone: event.target.value })} />
              <Input aria-label="Courriel" value={form.courriel} placeholder="Courriel" onChange={(event) => setForm({ ...form, courriel: event.target.value })} />
              <Select aria-label="Statut du site" value={form.actif ? 'actif' : 'inactif'} onChange={(event) => setForm({ ...form, actif: event.target.value === 'actif' })}>
                <option value="actif">Actif</option>
                <option value="inactif">Inactif</option>
              </Select>
              <Button size="sm" type="submit">Enregistrer l'identification</Button>
            </form>
          ) : (
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div><dt className="text-xs text-text-muted">Type</dt><dd>{SITE_LABELS[item.type_site] || item.type_site}</dd></div>
              <div><dt className="text-xs text-text-muted">Adresse</dt><dd>{item.adresse || '—'}</dd></div>
              <div><dt className="text-xs text-text-muted">Localisation</dt><dd>{item.localisation || '—'}</dd></div>
              <div><dt className="text-xs text-text-muted">Coordonnées</dt><dd>{[item.telephone, item.courriel].filter(Boolean).join(' · ') || '—'}</dd></div>
              <div><dt className="text-xs text-text-muted">Statut</dt><dd>{item.actif ? 'Actif' : 'Inactif'}</dd></div>
            </dl>
          )}
        </SectionCard>
        <SectionCard title="Organisations associées">
          {others.map((entry) => (
            <div key={`${entry.id}-${entry.role}`} className="mb-1 flex flex-wrap items-center gap-2">
              <button type="button" className="text-sm text-nge" onClick={() => navigate(`/ftp/organisations/${entry.id}`)}>{entry.libelle || organisationLabel(entry)}</button>
              <span className="text-xs text-text-muted">{ROLE_LABELS[entry.role] || entry.role}</span>
              {editing ? (
                <>
                  <Select aria-label={`Rôle de ${entry.libelle || entry.nom}`} value={entry.role} onChange={(event) => commit(() => ftpDocumentApi.changeSiteOrganisation(item.id, { organisation_id: entry.id, role: event.target.value, ancien_role: entry.role }))}>
                    {Object.entries(ROLE_LABELS).filter(([value]) => ['exploitant', 'fournisseur', 'distributeur', 'rattachement'].includes(value)).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                  </Select>
                  <Button size="sm" type="button" onClick={() => commit(() => ftpDocumentApi.removeSiteOrganisation(item.id, { organisation_id: entry.id, role: entry.role }))}>Retirer</Button>
                </>
              ) : null}
            </div>
          ))}
          {!others.length ? <p className="text-sm text-text-muted">Aucune organisation renseignée.</p> : null}
          {editing ? (
            <form className="mt-2 flex flex-wrap gap-2" onSubmit={(event) => {
              event.preventDefault()
              commit(() => ftpDocumentApi.addSiteOrganisation(item.id, { organisation_id: Number(organisationId), role }))
            }}>
              <Select aria-label="Organisation à associer" value={organisationId} onChange={(event) => setOrganisationId(event.target.value)}>
                <option value="">Organisation</option>
                {organisations.map((entry) => <option key={entry.id} value={entry.id}>{organisationLabel(entry)}</option>)}
              </Select>
              <Select aria-label="Rôle sur le site" value={role} onChange={(event) => setRole(event.target.value)}>
                {Object.entries(ROLE_LABELS).filter(([value]) => ['exploitant', 'fournisseur', 'distributeur', 'rattachement'].includes(value)).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </Select>
              <Button size="sm" type="submit" disabled={!organisationId}>Associer</Button>
            </form>
          ) : null}
        </SectionCard>
        <SectionCard title="Caractéristiques de l'installation">
          {characteristics.map((entry) => (
            <Characteristic key={entry.id} entry={entry} editing={editing} onSave={(body) => commit(() => ftpDocumentApi.updateSiteInformation(item.id, entry.id, body))} />
          ))}
          {!characteristics.length ? <p className="text-sm text-text-muted">Aucune caractéristique enregistrée pour ce type de site.</p> : null}
          {editing ? (
            <form className="mt-2 grid gap-2 md:grid-cols-4" onSubmit={(event) => {
              event.preventDefault()
              commit(async () => {
                const loaded = await ftpDocumentApi.addSiteInformation(item.id, fact)
                setFact({ code: '', valeur: '', unite: '', portee: 'verifiee' })
                return loaded
              })
            }}>
              <Input aria-label="Code de caractéristique" value={fact.code} placeholder="Code" onChange={(event) => setFact({ ...fact, code: event.target.value })} />
              <Input aria-label="Valeur de caractéristique" value={fact.valeur} placeholder="Valeur" onChange={(event) => setFact({ ...fact, valeur: event.target.value })} />
              <Input aria-label="Unité" value={fact.unite} placeholder="Unité" onChange={(event) => setFact({ ...fact, unite: event.target.value })} />
              <Button size="sm" type="submit" disabled={!fact.code.trim() || !fact.valeur.trim()}>Ajouter</Button>
            </form>
          ) : null}
        </SectionCard>
        <SectionCard title="Fournisseurs du site">
          <p className="mb-2 text-xs text-text-muted">Ces fournisseurs restent attachés au site. Ils ne sont pas recopiés sur les FTP.</p>
          {suppliers.map((entry) => (
            <div key={`${entry.id}-${entry.role}`} className="mb-1 flex flex-wrap items-center gap-2">
              <button type="button" className="text-sm text-nge" onClick={() => navigate(`/ftp/organisations/${entry.id}`)}>{entry.libelle || organisationLabel(entry)}</button>
              {editing ? <Button size="sm" type="button" onClick={() => commit(() => ftpDocumentApi.removeSiteOrganisation(item.id, { organisation_id: entry.id, role: 'fournisseur' }))}>Retirer</Button> : null}
            </div>
          ))}
          {!suppliers.length ? <p className="text-sm text-text-muted">Aucun fournisseur de site.</p> : null}
          {editing ? (
            <form className="mt-2 flex flex-wrap gap-2" onSubmit={(event) => {
              event.preventDefault()
              commit(() => ftpDocumentApi.addSiteOrganisation(item.id, { organisation_id: Number(supplierId), role: 'fournisseur' }))
            }}>
              <Select aria-label="Fournisseur du site" value={supplierId} onChange={(event) => setSupplierId(event.target.value)}>
                <option value="">Organisation</option>
                {organisations.map((entry) => <option key={entry.id} value={entry.id}>{organisationLabel(entry)}</option>)}
              </Select>
              <Button size="sm" type="submit" disabled={!supplierId}>Ajouter le fournisseur</Button>
            </form>
          ) : null}
        </SectionCard>
        <SectionCard title="Catalogues de production">
          {item.catalogues?.map((entry) => (
            <button key={entry.id} type="button" className="block text-sm text-nge" onClick={() => navigate(`/ftp/catalogues/${entry.id}?origine=site&site=${item.id}`)}>{entry.titre}{entry.organisation ? ` · ${entry.organisation}` : ''}</button>
          ))}
          {!item.catalogues?.length ? <p className="text-sm text-text-muted">Aucun catalogue de production.</p> : null}
          <div className="mt-2 flex flex-wrap gap-2">
            <Button size="sm" type="button" onClick={() => setManualOpen((open) => !open)}>Nouveau catalogue</Button>
            <Button size="sm" type="button" onClick={() => setImportOpen(true)}>Importer un catalogue</Button>
          </div>
          {manualOpen ? (
            <form className="mt-2 grid gap-2" onSubmit={(event) => {
              event.preventDefault()
              commit(async () => {
                const created = await ftpDocumentApi.createCatalogue({ ...catalogue, sites: [item.id], statut: 'brouillon', disponible: false })
                setCatalogue({ titre: '', indice: '', date_edition: '' })
                navigate(`/ftp/catalogues/${created.id}?origine=site&site=${item.id}`)
                return null
              })
            }}>
              <Input aria-label="Titre du catalogue" value={catalogue.titre} placeholder="Titre du catalogue" onChange={(event) => setCatalogue({ ...catalogue, titre: event.target.value })} />
              <Input aria-label="Indice du catalogue" value={catalogue.indice} placeholder="Indice, facultatif" onChange={(event) => setCatalogue({ ...catalogue, indice: event.target.value })} />
              <Input aria-label="Date d'édition" type="date" value={catalogue.date_edition} onChange={(event) => setCatalogue({ ...catalogue, date_edition: event.target.value })} />
              <div className="flex gap-2">
                <Button size="sm" type="submit" disabled={!catalogue.titre.trim()}>Créer le catalogue</Button>
                <Button size="sm" type="button" onClick={() => setManualOpen(false)}>Annuler</Button>
              </div>
            </form>
          ) : null}
          <Modal open={importOpen} onClose={() => setImportOpen(false)} title="Importer un catalogue" size="4xl">
            <CatalogueImportPanel
              siteContexte={{ id: item.id, nom: item.nom }}
              onCancel={() => setImportOpen(false)}
              onImported={(saved) => navigate(`/ftp/catalogues/${saved.id}?origine=site&site=${item.id}`)}
              report={report}
            />
          </Modal>
        </SectionCard>
        <SectionCard title="Produits et formulations">
          {item.produits?.map((product) => (
            <button key={product.id} type="button" className="block text-sm text-nge" onClick={() => navigate(`/ftp/produits/${product.id}`)}>{product.nom}</button>
          ))}
          {item.formulations?.map((formulation) => (
            <p key={formulation.id} className="text-sm">{formulation.nom} · {formulation.produit}</p>
          ))}
          {!item.produits?.length && !item.formulations?.length ? <p className="text-sm text-text-muted">Aucune FTP ni formulation associée.</p> : null}
          {editing ? (
            <form className="mt-2 flex flex-wrap gap-2" onSubmit={(event) => {
              event.preventDefault()
              commit(() => ftpDocumentApi.linkSiteProduct(item.id, { produit_id: Number(productId) }))
            }}>
              <Select aria-label="FTP à associer" value={productId} onChange={(event) => setProductId(event.target.value)}>
                <option value="">FTP publiée</option>
                {products.map((product) => <option key={product.id} value={product.id}>{product.nom}</option>)}
              </Select>
              <Button size="sm" type="submit" disabled={!productId}>Associer une FTP</Button>
            </form>
          ) : null}
        </SectionCard>
        <div className="lg:col-span-2">
          <DocumentActions
            kind="sites"
            ownerId={item.id}
            items={item.documents}
            documentary={(item.informations || []).filter((entry) => String(entry.code).startsWith('laboratoire_'))}
            editing={editing}
            nature={nature}
            setNature={setNature}
            commit={commit}
            reloadTarget={() => ftpDocumentApi.site(item.id)}
          />
        </div>
      </div>
      <History items={item.historique} />
    </>
  )
}

function Characteristic({ entry, editing, onSave }) {
  const [valeur, setValeur] = useState(entry.valeur || '')
  const [unite, setUnite] = useState(entry.unite || '')
  const label = FACT_LABELS[entry.code] || entry.code
  if (!editing) {
    return (
      <p className="text-sm">{label} · {entry.valeur} {entry.unite} · {PROVENANCE[entry.portee] || entry.portee}{entry.source_date ? ` · ${entry.source_titre} · ${entry.source_date}` : ''}</p>
    )
  }
  return (
    <form className="mb-2 flex flex-wrap gap-2" onSubmit={(event) => { event.preventDefault(); onSave({ valeur, unite, portee: entry.portee }) }}>
      <span className="self-center text-sm">{label}</span>
      <Input aria-label={`Valeur ${label}`} value={valeur} onChange={(event) => setValeur(event.target.value)} />
      <Input aria-label={`Unité ${label}`} value={unite} onChange={(event) => setUnite(event.target.value)} />
      <Button size="sm" type="submit">Enregistrer</Button>
    </form>
  )
}

function CatalogueBody({ item, reload, report = () => {} }) {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const origin = catalogueOrigin(searchParams)
  const { editing, setEditing, commit } = useEditor(item, reload, report)
  const [form, setForm] = useState(null)
  const [sites, setSites] = useState([])
  const [linkSite, setLinkSite] = useState('')
  const [siteQuery, setSiteQuery] = useState('')
  const [nature, setNature] = useState('catalogue_production')
  const counters = catalogueCounters(item.references || [])
  useEffect(() => {
    if (!editing) return
    ftpDocumentApi.directory().then((loaded) => setSites(loaded.sites || []))
  }, [editing])
  useEffect(() => {
    setLinkSite((current) => compatibleSite(current, sites, item.organisation_id))
  }, [item.organisation_id, sites])
  function openEdit() {
    setForm({
      titre: item.titre || '',
      indice: item.indice || '',
      date_edition: item.date_edition || '',
      statut: item.statut || 'brouillon',
      disponible: Boolean(item.disponible),
    })
    setEditing(true)
  }
  async function originalBlob() {
    const revision = item.documents?.[0]
    if (!revision) return null
    return { blob: await ftpDocumentApi.original(revision.revision_id), name: revision.nom_original || item.titre || 'catalogue' }
  }
  async function openOriginal() {
    try {
      const loaded = await originalBlob()
      if (!loaded) return
      window.open(URL.createObjectURL(loaded.blob), '_blank', 'noopener')
    } catch (reason) {
      report(reason?.message || 'Le document original n’a pas pu être ouvert.')
    }
  }
  async function downloadOriginal() {
    try {
      const loaded = await originalBlob()
      if (!loaded) return
      const url = URL.createObjectURL(loaded.blob)
      const link = document.createElement('a')
      link.href = url
      link.download = loaded.name
      link.click()
      URL.revokeObjectURL(url)
    } catch (reason) {
      report(reason?.message || 'Le document original n’a pas pu être téléchargé.')
    }
  }
  return (
    <>
      <div className="mb-3 flex flex-wrap justify-end gap-2">
        {item.documents?.length ? <Button size="sm" type="button" onClick={openOriginal}>Ouvrir le document original</Button> : null}
        {item.documents?.length ? <Button size="sm" type="button" onClick={downloadOriginal}>Télécharger le document original</Button> : null}
        {!item.references?.length && !item.documents?.length ? (
          <Button size="sm" type="button" onClick={() => {
            if (!window.confirm(`Supprimer le catalogue « ${item.titre} » ? Cette confirmation concerne un catalogue vide.`)) return
            commit(async () => {
              await ftpDocumentApi.deleteCatalogue(item.id)
              navigate(origin.href)
              return null
            })
          }}>Supprimer le catalogue vide</Button>
        ) : null}
        <EditSwitch editing={editing} onClick={() => (editing ? setEditing(false) : openEdit())} />
      </div>
      <div className="grid items-start gap-3 lg:grid-cols-2">
        <SectionCard title="Identification">
          {editing && form ? (
            <form className="grid gap-2" onSubmit={(event) => {
              event.preventDefault()
              commit(async () => {
                await ftpDocumentApi.updateCatalogue(item.id, form)
                navigate(origin.href)
                return null
              })
            }}>
              <Input aria-label="Titre" value={form.titre} onChange={(event) => setForm({ ...form, titre: event.target.value })} />
              <Input aria-label="Indice" value={form.indice} placeholder="Indice" onChange={(event) => setForm({ ...form, indice: event.target.value })} />
              <Input aria-label="Date d'édition" type="date" value={form.date_edition || ''} onChange={(event) => setForm({ ...form, date_edition: event.target.value })} />
              <Select aria-label="Statut du catalogue" value={form.statut} onChange={(event) => setForm({ ...form, statut: event.target.value })}>
                <option value="brouillon">Brouillon</option>
                <option value="documentaire">Documentaire</option>
                <option value="confirme">Confirmé</option>
                <option value="archive">Archivé</option>
              </Select>
              <div className="flex gap-2">
                <Button size="sm" type="submit">Enregistrer</Button>
                <Button size="sm" type="button" onClick={() => navigate(origin.href)}>Annuler</Button>
              </div>
            </form>
          ) : (
            <>
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div><dt className="text-xs text-text-muted">Titre</dt><dd>{item.titre}</dd></div>
              {item.organisation ? <div><dt className="text-xs text-text-muted">Émetteur</dt><dd>{item.organisation}</dd></div> : null}
              {item.sites?.length ? <div><dt className="text-xs text-text-muted">Site</dt><dd>{item.sites.map((site) => site.nom).join(', ')}</dd></div> : null}
              {item.date_edition ? <div><dt className="text-xs text-text-muted">Date d’édition</dt><dd>{item.date_edition}</dd></div> : null}
              {item.indice ? <div><dt className="text-xs text-text-muted">Indice</dt><dd>{item.indice}</dd></div> : null}
              <div><dt className="text-xs text-text-muted">Références</dt><dd>{counters.total}</dd></div>
              <div><dt className="text-xs text-text-muted">FTP publiées</dt><dd>{counters.avecFtp}</dd></div>
              <div><dt className="text-xs text-text-muted">FTP reçues</dt><dd>{counters.recues}</dd></div>
              <div><dt className="text-xs text-text-muted">En vérification</dt><dd>{counters.verification}</dd></div>
              <div><dt className="text-xs text-text-muted">En cours de traitement</dt><dd>{counters.enCours}</dd></div>
              <div><dt className="text-xs text-text-muted">FTP à demander</dt><dd>{counters.sansFtp}</dd></div>
            </dl>
            {item.disponible ? null : <p className="mt-2 text-xs text-text-muted">La disponibilité actuelle n’est pas déduite du catalogue.</p>}
            </>
          )}
          {item.editions?.length ? (
            <div className="mt-3">
              <p className="text-xs text-text-muted">Éditions successives</p>
              {item.editions.map((edition) => <p key={edition.id} className="text-sm">{edition.indice || 'sans indice'} · {edition.date_edition || 'date absente'} · {edition.detail}</p>)}
            </div>
          ) : null}
        </SectionCard>
        <SectionCard title="Sites concernés">
          {item.sites?.map((site) => <button key={site.id} type="button" className="block text-sm text-nge" onClick={() => navigate(`/ftp/sites/${site.id}`)}>{siteChoiceLabel({ ...site, sigle: site.sigle || item.sigle })}</button>)}
          {!item.sites?.length ? <p className="text-sm text-text-muted">Aucun site.</p> : null}
          {editing ? (
            <form className="mt-2 flex flex-wrap gap-2" onSubmit={(event) => {
              event.preventDefault()
              commit(() => ftpDocumentApi.updateCatalogue(item.id, { sites: [Number(linkSite)] }))
            }}>
              {item.organisation_id ? null : (
                <Input aria-label="Recherche de site à rattacher" value={siteQuery} placeholder="Rechercher un site" onChange={(event) => setSiteQuery(event.target.value)} />
              )}
              <Select aria-label="Site à rattacher" className="w-full max-w-md" value={linkSite} onChange={(event) => setLinkSite(event.target.value)}>
                <option value="">Site</option>
                {(item.organisation_id ? sitesForOrganisation(sites, item.organisation_id) : siteSearch(sites, siteQuery)).map((site) => <option key={site.id} value={site.id}>{siteChoiceLabel(site)}</option>)}
              </Select>
              <Button size="sm" type="submit" disabled={!linkSite}>Rattacher le site</Button>
            </form>
          ) : null}
        </SectionCard>
        <div className="lg:col-span-2">
          <SectionCard title="Références de production">
            <CatalogueReferences item={item} commit={commit} report={report} navigate={navigate} editing={editing} />
          </SectionCard>
        </div>
        <div className="lg:col-span-2">
          <DocumentActions kind="catalogues" ownerId={item.id} items={item.documents} editing={editing} nature={nature} setNature={setNature} commit={commit} reloadTarget={() => ftpDocumentApi.catalogue(item.id)} />
        </div>
      </div>
      <History items={item.historique} />
    </>
  )
}

function DocumentActions({ kind, ownerId, items = [], documentary = [], editing, nature, setNature, commit, reloadTarget }) {
  const [mode, setMode] = useState('fichier')
  const [file, setFile] = useState(null)
  const [revisions, setRevisions] = useState([])
  const [revisionId, setRevisionId] = useState('')
  useEffect(() => {
    if (!editing) return
    ftpDocumentApi.revisions().then((loaded) => setRevisions(loaded.revisions || []))
  }, [editing])
  const targetKey = kind === 'sites' ? 'site_id' : kind === 'organisations' ? 'organisation_id' : 'catalogue_id'
  return (
    <SectionCard title="Documents">
      {items.map((item) => <p key={item.id} className="text-sm">{item.nom_original || item.titre} · {NATURES.find(([value]) => value === item.nature)?.[1] || item.nature}</p>)}
      {!items.length ? <p className="text-sm text-text-muted">Aucun document rattaché. Le fichier d’une FTP n’est pas recopié.</p> : null}
      {documentary.length ? (
        <div className="mt-3">
          <p className="text-xs text-text-muted">Mentions relevées dans les documents sources. Elles ne désignent pas le laboratoire d’une FTP.</p>
          {documentary.map((entry) => <p key={entry.id || entry.code} className="text-sm">{entry.valeur} · {entry.source_titre || 'Document source'}{entry.source_date ? ` · ${entry.source_date}` : ''}</p>)}
        </div>
      ) : null}
      {editing ? (
        <form className="mt-3 grid gap-2" onSubmit={(event) => {
          event.preventDefault()
          commit(async () => {
            if (mode === 'fichier') {
              return ftpDocumentApi.depositLinkedDocument(kind, ownerId, file, { nature })
            }
            await ftpDocumentApi.linkDocument({ revision_id: Number(revisionId), nature, [targetKey]: ownerId })
            return reloadTarget()
          })
        }}>
          <Select aria-label="Mode d'ajout du document" value={mode} onChange={(event) => setMode(event.target.value)}>
            <option value="fichier">Déposer un nouveau fichier</option>
            <option value="existant">Rattacher un document existant</option>
          </Select>
          <Select aria-label="Nature du document" value={nature} onChange={(event) => setNature(event.target.value)}>
            {NATURES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </Select>
          {mode === 'fichier' ? (
            <input aria-label="Fichier à déposer" type="file" onChange={(event) => setFile(event.target.files?.[0] || null)} />
          ) : (
            <Select aria-label="Document existant" value={revisionId} onChange={(event) => setRevisionId(event.target.value)}>
              <option value="">Document</option>
              {revisions.map((revision) => <option key={revision.id} value={revision.id}>{revision.nom_original || revision.titre}</option>)}
            </Select>
          )}
          <Button size="sm" type="submit" disabled={mode === 'fichier' ? !file : !revisionId}>Ajouter un document</Button>
        </form>
      ) : null}
    </SectionCard>
  )
}

function History({ items = [] }) {
  return (
    <details className="rounded border border-border bg-surface">
      <summary className="cursor-pointer px-3 py-2 text-sm font-medium">Historique</summary>
      <div className="border-t border-border px-3 py-2">
        {items.map((item, index) => <p key={`${item.survenu_le}-${index}`} className="text-sm">{item.survenu_le} · {item.detail} · {item.auteur}</p>)}
        {!items.length ? <p className="text-sm text-text-muted">Aucun événement.</p> : null}
      </div>
    </details>
  )
}
