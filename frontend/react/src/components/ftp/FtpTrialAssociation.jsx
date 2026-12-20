import { useState } from 'react'
import FtpPicker from '@/components/ftp/FtpPicker'
import { applyFtpTrial, ftpTrialSnapshot } from '@/lib/ftp/trialLink'
import { ftpDocumentApi } from '@/services/api'

export default function FtpTrialAssociation({ profile, values, readOnly = false, onApply }) {
  const [open, setOpen] = useState(false)
  const [message, setMessage] = useState('')
  const link = values?.ftp_lien && typeof values.ftp_lien === 'object' ? values.ftp_lien : null
  const characteristics = Array.isArray(values?.ftp_caracteristiques) ? values.ftp_caracteristiques : []

  async function chosen(result) {
    const selection = result?.selection?.[0]
    if (!selection?.product_id) {
      setMessage('Cette entrée du catalogue n’a pas de fiche publiée. La saisie manuelle reste possible.')
      return
    }
    try {
      const product = await ftpDocumentApi.product(selection.product_id)
      const snapshot = ftpTrialSnapshot(product, selection)
      if (!snapshot) {
        setMessage('Cette fiche n’a pas de version publiée.')
        return
      }
      if (snapshot.version_id) {
        await ftpDocumentApi.recordUtilisation({
          version_id: snapshot.version_id,
          consommateur: profile,
          caracteristiques: (product.resultats || []).map((item) => ({
            id: item.id,
            libelle: item.libelle,
            valeur: item.valeur,
            unite: item.unite,
          })),
        })
      }
      onApply?.(applyFtpTrial(profile, values, snapshot))
      setMessage('')
    } catch (error) {
      setMessage(error?.message || 'La fiche publiée n’a pas pu être lue.')
    }
  }

  return (
    <div className="md:col-span-3 flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          className="rounded-lg border border-border px-3 py-1.5 text-sm font-semibold text-nge disabled:opacity-40"
          disabled={readOnly}
          onClick={() => setOpen(true)}
        >
          Choisir dans le catalogue FTP
        </button>
        {link ? (
          <button
            type="button"
            className="rounded-lg border border-border px-3 py-1.5 text-sm disabled:opacity-40"
            disabled={readOnly}
            onClick={() => onApply?.(applyFtpTrial(profile, values, null))}
          >
            Retirer l’association
          </button>
        ) : null}
      </div>
      {link?.identifiant || link?.reference ? (
        <p className="text-[12px] text-text">
          Référence retenue : {link.identifiant || link.reference}
          {link.version != null ? ` · version ${link.version}` : ''}
        </p>
      ) : null}
      {characteristics.length ? (
        <ul className="m-0 list-disc pl-4 text-[12px] text-text-muted">
          {characteristics.slice(0, 8).map((item) => (
            <li key={`${item.libelle}-${item.valeur}`}>
              {item.libelle} : {item.valeur}{item.unite ? ` ${item.unite}` : ''}
            </li>
          ))}
        </ul>
      ) : null}
      {message ? <p className="text-[12px] text-[#a32d2d]">{message}</p> : null}
      <FtpPicker
        open={open}
        mode="single"
        context={{ label: 'Feuille d’essai' }}
        onClose={() => setOpen(false)}
        onSelect={chosen}
      />
    </div>
  )
}
