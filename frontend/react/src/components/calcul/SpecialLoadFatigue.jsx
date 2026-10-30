import { useState } from 'react'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'

const DOSSIER_FIELDS = [
  ['eps6', 'ε6 µdef', 'donnee_dossier'],
  ['b', 'b', 'donnee_dossier'],
  ['sn', 'SN', 'donnee_dossier'],
  ['e10', 'E10 MPa', 'donnee_dossier'],
  ['e_theta', 'Eθ MPa', 'donnee_dossier'],
]

const KC_SOURCES = [
  ['', '—'],
  ['NF', 'NF'],
  ['catalogue', 'catalogue'],
  ['fiche_materiau', 'fiche matériau'],
  ['hypothese', 'hypothèse'],
  ['autre', 'autre'],
]

const STATES = [
  ['av_charge', 'Avant chargé'],
  ['ar_charge', 'Arrière chargé'],
  ['complet_charge', 'Véhicule chargé complet'],
  ['av_vide', 'Avant vide'],
  ['ar_vide', 'Arrière vide'],
  ['complet_vide', 'Véhicule vide complet'],
]

const BADGE = {
  donnee_dossier: 'bg-[#e8eef6] text-[#003170]',
  donnee_mesuree: 'bg-[#ecfdf3] text-[#166534]',
  donnee_client: 'bg-[#e8eef6] text-[#003170]',
  donnee_normative: 'bg-[#ecfdf3] text-[#166534]',
  hypothese: 'bg-[#fff7ed] text-[#9a3412]',
  decision_dst_non_retenue: 'bg-[#fff7ed] text-[#9a3412]',
  scenario_dst: 'bg-[#e8eef6] text-[#003170]',
  scenario_dst_conservateur: 'bg-[#fff7ed] text-[#9a3412]',
  a_confirmer: 'bg-[#fef3c7] text-[#92400e]',
  'TEST SOFTWARE': 'bg-[#fce7f3] text-[#9d174d]',
}

function filled(value) {
  return value !== '' && value != null && Number.isFinite(Number(value))
}

function passage(passages, key) {
  const value = Number(passages?.[key])
  return Number.isFinite(value) && value > 0 ? value : 0
}

function doubleCountWarnings(passages) {
  const warnings = []
  if (passage(passages, 'complet_charge') > 0 && (passage(passages, 'av_charge') > 0 || passage(passages, 'ar_charge') > 0)) {
    warnings.push('Double comptage : véhicule chargé complet et essieux chargés sont actifs ensemble.')
  }
  if (passage(passages, 'complet_vide') > 0 && (passage(passages, 'av_vide') > 0 || passage(passages, 'ar_vide') > 0)) {
    warnings.push('Double comptage : véhicule vide complet et essieux vides sont actifs ensemble.')
  }
  return warnings
}

function Badge({ kind }) {
  if (!kind) return null
  return <span className={`ml-1 rounded px-1 py-0.5 text-[10px] ${BADGE[kind] || 'bg-[#f1f5f9] text-text-muted'}`}>{kind.replaceAll('_', ' ')}</span>
}

export function specialFatigueReady(params) {
  const fatigue = params?.fatigue_special || {}
  const traffic = params?.traffic_special || {}
  const cycle = params?.cycle_special || {}
  const passages = cycle.passages || {}
  const states = params?.special_states || {}
  const shMode = fatigue.sh_mode || 'SH_NON_DEFINI'
  const shReady = shMode === 'SH_FORMULE_RALAB' || (shMode === 'SH_SAISI' && filled(fatigue.sh))
  const active = STATES.filter(([key]) => passage(passages, key) > 0).map(([key]) => key)
  return filled(fatigue.eps6) && filled(fatigue.b) && filled(fatigue.sn) && filled(fatigue.e10) && filled(fatigue.e_theta)
    && filled(fatigue.kc) && Boolean(fatigue.kc_source) && filled(fatigue.risque) && shReady
    && cycle.definition === 'explicite' && active.length > 0 && doubleCountWarnings(passages).length === 0
    && filled(traffic.annual_rotations) && Array.isArray(traffic.duration_years) && traffic.duration_years.length > 0
    && active.every((key) => (states[key]?.wheels || []).length > 0)
}

