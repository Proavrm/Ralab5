import { useMemo, useState } from 'react'
import { collectBlockingGaps, gapFieldsForLayer } from '@/lib/alizeMissingInputs'
import Input, { Select, Textarea } from '@/components/ui/Input'
import { SectionCard } from '@/components/layout/FicheLayout'
import { SOURCE_TYPES, SourceChip, tracedValueOf } from '@/lib/tracedValue'
import {
  PROPERTY_FIELDS,
  baseMaterialCode,
  formatNumber,
  appliedSheet,
  propertyOriginLabel,
  layerHasNormativeApplied,
  layerHasCatalogApplied,
  layerHasManual,
} from '@/lib/materialPropertyPicker'
import { applyGelDocumentReference, gelInputsChanged, persistableGel, suggestHnM } from '@/lib/gelGovernance'

function num(v) {
  if (v == null || v === '') return null
  if (typeof v === 'object' && v.value != null) return Number(v.value)
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

function fmt(v, digits = 1, unit = '') {
  const n = num(v)
  if (n == null) return '—'
  const text = Number.isInteger(n) && digits === 0 ? String(n) : n.toFixed(digits)
  return unit ? `${text} ${unit}` : text
}

function CalcCell({ children }) {
  return <span className="font-semibold tabular-nums text-[#003170]">{children}</span>
}

function sparkline(series, yKey, color) {
  const pts = (series || []).filter((row) => row[yKey] != null && row.t_j != null)
  if (pts.length < 2) return null
  const xs = pts.map((row) => Number(row.t_j))
  const ys = pts.map((row) => Number(row[yKey]))
  const x0 = Math.min(...xs)
  const x1 = Math.max(...xs)
  const y0 = Math.min(...ys)
  const y1 = Math.max(...ys)
  const w = 220
  const h = 64
  const path = pts.map((row, index) => {
    const x = 4 + ((Number(row.t_j) - x0) / (x1 - x0 || 1)) * (w - 8)
    const y = h - 8 - ((Number(row[yKey]) - y0) / ((y1 - y0) || 1)) * (h - 16)
    return `${index ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`
  }).join(' ')
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="h-16 w-full" role="img">
      <path d={path} fill="none" stroke={color} strokeWidth="1.6" />
    </svg>
  )
}

function FrostSeriesCharts({ gelRes }) {
  const series = gelRes?.alize_1d?.series || []
  if (series.length < 2) return null
  const cards = [
    ['Transmission du gel — Q plateforme', 'q_platform', '#003170'],
    ['Température de surface', 't_surface', '#003170'],
    ['Température à la plateforme', 't_platform', '#b45309'],
    ['Indice de gel de surface', 'is', '#003170'],
    ['Indice de gel à la plateforme', 'i_platform', '#0f766e'],
    ['Front de gel', 'zgel_m', '#9f1239'],
  ]
  return (
    <div className="mt-2 grid grid-cols-1 gap-2 md:grid-cols-2">
      {cards.map(([title, key, color]) => (
        <div key={key} className="rounded border border-[#dbe1ea] bg-white px-2 py-1">
          <div className="text-[10px] font-bold uppercase text-[#003170]">{title}</div>
          {sparkline(series, key, color)}
        </div>
      ))}
    </div>
  )
}

function isAraseOrPf(layer) {
  const fn = String(layer?.fonction || '').toLowerCase()
  const fam = String(layer?.famille || '').toLowerCase()
  const code = String(layer?.materiau || '').toUpperCase()
  return code.startsWith('PF') || fn === 'plateforme' || fn === 'arase' || fam.includes('plateforme') || fam.includes('arase')
}

export function StructureLevels({ layers, platform }) {
  const araseE = platform?.arase?.E ?? platform?.arase?.module ?? platform?.module_pf
  const pfVisee = platform?.plateforme?.classe_plateforme_visee || platform?.plateforme?.classe_visee || platform?.classe_visee
  const pfCalcul = platform?.plateforme?.classe_plateforme
  const ePfCalcul = platform?.plateforme?.module_plateforme_calcul
  const rows = []
  rows.push({ key: 'ch', label: 'CHAUSSÉE', kind: 'header' })
  ;(layers || []).forEach((layer, i) => {
    if (isAraseOrPf(layer)) return
    const blob = `${layer.materiau || ''} ${layer.fonction || ''}`.toLowerCase()
    const isMac = blob.includes('machefer') || blob.includes('mâchefer')
    if (isMac) {
      rows.push({
        key: `tete-${i}`,
        label: 'TÊTE DE PLATEFORME',
        kind: 'level',
        note: [
          pfVisee ? `PF visée ${pfVisee}` : null,
          pfCalcul ? `classe calcul ${pfCalcul}` : null,
          ePfCalcul != null && ePfCalcul !== '' ? `E PF calcul ${ePfCalcul} MPa` : null,
          'niveau QPF',
        ].filter(Boolean).join(' · '),
      })
    }
    rows.push({
      key: `l-${i}`,
      label: layer.materiau || layer.fonction || `Couche ${i + 1}`,
      ep: layer.epaisseur,
      e: layer.module,
      fn: layer.fonction,
      kind: isMac ? 'forme' : 'layer',
    })
  })
  rows.push({
    key: 'arase',
    label: 'ARASE',
    e: araseE,
    kind: 'arase',
    note: 'εz mécanique · demi-espace',
  })
  rows.push({ key: 'sol', label: 'SOL SUPPORT', kind: 'hint' })
  return (
    <SectionCard title="Niveaux de la structure" technical>
      <div className="space-y-1">
        {rows.map((row) => (
          <div
            key={row.key}
            className={`flex items-center justify-between rounded border px-2 py-1 text-[12px] ${
              row.kind === 'header' ? 'border-[#003170] bg-[#003170] font-bold text-white'
                : row.kind === 'level' ? 'border-amber-300 bg-amber-50 font-semibold text-amber-950'
                  : row.kind === 'arase' ? 'border-[#003170] bg-[#e8eef6] font-semibold text-[#003170]'
                    : row.kind === 'forme' ? 'border-slate-300 bg-slate-50'
                      : row.kind === 'hint' ? 'border-dashed border-[#dbe1ea] text-text-muted'
                        : 'border-[#e5e9f0] bg-white'
            }`}
          >
            <span>
              {row.label}
              {row.fn && row.kind === 'layer' ? <span className="ml-1 font-normal text-text-muted">· {row.fn}</span> : null}
              {row.note ? <span className="ml-1 font-normal text-[11px] opacity-80">({row.note})</span> : null}
            </span>
            <span className="tabular-nums">
              {row.ep != null && row.ep !== '' ? `${row.ep} cm` : ''}
              {row.e != null && row.e !== '' ? `${row.ep != null && row.ep !== '' ? ' · ' : ''}E = ${row.e} MPa` : ''}
            </span>
          </div>
        ))}
      </div>
      <p className="mt-1 text-[10px] text-text-muted">
        L’arase n’est pas la classe PF visée. QPF est à la tête de plateforme ; εz est au sommet de l’arase.
      </p>
    </SectionCard>
  )
}

