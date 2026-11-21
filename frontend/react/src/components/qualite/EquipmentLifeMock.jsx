import { useState } from 'react'

export const LIFE_MOCK_NOTE = 'Exemple fictif — rien n’est enregistré.'

export const LIFE_MOCK_EVENTS = [
  { date: '12-11-2026', intervention: 'Prêt', etat: 'Sorti', statut: 'En cours', intervenant: 'LC — La Chavane', document: '—', family: 'mouvement' },
  { date: '02-09-2026', intervention: 'Retour de prêt', etat: 'Rendu', statut: 'Clôturé', intervenant: 'PDC — Pont-du-Château', document: '—', family: 'mouvement' },
  { date: '15-06-2026', intervention: 'Transfert', etat: 'Déplacé', statut: 'Clôturé', intervenant: 'SP — Saint-Priest', document: '—', family: 'mouvement' },
  { date: '03-03-2026', intervention: "Changement d'état", etat: 'En service', statut: 'Appliqué', intervenant: 'Responsable matériel', document: '—', family: 'mouvement' },
  { date: '02-11-2026', intervention: 'SAV', etat: 'En SAV', statut: 'En cours', intervenant: 'CERIB', document: 'SAV-2026-014', family: 'sav' },
  { date: '18-10-2026', intervention: 'Retour SAV', etat: 'En service', statut: 'Clôturé', intervenant: 'CERIB', document: 'SAV-2026-011', family: 'sav' },
  { date: '04-06-2026', intervention: 'Maintenance', etat: 'En maintenance', statut: 'Réalisée', intervenant: 'Atelier interne', document: 'MAINT-2026-008', family: 'sav' },
  { date: '22-01-2026', intervention: 'Réparation', etat: 'En service', statut: 'Clôturée', intervenant: 'Constructeur', document: 'REP-2026-002', family: 'sav' },
  { date: '29-01-2025', intervention: 'Vérification périodique', etat: 'Conforme', statut: 'En service', intervenant: 'CERIB', document: 'M_YB250078', family: 'metro' },
  { date: '08-07-2025', intervention: 'Étalonnage', etat: 'Valide', statut: 'En service', intervenant: 'CERIB', document: 'M_EXEMPLE', family: 'metro' },
]

const LOAN_ACTIONS = ['Prêter', 'Enregistrer un retour', 'Transférer', 'Localisation']
const SAV_ACTIONS = ['Envoyer en SAV', 'Retour SAV', 'Maintenance', 'Réparation']

function SectionTitle({ children }) {
  return (
    <div className="flex items-center justify-between gap-2 mb-2">
      <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted">{children}</h3>
      <span className="text-[10px] uppercase tracking-wide text-text-muted">Mockup</span>
    </div>
  )
}

function ActionRow({ labels }) {
  return (
    <div className="mt-2">
      <div className="flex flex-wrap gap-x-3 gap-y-1">
        {labels.map((label) => (
          <button
            key={label}
            type="button"
            className="text-[11px] text-nge hover:underline"
            title="Mockup — cette action n’est pas encore branchée"
          >
            {label}
          </button>
        ))}
      </div>
      <p className="text-[10px] text-text-muted mt-1">Actions prévues, sans effet dans ce mockup.</p>
    </div>
  )
}

function HistoryBlock({ title, events }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="mt-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-bold uppercase tracking-wide text-text-muted">{title}</span>
        <button type="button" className="text-[11px] text-nge hover:underline" onClick={() => setOpen((value) => !value)}>
          {open ? 'Replier' : `Consulter (${events.length})`}
        </button>
      </div>
      {!open ? (
        <p className="text-xs text-text-muted mt-1">{events.length} ligne(s) d’exemple. Le détail reste disponible.</p>
      ) : (
        <div className="mt-2 flex flex-col gap-1">
          {events.map((event) => (
            <div key={`${event.date}-${event.intervention}`} className="text-xs">
              <span className="font-medium">{event.date}</span>
              {' · '}{event.intervention}
              {' · '}{event.etat}
              {' · '}{event.intervenant}
            </div>
          ))}
          <p className="text-[10px] text-text-muted">{LIFE_MOCK_NOTE}</p>
        </div>
      )}
    </div>
  )
}

