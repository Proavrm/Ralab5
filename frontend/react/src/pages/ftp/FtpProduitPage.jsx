import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import Button from '@/components/ui/Button'
import Input from '@/components/ui/Input'
import { FicheMain, FichePageShell, FicheTopbar, SectionCard } from '@/components/layout/FicheLayout'
import RaLabLoader from '@/components/common/RaLabLoader'
import FtpVerificationPanel from '@/components/ftp/FtpVerificationPanel'
import ReferenceDossier from '@/components/ftp/ReferenceDossier'
import { useFtpAccess } from '@/lib/ftp/access'
import { depositPath } from '@/lib/ftp/catalogueDeposit'
import { joinFilled, productDesignation } from '@/lib/ftp/designation'
import { currentVersionSummary, frenchDate } from '@/lib/ftp/sheetChrome'
import { ftpDocumentApi } from '@/services/api'

const VERSION_LABEL = {
  publiee: 'Version interne en vigueur',
  brouillon: 'Brouillon de correction',
  a_verifier: 'À vérifier',
  archivee: 'Version interne conservée',
  verifiee: 'Vérifiée',
}

const EVENT_LABEL = {
  publication: 'Publication',
  correction: 'Correction documentaire',
  retrait: 'Retrait du référentiel actif',
  suspension: 'Suspension temporaire',
  retablissement: 'Rétablissement',
  nouvelle_version: 'Préparation d’une version interne',
  depot: 'Dépôt du document',
}

const ACTIONS = [
  ['Corriger la fiche', 'Corrige une erreur de la représentation numérique. Le PDF, la révision du producteur et le numéro de FTP restent les mêmes.'],
  ['Ajouter une révision', 'Traite un nouveau document émis par le producteur. Ce n’est pas une correction de la fiche actuelle.'],
  ['Retirer la FTP', 'Retire la fiche du référentiel actif. Le document, les versions et la traçabilité sont conservés.'],
]

