import { formatCoordinate } from '@/lib/implantation/graphicStyle'
import { shownPointIdentification } from '@/lib/pointMetier'
import { publicationOptionLabel } from '@/lib/implantation/publicationLabel'
import { symbolById } from '@/lib/implantation/symbolLibrary'

function Line({ label, value }) {
  return (
    <div className="grid grid-cols-[112px_minmax(0,1fr)] gap-2 py-1 text-[12px]">
      <span className="text-text-muted">{label}</span>
      <span className="min-w-0 break-words text-[#172033]">{value || '—'}</span>
    </div>
  )
}

export default function PointConsultation({ point, onOpenOrigin }) {
  if (!point) return null
  const displayed = shownPointIdentification(point) || 'Sans nom'
  const method = point.objet_kind === 'pmt_ligne'
    ? `${point.feuille_reference || 'Feuille'} · ${displayed}`
    : ''
  return (
    <section className="px-3 py-2">
      <h3 className="text-[12px] font-semibold text-[#172033]">Consultation</h3>
      <Line label="Identification" value={displayed} />
      <Line label="État" value={point.etat === 'realise' ? 'Réalisé' : 'Prévisionnel'} />
      <Line label="Coordonnées" value={`X ${formatCoordinate(point.x)} · Y ${formatCoordinate(point.y)}`} />
      <Line label="Symbole" value={symbolById(point.symbole).label} />
      <Line label="Couleur" value={point.couleur} />
      <Line label="Référentiel" value={point.referentiel_libelle ? `${point.referentiel_libelle} · n° ${point.referentiel_id}` : `n° ${point.referentiel_id}`} />
      <Line label="Assemblage" value={point.representation_nom} />
      <Line label="Révision" value={publicationOptionLabel(point)} />
      <Line label="Campagne" value={point.campagne_reference} />
      <Line label="Intervention" value={point.intervention_reference} />
      <Line label="Méthodologie" value={point.code_feuille} />
      <Line label="Feuille" value={point.feuille_reference} />
      <Line label="Association" value={method} />
      <button
        type="button"
        className="mt-2 rounded border border-border px-2 py-1 text-[12px] disabled:opacity-50"
        disabled={!point.revision_id || !point.representation_id}
        onClick={() => onOpenOrigin(point)}
      >
        Ouvrir la révision d'origine
      </button>
    </section>
  )
}