function Fact({ label, value, example = false }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-[10px] text-text-muted">{label}</span>
      <span className="text-[13px] font-medium">
        {value || '—'}
        {example ? <span className="ml-1 text-[10px] font-normal uppercase tracking-wide text-text-muted">exemple</span> : null}
      </span>
    </div>
  )
}

function FoldedSection({ title, summary, children }) {
  const [open, setOpen] = useState(false)
  return (
    <section className="border-t border-border pt-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-[11px] font-bold uppercase tracking-wide text-text-muted">{title}</h3>
        <button type="button" className="text-[11px] text-nge hover:underline" onClick={() => setOpen((value) => !value)}>
          {open ? 'Replier' : 'Consulter'}
        </button>
      </div>
      {open ? children : <p className="text-xs text-text-muted mt-1">{summary}</p>}
    </section>
  )
}

export default function EquipmentLifeSections({ ownerLabel, equipmentStatus }) {
  return (
    <section className="border-t border-border pt-4">
      <SectionTitle>Situation</SectionTitle>
      <p className="text-[10px] text-text-muted mb-2">{LIFE_MOCK_NOTE}</p>
      <div className="grid grid-cols-2 gap-3">
        <Fact label="Laboratoire propriétaire" value={ownerLabel} />
        <Fact label="Laboratoire utilisateur" value="LC — La Chavane" example />
        <Fact label="Localisation actuelle" value="Atelier métrologie" example />
        <Fact label="Affectation" value="Pesées laboratoire" example />
        <Fact label="État matériel" value={equipmentStatus} />
        <Fact label="Prêt éventuel" value="Prêt en cours" example />
        <Fact label="SAV éventuel" value="En SAV" example />
      </div>
    </section>
  )
}

export function EquipmentLifeFolded() {
  const movements = LIFE_MOCK_EVENTS.filter((event) => event.family === 'mouvement')
  const services = LIFE_MOCK_EVENTS.filter((event) => event.family === 'sav')

  return (
    <>
      <FoldedSection title="Prêts / Mouvements" summary="Exemple fictif. Le détail reste disponible.">
        <div className="rounded border border-border px-3 py-2 mt-2">
          <div className="flex items-center justify-between gap-2">
            <div className="text-sm font-semibold">Prêt en cours</div>
            <span className="text-[10px] uppercase tracking-wide text-text-muted">Exemple</span>
          </div>
          <div className="text-xs mt-1">Laboratoire / site destinataire : LC — La Chavane</div>
          <div className="text-xs">Date de départ : 12-11-2026</div>
          <div className="text-xs">Retour prévu : 20-11-2026</div>
        </div>
        <ActionRow labels={LOAN_ACTIONS} />
        <HistoryBlock title="Historique des mouvements" events={movements} />
      </FoldedSection>

      <FoldedSection title="SAV / Maintenance" summary="Exemple fictif. Le détail reste disponible.">
        <div className="rounded border border-border px-3 py-2 mt-2">
          <div className="flex items-center justify-between gap-2">
            <div className="text-sm font-semibold">En SAV</div>
            <span className="text-[10px] uppercase tracking-wide text-text-muted">Exemple</span>
          </div>
          <div className="text-xs mt-1">Prestataire : CERIB</div>
          <div className="text-xs">Départ : 02-11-2026 · Retour prévu : 16-11-2026</div>
          <div className="text-xs text-text-muted mt-1">Autres situations prévues : Aucun SAV, En maintenance, En réparation.</div>
        </div>
        <ActionRow labels={SAV_ACTIONS} />
        <HistoryBlock title="Historique SAV / maintenance" events={services} />
      </FoldedSection>
    </>
  )
}