export default function SpecialLoadFatigue({
  params,
  presets = [],
  onChangeParams,
}) {
  const [open, setOpen] = useState(false)
  const fatigue = params.fatigue_special || {}
  const statuts = fatigue.statuts || {}
  const traffic = params.traffic_special || {}
  const cycle = params.cycle_special || { definition: 'undefined', passages: {} }
  const passages = cycle.passages || {}
  const states = params.special_states || {}
  const warnings = doubleCountWarnings(passages)
  const shMode = fatigue.sh_mode || 'SH_NON_DEFINI'
  const shReady = shMode === 'SH_FORMULE_RALAB' || (shMode === 'SH_SAISI' && filled(fatigue.sh))
  const activeStates = STATES.filter(([key]) => passage(passages, key) > 0).map(([key]) => key)
  const wheelsReady = activeStates.length > 0 && activeStates.every((key) => (states[key]?.wheels || []).length > 0)
  const checks = [
    ['ε6', filled(fatigue.eps6)],
    ['b', filled(fatigue.b)],
    ['SN', filled(fatigue.sn)],
    ['E10', filled(fatigue.e10)],
    ['Eθ', filled(fatigue.e_theta)],
    ['kc', filled(fatigue.kc) && Boolean(fatigue.kc_source)],
    ['risque', filled(fatigue.risque)],
    ['Sh', shReady],
    ['définition rotation/cycle', cycle.definition === 'explicite' && activeStates.length > 0 && warnings.length === 0],
    ['rotations annuelles', filled(traffic.annual_rotations)],
    ['durées', Array.isArray(traffic.duration_years) && traffic.duration_years.length > 0],
    ['roues des états actifs', wheelsReady],
  ]
  function patchFatigue(partial) {
    onChangeParams({
      ...params,
      fatigue_special: { ...fatigue, ...partial },
    })
  }

  function patchTraffic(partial) {
    onChangeParams({
      ...params,
      traffic_special: { ...traffic, ...partial },
    })
  }

  function patchPassage(key, value) {
    onChangeParams({
      ...params,
      cycle_special: {
        ...cycle,
        definition: cycle.definition || 'undefined',
        passages: { ...passages, [key]: value },
      },
    })
  }

  function loadKalmarStates() {
    const next = { ...states }
    presets.forEach((preset) => {
      if (!preset.case || !preset.wheels) return
      next[preset.case] = {
        wheels: preset.wheels,
        status: preset.status || 'valeurs_projet_a_confirmer',
        note: preset.note || '',
      }
    })
    onChangeParams({ ...params, special_states: next })
  }

  return (
    <div className="rounded border border-[#dbe1ea]">
      <button type="button" className="w-full px-3 py-2 text-left text-[13px] font-semibold" onClick={() => setOpen((value) => !value)}>
        Fatigue / dommage
      </button>
      {open ? (
        <div className="space-y-3 border-t border-[#dbe1ea] px-3 py-2">
          <p className="text-[12px] text-[#003170]">Méthode du dossier : alize_mobile_damage. Kc = 1,70. Sh = 0,025 m sur l&apos;assise bitumineuse totale. Le coefficient f n&apos;appartient pas à cette méthode.</p>
          <div className="grid grid-cols-2 gap-2 md:grid-cols-3">
            {DOSSIER_FIELDS.map(([key, label, kind]) => (
              <label key={key} className="text-[12px]">
                {label}<Badge kind={statuts[key] || kind} />
                <Input value={fatigue[key] ?? ''} onChange={(event) => patchFatigue({ [key]: event.target.value })} />
              </label>
            ))}
            <label className="text-[12px]">kc<Badge kind={statuts.kc || 'a_confirmer'} />
              <Input value={fatigue.kc ?? ''} onChange={(event) => patchFatigue({ kc: event.target.value })} />
            </label>
            <label className="text-[12px]">Source kc
              <Select value={fatigue.kc_source || ''} onChange={(event) => patchFatigue({ kc_source: event.target.value })}>
                {KC_SOURCES.map(([value, label]) => <option key={value || 'vide'} value={value}>{label}</option>)}
              </Select>
            </label>
            <label className="text-[12px]">Précision source kc
              <Input value={fatigue.kc_source_detail ?? ''} placeholder="référence, pas une autre GB" onChange={(event) => patchFatigue({ kc_source_detail: event.target.value })} />
            </label>
            <label className="text-[12px]">Risque [%]<Badge kind={statuts.risque || 'a_confirmer'} />
              <Input value={fatigue.risque ?? ''} onChange={(event) => patchFatigue({ risque: event.target.value })} />
            </label>
          </div>
          <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
            <label className="text-[12px]">Sh
              <Select value={shMode} onChange={(event) => patchFatigue({ sh_mode: event.target.value })}>
                <option value="SH_NON_DEFINI">Non défini — fatigue bloquée</option>
                <option value="SH_FORMULE_RALAB">Formule RaLab — à vérifier</option>
                <option value="SH_SAISI">Valeur saisie</option>
              </Select>
            </label>
            {shMode === 'SH_SAISI' ? (
              <>
                <label className="text-[12px]">Sh saisi [m]
                  <Input value={fatigue.sh ?? ''} onChange={(event) => patchFatigue({ sh: event.target.value })} />
                </label>
                <label className="text-[12px]">Source Sh
                  <Input value={fatigue.sh_source ?? ''} onChange={(event) => patchFatigue({ sh_source: event.target.value })} />
                </label>
              </>
            ) : null}
          </div>
          {shMode === 'SH_FORMULE_RALAB' ? (
            <p className="text-[12px] text-text-muted">
              Formule RaLab conservée : épaisseur de la dernière couche liée, valeur calculée et statut de la formule.
              {fatigue.sh_method_statut ? ` ${String(fatigue.sh_method_statut).replaceAll('_', ' ')}.` : ' Aucune valeur fixe n’est saisie.'}
            </p>
          ) : null}
          <p className="text-[12px] text-text-muted">ks n&apos;est pas saisi. Il est calculé depuis le module PF, avec sa source et son statut. Pour E calcul = 200 MPa, la table actuelle donne ks = 1,000, statut à vérifier NF P98-086.</p>
          <div className="rounded border border-dashed border-[#dbe1ea] p-2 text-[12px]">
            <p className="font-semibold text-[#003170]">Trafic reach stacker</p>
            <p className="text-text-muted">{traffic.rotation_note || 'La définition opérationnelle d’une rotation reste à confirmer dans le dossier.'}</p>
            <div className="mt-2 grid grid-cols-2 gap-2">
              <label>Rotations / an
                <Input value={traffic.annual_rotations ?? ''} onChange={(event) => patchTraffic({ annual_rotations: event.target.value })} />
              </label>
              <label>alpha_route enveloppe
                <Input value={traffic.alpha_route ?? ''} onChange={(event) => patchTraffic({ alpha_route: event.target.value })} />
              </label>
            </div>
            <p className="mt-1 text-text-muted">
              {traffic.alpha_route_statut ? `${String(traffic.alpha_route_statut).replaceAll('_', ' ')}. ` : ''}
              alpha_route est la part du trafic global placée sur une trajectoire. Le balayage transversal est le sigma gaussien du résultat mobile.
            </p>
            <p className="mt-1">Durées demandées : {(traffic.duration_years || []).join(' et ') || '—'} ans. 10 ans = 1 920 000 rotations et 20 ans = 3 840 000 rotations si le débit annuel reste 192 000, sans croissance.</p>
          </div>
          <div className="rounded border border-[#dbe1ea] p-2 text-[12px]">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <p className="font-semibold text-[#003170]">Schéma de cycle</p>
              <Select
                value={cycle.definition || 'undefined'}
                onChange={(event) => onChangeParams({
                  ...params,
                  cycle_special: { ...cycle, definition: event.target.value },
                })}
              >
                <option value="undefined">à définir — calcul bloqué</option>
                <option value="explicite">explicite</option>
              </Select>
            </div>
            <p className="mb-2 text-text-muted">Cycle retenu : 1 passage du véhicule chargé complet et 1 passage du véhicule vide complet par rotation.</p>
            {Array.isArray(cycle.scenarios) && cycle.scenarios.length ? (
              <ul className="mb-2 space-y-1">
                {cycle.scenarios.map((scenario) => (
                  <li key={scenario.id || scenario.nom}>
                    <span className="font-semibold">{scenario.nom || scenario.id}</span>
                    {scenario.statut ? <Badge kind={scenario.statut} /> : null}
                    {scenario.principe ? <span className="text-text-muted"> — {scenario.principe}</span> : null}
                  </li>
                ))}
              </ul>
            ) : null}
            <table className="w-full text-left">
              <thead>
                <tr className="text-[10px] uppercase tracking-wide text-text-muted">
                  <th>État</th>
                  <th>Passages par rotation</th>
                  <th>Roues</th>
                </tr>
              </thead>
              <tbody>
                {STATES.map(([key, label]) => (
                  <tr key={key} className="border-t border-[#e5e9f0]">
                    <td className="py-1">{label}</td>
                    <td><Input value={passages[key] ?? ''} onChange={(event) => patchPassage(key, event.target.value)} /></td>
                    <td className="text-text-muted">{(states[key]?.wheels || []).length ? `${states[key].wheels.length} roues` : 'non chargées'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <Button className="mt-2" size="sm" variant="secondary" type="button" onClick={loadKalmarStates}>
              Charger les scénarios Kalmar dans les états
            </Button>
            <p className="mt-1 text-text-muted">
              {states.complet_charge?.note || states.av_charge?.note || 'Valeurs projet / à confirmer. L\'entraxe avant reste provisoire. Ce chargement est une aide de saisie, pas une constante.'}
            </p>
            {warnings.map((warning) => <p key={warning} className="mt-1 text-amber-900">{warning}</p>)}
          </div>
          <ul className="grid grid-cols-2 gap-1 text-[12px] md:grid-cols-3">
            {checks.map(([label, ok]) => (
              <li key={label}>{ok ? '✓' : '✗'} {label}</li>
            ))}
          </ul>
          <p className="text-[12px] text-[#003170]">Le dommage du dossier est le résultat enregistré alize_mobile_damage. Cette fiche ne relance pas l&apos;ancien moteur de fatigue.</p>
        </div>
      ) : null}
    </div>
  )
}
