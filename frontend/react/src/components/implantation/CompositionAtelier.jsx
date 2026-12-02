import { useEffect, useMemo, useState } from 'react'
import ImplantationMark from '@/components/implantation/ImplantationMark'
import {
  activeView,
  addCompositionView,
  canOpenComposition,
  centerComposition,
  createCompositionSession,
  deleteCompositionView,
  dragCompositionPlan,
  duplicateCompositionView,
  fitCompositionPlan,
  fitCompositionPoints,
  inspectComposition,
  moveCompositionView,
  renameCompositionView,
  resetCompositionFraming,
  samePublication,
  selectCompositionView,
  setCompositionOrientation,
  setCompositionRotation,
  setCompositionZoom,
  stepCompositionZoom,
  toggleCompositionPoint,
} from '@/lib/implantation/compositionSession'
import { resolvePrintProperties } from '@/lib/implantation/restitutionGraphic'
import { PMT_ANNEXE_LEGENDE } from '@/lib/implantation/pmtAnnexeProfiles'

const MILLIMETRE = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

function shownPointIdentification(point) {
  return String(point?.identification_metier || point?.identification || '').trim()
}

export function useCompositionWorkshop({ enabled, context, points, bounds }) {
  const [open, setOpen] = useState(false)
  const [session, setSession] = useState(null)
  const [tool, setTool] = useState('cadrage')
  const [focusId, setFocusId] = useState(null)
  const view = activeView(session)
  const report = useMemo(() => (view ? inspectComposition(view, points) : null), [view, points])

  useEffect(() => {
    if (!open || !session) return
    if (!samePublication(session, context.revisionId)) {
      setOpen(false)
      setSession(null)
    }
  }, [open, session, context.revisionId])

  function enter() {
    if (!enabled) return
    setSession(createCompositionSession({
      ...context,
      bounds,
      pointIds: points.map((point) => point.id),
    }))
    setTool('cadrage')
    setFocusId(null)
    setOpen(true)
  }

  function close() {
    setOpen(false)
    setSession(null)
  }

  function change(updater) {
    setSession((current) => (current ? updater(current) : current))
  }

  const overlay = open && view && report && samePublication(session, context.revisionId)
    ? (
      <CompositionOverlay
        view={view}
        points={points}
        report={report}
        focusId={focusId}
        onSelect={setFocusId}
      />
    )
    : null

  return {
    open,
    allowed: enabled,
    tool,
    enter,
    close,
    overlay,
    wheelMode: open ? 'composition' : 'consultation',
    onWheel: (direction) => change((current) => stepCompositionZoom(current, direction)),
    onPlanDrag: (delta) => change((current) => dragCompositionPlan(current, delta)),
    toolbar: open ? (
      <CompositionToolbar
        tool={tool}
        onTool={setTool}
        onClose={close}
        onStep={(direction, coarse) => change((current) => stepCompositionZoom(current, direction, coarse))}
        onFit={() => change((current) => fitCompositionPlan(current, bounds))}
        onFitPoints={() => change((current) => fitCompositionPoints(current, points))}
        onCenter={() => change((current) => centerComposition(current, bounds))}
        onReset={() => change((current) => resetCompositionFraming(current))}
      />
    ) : null,
    left: open && session && view && report ? (
      <CompositionList
        session={session}
        view={view}
        points={points}
        report={report}
        publication={context.publicationLabel}
        focusId={focusId}
        onSelectView={(vueId) => change((current) => selectCompositionView(current, vueId))}
        onAdd={() => change((current) => addCompositionView(current, { ...context, bounds }))}
        onDuplicate={() => change((current) => duplicateCompositionView(current))}
        onMove={(direction) => change((current) => moveCompositionView(current, direction))}
        onDelete={() => change((current) => deleteCompositionView(current))}
        onTogglePoint={(pointId) => change((current) => toggleCompositionPoint(current, pointId))}
        onFocus={setFocusId}
      />
    ) : null,
    right: open && view && report ? (
      <CompositionProperties
        view={view}
        report={report}
        onRename={(nom) => change((current) => renameCompositionView(current, nom))}
        onOrientation={(orientation) => change((current) => setCompositionOrientation(current, orientation))}
        onRotation={(degrees) => change((current) => setCompositionRotation(current, degrees))}
        onZoom={(facteur) => change((current) => setCompositionZoom(current, facteur))}
      />
    ) : null,
    status: open && view ? `Recette provisoire · ${view.nom} · facteur ${MILLIMETRE.format(view.frame.facteur_projection)} mm/unité · non enregistré` : '',
  }
}

