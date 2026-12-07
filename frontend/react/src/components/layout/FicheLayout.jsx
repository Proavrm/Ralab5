/**
 * Composants visuels partagés — style fiche Demande / Campagnes
 *
 * Tokens NGE ( aussi dans index.css :root et tailwind.config.js ) :
 *   nge #003170 | nge-dark #00224f | nge-deep #002C77 | nge-yellow #ffcc00
 *   border #dbe1ea | text #172033 | text-muted #69758a
 */
import { useLayoutEffect, useRef, useState } from 'react'
import { ChevronDown, ChevronRight } from 'lucide-react'
import { cn, formatDate } from '@/lib/utils'
import LabName from '@/components/laboratoire/LabName'

const STICKY_HEADER_HEIGHT = '--fiche-sticky-header'

function useStickyHeaderHeight() {
  const ref = useRef(null)
  useLayoutEffect(() => {
    const element = ref.current
    const parent = element?.parentElement
    if (!element || !parent) return undefined
    const apply = () => parent.style.setProperty(STICKY_HEADER_HEIGHT, `${element.offsetHeight}px`)
    apply()
    const observer = new ResizeObserver(apply)
    observer.observe(element)
    return () => {
      observer.disconnect()
      parent.style.removeProperty(STICKY_HEADER_HEIGHT)
    }
  }, [])
  return ref
}

export function FeuilleHeaderIdentity({ identity, tone = 'default', centered = false }) {
  if (!identity) return null
  const refs = [
    identity.affaireRst ? `Affaire RST ${identity.affaireRst}` : '',
    identity.demande ? `Demande ${identity.demande}` : '',
    identity.affaireNge ? `N° affaire NGE ${identity.affaireNge}` : '',
    identity.numeroEtude ? `N° étude ${identity.numeroEtude}` : '',
  ].filter(Boolean)
  if (!identity.chantier && refs.length === 0) return null
  const inverse = tone === 'inverse'
  return (
    <div className={centered ? 'min-w-0 max-w-full overflow-hidden leading-tight text-center' : 'min-w-0 flex-1 self-center overflow-hidden leading-tight'}>
      {identity.chantier ? (
        <div className={inverse ? 'truncate text-[13px] font-semibold text-white' : 'truncate text-[13px] font-semibold text-[#243044]'}>
          {identity.chantier}
        </div>
      ) : null}
      {refs.length ? (
        <div className={inverse ? 'truncate text-[11px] text-white/75' : 'truncate text-[11px] text-[#8a95a8]'}>
          {refs.join(' · ')}
        </div>
      ) : null}
    </div>
  )
}

export const PAGE_BG = 'radial-gradient(circle at top right, rgba(255,204,0,0.18), transparent 32%), linear-gradient(180deg, #f8fafc 0%, #f3f6fb 42%, #eef3fa 100%)'

export const DASHBOARD_HERO_GRADIENT = 'linear-gradient(135deg, #003170 0%, #00224f 74%, #001a3d 100%)'

export const DASHBOARD_HERO_BG = [
  'radial-gradient(circle at top left, rgba(255, 204, 0, 0.16), transparent 30%)',
  'radial-gradient(circle at 85% 100%, rgba(255, 204, 0, 0.08), transparent 42%)',
  DASHBOARD_HERO_GRADIENT,
].join(', ')

/** Hero NGE partagé — dashboards transverse, labo, technicien, responsable. */
export function DashboardHero({
  eyebrow,
  title,
  subtitle,
  children,
  aside,
  className,
  contentClassName,
  size = 'default',
}) {
  const shellClass = size === 'large' ? 'rounded-[24px] p-6' : 'rounded-[20px] p-6'
  const titleClass = size === 'large' ? 'text-3xl' : 'text-2xl'

  return (
    <div
      className={cn('relative overflow-hidden border border-[rgba(0,49,112,0.12)] text-white', shellClass, className)}
      style={{
        background: DASHBOARD_HERO_BG,
        boxShadow: '0 10px 34px rgba(0,49,112,0.08)',
      }}
    >
      <div className="absolute right-0 bottom-0 w-[270px] h-2.5 bg-[#ffcc00] rounded-tl-full" />
      <div className={cn('relative flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between', contentClassName)}>
        <div className="max-w-3xl">
          {eyebrow ? (
            <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-white/70">{eyebrow}</p>
          ) : null}
          <h1 className={cn('mt-2 font-semibold tracking-tight', titleClass)}>{title}</h1>
          {subtitle ? (
            <p className="mt-2 text-sm leading-relaxed text-white/80">{subtitle}</p>
          ) : null}
          {children}
        </div>
        {aside}
      </div>
    </div>
  )
}