const RECAP_FIELDS = PROPERTY_FIELDS

export function MaterialSourceRecap({ layers, params, traffic = {}, platform = {} }) {
  const rows = (layers || []).filter((layer) => !isAraseOrPf(layer))
  const gaps = useMemo(
    () => collectBlockingGaps({ layers, traffic, platform, params }),
    [layers, traffic, platform, params],
  )
  if (!rows.length) return null
  return (
    <SectionCard title="Récapitulatif matériau" technical>
      <div className="space-y-3">
        {rows.map((layer, index) => {
          const sheet = appliedSheet(layer)
          const principal = sheet.ftpAvailable
            ? `FTP ${sheet.ftpRef}`.trim()
            : layerHasNormativeApplied(layer)
              ? 'Normatif'
              : layerHasCatalogApplied(layer)
                ? 'Catalogue — à confirmer'
                : layerHasManual(layer)
                  ? 'Manuel'
                  : 'Catalogue — à confirmer'
          const base = baseMaterialCode(layer.materiau)
          return (
            <div key={layer.id || `${layer.materiau || 'mat'}-${index}`} className="rounded border border-[#e5e9f0] p-2">
              <div className="text-[12px] font-semibold text-[#172033]">Matériau : {layer.materiau || base || '—'}</div>
              <div className="text-[12px] text-[#172033]">Source principale : {principal}</div>
              {sheet.ftpAvailable ? (
                <div className="mt-1 rounded border border-teal-400 bg-teal-50 px-2 py-1">
                  <div className="text-[11px] font-black tracking-wide text-teal-950">FTP DISPONIBLE</div>
                  {sheet.ftpRef ? <div className="text-[11px] font-semibold text-teal-800">{sheet.ftpRef}</div> : null}
                </div>
              ) : (
                <div className="mt-1 rounded border-2 border-amber-500 bg-amber-50 px-2 py-1">
                  <div className="text-[11px] font-black tracking-wide text-amber-950">AUCUNE FTP</div>
                  <div className="text-[11px] font-bold text-amber-900">
                    {layerHasNormativeApplied(layer)
                      ? 'Valeurs normatives utilisées'
                      : 'Aucune valeur normative qualifiée'}
                  </div>
                </div>
              )}
              <div className="mt-2 text-[10px] font-bold uppercase tracking-wide text-text-muted">Propriétés utilisées</div>
              <table className="mt-1 w-full text-left text-[12px]">
                <tbody>
                  {RECAP_FIELDS.map((field) => {
                    const value = layer[field.id]
                    const origin = propertyOriginLabel(layer, field.id, base)
                    const unit = field.id === 'eps6' ? ' µdef' : (field.id === 'module' || field.id === 'e10' || field.id === 'e15' || field.id === 'e_theta' ? ' MPa' : '')
                    const label = field.id === 'module' ? 'E mécanique' : field.id === 'e15' ? 'E15' : field.id === 'eps6' ? 'ε6' : field.id === 'poisson' ? 'ν' : field.id === 'e10' ? 'E10' : field.id === 'e_theta' ? 'Eθ' : field.id === 'ratio_E10_E15' ? 'ratio E10/E15' : field.id === 'sn' ? 'SN' : field.id
                    const blocking = gapFieldsForLayer(gaps, layer).some((item) => item.field === field.id)
                    const empty = value == null || value === ''
                    return (
                      <tr key={field.id} className={`border-t ${blocking ? 'border-red-200 bg-red-50' : 'border-[#eef1f6]'}`}>
                        <td className={`py-0.5 pr-2 font-medium ${blocking ? 'font-bold text-red-800' : ''}`}>
                          {label}{blocking ? ' — manquant' : ''}
                        </td>
                        <td className={`py-0.5 pr-2 tabular-nums ${blocking ? 'font-bold text-red-800' : ''}`}>
                          {empty ? (blocking ? 'MANQUANT' : 'NON RENSEIGNÉ') : `${formatNumber(value, field.id)}${unit}`}
                        </td>
                        <td className={`py-0.5 ${blocking ? 'font-semibold text-red-700' : 'text-text-muted'}`}>
                          {blocking ? 'À renseigner pour calculer' : origin}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )
        })}
      </div>
    </SectionCard>
  )
}

export function IdentificationStrip({ meta, detail }) {
  const cells = [
    ['Affaire', detail?.affaire_ref || '—'],
    ['Ouvrage', meta.ouvrage || '—'],
    ['Zone / profil', meta.zone_label || '—'],
    ['Variante', meta.nom_calcul || '—'],
    ['Indice', detail?.indice || 'R0'],
    ['Date', (detail?.updated_at || '').slice(0, 10) || '—'],
  ]
  return (
    <div className="grid grid-cols-2 gap-px overflow-hidden rounded border border-[#dbe1ea] bg-[#dbe1ea] md:grid-cols-6">
      {cells.map(([label, value]) => (
        <div key={label} className="bg-white px-2 py-1.5">
          <div className="text-[9px] font-bold uppercase tracking-wide text-text-muted">{label}</div>
          <div className="truncate text-[12px] font-semibold text-[#172033]" title={String(value)}>{value}</div>
        </div>
      ))}
    </div>
  )
}

export function TrafficBoard({ traffic, estimate, missingFields = [] }) {
  const npl = traffic.npl_calcule ?? estimate?.npl
  const ne = traffic.ne_calcule ?? traffic.ne_retenu ?? estimate?.ne
  const rows = [
    ['MJA PL', traffic.mja_pl, 'PL/j/voie', 'saisie'],
    ['Durée', traffic.duree_ans, 'ans', 'saisie'],
    ['Croissance', traffic.croissance_pct ?? 0, '%', 'saisie'],
    ['Progression', traffic.progression || 'geometrique', '—', 'saisie'],
    ['CAM', traffic.cam, '—', 'saisie'],
    ['CAM bitumineux', traffic.cam_bitumineux ?? traffic.cam, '—', 'saisie'],
    ['CAM sol', traffic.cam_sol ?? traffic.cam, '—', 'saisie'],
    ['Risque', traffic.risque, '%', 'saisie'],
    ['NPL', npl, 'PL', 'calculated'],
    ['NE bitumineux', traffic.ne_bitumineux ?? estimate?.neBitume ?? ne, 'essieux éq.', 'calculated'],
    ['NE sol', traffic.ne_sol ?? estimate?.neSol ?? ne, 'essieux éq.', 'calculated'],
  ]
  return (
    <SectionCard title="Trafic" technical>
      <table className="w-full text-left text-[12px]">
        <thead className="bg-[#f1f5f9] text-[10px] uppercase tracking-wide text-text-muted">
          <tr>
            <th className="px-2 py-1">Grandeur</th>
            <th className="px-2 py-1">Valeur</th>
            <th className="px-2 py-1">Unité</th>
            <th className="px-2 py-1">Origine</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, value, unit, origin]) => {
            const missing = missingFields.some((item) => (
              (item.field === 'cam' && label === 'CAM')
              || (item.field === 'duree_ans' && label === 'Durée')
              || (item.field === 'mja_pl' && label === 'MJA PL')
              || (item.field === 'risque' && label === 'Risque')
            ))
            return (
            <tr key={label} className={`border-t ${missing ? 'border-red-300 bg-red-50' : 'border-[#e5e9f0]'}`}>
              <td className={`px-2 py-1 ${missing ? 'font-bold text-red-800' : ''}`}>
                {label}{missing ? ' — manquant' : ''}
              </td>
              <td className={`px-2 py-1 ${missing ? 'font-bold text-red-800' : ''}`}>
                {origin === 'calculated' ? <CalcCell>{fmt(value, 0)}</CalcCell> : fmt(value, String(label).startsWith('CAM') ? 2 : 1)}
              </td>
              <td className="px-2 py-1 text-text-muted">{unit}</td>
              <td className="px-2 py-1"><SourceChip type={origin === 'calculated' ? 'calculated' : 'document'} /></td>
            </tr>
            )
          })}
        </tbody>
      </table>
      <p className="mt-2 font-mono text-[11px] text-text-muted">
        Progression {traffic.progression || 'geometrique'}
        {traffic.mja_exact != null ? ` · MJA exact ${fmt(traffic.mja_exact, 2)} → travail ${fmt(traffic.mja_pl, 0)}` : ''}
        {' · '}NPL = {fmt(npl, 0)} PL
        <br />
        NE bitumineux = NPL × CAM GB · NE sol = NPL × CAM sol. Un CAM unique reste le repli si un seul CAM est saisi.
      </p>
    </SectionCard>
  )
}