export { canOpenComposition }

function CompositionToolbar({ tool, onTool, onClose, onStep, onFit, onFitPoints, onCenter, onReset }) {
  return (
    <>
      <ToolButton pressed={tool === 'cadrage'} title="Déplacer le plan dans le cadre, sans changer la vue de consultation" onClick={() => onTool('cadrage')}>Plan</ToolButton>
      <ToolButton pressed={tool === 'pan'} title="Déplacer la vue de consultation, sans changer le cadrage d’impression" onClick={() => onTool('pan')}>Vue</ToolButton>
      <ToolButton title="Pas de restitution −1 %" onClick={() => onStep(-1, false)}>−1 %</ToolButton>
      <ToolButton title="Pas de restitution +1 %" onClick={() => onStep(1, false)}>+1 %</ToolButton>
      <ToolButton title="Pas de restitution −10 %" onClick={() => onStep(-1, true)}>−10 %</ToolButton>
      <ToolButton title="Pas de restitution +10 %" onClick={() => onStep(1, true)}>+10 %</ToolButton>
      <ToolButton title="Ajuster le plan dans le cadre" onClick={onFit}>Ajuster le plan</ToolButton>
      <ToolButton title="Ajuster autour des implantations concernées" onClick={onFitPoints}>Ajuster les points</ToolButton>
      <ToolButton title="Centrer la composition" onClick={onCenter}>Centrer</ToolButton>
      <ToolButton title="Revenir au cadrage initial de la vue" onClick={onReset}>Réinitialiser</ToolButton>
      <ToolButton title="Fermer la recette sans enregistrer" onClick={onClose}>Quitter</ToolButton>
    </>
  )
}

