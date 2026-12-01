import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import { FicheMain, FichePageShell, FicheTopbar, SectionCard } from '@/components/layout/FicheLayout'
import { ftpDocumentApi } from '@/services/api'

const SITE_LABELS = {
  centrale_enrobage: "Centrale d'enrobage",
  centrale_beton: 'Centrale à béton',
  carriere: 'Carrière',
  usine: 'Usine',
  recyclage: 'Installation de recyclage',
  autre: 'Autre installation',
}

const PROVENANCE = {
  documentaire: 'Information documentaire',
  verifiee: 'Information vérifiée',
}

export function FtpOrganisationPage() {
  return <AnnuaireFiche load={ftpDocumentApi.organisation} title="Organisation" render={(item, reload) => <OrganisationBody item={item} reload={reload} />} />
}

export function FtpSitePage() {
  return <AnnuaireFiche load={ftpDocumentApi.site} title="Site de production" render={(item, reload) => <SiteBody item={item} reload={reload} />} />
}

export function FtpCataloguePage() {
  return <AnnuaireFiche load={ftpDocumentApi.catalogue} title="Catalogue de production" render={(item, reload) => <CatalogueBody item={item} reload={reload} />} />
}

function AnnuaireFiche({ load, title, render }) {
  const { id } = useParams()
  const navigate = useNavigate()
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
        <FicheTopbar eyebrow="Référentiels techniques" title={title} backLabel="Référentiel FTP" onBack={() => navigate('/ftp')} />
        <FicheMain><p className="text-sm text-text-muted">{error || 'Ouverture de la fiche.'}</p></FicheMain>
      </FichePageShell>
    )
  }
  return (
    <FichePageShell>
      <FicheTopbar eyebrow="Référentiels techniques" title={item.nom || item.titre} subtitle={item.sigle || SITE_LABELS[item.type_site] || item.indice || ''} backLabel="Référentiel FTP" onBack={() => navigate('/ftp')} />
      <FicheMain>
        {error ? <p className="text-sm text-red-700">{error}</p> : null}
        {render(item, (loaded) => setItem(loaded))}
      </FicheMain>
    </FichePageShell>
  )
}

function OrganisationBody({ item, reload }) {
  const navigate = useNavigate()
  const [contact, setContact] = useState('')
  return (
    <>
      <SectionCard title="Identification">
        <dl className="grid gap-3 text-sm sm:grid-cols-2">
          <div><dt className="text-xs text-text-muted">Raison sociale</dt><dd>{item.raison_sociale || '—'}</dd></div>
          <div><dt className="text-xs text-text-muted">Nom commercial</dt><dd>{item.nom_commercial || '—'}</dd></div>
          <div><dt className="text-xs text-text-muted">Sigle</dt><dd>{item.sigle || '—'}</dd></div>
          <div><dt className="text-xs text-text-muted">Code</dt><dd>{item.code || '—'}</dd></div>
          <div><dt className="text-xs text-text-muted">Adresse</dt><dd>{item.adresse || '—'}</dd></div>
          <div><dt className="text-xs text-text-muted">Coordonnées</dt><dd>{[item.telephone, item.courriel].filter(Boolean).join(' · ') || '—'}</dd></div>
          <div><dt className="text-xs text-text-muted">Rôles</dt><dd>{item.roles?.join(', ') || '—'}</dd></div>
          <div><dt className="text-xs text-text-muted">Statut</dt><dd>{item.actif ? 'Actif' : 'Inactif'}</dd></div>
        </dl>
      </SectionCard>
      <SectionCard title="Sites associés">
        {item.sites?.map((site) => (
          <button key={`${site.id}-${site.role}`} type="button" className="block text-sm text-nge" onClick={() => navigate(`/ftp/sites/${site.id}`)}>{site.nom} · {site.role}</button>
        ))}
        {!item.sites?.length ? <p className="text-sm text-text-muted">Aucun site associé.</p> : null}
      </SectionCard>
      <SectionCard title="Contacts">
        {item.contacts?.map((entry) => <p key={entry.id} className="text-sm">{entry.nom}{entry.fonction ? ` · ${entry.fonction}` : ''}</p>)}
        <form className="mt-2 flex gap-2" onSubmit={async (event) => {
          event.preventDefault()
          const loaded = await ftpDocumentApi.addContact(item.id, { nom: contact })
          setContact('')
          reload(loaded)
        }}>
          <Input aria-label="Nom du contact" value={contact} placeholder="Nom du contact" onChange={(event) => setContact(event.target.value)} />
          <Button size="sm" type="submit">Ajouter</Button>
        </form>
      </SectionCard>
      <Documents items={item.documents} />
      <History items={item.historique} />
    </>
  )
}