export function LoadSketch({ params }) {
  const isFr = (params?.charge_type || 'jumelage_fr') === 'jumelage_fr'
  const p = isFr ? 0.662 : (params?.charge_pression ?? null)
  const a = isFr ? 0.125 : (params?.charge_rayon ?? null)
  const d = isFr ? 0.375 : (params?.charge_entraxe ?? null)
  return (
    <SectionCard title="Chargement" technical>
      <svg viewBox="0 0 280 92" className="w-full max-w-sm text-[#003170]">
        <line x1="20" y1="70" x2="260" y2="70" stroke="#94a3b8" strokeWidth="1" />
        <circle cx="95" cy="48" r="18" fill="#e8eef6" stroke="#003170" strokeWidth="1.5" />
        <circle cx="185" cy="48" r="18" fill="#e8eef6" stroke="#003170" strokeWidth="1.5" />
        <line x1="95" y1="30" x2="185" y2="30" stroke="#003170" strokeWidth="1.5" />
        <text x="140" y="22" textAnchor="middle" fontSize="10" fill="#003170">entraxe {d ?? '—'} m</text>
        <text x="95" y="88" textAnchor="middle" fontSize="9" fill="#334155">a = {a ?? '—'} m</text>
        <text x="185" y="88" textAnchor="middle" fontSize="9" fill="#334155">p = {p ?? '—'} MPa</text>
        <text x="140" y="12" textAnchor="middle" fontSize="11" fontWeight="700" fill="#003170">
          {isFr ? 'essieu 130 kN · jumelage FR NF P98-086' : 'chargement saisi'}
        </text>
      </svg>
      <p className="mt-1 text-[11px] text-text-muted">
        {isFr ? 'Valeurs normatives NF P98-086 (pas une saisie dossier). Demi-essieu 65 kN = 2 × 32,5 kN.' : 'Pression, rayon et entraxe issus de la saisie — pas de repli 0,662 MPa.'}
      </p>
    </SectionCard>
  )
}

export function ResultGovernanceBanner({ results, params }) {
  const mechanical = String(results?.mechanical_status || results?.result_status || '').toLowerCase()
  const fatigue = String(results?.fatigue_status || '').toLowerCase()
  const gel = String(results?.gel_status || results?.gel?.result_status || '').toLowerCase()
  const domain = results?.dimensioning_domain || params?.dimensioning_domain
  const missing = Array.isArray(results?.fatigue_missing_inputs) ? results.fatigue_missing_inputs : []
  const parts = []
  if (domain) parts.push(`domaine ${domain}`)
  if (results?.engine_version) parts.push(results.engine_version)
  if (results?.calculated_at) parts.push(String(results.calculated_at).replace('T', ' ').replace('Z', ' UTC'))

  const toneFor = (status) => {
    if (status === 'stale') return 'border-amber-400 bg-amber-50 text-amber-950'
    if (status === 'legacy') return 'border-slate-300 bg-slate-50 text-slate-800'
    if (status === 'invalid' || status === 'non_calculable') return 'border-red-200 bg-red-50 text-red-900'
    if (status === 'current') return 'border-emerald-200 bg-emerald-50 text-emerald-900'
    return 'border-slate-200 bg-slate-50 text-slate-700'
  }

  if (results?.alize_mobile_damage) {
    return (
      <div className="rounded border border-slate-300 bg-slate-50 px-2 py-1.5 text-[12px] text-slate-800">
        <span className="font-bold uppercase">Reach Stacker — alize_mobile_damage</span>
        <span className="mt-0.5 block">Kc = 1,70 · Sh = 0,025 m sur l&apos;assise totale · cycle chargé + vide · enveloppe alpha_route = 1. Résultat enregistré, sans décision de structure.</span>
      </div>
    )
  }

  if (!mechanical && !fatigue && !gel) return null
  return (
    <div className="space-y-1">
      <div className={`rounded border px-2 py-1.5 text-[12px] ${toneFor(mechanical)}`}>
        <span className="font-bold uppercase">Mécanique {mechanical || '—'}</span>
        {mechanical === 'stale' ? ' — E, ν, épaisseur ou interface ont changé. Recalculer.' : null}
        {parts.length ? <span className="mt-0.5 block font-mono text-[11px] opacity-80">{parts.join(' · ')}</span> : null}
      </div>
      <div className={`rounded border px-2 py-1.5 text-[12px] ${toneFor(fatigue)}`}>
        <span className="font-bold uppercase">Fatigue {fatigue || '—'}</span>
        {fatigue === 'non_calculable' && missing.length ? (
          <span className="mt-0.5 block">missing_inputs = [{missing.join(', ')}]</span>
        ) : null}
        {fatigue === 'stale' ? ' — Eθ, E10, ε6, b, kc, SN ou ks ont changé. Recalculer.' : null}
      </div>
      {gel ? (
        <div className={`rounded border px-2 py-1 text-[11px] ${toneFor(gel)}`}>
          <span className="font-bold uppercase">Gel {gel}</span>
        </div>
      ) : null}
    </div>
  )
}