function CompositionList({ session, view, points, report, publication, focusId, onSelectView, onAdd, onDuplicate, onMove, onDelete, onTogglePoint, onFocus }) {
  const selected = new Set(view.pointIds)
  const issues = new Set([...report.outside, ...report.clippedSymbols, ...report.clippedLabels])
  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-auto">
      <p className="border-b border-border px-3 py-2 text-[12px] font-semibold text-[#172033]">Vues de restitution</p>
      <ul className="px-2 py-1">
        {session.vues.slice().sort((left, right) => left.ordre - right.ordre).map((item) => (
          <li key={item.vue_id}>
            <button type="button" className={`block w-full truncate rounded px-2 py-1 text-left text-[13px] ${item.vue_id === view.vue_id ? 'bg-[#e7eef8] font-semibold' : ''}`} onClick={() => onSelectView(item.vue_id)}>
              {item.ordre}. {item.nom}
            </button>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-1 px-2 pb-2">
        <Mini onClick={onAdd}>Ajouter</Mini>
        <Mini onClick={onDuplicate}>Dupliquer</Mini>
        <Mini onClick={() => onMove(-1)}>Monter</Mini>
        <Mini onClick={() => onMove(1)}>Descendre</Mini>
        <Mini onClick={onDelete}>Supprimer</Mini>
      </div>
      <p className="border-t border-border px-3 py-2 text-[12px] text-text-muted">Publication n° {session.revisionId}{publication ? ` · ${publication}` : ''}</p>
      <p className="px-3 pb-1 text-[12px] font-semibold text-[#172033]">Implantations concernées</p>
      <ul className="px-2">
        {points.map((point) => (
          <li key={point.id} className={`mb-1 flex items-center gap-2 rounded px-2 py-1 ${focusId === point.id ? 'bg-[#fff4cc]' : ''}`}>
            <input type="checkbox" checked={selected.has(point.id)} aria-label={`Inclure ${shownPointIdentification(point) || 'point'}`} onChange={() => onTogglePoint(point.id)} />
            <button type="button" className="min-w-0 flex-1 truncate text-left text-[13px]" onClick={() => onFocus(point.id)}>
              {shownPointIdentification(point) || 'Sans nom'}
            </button>
          </li>
        ))}
      </ul>
      <div className="border-t border-border px-3 py-2 text-[12px]">
        <p>{report.total} concernée{report.total > 1 ? 's' : ''} · {report.inside} dans le cadre</p>
        <IssueList title="Hors cadre" ids={report.outside} points={points} onFocus={onFocus} />
        <IssueList title="Symboles coupés" ids={report.clippedSymbols} points={points} onFocus={onFocus} />
        <IssueList title="Libellés coupés" ids={report.clippedLabels} points={points} onFocus={onFocus} />
        {report.legend.depassement ? <p className="mt-1 text-red-800">La légende dépasse la réservation.</p> : null}
        {issues.size === 0 && !report.legend.depassement ? <p className="mt-1 text-text-muted">Aucun écart de cadrage signalé.</p> : null}
      </div>
    </div>
  )
}

function CompositionProperties({ view, report, onRename, onOrientation, onRotation, onZoom }) {
  const zone = view.zone_nominale_mm
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-auto px-3 py-2 text-[12px]">
      <p className="font-semibold uppercase tracking-[0.12em] text-text-muted">Recette provisoire</p>
      <label className="block">Nom de la vue
        <input className="mt-1 w-full rounded border border-border px-2 py-1 text-[13px]" value={view.nom} onChange={(event) => onRename(event.target.value)} />
      </label>
      <label className="block">Orientation
        <select className="mt-1 w-full rounded border border-border px-2 py-1 text-[13px]" value={view.orientation} onChange={(event) => onOrientation(event.target.value)}>
          <option value="portrait">Portrait · pmt.annexe.portrait</option>
          <option value="paysage">Paysage · pmt.annexe.paysage</option>
        </select>
      </label>
      <p>Zone nominale {MILLIMETRE.format(zone.largeur)} × {MILLIMETRE.format(zone.hauteur)} mm. Ce n’est pas une zone effective vérifiée. Les réservations du modèle ne sont pas déduites.</p>
      <p>Cadre {MILLIMETRE.format(report.legend.cadre_mm.largeur)} × {MILLIMETRE.format(report.legend.cadre_mm.hauteur)} mm après la légende.</p>
      <label className="block">Rotation de présentation
        <input className="mt-1 w-full rounded border border-border px-2 py-1 text-[13px]" type="number" min="-180" max="180" step="1" value={view.frame.rotation_presentation_deg} onChange={(event) => onRotation(event.target.value)} />
      </label>
      <label className="block">Facteur de restitution
        <input className="mt-1 w-full rounded border border-border px-2 py-1 text-[13px]" type="number" min="0" step="0.01" value={view.frame.facteur_projection} onChange={(event) => onZoom(event.target.value)} />
      </label>
      <p>La molette et les pas modifient ce facteur. Le zoom de consultation reste dans la barre, sur Vue.</p>
      <p className="text-text-muted">Légende sous le plan, mesure de texte provisoire, police cible Century Gothic. Une légende vide ne réserve pas de surface.</p>
      <p className="text-text-muted">Cet état n’est pas une composition enregistrée. Il disparaît en quittant la recette.</p>
    </div>
  )
}

function CompositionOverlay({ view, points, report, focusId, onSelect }) {
  const frame = view.frame
  const scale = frame.facteur_projection || 1
  const width = frame.largeur_mm / scale
  const height = frame.hauteur_mm / scale
  const selected = new Set(view.pointIds)
  const legend = report.legend
  return (
    <div className="pointer-events-none absolute left-0 top-0" style={{ zIndex: 1800 }}>
      <div
        data-composition-frame="true"
        className="absolute border-2 border-[#003170]"
        style={{
          left: frame.centre_referentiel.x,
          top: frame.centre_referentiel.y,
          width,
          height,
          transform: `translate(-50%, -50%) rotate(${-frame.rotation_presentation_deg}deg)`,
          boxShadow: '0 0 0 9999px rgba(23, 32, 51, 0.38)',
        }}
      >
        {legend.lignes.length > 0 ? (
          <div
            className="absolute left-0 text-[#172033]"
            style={{
              top: height + legend.espacement_mm / scale,
              width,
              fontFamily: 'Century Gothic, sans-serif',
            }}
          >
            {legend.lignes.map((row, index) => (
              <div key={row.map((item) => item.signature).join('|')} className="flex flex-wrap" style={{ marginTop: index === 0 ? 0 : PMT_ANNEXE_LEGENDE.interligne_mm / scale, columnGap: PMT_ANNEXE_LEGENDE.gouttiere_mm / scale }}>
                {row.map((item) => (
                  <span key={item.signature} className="inline-flex items-center" style={{ gap: 1.5 / scale }}>
                    <ImplantationMark symbol={item.symbole} color={item.couleur} size={item.taille_mm / scale} labelVisible={false} realized={item.etat === 'realise'} />
                    <span style={{ fontSize: (item.texte_pt * 25.4) / 72 / scale }}>{item.signification}</span>
                  </span>
                ))}
              </div>
            ))}
          </div>
        ) : null}
      </div>
      {points.filter((point) => selected.has(point.id)).map((point) => {
        const physical = resolvePrintProperties(point)
        const problem = report.outside.includes(point.id) || report.clippedSymbols.includes(point.id) || report.clippedLabels.includes(point.id)
        return (
          <button
            key={point.id}
            type="button"
            data-implantation={point.id}
            title={shownPointIdentification(point)}
            className="pointer-events-auto absolute"
            style={{ left: point.x, top: point.y, transform: 'translate(-50%, -50%)', outline: problem || focusId === point.id ? '2px solid #9b1c1c' : 'none' }}
            onPointerDown={(event) => {
              event.stopPropagation()
              onSelect(point.id)
            }}
          >
            <ImplantationMark
              symbol={point.symbole || 'cercle'}
              color={point.couleur || '#003170'}
              strokeColor={point.couleur_contour || null}
              fillColor={point.couleur_remplissage || null}
              textColor={point.couleur_texte || null}
              filled={point.remplissage == null ? null : Boolean(point.remplissage)}
              size={physical.taille_mm / scale}
              strokeWidth={(physical.epaisseur_mm / physical.taille_mm) * 16}
              rotation={Number(point.rotation) || 0}
              identification={shownPointIdentification(point)}
              labelVisible={point.libelle_visible !== false}
              textSize={(physical.texte_pt * 25.4) / 72 / scale}
              labelPosition={physical.position}
              labelOffset={physical.decalage_mm / scale}
              textRotation={Number(point.rotation_texte) || 0}
              realized={point.etat === 'realise'}
              selected={focusId === point.id}
            />
          </button>
        )
      })}
    </div>
  )
}

function IssueList({ title, ids, points, onFocus }) {
  if (!ids.length) return null
  return (
    <div className="mt-1">
      <p className="font-semibold text-red-800">{title}</p>
      {ids.map((id) => {
        const point = points.find((item) => item.id === id)
        return (
          <button key={id} type="button" className="block max-w-full truncate text-left text-[#172033]" onClick={() => onFocus(id)}>
            {point ? shownPointIdentification(point) || 'Sans nom' : id}
          </button>
        )
      })}
    </div>
  )
}

function ToolButton({ children, pressed = false, title, onClick }) {
  return (
    <button type="button" title={title} aria-pressed={pressed} onClick={onClick} className={`rounded-md px-2.5 py-1 text-[12px] font-medium ${pressed ? 'bg-nge text-white' : 'text-text hover:bg-[#eef3fa]'}`}>
      {children}
    </button>
  )
}

function Mini({ children, onClick }) {
  return <button type="button" className="rounded border border-border px-1.5 py-0.5 text-[11px]" onClick={onClick}>{children}</button>
}