export default function FtpProduitPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const retour = searchParams.get('retour') || ''
  function back() {
    if (retour.startsWith('/ftp')) navigate(retour)
    else navigate('/ftp')
  }
  const access = useFtpAccess()
  const [payload, setPayload] = useState(null)
  const [families, setFamilies] = useState([])
  const [parameters, setParameters] = useState([])
  const [organisations, setOrganisations] = useState([])
  const [sites, setSites] = useState([])
  const [laboratories, setLaboratories] = useState([])
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [mode, setMode] = useState('consultation')
  const [dialog, setDialog] = useState('')
  const [motif, setMotif] = useState('')
  const [documentSummary, setDocumentSummary] = useState('')

  async function load() {
    const loaded = await ftpDocumentApi.product(id)
    setPayload(loaded)
    return loaded
  }

  useEffect(() => {
    let cancelled = false
    setError('')
    Promise.all([
      ftpDocumentApi.product(id),
      ftpDocumentApi.families(),
      ftpDocumentApi.parameters({}),
      ftpDocumentApi.organisations(),
    ]).then(([loaded, familyList, parameterList, organisationList]) => {
      if (cancelled) return
      setPayload(loaded)
      setFamilies(familyList.familles || [])
      setParameters(parameterList.parametres || [])
      setOrganisations(organisationList.organisations || [])
      setSites(organisationList.sites || [])
      setLaboratories(organisationList.laboratoires || [])
    }).catch((reason) => {
      if (!cancelled) setError(reason?.message || 'La fiche est indisponible.')
    })
    return () => { cancelled = true }
  }, [id])

  useEffect(() => {
    setDocumentSummary('')
  }, [id])

  const dossier = useMemo(() => {
    const document = payload?.documents?.[0]
    if (!payload?.revision_id) return null
    return {
      revision: {
        id: payload.revision_id,
        numero: document?.numero || 1,
        nom_original: document?.nom_original || 'document.pdf',
        empreinte_sha256: document?.empreinte_sha256 || payload?.empreinte_sha256 || '',
        extraction_id: payload?.extraction_id || null,
        taille_octets: 1,
      },
      extraction_id: payload?.extraction_id || null,
      empreinte_sha256: document?.empreinte_sha256 || payload?.empreinte_sha256 || '',
    }
  }, [payload])

  const catalogueContext = useMemo(() => {
    const context = payload?.contexte
    if (!context?.code && !context?.site && !context?.organisation) return null
    return {
      code: context.code || '',
      site: context.site || '',
      organisation: context.organisation || '',
      famille: context.famille || payload.famille_libelle || '',
      categorie: context.categorie || payload.categorie_libelle || '',
      type: context.type || '',
      taux_recyclage: context.taux_recyclage ?? null,
      catalogueId: context.catalogue_id ? String(context.catalogue_id) : '',
      referenceId: context.reference_id ? String(context.reference_id) : '',
    }
  }, [payload])

  async function startCorrection() {
    setBusy(true)
    setError('')
    try {
      await ftpDocumentApi.beginCorrection(id)
      setMode('correction')
      setNotice('Brouillon de correction ouvert. La version publiée reste inchangée tant que la correction n’est pas publiée.')
    } catch (reason) {
      setError(reason?.message || 'La correction n’a pas été ouverte.')
    } finally {
      setBusy(false)
    }
  }

  async function confirmDialog() {
    const reason = motif.trim()
    if (!reason) {
      setError('Le motif est requis.')
      return
    }
    setBusy(true)
    setError('')
    try {
      if (dialog === 'retrait') {
        await ftpDocumentApi.withdrawProduct(id, reason)
        back()
        return
      }
      await ftpDocumentApi.setAvailability(id, dialog === 'suspension', reason)
      setDialog('')
      setMotif('')
      setNotice(dialog === 'suspension'
        ? 'FTP suspendue. Elle n’est plus proposée aux modules consommateurs.'
        : 'FTP rétablie. Elle redevient sélectionnable.')
      await load()
    } catch (reasonError) {
      setError(reasonError?.message || 'L’opération a été refusée.')
    } finally {
      setBusy(false)
    }
  }

  if (!payload) {
    return (
      <FichePageShell>
        <FicheTopbar eyebrow="Référentiels techniques" title="Fiche technique" backLabel="Référentiel FTP" onBack={back} />
        <FicheMain>
          {error ? <p className="text-sm text-red-700">{error}</p> : <div className="relative min-h-[50vh]"><RaLabLoader open blocking message="Ouverture de la fiche publiée." /></div>}
        </FicheMain>
      </FichePageShell>
    )
  }

  const suspended = payload.disponibilite === 'suspendue'
  const fill = Boolean(dossier) && !payload.base
  const cardBody = fill ? 'max-h-[36vh] overflow-y-auto' : ''

  return (
    <FichePageShell className={fill ? 'overflow-hidden' : ''}>
      <FicheTopbar
        eyebrow={`${payload.famille_libelle || payload.famille_code || 'FTP'} · ${payload.categorie_libelle || payload.categorie_code || ''}`}
        title={productDesignation({ ...(payload.contexte || {}), nom: payload.nom })}
        subtitle={joinFilled([payload.contexte?.code, payload.contexte?.organisation, payload.contexte?.site]) || 'Fiche technique'}
        backLabel="Référentiel FTP"
        onBack={back}
      >
        <span className="rounded-full bg-bg px-2 py-1 text-xs text-text">{payload.base ? 'FTP de base' : suspended ? 'FTP suspendue' : 'FTP en vigueur'}</span>
      </FicheTopbar>
      <FicheMain className={fill ? 'min-h-0 flex-1 overflow-hidden py-2' : ''}>
        {error ? <p className="text-sm text-red-700">{error}</p> : null}
        {payload.engagement?.etat && payload.engagement.etat !== 'non_renseignee' ? (
          <p className="text-sm">{payload.engagement.etat === 'expiree' ? 'Engagement expiré' : payload.engagement.etat === 'echeance_proche' ? 'Échéance proche' : payload.engagement.etat === 'valide' ? 'Engagement valide' : 'Non applicable'}{payload.engagement.texte ? ` · ${payload.engagement.texte}` : ''}. La fiche publiée reste consultable.</p>
        ) : null}
        {notice ? <p className="text-sm">{notice}</p> : null}
        {payload.base ? null : (
        <SectionCard title="Opérations sur la FTP publiée" collapsible defaultOpen={false} bodyClassName={cardBody}>
          <p className="mb-2 text-sm">Numéro FTP du document : {payload.numero_document || 'Non indiqué dans le document'}.</p>
          <div className="grid gap-2 md:grid-cols-3">
            {ACTIONS.map(([title, text]) => (
              <p key={title} className="text-sm"><span className="font-medium">{title}.</span> {text}</p>
            ))}
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button size="sm" variant="primary" disabled={!access.canUpdate || busy || mode === 'correction'} onClick={startCorrection}>Corriger la fiche</Button>
            <Button size="sm" disabled={!access.canCreate || busy} onClick={() => {
              const contexte = payload.contexte || {}
              if (!contexte.catalogue_id || !contexte.reference_id) {
                setDialog('revision')
                return
              }
              navigate(depositPath({
                catalogue: contexte.catalogue_id,
                catalogueTitre: contexte.catalogue,
                site: contexte.site_id,
                siteNom: contexte.site,
                organisation: contexte.organisation_id,
                organisationNom: contexte.organisation,
                reference: contexte.reference_id,
                code: contexte.code,
                produit: payload.id,
                action: 'deposer',
                retour: `/ftp/produits/${payload.id}`,
              }))
            }}>Ajouter un document</Button>
            <Button size="sm" disabled={!access.canValidate || busy} onClick={() => { setMotif(''); setDialog(suspended ? 'retablissement' : 'suspension') }}>{suspended ? 'Rétablir la FTP' : 'Suspendre la FTP'}</Button>
            <Button size="sm" disabled={!access.canValidate || busy} onClick={() => { setMotif(''); setDialog('retrait') }}>Retirer la FTP</Button>
          </div>
        </SectionCard>
        )}
        {dialog ? (
          <SectionCard title={dialog === 'revision' ? 'Ajouter une révision du producteur' : dialog === 'retrait' ? 'Retirer la FTP' : dialog === 'suspension' ? 'Suspendre la FTP' : 'Rétablir la FTP'}>
            <p className="mb-2 text-sm">
              {dialog === 'revision'
                ? 'Un nouveau PDF émis par le producteur sera déposé. La correction de la fiche actuelle ne demande pas ce dépôt.'
                : dialog === 'retrait'
                  ? 'Le PDF, les versions internes et l’historique restent. La fiche quitte le référentiel actif et les références de catalogue sont détachées.'
                  : 'La suspension retire la FTP des sélections. Le document, les versions et les associations restent.'}
            </p>
            {dialog === 'revision' ? (
              <div className="flex gap-2">
                <Button size="sm" variant="primary" onClick={() => {
                  const contexte = payload.contexte || {}
                  navigate(contexte.catalogue_id && contexte.reference_id ? depositPath({
                    catalogue: contexte.catalogue_id,
                    site: contexte.site_id,
                    siteNom: contexte.site,
                    organisation: contexte.organisation_id,
                    organisationNom: contexte.organisation,
                    reference: contexte.reference_id,
                    code: contexte.code,
                    produit: payload.id,
                    action: 'deposer',
                    retour: `/ftp/produits/${payload.id}`,
                  }) : '/ftp?vue=documents')
                }}>Déposer le document</Button>
                <Button size="sm" onClick={() => setDialog('')}>Fermer</Button>
              </div>
            ) : (
              <div className="flex flex-wrap items-center gap-2">
                <Input aria-label="Motif" value={motif} onChange={(event) => setMotif(event.target.value)} placeholder="Motif" />
                <Button size="sm" variant="primary" disabled={busy} onClick={confirmDialog}>Confirmer</Button>
                <Button size="sm" onClick={() => setDialog('')}>Fermer</Button>
              </div>
            )}
          </SectionCard>
        ) : null}
        {payload.base ? (
          <FtpVerificationPanel
            mode="consultation"
            sheetKind="base"
            seed={{
              origine: 'base',
              produit: { nom: payload.nom || '' },
              famille: {
                extrait: payload.contexte?.famille || payload.famille_libelle || '',
                famille_code: payload.famille_code || '',
                categorie_code: payload.categorie_code || '',
                type_code: payload.contexte?.type || '',
                statut: payload.famille_code && payload.categorie_code ? 'valide' : 'attente',
              },
              identification: { reference: payload.contexte?.code || '' },
              resultats: [],
              series: [],
              acteurs: [],
            }}
            productId={payload.id}
            families={families}
            parameters={parameters}
            organisations={organisations}
            sites={sites}
            laboratories={laboratories}
            catalogueContext={catalogueContext}
          />
        ) : dossier ? (
          <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
            <FtpVerificationPanel
              mode={mode}
              fillViewport
              seed={payload.representation}
              publishedMeasures={{ series: payload.series || [], resultats: payload.resultats || [] }}
              productId={payload.id}
              dossier={dossier}
              families={families}
              parameters={parameters}
              organisations={organisations}
              sites={sites}
              laboratories={laboratories}
              catalogueContext={catalogueContext}
              onReturn={() => { setMode('consultation'); load() }}
              onPublished={() => { setMode('consultation'); setNotice('Correction publiée. Une seule FTP reste en vigueur.'); load() }}
            />
          </div>
        ) : payload.version?.statut === 'publiee' ? (
          <FtpVerificationPanel
            mode="consultation"
            seed={payload.representation}
            publishedMeasures={{ series: payload.series || [], resultats: payload.resultats || [] }}
            productId={payload.id}
            families={families}
            parameters={parameters}
            organisations={organisations}
            sites={sites}
            laboratories={laboratories}
            catalogueContext={catalogueContext}
          />
        ) : <p className="text-sm text-text-muted">Le document original de cette fiche est introuvable.</p>}
        <SectionCard
          title="Documents associés"
          collapsible
          defaultOpen={false}
          summary={payload.contexte?.reference_id ? documentSummary : (payload.base ? 'Document FTP original à recevoir' : '')}
          bodyClassName={cardBody}
        >
          {payload.base ? <p className="text-sm">Document FTP original à recevoir.</p> : null}
          {!payload.base && !dossier ? <p className="text-sm text-text-muted">Le document original de cette fiche est introuvable.</p> : null}
          {payload.contexte?.reference_id && payload.contexte?.catalogue_id ? (
            <div className="mt-2 flex flex-wrap gap-2">
              <Button size="sm" variant="primary" onClick={() => navigate(depositPath({
                catalogue: payload.contexte.catalogue_id,
                catalogueTitre: payload.contexte.catalogue,
                site: payload.contexte.site_id,
                siteNom: payload.contexte.site,
                organisation: payload.contexte.organisation_id,
                organisationNom: payload.contexte.organisation,
                reference: payload.contexte.reference_id,
                code: payload.contexte.code,
                famille: payload.contexte.famille || payload.famille_libelle,
                categorie: payload.contexte.categorie || payload.categorie_libelle,
                type: payload.contexte.type,
                produit: payload.id,
                action: 'deposer',
                retour: `/ftp/produits/${payload.id}`,
              }))}>Ajouter un document</Button>
              {payload.base ? (
                <Button size="sm" onClick={() => navigate(depositPath({
                  catalogue: payload.contexte.catalogue_id,
                  catalogueTitre: payload.contexte.catalogue,
                  site: payload.contexte.site_id,
                  siteNom: payload.contexte.site,
                  organisation: payload.contexte.organisation_id,
                  organisationNom: payload.contexte.organisation,
                  reference: payload.contexte.reference_id,
                  code: payload.contexte.code,
                  famille: payload.contexte.famille || payload.famille_libelle,
                  categorie: payload.contexte.categorie || payload.categorie_libelle,
                  type: payload.contexte.type,
                  produit: payload.id,
                  kind: 'ftp',
                  action: 'deposer',
                  retour: `/ftp/produits/${payload.id}`,
                }))}>Déposer la FTP originale</Button>
              ) : null}
            </div>
          ) : null}
          {payload.contexte?.reference_id ? <div className="mt-3"><ReferenceDossier referenceId={payload.contexte.reference_id} report={setError} onSummary={setDocumentSummary} /></div> : null}
        </SectionCard>
        <SectionCard title="Historique" collapsible defaultOpen={false} summary={currentVersionSummary(payload.versions)} bodyClassName={cardBody}>
          <p className="text-sm font-medium">Versions internes de la représentation numérique</p>
          {(payload.versions || []).map((item) => (
            <p key={item.id} className="mt-1 text-sm text-text-muted">{joinFilled([item.numero ? `Version ${item.numero}` : '', VERSION_LABEL[item.statut] || item.statut, frenchDate(item.date_publication)])}</p>
          ))}
          <p className="mt-3 text-sm font-medium">Révision documentaire du producteur et événements</p>
          {(payload.documents || []).map((item) => (
            <p key={item.id} className="mt-1 text-sm">{item.nom_original}{item.indice_texte ? ` · indice ${item.indice_texte}` : ''} · révision documentaire {item.numero}</p>
          ))}
          {(payload.historique || []).map((item, index) => (
            <p key={`${item.type}-${index}`} className="mt-1 text-sm text-text-muted" title={[item.survenu_le, item.type].filter(Boolean).join(' · ')}>{frenchDate(item.survenu_le)} · {EVENT_LABEL[item.type] || item.type}{item.detail ? ` · ${item.detail}` : ''}{item.auteur ? ` · ${item.auteur}` : ''}</p>
          ))}
        </SectionCard>
      </FicheMain>
    </FichePageShell>
  )
}