export function MechanicalResults({ results, criteria }) {
  const z = (criteria || []).find((c) => String(c.critere || '').includes('epsilonZ') || String(c.critere || '').includes('plateforme')) || {}
  const ez = results.epsZ_calc ?? z.valeur_calculee
  const adm = results.epsZ_adm ?? z.valeur_admissible
  const taux = results.taux_ez_pct
  const marge = results.marge_ez_pct
  const avis = results.avis_ez || '—'
  const tone = String(avis).includes('NON') ? 'bg-red-50 border-red-200 text-red-800'
    : String(avis).includes('faible') || String(avis).includes('SEUIL') ? 'bg-amber-50 border-amber-200 text-amber-900'
      : String(avis).includes('FAVORABLE') || String(avis).includes('conforme') ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
        : 'bg-slate-50 border-slate-200'
  const va = results.reglementaire_report?.criteria?.find((c) => c.type === 'epsilonZ') || {}
  const stale = ['stale', 'legacy', 'invalid'].includes(String(results.mechanical_status || results.result_status || '').toLowerCase())
  return (
        <SectionCard title="Résultats mécaniques — arase" technical>
      {stale ? (
        <p className="mb-2 text-[12px] font-semibold text-amber-900">
          Valeurs ci-dessous non affichées comme résultat actuel d’une structure modifiée.
        </p>
      ) : null}
      <div className={`mb-2 rounded border px-2 py-1.5 text-[12px] font-bold ${stale ? 'bg-slate-100 border-slate-200 text-slate-500' : tone}`}>{stale ? '—' : avis}</div>
      <table className={`w-full text-left text-[12px] ${stale ? 'opacity-50' : ''}`}>
        <tbody>
          <tr className="border-t border-[#e5e9f0]"><td className="px-2 py-1">εz calculée</td><td className="px-2 py-1"><CalcCell>{fmt(ez, 1, 'µdéf')}</CalcCell></td></tr>
          <tr className="border-t border-[#e5e9f0]"><td className="px-2 py-1">εz admissible</td><td className="px-2 py-1"><CalcCell>{fmt(adm, 1, 'µdéf')}</CalcCell></td></tr>
          <tr className="border-t border-[#e5e9f0]"><td className="px-2 py-1">Taux de travail</td><td className="px-2 py-1"><CalcCell>{fmt(taux, 1, '%')}</CalcCell></td></tr>
          <tr className="border-t border-[#e5e9f0]"><td className="px-2 py-1">Marge</td><td className="px-2 py-1"><CalcCell>{fmt(marge, 1, '%')}</CalcCell></td></tr>
          <tr className="border-t border-[#e5e9f0]"><td className="px-2 py-1">E arase</td><td className="px-2 py-1">{fmt(results.platform_E, 0, 'MPa')} · {results.platform_E_origin || '—'}</td></tr>
          <tr className="border-t border-[#e5e9f0]"><td className="px-2 py-1">PF visée</td><td className="px-2 py-1">{results.platform_classe_visee || '—'}</td></tr>
          <tr className="border-t border-[#e5e9f0]"><td className="px-2 py-1">PF calcul (ks)</td><td className="px-2 py-1">{results.classe_plateforme || '—'}</td></tr>
          <tr className="border-t border-[#e5e9f0]"><td className="px-2 py-1">ks</td><td className="px-2 py-1">{results.ks?.ks != null ? Number(results.ks.ks).toFixed(3) : '—'} · {results.ks?.ks_rule || '—'}{results.ks?.ks_status ? ` · ${results.ks.ks_status}` : ''}{results.ks_layer ? ` · couche ${results.ks_layer}` : ''}</td></tr>
        </tbody>
      </table>
      <p className="mt-2 font-mono text-[11px] text-text-muted">
        εz,adm = A × NE^(−0,222) · A = {va.details?.A ?? '—'} · NE = {fmt(results.ne?.value ?? results.ne, 0)}
        <br />
        Taux = εz / εz,adm × 100
      </p>
    </SectionCard>
  )
}

export function AlertsPanel({ alerts }) {
  const items = [...(alerts || [])].sort((a, b) => {
    const rank = (s) => (s === 'warning' ? 0 : s === 'info' ? 1 : 2)
    return rank(a.severity) - rank(b.severity)
  })
  if (!items.length) return null
  return (
    <SectionCard title="Hypothèses / alertes" technical>
      <ul className="space-y-1.5">
        {items.map((alert, index) => (
          <li
            key={`${alert.code}-${index}`}
            className={`rounded border px-2 py-1.5 text-[12px] ${
              alert.severity === 'info' ? 'border-slate-200 bg-slate-50 text-slate-800' : 'border-amber-200 bg-amber-50 text-amber-950'
            }`}
          >
            <span className="mr-1 font-bold uppercase tracking-wide">
              {alert.severity === 'info' ? 'Info' : 'Attention'}
            </span>
            {alert.message}
          </li>
        ))}
      </ul>
    </SectionCard>
  )
}

function gelNum(gel, key) {
  const raw = tracedValueOf(gel?.[key])
  return raw == null ? '' : raw
}