export const DEMANDE_STAT_CLS = {
  'À qualifier': 'bg-[#f1efe8] text-[#5f5e5a]',
  Demande: 'bg-[#e6f1fb] text-[#185fa5]',
  'En Cours': 'bg-[#eaf3de] text-[#3b6d11]',
  Répondu: 'bg-[#eeedfe] text-[#534ab7]',
  Fini: 'bg-[#e0f5ef] text-[#0f6e56]',
  'Envoyé - Perdu': 'bg-[#fcebeb] text-[#a32d2d]',
  'À cadrer': 'bg-[#f1efe8] text-[#5f5e5a]',
  'En cours': 'bg-[#eaf3de] text-[#3b6d11]',
  Terminée: 'bg-[#e0f5ef] text-[#0f6e56]',
  Archivée: 'bg-[#eeedfe] text-[#534ab7]',
  Planifiée: 'bg-[#e6f1fb] text-[#185fa5]',
  Réalisée: 'bg-[#e0f5ef] text-[#0f6e56]',
  Annulée: 'bg-[#fcebeb] text-[#a32d2d]',
  Importée: 'bg-[#eeedfe] text-[#534ab7]',
  Ouverte: 'bg-[#eaf3de] text-[#3b6d11]',
  Clôturée: 'bg-[#e0f5ef] text-[#0f6e56]',
}

export const PRIO_CLS = {
  Basse: 'bg-[#f1efe8] text-[#5f5e5a]',
  Normale: 'bg-[#e6f1fb] text-[#185fa5]',
  Haute: 'bg-[#faeeda] text-[#854f0b]',
  Critique: 'bg-[#fcebeb] text-[#a32d2d]',
  Urgente: 'bg-[#fcebeb] text-[#a32d2d]',
}

export function computeUrgDate(demande) {
  if (!demande?.date_echeance || ['Fini', 'Envoyé - Perdu', 'Archivée'].includes(demande?.statut)) return null
  return (new Date(demande.date_echeance) - new Date()) / 86400000
}