function SiteBody({ item, reload }) {
  const navigate = useNavigate()
  const [organisationId, setOrganisationId] = useState('')
  const [organisations, setOrganisations] = useState([])
  useEffect(() => {
    ftpDocumentApi.directory().then((loaded) => setOrganisations(loaded.organisations || []))
  }, [])
  const characteristics = (item.informations || []).filter((entry) => !String(entry.code).startsWith('laboratoire_'))
  const documentaryLabs = (item.informations || []).filter((entry) => String(entry.code).startsWith('laboratoire_'))
  return (
    <>
      <SectionCard title="Identification">
        <dl className="grid gap-3 text-sm sm:grid-cols-2">
          <div><dt className="text-xs text-text-muted">Type</dt><dd>{SITE_LABELS[item.type_site] || item.type_site}</dd></div>
          <div><dt className="text-xs text-text-muted">Adresse</dt><dd>{item.adresse || '—'}</dd></div>
          <div><dt className="text-xs text-text-muted">Localisation</dt><dd>{item.localisation || '—'}</dd></div>
          <div><dt className="text-xs text-text-muted">Statut</dt><dd>{item.actif ? 'Actif' : 'Inactif'}</dd></div>
        </dl>
      </SectionCard>
      <SectionCard title="Organisations associées">
        {item.organisations?.map((entry) => (
          <button key={`${entry.id}-${entry.role}`} type="button" className="block text-sm text-nge" onClick={() => navigate(`/ftp/organisations/${entry.id}`)}>{entry.nom} · {entry.role}</button>
        ))}
        {!item.organisations?.length ? <p className="text-sm text-text-muted">Aucune organisation renseignée.</p> : null}
        <form className="mt-2 flex flex-wrap gap-2" onSubmit={async (event) => {
          event.preventDefault()
          const loaded = await ftpDocumentApi.addSiteOrganisation(item.id, { organisation_id: Number(organisationId), role: 'exploitant' })
          reload(loaded)
        }}>
          <Select aria-label="Organisation à associer" value={organisationId} onChange={(event) => setOrganisationId(event.target.value)}>
            <option value="">Organisation</option>
            {organisations.map((entry) => <option key={entry.id} value={entry.id}>{entry.nom}</option>)}
          </Select>
          <Button size="sm" type="submit" disabled={!organisationId}>Associer comme exploitant</Button>
        </form>
      </SectionCard>
      <SectionCard title="Caractéristiques de l'installation">
        {characteristics.map((entry) => (
          <p key={`${entry.code}-${entry.valeur}`} className="text-sm">{entry.code} · {entry.valeur} {entry.unite} · {PROVENANCE[entry.portee] || entry.portee}{entry.source_date ? ` · ${entry.source_titre} · ${entry.source_date}` : ''}</p>
        ))}
        {!characteristics.length ? <p className="text-sm text-text-muted">Aucune caractéristique enregistrée pour ce type de site.</p> : null}
      </SectionCard>
      <SectionCard title="Mentions documentaires de laboratoires">
        <p className="mb-1 text-xs text-text-muted">Ces mentions restent documentaires. Elles ne sont pas attribuées aux FTP de la centrale.</p>
        {documentaryLabs.map((entry) => <p key={entry.code} className="text-sm">{entry.valeur} · {entry.source_titre} · {entry.source_date}</p>)}
        {!documentaryLabs.length ? <p className="text-sm text-text-muted">Aucune mention documentaire.</p> : null}
      </SectionCard>
      <SectionCard title="Catalogues et produits">
        {item.catalogues?.map((catalogue) => (
          <button key={catalogue.id} type="button" className="block text-sm text-nge" onClick={() => navigate(`/ftp/catalogues/${catalogue.id}`)}>{catalogue.titre}</button>
        ))}
        {item.produits?.map((product) => (
          <button key={product.id} type="button" className="block text-sm text-nge" onClick={() => navigate(`/ftp/produits/${product.id}`)}>{product.nom}</button>
        ))}
        {!item.catalogues?.length && !item.produits?.length ? <p className="text-sm text-text-muted">Aucun catalogue ni FTP rattachée.</p> : null}
      </SectionCard>
      <Documents items={item.documents} />
      <History items={item.historique} />
    </>
  )
}