export function GelPanel({ gel, onChange, layers, results, snapshot }) {
  const patch = (key, value, extra = {}) => {
    onChange?.(persistableGel({
      ...gel,
      [key]: typeof gel?.[key] === 'object' && gel[key] && 'value' in gel[key]
        ? { ...gel[key], value, source_type: extra.source_type || gel[key].source_type || 'user_input', ...extra }
        : value,
    }))
  }
  const gelRes = results?.gel || {}
  const hnHint = gelRes.hn_hint || suggestHnM(layers)
  const hnPersisted = gelNum(gel, 'hn_m')
  const thermal = gelRes.thermal_layers || gel?.thermal_layers || []
  const qng = gelRes.Qng
  const qpf = gelRes.QPF
  const ia = gelRes.IA_calculee || gelRes.IA_simplifiee
  const iaAlize = gelRes.alize_1d
  const iaEtude = gel?.ia_etude
  const ir = gel?.ir
  const vExt = gelRes.verdict_externe
  const vSimp = gelRes.verdict_simplifie_ralab
  const detail = gelRes.detail || gelRes.simplifie || {}
  const methodeVersion = String(gelRes.simplifie?.methode_version || gelRes.moteur?.methode_simplifiee || '')
  const h9 = methodeVersion.includes('H.9')
  const executedSolver = gelRes.alize_1d?.solver_id || ''
  const modeValue = gel?.mode_gel || (gelRes.ok ? (executedSolver === 'propagate_frost_2019' ? 'numerique_2019' : 'rejeu_historique') : 'numerique_2019')
  const stale = gelRes.result_status === 'stale' || (Boolean(snapshot) && gelRes.ok && gelInputsChanged(gel, snapshot, layers))
  const tone = (avis) => (
    String(avis || '').includes('DEFAVOR') ? 'border-red-300 bg-red-50 text-red-900'
      : String(avis || '').includes('FAVOR') ? 'border-emerald-300 bg-emerald-50 text-emerald-900'
        : 'border-slate-300 bg-white text-slate-800'
  )
  return (
    <SectionCard title="Gel / dégel" technical>
      {stale ? (
        <p className="mb-2 rounded border border-amber-400 bg-amber-50 px-2 py-1.5 text-[12px] text-amber-950">
          <span className="font-bold uppercase">Résultat gel périmé</span>
          {' — '}un input a changé. Recalculer pour obtenir Qng / QPF / IA à partir des valeurs visibles.
        </p>
      ) : null}
      <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
        {[
          ['ir', 'IR', '°C.j'],
          ['an', 'An', '(°C.j)^0.5/m'],
          ['hn_m', 'Hn', 'm'],
          ['qg', 'Qg', '(°C.j)^0.5'],
          ['qm', 'Qm', '(°C.j)^0.5'],
          ['ia_etude', 'IA étude (numérique)', '°C.j'],
        ].map(([key, label, unit]) => (
          <label key={key} className="text-[11px]">
            <span className="mb-0.5 block font-semibold uppercase text-text-muted">{label} [{unit}]</span>
            <Input
              value={gelNum(gel, key)}
              placeholder=""
              onChange={(e) => patch(key, e.target.value)}
            />
            {key === 'hn_m' && hnPersisted === '' && hnHint?.value != null ? (
              <span className="mt-0.5 block text-[10px] italic text-text-muted">{hnHint.label || `suggestion : ${hnHint.value} m`}</span>
            ) : null}
          </label>
        ))}
      </div>
      <label className="mt-2 block text-[11px]">
        <span className="mb-0.5 block font-semibold uppercase text-text-muted">Méthode de calcul</span>
        <Select
          className="w-full"
          value={modeValue}
          onChange={(e) => onChange?.(persistableGel({ ...gel, mode_gel: e.target.value }))}
        >
          <option value="numerique_2019">Calcul numérique NF P 98-086:2019</option>
          <option value="simplifie_h9">Calcul simplifié H.9</option>
          {modeValue === 'rejeu_historique' ? <option value="rejeu_historique">Rejeu historique</option> : null}
        </Select>
      </label>
      <p className="mt-1 text-[11px] text-text-muted">
        {modeValue === 'numerique_2019'
          ? 'Méthode des nouvelles études. Scénario NF P 98-086:2019. H.9 reste le prédimensionnement. Statut : étude. La précision de 0,5 % sur QPF(t) n’est pas démontrée.'
          : modeValue === 'simplifie_h9'
            ? 'H.9 est un prédimensionnement. Le solveur numérique n’est pas exécuté.'
            : 'Archive. Rejeu du solveur historique. Ce choix n’est pas proposé pour une nouvelle étude.'}
      </p>
      <p className="mt-2 text-[11px] text-text-muted">
        Les champs vides restent vides. Une suggestion n’est pas une saisie. Calculer n’invente pas IR / An / hn / Qg / Qm.
      </p>
      <p className="mt-2 font-mono text-[11px] text-text-muted">
        Qng = An × hn² / (hn + 0,10) = {qng != null ? fmt(qng, 3, '(°C.j)^0.5') : '—'}
        <br />
        QPF = Qng + Qg + Qm = {qpf != null ? fmt(qpf, 3, '(°C.j)^0.5') : '—'}
        {gelRes.qpf_level ? <><br />Niveau QPF : {gelRes.qpf_level}</> : null}
      </p>
      <p className="mt-3 text-[10px] font-bold uppercase tracking-wide text-[#003170]">Dimensionnement contractuel</p>
      <div className="mt-1 grid grid-cols-1 gap-2 md:grid-cols-2">
        <div className={`rounded border px-2 py-1.5 text-[12px] ${tone(vExt?.avis)}`}>
          <div className="text-[10px] font-bold uppercase tracking-wide">Résultat externe</div>
          <div>IA = <CalcCell>{fmt(vExt?.IA ?? iaEtude, 1, '°C.j')}</CalcCell></div>
          <div>IR = <CalcCell>{fmt(vExt?.IR ?? ir, 1, '°C.j')}</CalcCell></div>
          <div className="font-bold">{vExt?.avis || '—'}</div>
          <div className="text-[10px] opacity-80">{vExt?.source_type || iaEtude?.source_type || 'external_calculation/document'} · pas un calcul RaLab</div>
        </div>
        <div className={`rounded border px-2 py-1.5 text-[12px] ${tone(vSimp?.avis)}`}>
          <div className="text-[10px] font-bold uppercase tracking-wide">Contrôle simplifié NF</div>
          <div>IA = <CalcCell>{fmt(vSimp?.IA ?? ia, 1, '°C.j')}</CalcCell></div>
          <div>IR = <CalcCell>{fmt(vSimp?.IR ?? ir, 1, '°C.j')}</CalcCell></div>
          <div className="font-bold">{vSimp?.avis || '—'}</div>
          <div className="text-[10px] opacity-80">{h9 ? 'H.9 · prédimensionnement' : 'méthode simplifiée historique · équations 11-12'}</div>
        </div>
      </div>
      <div className={`mt-2 rounded border px-2 py-1.5 text-[12px] ${iaAlize?.status === 'calculated' ? 'border-[#003170] bg-[#f4f7fb]' : 'border-slate-300 bg-white'}`}>
        <div className="text-[10px] font-bold uppercase tracking-wide text-[#003170]">Moteur gel 1D — méthode principale</div>
        {iaAlize?.status === 'calculated' ? (
          <>
            <div>IA = <CalcCell>{fmt(iaAlize.IA, 1, '°C.j')}</CalcCell></div>
            <div>Temps = <CalcCell>{fmt(iaAlize.temps_j, 2, 'j')}</CalcCell> · Zgel = <CalcCell>{fmt(iaAlize.zgel_m, 3, 'm')}</CalcCell> · Is = <CalcCell>{fmt(iaAlize.is_c_j, 1, '°C.j')}</CalcCell></div>
            <div className="text-[10px] text-text-muted">
              {iaAlize.solver_id || 'propagate_frost'} · {iaAlize.implementation_version || iaAlize.engine_version}
              {' · '}{iaAlize.scenario || 'historique'} · statut {iaAlize.qualification_status || 'etude'}
            </div>
            {iaAlize.qualification_limite ? <div className="text-[10px] text-text-muted">{iaAlize.qualification_limite}</div> : null}
          </>
        ) : (
          <div className="text-[12px] text-text-muted">
            {iaAlize?.reason || 'Recalculer pour exécuter le moteur 1D. Aucune valeur n’est inventée.'}
          </div>
        )}
      </div>
      {gelRes.ecart_methode ? (
        <p className="mt-2 rounded border border-amber-300 bg-amber-50 px-2 py-1 text-[12px] font-semibold text-amber-950">
          {gelRes.ecart_methode.message || 'Écart de méthode à justifier'}
        </p>
      ) : null}
      <div className="mt-2 grid grid-cols-1 gap-2 md:grid-cols-2">
        <label className="text-[11px]">
          <span className="mb-0.5 block font-semibold uppercase text-text-muted">Méthode de conformité retenue</span>
          <Select
            className="w-full"
            value={gel?.methode_conformite_retenue || ''}
            onChange={(e) => onChange?.(persistableGel({
              ...gel,
              methode_conformite_retenue: e.target.value || null,
            }))}
          >
            <option value="">None — aucun verdict global</option>
            <option value="externe">Résultat externe (IA étude)</option>
            <option value="alize_1d">Moteur gel 1D</option>
            <option value="simplifiee">Contrôle simplifié NF</option>
          </Select>
        </label>
        <label className="text-[11px]">
          <span className="mb-0.5 block font-semibold uppercase text-text-muted">Justification de la méthode</span>
          <Textarea
            rows={2}
            value={gel?.methode_conformite_justification || ''}
            onChange={(e) => onChange?.(persistableGel({
              ...gel,
              methode_conformite_justification: e.target.value,
            }))}
          />
        </label>
      </div>
      <p className="mt-1 text-[11px] text-text-muted">
        {gel?.methode_conformite_retenue && gel?.methode_conformite_justification
          ? (gelRes.conforme == null ? (gelRes.conclusion || '—') : `Verdict global (méthode retenue) : ${gelRes.conforme ? 'CONFORME' : 'NON CONFORME'}`)
          : (gelRes.conclusion || 'Deux verdicts indépendants — pas de GEL CONFORME global tant que la méthode n’est pas choisie et justifiée')}
      </p>
      {gelRes.simplifie?.limite ? (
        <p className="mt-2 text-[11px] text-amber-800">{gelRes.simplifie.limite}</p>
      ) : null}
      <details className="mt-2 rounded border border-[#dbe1ea] bg-[#f8fafc] px-2 py-1.5">
        <summary className="cursor-pointer text-[11px] font-bold uppercase tracking-wide text-[#003170]">Détail du calcul (formules)</summary>
        <ul className="mt-1 space-y-0.5 font-mono text-[11px] text-slate-800">
          <li>Qng = An × hn² / (hn + 0,10) = {fmt(detail.Qng || qng, 3, '(°C.j)^0.5')}</li>
          <li>QPF = Qng + Qg + Qm = {fmt(detail.QPF || qpf, 3, '(°C.j)^0.5')}</li>
          <li>It = QPF² = {fmt(detail.It || gelRes.simplifie?.It, 2, '°C.j')}</li>
          <li>ā = {fmt(detail.a_bar || gelRes.simplifie?.a, 3, h9 ? '1/m' : '(°C.j)^0.5 / m')}</li>
          <li>b̄ = {fmt(detail.b_bar || gelRes.simplifie?.b, 3, '(°C.j)^0.5 / m')}</li>
          <li>h = {fmt(detail.h_m || gelRes.simplifie?.h_m, 3, 'm')}</li>
          <li>{h9 ? 'IS = [(1 + ā·h)·QPF + b̄·h]²' : 'IS = (1 + ā·h)·It + b̄·h'} = {fmt(detail.IS || gelRes.simplifie?.IS, 2, '°C.j')}</li>
          <li>IA = IS / 0,7 + 10 = {fmt(detail.IA || ia, 2, '°C.j')}</li>
        </ul>
      </details>
      <details className="mt-2 rounded border border-[#dbe1ea] bg-[#f8fafc] px-2 py-1.5" open={Boolean(thermal.length)}>
        <summary className="cursor-pointer text-[11px] font-bold uppercase tracking-wide text-[#003170]">
          {modeValue === 'rejeu_historique' ? 'Hypothèses thermiques — catalogue historique' : 'Valeurs conventionnelles — tableau D.16'}
        </summary>
        <table className="mt-1 w-full text-left text-[11px]">
          <thead><tr className="text-text-muted"><th className="py-1">Couche</th><th>h [m]</th><th>ρd [kg/m³]</th><th>w [%]</th><th>λu</th><th>λf</th></tr></thead>
          <tbody>
            {thermal.map((layer, i) => (
              <tr key={i} className="border-t border-[#e5e9f0]">
                <td className="py-1">{layer.materiau}{layer.inferred ? ' · Catalogue — à confirmer' : ''}</td>
                <td>{layer.halfspace ? '∞' : fmt(layer.epaisseur_m, 2)}</td>
                <td>{fmt(layer.rho_d, 0)}</td>
                <td>{fmt(layer.w_pct, 1)}</td>
                <td>{fmt(layer.lambda_u, 1)}</td>
                <td>{fmt(layer.lambda_f, 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-1 text-[10px] text-text-muted">
          {modeValue === 'rejeu_historique'
            ? 'Archive. Les caractéristiques affichées suivent le catalogue historique. An, Qg et Qm restent des hypothèses de projet.'
            : 'ρd, w et λ non saisis sont les valeurs conventionnelles du tableau D.16 de la NF P 98-086:2019. Ce ne sont pas des mesures de chantier. An, la gélivité du sol, Qg et Qm restent des hypothèses de projet.'}
        </p>
        <label className="mt-2 flex items-center gap-2 text-[11px]">
          <input
            type="checkbox"
            checked={Boolean(gel?.sol_a_assumed)}
            onChange={(e) => onChange?.(persistableGel({ ...gel, sol_a_assumed: e.target.checked, assimilate_sol_a: e.target.checked }))}
          />
          {modeValue === 'rejeu_historique'
            ? 'Assimiler le support thermique à Sol A — hypothèse de l’archive'
            : 'Assimiler le support à Sol A (tableau D.16) — hypothèse de gélivité du projet, pas une mesure'}
        </label>
      </details>
      <FrostSeriesCharts gelRes={gelRes} />
      <GelDocumentReferenceForm gel={gel} onChange={onChange} />
      <GelClimatBlock gel={gel} onChange={onChange} comparaison={gelRes.comparaison_climatique} />
    </SectionCard>
  )
}

function GelClimatBlock({ gel, onChange, comparaison }) {
  const climat = gel?.climat_fd || {}
  const [importText, setImportText] = useState('')
  const [importError, setImportError] = useState('')
  const patch = (partial) => onChange?.(persistableGel({
    ...gel,
    climat_fd: { ...climat, ...partial },
  }))
  function storeImport() {
    setImportError('')
    let parsed
    try {
      parsed = JSON.parse(importText)
    } catch {
      setImportError('Le texte n’est pas un JSON de valeurs officielles.')
      return
    }
    if (!Array.isArray(parsed) || parsed.length === 0) {
      setImportError('L’import attend une liste de relevés. Aucune valeur n’est complétée.')
      return
    }
    patch({ valeurs_importees: parsed })
  }
  const simulation = comparaison?.simulation
  const contractuel = comparaison?.dimensionnement
  const margeContractuelle = (contractuel?.marges || []).find((row) => row.marge_c_j != null)
  return (
    <div className="mt-3 rounded border border-dashed border-[#003170] bg-white px-2 py-2">
      <div className="text-[10px] font-bold uppercase tracking-wide text-[#003170]">Simulation climatique FD P 98-087:2026</div>
      <p className="mt-1 text-[11px] text-text-muted">
        Complément de la NF P 98-086:2019. Périodes 1951–2021, 1971–2021 et 1991–2021. HE : hiver rigoureux exceptionnel. HRNE : hiver rigoureux non exceptionnel.
        La bibliothèque livrée est vide. Un indice n’est pas inventé ni extrapolé. Cette simulation ne modifie pas IA ni l’IR du dimensionnement.
      </p>
      <div className="mt-2 grid grid-cols-2 gap-2 md:grid-cols-4">
        <label className="text-[11px]">
          <span className="mb-0.5 block font-semibold uppercase text-text-muted">Département</span>
          <Input value={climat.departement || ''} onChange={(e) => patch({ departement: e.target.value })} placeholder="63" />
        </label>
        <label className="text-[11px]">
          <span className="mb-0.5 block font-semibold uppercase text-text-muted">Période</span>
          <Select value={climat.periode || ''} onChange={(e) => patch({ periode: e.target.value })}>
            <option value="">—</option>
            <option value="1951-2021">1951–2021</option>
            <option value="1971-2021">1971–2021</option>
            <option value="1991-2021">1991–2021</option>
          </Select>
        </label>
        <label className="text-[11px]">
          <span className="mb-0.5 block font-semibold uppercase text-text-muted">Hiver</span>
          <Select value={climat.hiver || ''} onChange={(e) => patch({ hiver: e.target.value })}>
            <option value="">—</option>
            <option value="HE">HE — exceptionnel</option>
            <option value="HRNE">HRNE — non exceptionnel</option>
          </Select>
        </label>
        <label className="text-[11px]">
          <span className="mb-0.5 block font-semibold uppercase text-text-muted">Choix du maître d’ouvrage</span>
          <Select value={climat.choix_moa || ''} onChange={(e) => patch({ choix_moa: e.target.value })}>
            <option value="">Non choisi</option>
            <option value="historique">Indice historique du dimensionnement</option>
            <option value="fascicule">Indice importé du fascicule</option>
            <option value="saisie">Saisie manuelle</option>
          </Select>
        </label>
      </div>
      <label className="mt-2 block text-[11px]">
        <span className="mb-0.5 block font-semibold uppercase text-text-muted">Justification du choix</span>
        <Input value={climat.justification_moa || ''} onChange={(e) => patch({ justification_moa: e.target.value })} placeholder="Décision écrite du maître d’ouvrage" />
      </label>
      <div className="mt-2 grid grid-cols-1 gap-2 md:grid-cols-3">
        <label className="text-[11px]">
          <span className="mb-0.5 block font-semibold uppercase text-text-muted">Saisie manuelle [°C.j]</span>
          <Input value={climat.saisie_valeur || ''} onChange={(e) => patch({ saisie_valeur: e.target.value })} />
        </label>
        <label className="text-[11px] md:col-span-2">
          <span className="mb-0.5 block font-semibold uppercase text-text-muted">Source de la saisie</span>
          <Input value={climat.saisie_source || ''} onChange={(e) => patch({ saisie_source: e.target.value })} placeholder="Document, page, organisme" />
        </label>
      </div>
      <label className="mt-2 flex items-center gap-2 text-[11px]">
        <input type="checkbox" checked={Boolean(climat.saisie_verifiee)} onChange={(e) => patch({ saisie_verifiee: e.target.checked })} />
        Relevé vérifié sur la source. Sans cette coche, la simulation n’est pas déclarée favorable.
      </label>
      <label className="mt-2 block text-[11px]">
        <span className="mb-0.5 block font-semibold uppercase text-text-muted">Import JSON des valeurs officielles</span>
        <Textarea rows={3} value={importText} onChange={(e) => setImportText(e.target.value)} placeholder='Liste JSON : departement, periode, hiver (HE ou HRNE), indice_c_j, source citant FD P 98-087:2026, verifie' />
      </label>
      <button type="button" className="mt-1 rounded border border-[#003170] px-2 py-1 text-[11px] font-semibold text-[#003170]" onClick={storeImport}>
        Enregistrer l’import dans le gel
      </button>
      {importError ? <p className="mt-1 text-[11px] text-red-800">{importError}</p> : null}
      {Array.isArray(climat.valeurs_importees) ? (
        <p className="mt-1 text-[10px] text-text-muted">{climat.valeurs_importees.length} ligne(s) en attente de validation au calcul.</p>
      ) : null}
      <div className="mt-2 grid grid-cols-1 gap-2 md:grid-cols-2">
        <div className="rounded border border-slate-300 bg-slate-50 px-2 py-1.5 text-[12px]">
          <div className="text-[10px] font-bold uppercase">Marge du dimensionnement</div>
          <div>IR = <CalcCell>{fmt(contractuel?.indice_c_j, 1, '°C.j')}</CalcCell></div>
          <div>Marge IA − IR = <CalcCell>{fmt(margeContractuelle?.marge_c_j, 2, '°C.j')}</CalcCell></div>
          <div className="text-[10px] text-text-muted">Le verdict de structure reste celui du dimensionnement contractuel. Cette carte n’en ajoute pas un autre.</div>
        </div>
        <div className={`rounded border px-2 py-1.5 text-[12px] ${simulation?.favorable ? 'border-emerald-300 bg-emerald-50' : 'border-amber-300 bg-amber-50'}`}>
          <div className="text-[10px] font-bold uppercase">Simulation complémentaire</div>
          <div>Indice = <CalcCell>{fmt(simulation?.indice_c_j, 1, '°C.j')}</CalcCell></div>
          <div className="font-bold">{simulation?.avis || 'non_verifie'}</div>
          {simulation?.motif ? <div className="text-[11px]">{simulation.motif}</div> : null}
          {(simulation?.marges || []).map((row) => (
            <div key={row.serie}>{row.serie} : marge <CalcCell>{fmt(row.marge_c_j, 2, '°C.j')}</CalcCell></div>
          ))}
          <div className="text-[10px]">{simulation?.portee || 'Pas un résultat de dimensionnement.'}</div>
        </div>
      </div>
      {comparaison?.choix_maitre_ouvrage ? (
        <p className="mt-1 text-[11px] text-text-muted">
          Choix enregistré : {comparaison.choix_maitre_ouvrage.reference}. Il ne remplace pas l’IR du calcul.
        </p>
      ) : null}
    </div>
  )
}

function GelDocumentReferenceForm({ gel, onChange }) {
  const [draft, setDraft] = useState({
    source_type: 'document_reference',
    source_reference: '',
    ir: '',
    an: '',
    hn_m: '',
    qg: '',
    qm: '',
    ia_etude: '',
  })
  function apply() {
    if (!window.confirm('Appliquer cette référence documentaire aux inputs gel ? Cela ne calcule pas : il faudra cliquer Calculer.')) return
    onChange?.(applyGelDocumentReference(gel, draft, {
      sourceType: draft.source_type,
      sourceReference: draft.source_reference,
    }))
  }
  return (
    <details className="mt-2 rounded border border-[#dbe1ea] bg-white px-2 py-1.5">
      <summary className="cursor-pointer text-[11px] font-bold uppercase tracking-wide text-[#003170]">Appliquer une référence documentaire</summary>
      <p className="mt-1 text-[11px] text-text-muted">
        Les valeurs d’une note / étude restent une référence jusqu’à ce bouton. Elles ne sont jamais injectées depuis riom_gel().
      </p>
      <div className="mt-2 grid grid-cols-2 gap-2 md:grid-cols-4">
        <label className="col-span-2 text-[11px]">
          <span className="mb-0.5 block font-semibold uppercase text-text-muted">Source</span>
          <Select value={draft.source_type} onChange={(e) => setDraft((prev) => ({ ...prev, source_type: e.target.value }))}>
            <option value="document_reference">document_reference</option>
            <option value="project_reference">project_reference</option>
            <option value="external_calculation">external_calculation</option>
          </Select>
        </label>
        <label className="col-span-2 text-[11px]">
          <span className="mb-0.5 block font-semibold uppercase text-text-muted">Référence</span>
          <Input value={draft.source_reference} onChange={(e) => setDraft((prev) => ({ ...prev, source_reference: e.target.value }))} placeholder="Ex. NT RIOM p. …" />
        </label>
        {[['ir', 'IR'], ['an', 'An'], ['hn_m', 'hn'], ['qg', 'Qg'], ['qm', 'Qm'], ['ia_etude', 'IA étude']].map(([key, label]) => (
          <label key={key} className="text-[11px]">
            <span className="mb-0.5 block font-semibold uppercase text-text-muted">{label}</span>
            <Input value={draft[key]} onChange={(e) => setDraft((prev) => ({ ...prev, [key]: e.target.value }))} />
          </label>
        ))}
      </div>
      <button type="button" className="mt-2 rounded border border-[#003170] px-2 py-1 text-[11px] font-semibold text-[#003170]" onClick={apply}>
        Appliquer la référence aux inputs
      </button>
      {gel?.source_type ? (
        <p className="mt-1 text-[10px] text-text-muted">
          source_type actuel = {gel.source_type}
          {gel.source_reference ? ` · ${gel.source_reference}` : ''}
          {' '}
          <SourceChip type={gel.source_type} />
        </p>
      ) : null}
    </details>
  )
}

export function LayerSourceSelect({ layer, onPatch }) {
  const meta = layer?.meta?.module || {}
  return (
    <div className="mt-1 flex flex-wrap items-center gap-1">
      <SourceChip type={meta.source_type} status={meta.status} title={meta.source_reference} />
      <Select
        className="max-w-[9rem] py-0.5 text-[11px]"
        value={meta.source_type || 'assumed'}
        onChange={(e) => onPatch?.({
          meta: {
            ...(layer.meta || {}),
            module: { ...(meta || {}), source_type: e.target.value, status: e.target.value, unit: 'MPa', value: layer.module },
          },
        })}
      >
        {SOURCE_TYPES.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
      </Select>
    </div>
  )
}
