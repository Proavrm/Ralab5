import { useEffect, useState } from 'react'
import FtpAnalysePanel from '@/components/ftp/FtpAnalysePanel'
import FtpBibliotheque from '@/components/ftp/FtpBibliotheque'
import FtpDepotPanel from '@/components/ftp/FtpDepotPanel'
import FtpVerificationPanel from '@/components/ftp/FtpVerificationPanel'
import { useFtpAccess } from '@/lib/ftp/access'
import { selectionFrom } from '@/lib/ftp/bibliotheque'
import { ftpDocumentApi } from '@/services/api'
import './ftp-bibliotheque.css'

export default function FtpPicker({
  open,
  mode = 'single',
  familyCode = '',
  context = null,
  onSelect,
  onClose,
}) {
  const access = useFtpAccess()
  const [depositOpen, setDepositOpen] = useState(false)
  const [depositEntry, setDepositEntry] = useState(null)
  const [dossier, setDossier] = useState(null)
  const [families, setFamilies] = useState([])
  const [parameters, setParameters] = useState([])
  const [organisations, setOrganisations] = useState([])
  const [sites, setSites] = useState([])
  const [laboratories, setLaboratories] = useState([])

  useEffect(() => {
    if (open) return undefined
    setDepositOpen(false)
    setDossier(null)
    setDepositEntry(null)
    return undefined
  }, [open])

  useEffect(() => {
    if (!open) return undefined
    function onKey(event) {
      if (event.key === 'Escape') onClose?.()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose, open])

  useEffect(() => {
    if (!dossier) return undefined
    let cancelled = false
    Promise.all([
      ftpDocumentApi.families(),
      ftpDocumentApi.parameters(),
      ftpDocumentApi.organisations(),
    ]).then(([familyList, parameterList, organisationList]) => {
      if (cancelled) return
      setFamilies(familyList.familles || parameterList.familles || [])
      setParameters(parameterList.parametres || [])
      setOrganisations(organisationList.organisations || [])
      setSites(organisationList.sites || [])
      setLaboratories(organisationList.laboratoires || [])
    }).catch(() => {})
    return () => { cancelled = true }
  }, [dossier])

  if (!open) return null

  const caller = {
    ...(context || {}),
    famille: context?.famille || familyCode || '',
    label: context?.label || 'Sélecteur universel',
  }

  async function deposited(item) {
    if (depositEntry?.catalogue_id && depositEntry?.reference_id && item?.revision?.id) {
      try {
        await ftpDocumentApi.linkDocument({
          revision_id: item.revision.id,
          nature: 'technique',
          catalogue_id: Number(depositEntry.catalogue_id),
          reference_id: Number(depositEntry.reference_id),
          ...(depositEntry.site_id ? { site_id: Number(depositEntry.site_id) } : {}),
          ...(depositEntry.organisation_id ? { organisation_id: Number(depositEntry.organisation_id) } : {}),
        })
      } catch {
        /* Le document reste déposé même si le lien de contexte est refusé. */
      }
    }
    setDepositOpen(false)
    setDossier(item)
  }

  return (
    <div className="ftp-biblio-overlay" role="dialog" aria-modal="true" aria-label="Sélecteur de FTP">
      {dossier ? (
        <div className="ftp-biblio">
          <section className="shell">
            <div className="context">
              <strong>Parcours documentaire</strong>
              <span className="right"><button type="button" className="btn" onClick={() => setDossier(null)}>Retour à la bibliothèque</button></span>
            </div>
            <main>
              {dossier.statut === 'interpretee' ? (
                <FtpVerificationPanel
                  dossier={dossier}
                  families={families}
                  parameters={parameters}
                  organisations={organisations}
                  sites={sites}
                  laboratories={laboratories}
                  onReturn={() => setDossier(null)}
                />
              ) : (
                <FtpAnalysePanel
                  dossier={dossier}
                  families={families}
                  onExtracted={(saved) => {
                    if (saved?.statut === 'interpretee') {
                      setDossier((current) => (current ? { ...current, statut: 'interpretee' } : current))
                    }
                  }}
                />
              )}
            </main>
          </section>
        </div>
      ) : (
        <FtpBibliotheque
          mode="selecteur"
          context={caller}
          canCreate={access.canCreate}
          onClose={onClose}
          onSelect={(entry) => {
            const selection = selectionFrom(entry)
            onSelect?.({ selection: mode === 'multiple' ? [selection] : [selection] })
            onClose?.()
          }}
          onConsult={(entry) => {
            if (entry?.produit_id) window.open(`/ftp/produits/${entry.produit_id}`, '_blank', 'noopener')
          }}
          onResume={async (entry) => {
            const documentId = entry.reprise_document_id || entry.document_id
            if (!documentId) return
            setDossier(await ftpDocumentApi.detail(documentId))
          }}
          onDeposit={(entry) => {
            setDepositEntry(entry)
            setDepositOpen(true)
          }}
        />
      )}
      {depositOpen ? (
        <div className="ftp-biblio-overlay" style={{ background: 'rgba(8, 35, 68, 0.35)' }}>
          <div className="ftp-biblio">
            <section className="shell">
              <main>
                <FtpDepotPanel lockedKind="ftp" onDeposited={deposited} />
                <button type="button" className="btn" onClick={() => setDepositOpen(false)}>Annuler</button>
              </main>
            </section>
          </div>
        </div>
      ) : null}
    </div>
  )
}