function CatalogueBody({ item, reload }) {
  const navigate = useNavigate()
  const [code, setCode] = useState('')
  const [appellation, setAppellation] = useState('')
  const [siteId, setSiteId] = useState(item.sites?.[0]?.id || '')
  return (
    <>
      <SectionCard title="Identification">
        <dl className="grid gap-3 text-sm sm:grid-cols-2">
          <div><dt className="text-xs text-text-muted">Indice</dt><dd>{item.indice || '—'}</dd></div>
          <div><dt className="text-xs text-text-muted">Édition</dt><dd>{item.date_edition || '—'}</dd></div>
          <div><dt className="text-xs text-text-muted">Émetteur</dt><dd>{item.organisation || '—'}</dd></div>
          <div><dt className="text-xs text-text-muted">Disponibilité</dt><dd>{item.disponible ? 'Confirmée' : 'Non confirmée comme actuelle'}</dd></div>
        </dl>
      </SectionCard>
      <SectionCard title="Sites concernés">
        {item.sites?.map((site) => <button key={site.id} type="button" className="block text-sm text-nge" onClick={() => navigate(`/ftp/sites/${site.id}`)}>{site.nom}</button>)}
      </SectionCard>
      <SectionCard title="Références de production">
        {item.references?.map((reference) => (
          <p key={reference.id} className="text-sm">{reference.code} · {reference.appellation_francaise || '—'} · {reference.liant || 'liant non renseigné'} · {reference.version_id ? 'FTP rattachée' : 'sans FTP'}</p>
        ))}
        {!item.references?.length ? <p className="text-sm text-text-muted">Aucune référence. Le catalogue SEG du 14/05/2018 n’est pas importé.</p> : null}
        <form className="mt-2 grid gap-2 md:grid-cols-4" onSubmit={async (event) => {
          event.preventDefault()
          await ftpDocumentApi.addReference(item.id, { code, appellation_francaise: appellation, site_id: siteId || null })
          setCode('')
          setAppellation('')
          reload(await ftpDocumentApi.catalogue(item.id))
        }}>
          <Input aria-label="Code de production" value={code} placeholder="Code" onChange={(event) => setCode(event.target.value)} />
          <Input aria-label="Appellation française" value={appellation} placeholder="Appellation française" onChange={(event) => setAppellation(event.target.value)} />
          <Select aria-label="Site de la référence" value={siteId} onChange={(event) => setSiteId(event.target.value)}>
            <option value="">Site</option>
            {item.sites?.map((site) => <option key={site.id} value={site.id}>{site.nom}</option>)}
          </Select>
          <Button size="sm" type="submit">Ajouter la référence</Button>
        </form>
      </SectionCard>
      <History items={item.historique} />
    </>
  )
}

function Documents({ items = [] }) {
  return (
    <SectionCard title="Documents">
      {items.map((item) => <p key={item.id} className="text-sm">{item.nom_original || item.titre} · {item.nature}</p>)}
      {!items.length ? <p className="text-sm text-text-muted">Aucun document rattaché. Le fichier d’une FTP n’est pas recopié.</p> : null}
    </SectionCard>
  )
}

function History({ items = [] }) {
  return (
    <SectionCard title="Historique">
      {items.map((item, index) => <p key={`${item.survenu_le}-${index}`} className="text-sm">{item.survenu_le} · {item.detail} · {item.auteur}</p>)}
      {!items.length ? <p className="text-sm text-text-muted">Aucun événement.</p> : null}
    </SectionCard>
  )
}
