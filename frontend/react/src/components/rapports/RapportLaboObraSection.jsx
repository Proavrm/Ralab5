import { formatDateFr, valueOrEmpty } from '@/components/rapports/RapportLaboShell'
import { buildRapportObraContext } from '@/lib/rapportObraContext'

/**
 * Section 1 — renseignements généraux (contexte chantier / client).
 * Même grille que la synthèse TV.
 */
export default function RapportLaboObraSection({
  essai,
  echantillon,
  context,
  title = 'RENSEIGNEMENTS GENERAUX',
}) {
  const ctx = context || buildRapportObraContext({ essai, echantillon })

  return (
    <section className="rapport-section rapport-section-general rapport-section-obra">
      <h2>1/ <span>{title}</span></h2>
      <div className="rapport-general-grid">
        <div className="rapport-field-list">
          <div><span>Client / MOA :</span><strong>{valueOrEmpty(ctx.client)}</strong></div>
          <div><span>Chantier :</span><strong>{valueOrEmpty(ctx.chantier)}</strong></div>
          <div><span>Affaire RST :</span><strong>{valueOrEmpty(ctx.affaire_rst)}</strong></div>
          <div><span>Demande :</span><strong>{valueOrEmpty(ctx.demande_ref)}</strong></div>
        </div>
        <div className="rapport-field-list">
          <div><span>Échantillon :</span><strong>{valueOrEmpty(ctx.echantillon_ref)}</strong></div>
          <div><span>Matériau :</span><strong>{valueOrEmpty(ctx.materiau)}</strong></div>
          <div><span>Provenance :</span><strong>{valueOrEmpty(ctx.provenance)}</strong></div>
          <div><span>Destination :</span><strong>{valueOrEmpty(ctx.destination)}</strong></div>
        </div>
      </div>
    </section>
  )
}

export function RapportLaboEssaiMetaSection({
  essai,
  computed = {},
  sectionNumber = 2,
  extraLeft = [],
  extraRight = [],
}) {
  return (
    <section className="rapport-section rapport-section-general rapport-section-essai-meta">
      <h2>{sectionNumber}/ <span>ESSAI — MÉTHODE ET CONDITIONS</span></h2>
      <div className="rapport-general-grid">
        <div className="rapport-field-list">
          <div><span>Opérateur :</span><strong>{valueOrEmpty(essai?.operateur)}</strong></div>
          <div><span>Date de l&apos;essai :</span><strong>{valueOrEmpty(formatDateFr(essai?.date_debut))}</strong></div>
          <div><span>Date de fin :</span><strong>{valueOrEmpty(formatDateFr(essai?.date_fin))}</strong></div>
          <div><span>Méthode :</span><strong>{valueOrEmpty(computed.methode)}</strong></div>
          {extraLeft.map((row) => (
            <div key={row.label}><span>{row.label} :</span><strong>{valueOrEmpty(row.value)}</strong></div>
          ))}
        </div>
        <div className="rapport-field-list">
          <div><span>Réf. essai :</span><strong>{valueOrEmpty(essai?.reference || essai?.id)}</strong></div>
          <div><span>Statut :</span><strong>{valueOrEmpty(essai?.statut)}</strong></div>
          {extraRight.map((row) => (
            <div key={row.label}><span>{row.label} :</span><strong>{valueOrEmpty(row.value)}</strong></div>
          ))}
        </div>
      </div>
    </section>
  )
}

export function RapportLaboNote({ children }) {
  if (!children) return null
  return <p className="rapport-essai-note">{children}</p>
}
