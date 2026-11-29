import ToolPictogram from '@/components/implantation/ToolPictogram'
import { AffaireSelectControl, useImplantationAffaire } from '@/components/implantation/ImplantationFrame'
import { IMPLANTATION_TOOLS, toolAvailabilityLabel } from '@/lib/implantation/toolsCatalog'

export default function OutilsImplantationPage() {
  const affaireState = useImplantationAffaire()

  return (
    <div className="mx-auto flex w-full max-w-[1100px] flex-col gap-4 py-2">
      <header className="flex flex-col gap-3">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-text-muted">Implantation</p>
          <h1 className="text-xl font-semibold text-text">Outils d’implantation</h1>
          <p className="mt-1 max-w-2xl text-sm text-text-muted">
            Choisissez le mode d’implantation adapté à l’intervention. L’ouverture d’un outil demandera une affaire autorisée.
          </p>
        </div>
        <AffaireSelectControl {...affaireState} id="implantation-outils-affaire" tone="dark" />
        <p className="text-[12px] text-text-muted">Aucun outil ne s’ouvre dans cette consultation.</p>
      </header>
      <ul className="grid gap-3 md:grid-cols-2">
        {IMPLANTATION_TOOLS.map((tool) => (
          <li key={tool.id} className="overflow-hidden rounded-xl border border-border bg-white">
            <ToolPictogram id={tool.id} />
            <div className="border-t border-border px-4 py-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <h2 className="text-sm font-semibold text-text">{tool.label}</h2>
                <span className="rounded-full border border-border px-2 py-0.5 text-[11px] text-text-muted">{toolAvailabilityLabel(tool.availability)}</span>
              </div>
              <p className="mt-1 text-sm text-text-muted">{tool.summary}</p>
              <p className="mt-2 text-[12px] text-text">{tool.uses.join(' · ')}</p>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}