export function FicheBadge({ s, map }) {
  const cls = (map || DEMANDE_STAT_CLS)[s] || 'bg-[#f1efe8] text-[#5f5e5a]'
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-1.5 text-[11px] font-black leading-none ${cls}`}>
      {s || '—'}
    </span>
  )
}

export function FieldCard({ label, value, highlight, className = '' }) {
  return (
    <div className={`min-w-0 rounded-[14px] px-3 py-2.5 ${highlight ? 'border border-[#efd36b] bg-gradient-to-b from-[#fffdf2] to-[#fbfcfe]' : 'border border-[#e4e9f1] bg-[#fbfcfe]'} ${className}`}>
      <div className="text-[10px] font-black uppercase tracking-[.09em] text-[#69758a]">{label}</div>
      <div className="mt-1.5 min-h-[22px] text-[13px] font-black text-[#172033] break-words">{value || '—'}</div>
    </div>
  )
}

export function MetricCard({ label, value, detail }) {
  return (
    <div className="relative overflow-hidden rounded-[10px] border border-[#dbe1ea] bg-white px-2.5 py-2">
      <div className="absolute top-0 left-0 w-full h-[2px]" style={{ background: 'linear-gradient(90deg, #ffcc00, transparent 78%)' }} />
      <div className="flex items-center justify-between gap-2">
        <span className="text-[8.5px] font-black uppercase tracking-[.11em] text-[#69758a] truncate">{label}</span>
        <span className="text-[8.5px] font-medium text-[#8a95a8] truncate text-right">{detail}</span>
      </div>
      <div className="mt-1 text-[16px] font-black leading-none text-[#003170]">{value}</div>
    </div>
  )
}

export function SectionCard({
  title,
  subtitle,
  chip,
  actions,
  children,
  technical,
  collapsible = false,
  defaultOpen = true,
  summary = null,
  bodyClassName = '',
}) {
  const [open, setOpen] = useState(Boolean(defaultOpen))
  const shown = !collapsible || open
  const titleClass = `font-black uppercase tracking-[.12em] ${technical ? 'text-[11px] text-[#536079]' : 'text-[13px] text-[#003170]'}`
  const heading = (
    <>
      <div className={titleClass}>{title}</div>
      {summary ? <div className="mt-0.5 text-[11px] font-semibold normal-case tracking-normal text-[#69758a]">{summary}</div> : subtitle ? <div className="mt-0.5 text-[11px] text-[#69758a]">{subtitle}</div> : null}
    </>
  )
  return (
    <section className={`section-card overflow-hidden rounded-[18px] border bg-white ${collapsible ? 'shrink-0' : ''} ${technical ? 'opacity-[.82] border-dashed border-[#dbe1ea] shadow-none' : 'border-[#dbe1ea] shadow-[0_6px_22px_rgba(0,49,112,0.06)]'}`}>
      <div
        className={`section-card-head flex justify-between items-center gap-3 px-5 py-2.5 ${shown ? 'border-b border-[#e5e9f0]' : ''} ${technical ? 'min-h-[40px] bg-[#f7f8fb]' : 'min-h-[44px]'}`}
        style={!technical ? { background: 'linear-gradient(90deg, #f8fafc 0%, #f8fafc 78%, #fff6cf 100%)' } : undefined}
      >
        {collapsible ? (
          <button type="button" className="flex min-w-0 flex-1 items-center gap-2 text-left" aria-expanded={open} onClick={() => setOpen((value) => !value)}>
            {open ? <ChevronDown size={16} className="shrink-0 text-[#003170]" aria-hidden="true" /> : <ChevronRight size={16} className="shrink-0 text-[#003170]" aria-hidden="true" />}
            <span className="min-w-0">{heading}</span>
          </button>
        ) : (
          <div>{heading}</div>
        )}
        <div className="flex items-center gap-2 flex-wrap justify-end">
          {chip}
          {actions}
        </div>
      </div>
      {shown ? <div className={`section-card-body ${technical ? 'p-3.5' : 'p-5'} ${bodyClassName}`}>{children}</div> : null}
    </section>
  )
}

export function FicheTopbar({ backLabel, onBack, eyebrow, title, subtitle, identity, centered = false, children }) {
  const ref = useStickyHeaderHeight()
  const sheetEyebrow = centered && /^feuille essai$/i.test(String(eyebrow || '').trim()) ? "Feuille d'essai" : eyebrow
  const heading = centered ? [title, subtitle].filter(Boolean).join(' · ') : title
  return (
    <div
      ref={ref}
      className="sticky top-0 z-20 shrink-0 border-b border-[#dbe1ea]"
      style={{ background: 'rgba(255,255,255,0.96)', boxShadow: '0 6px 24px rgba(0,49,112,0.08)', backdropFilter: 'blur(12px)' }}
    >
      <div style={{ height: '1px', background: 'linear-gradient(90deg, #003170 0%, #003170 70%, #ffcc00 70%, #ffcc00 100%)' }} />
      <div className="fiche-topbar-inner w-full max-w-full mx-auto px-6 flex flex-wrap items-center gap-1.5 py-1.5">
        {onBack ? (
          <button
            type="button"
            onClick={onBack}
            className="px-2.5 py-1 rounded-xl text-[#69758a] text-[11px] font-bold hover:bg-[#f3f6fb] hover:text-[#172033] transition-colors shrink-0 leading-none"
          >
            {backLabel}
          </button>
        ) : null}
        <div className={centered ? 'flex min-w-0 flex-1 flex-col items-center px-2 text-center leading-tight' : (identity ? 'min-w-0 shrink leading-tight' : 'flex-1 min-w-[220px] leading-tight')}>
          <div className={centered ? 'text-[#8a95a8] text-[10px] font-bold tracking-[.14em] uppercase' : 'text-[#8a95a8] text-[9px] font-bold tracking-[.12em] uppercase truncate'}>{sheetEyebrow}</div>
          <div className={centered ? 'text-[15px] font-black' : 'text-[13px] font-black truncate'}>{heading}</div>
          {!centered && subtitle ? <div className="text-[11px] font-bold text-[#69758a] truncate">{subtitle}</div> : null}
          {centered ? <FeuilleHeaderIdentity identity={identity} centered /> : null}
        </div>
        {centered ? null : <FeuilleHeaderIdentity identity={identity} />}
        {children}
      </div>
    </div>
  )
}

export function EmptyStateBox({ icon, title, description, action }) {
  return (
    <div className="rounded-[14px] border border-dashed border-[#dbe1ea] bg-[#f8fafc] px-4 py-8 flex flex-col items-center gap-3 text-center">
      <div className="text-[32px]">{icon}</div>
      <div className="text-[15px] font-black text-[#172033]">{title}</div>
      {description ? <div className="text-[13px] text-[#69758a] max-w-[480px] leading-6">{description}</div> : null}
      {action}
    </div>
  )
}

export function DemandeHero({ demande, badgeLabel = 'RaLab 5 · Demande RST' }) {
  if (!demande) return null
  const urgDate = computeUrgDate(demande)
  return (
    <section className="overflow-hidden rounded-[26px] border border-[#dbe1ea] bg-white" style={{ boxShadow: '0 10px 34px rgba(0,49,112,0.08)' }}>
      <div
        className="relative flex flex-wrap justify-between gap-6 text-white px-[30px] pt-[30px] pb-7"
        style={{ background: 'linear-gradient(135deg, #003170 0%, #00224f 74%, #001a3d 100%)' }}
      >
        <div className="absolute right-0 bottom-0 w-[270px] h-2.5 bg-[#ffcc00] rounded-tl-full" />
        <div>
          <div className="inline-flex items-center gap-2 mb-3.5 rounded-full border border-[rgba(255,204,0,0.55)] bg-[rgba(255,204,0,0.12)] px-2.5 py-1.5 text-[11px] font-black tracking-[.12em] uppercase">
            <span className="w-[9px] h-[9px] rounded-full bg-[#ffcc00]" style={{ boxShadow: '0 0 0 4px rgba(255,204,0,0.18)' }} />
            {badgeLabel}
          </div>
          <h1 className="text-[32px] font-black leading-none tracking-tight m-0">{demande.reference}</h1>
          <div className="mt-3 text-[20px] font-black">{demande.nature || demande.type_mission || '—'}</div>
          <div className="flex flex-wrap gap-x-6 gap-y-1.5 mt-2.5 text-[13px] text-white/80">
            {demande.affaire_ref ? <span>Affaire : <strong className="text-white">{demande.affaire_ref}</strong></span> : null}
            {demande.chantier ? <span>Chantier : <strong className="text-white">{demande.chantier}</strong></span> : null}
            {demande.client ? <span>Client : <strong className="text-white">{demande.client}</strong></span> : null}
            {demande.site ? <span>Site : <strong className="text-white">{demande.site}</strong></span> : null}
          </div>
        </div>
        <div className="min-w-[260px] max-w-[440px] rounded-[18px] border border-white/20 bg-white/[.11] p-4 text-right">
          <div className="flex flex-wrap justify-end gap-2">
            <FicheBadge s={demande.statut} />
            <FicheBadge s={demande.priorite} map={PRIO_CLS} />
          </div>
          <div className="mt-4 text-white/65 text-[11px] font-black tracking-[.12em] uppercase">Laboratoire</div>
          <div className="mt-1.5 text-[13px] font-black"><LabName code={demande.labo_code} /></div>
          {urgDate !== null ? (
            <div className={`mt-2 text-[12px] font-black ${urgDate < 0 ? 'text-[#ff6b6b]' : urgDate <= 7 ? 'text-[#ffcc00]' : 'text-white/70'}`}>
              {urgDate < 0 ? `Échéance dépassée (${Math.abs(Math.round(urgDate))}j)` : `Échéance dans ${Math.round(urgDate)}j`}
            </div>
          ) : null}
        </div>
      </div>
    </section>
  )
}

export function AffaireHero({ affaire, badgeLabel = 'RaLab 5 · Affaire RST' }) {
  if (!affaire) return null
  return (
    <section className="overflow-hidden rounded-[26px] border border-[#dbe1ea] bg-white" style={{ boxShadow: '0 10px 34px rgba(0,49,112,0.08)' }}>
      <div
        className="relative flex flex-wrap justify-between gap-6 text-white px-[30px] pt-[30px] pb-7"
        style={{ background: 'linear-gradient(135deg, #003170 0%, #00224f 74%, #001a3d 100%)' }}
      >
        <div className="absolute right-0 bottom-0 w-[270px] h-2.5 bg-[#ffcc00] rounded-tl-full" />
        <div>
          <div className="inline-flex items-center gap-2 mb-3.5 rounded-full border border-[rgba(255,204,0,0.55)] bg-[rgba(255,204,0,0.12)] px-2.5 py-1.5 text-[11px] font-black tracking-[.12em] uppercase">
            <span className="w-[9px] h-[9px] rounded-full bg-[#ffcc00]" style={{ boxShadow: '0 0 0 4px rgba(255,204,0,0.18)' }} />
            {badgeLabel}
          </div>
          <h1 className="text-[32px] font-black leading-none tracking-tight m-0">{affaire.reference}</h1>
          <div className="mt-3 text-[20px] font-black">{affaire.chantier || '—'}</div>
          <div className="flex flex-wrap gap-x-6 gap-y-1.5 mt-2.5 text-[13px] text-white/80">
            {affaire.client ? <span>Client : <strong className="text-white">{affaire.client}</strong></span> : null}
            {affaire.site ? <span>Site : <strong className="text-white">{affaire.site}</strong></span> : null}
            {affaire.responsable ? <span>Responsable : <strong className="text-white">{affaire.responsable}</strong></span> : null}
          </div>
        </div>
        <div className="min-w-[260px] max-w-[440px] rounded-[18px] border border-white/20 bg-white/[.11] p-4 text-right">
          <div className="flex flex-wrap justify-end gap-2">
            <FicheBadge s={affaire.statut} />
            {affaire.titulaire ? (
              <span className="inline-flex items-center rounded-full px-2.5 py-1.5 text-[11px] font-black leading-none bg-[#002C77] text-white">
                {affaire.titulaire}
              </span>
            ) : null}
          </div>
          <div className="mt-4 text-white/65 text-[11px] font-black tracking-[.12em] uppercase">Demandes</div>
          <div className="mt-1.5 text-[13px] font-black">
            {affaire.nb_demandes_actives ?? 0} active{(affaire.nb_demandes_actives ?? 0) !== 1 ? 's' : ''} / {affaire.nb_demandes ?? 0}
          </div>
          {affaire.date_ouverture ? (
            <div className="mt-2 text-[12px] font-black text-white/70">Ouverture {formatDate(affaire.date_ouverture)}</div>
          ) : null}
        </div>
      </div>
    </section>
  )
}

export function FichePageShell({ children, className }) {
  return (
    <div
      className={cn('fiche-page-shell flex flex-col h-full min-h-0 overflow-x-hidden', className)}
      style={{
        background: PAGE_BG,
        marginTop: 'calc(var(--app-main-pt, 1.5rem) * -1)',
        marginLeft: 'calc(var(--app-main-px, 1.5rem) * -1)',
        marginRight: 'calc(var(--app-main-px, 1.5rem) * -1)',
      }}
    >
      {children}
    </div>
  )
}

export function FicheMain({ children, className }) {
  return <div className={cn('fiche-main w-full max-w-full mx-auto px-7 py-4 flex flex-col gap-4', className)}>{children}</div>
}

/** Shell plein écran pour feuilles essai / terrain (DE, PMT, SC, VC…). */
export function WorksheetPageShell({ children, className }) {
  return (
    <div
      className={cn('flex flex-col h-full overflow-y-auto overflow-x-hidden', className)}
      style={{
        background: PAGE_BG,
        marginTop: 'calc(var(--app-main-pt, 1.5rem) * -1)',
        marginLeft: 'calc(var(--app-main-px, 1.5rem) * -1)',
        marginRight: 'calc(var(--app-main-px, 1.5rem) * -1)',
      }}
    >
      {children}
    </div>
  )
}

/** Même barre que les fiches Affaire, Demande et Passation. */
export function WorksheetTopbar({ backLabel = '← Retour', onBack, eyebrow, title, subtitle, identity, children }) {
  return (
    <FicheTopbar
      backLabel={backLabel}
      onBack={onBack}
      eyebrow={eyebrow}
      title={title}
      subtitle={subtitle}
      identity={identity}
      centered
    >
      {children}
    </FicheTopbar>
  )
}

/** Rangée secondaire sous WorksheetTopbar (sélecteurs, contexte). */
export function WorksheetSubbar({ children, className }) {
  return (
    <div
      className={cn('sticky z-10 shrink-0 flex flex-wrap items-center gap-2 border-b border-border bg-white/90 px-6 py-2.5', className)}
      style={{ top: `var(${STICKY_HEADER_HEIGHT}, 0px)` }}
    >
      {children}
    </div>
  )
}

export function WorksheetMain({ children, className }) {
  return <div className={cn('mx-auto flex w-full max-w-[1280px] flex-1 flex-col gap-4 px-6 py-4', className)}>{children}</div>
}
