import { useMemo, useState } from 'react'

function fmt(value, digits = 2) {
  const n = Number(value)
  if (!Number.isFinite(n)) return '—'
  return n.toLocaleString('fr-FR', { maximumFractionDigits: digits, minimumFractionDigits: digits })
}

function yearRow(damage, years) {
  return (damage?.durees || []).find((item) => Number(item.annees) === years)
}

function MobileStudy({ mobile }) {
  const rows = mobile?.rows || []
  if (!rows.length) return null
  return (
    <div className="space-y-2">
      <h3 className="text-[13px] font-bold text-[#003170]">Dommage mobile — alize_mobile_damage</h3>
      <p className="text-[12px] text-[#003170]">{mobile.scenario} · {mobile.cycle}</p>
      <p className="text-[12px] text-text-muted">
        Peq {fmt(mobile.peq_kN, 2)} kN · Kc {fmt(mobile.kc, 2)} · Sh {fmt(mobile.sh_m, 3)} m · δ {fmt(mobile.delta, 5)} · kr {fmt(mobile.kr, 5)} · kθ = √(E10 / E scénario). E de référence formulation {fmt(mobile.e_reference_mpa, 0)} MPa.
      </p>
      <p className="text-[12px] text-text-muted">{mobile.sh_regle}</p>
      <p className="text-[12px] text-text-muted">{mobile.note_25_cm}</p>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-[12px]">
          <thead className="bg-[#f1f5f9] text-[10px] uppercase tracking-wide text-text-muted">
            <tr>
              {['Structure', 'V', 'ans', 'σ', 'E', 'εt', 'εt adm', 'D GB', 'D GB balayé', 'εz', 'D PF balayé', 'Y'].map((label) => (
                <th key={label} className="px-2 py-1">{label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={`${row.structure}-${row.vitesse_kmh}-${row.annees}-${row.sigma_m}`} className="border-t border-[#e5e9f0]">
                <td className="px-2 py-1">{row.structure}</td>
                <td className="px-2 py-1">{fmt(row.vitesse_kmh, 0)}</td>
                <td className="px-2 py-1">{fmt(row.annees, 0)}</td>
                <td className="px-2 py-1">{fmt(row.sigma_m, 2)}</td>
                <td className="px-2 py-1">{fmt(row.E_gb_MPa, 1)}</td>
                <td className="px-2 py-1">{fmt(row.eps_t_max_udef, 2)}</td>
                <td className="px-2 py-1">{fmt(row.eps_t_adm_udef, 2)}</td>
                <td className="px-2 py-1">{fmt(row.D_gb_sans_balayage, 3)}</td>
                <td className="px-2 py-1">{fmt(row.D_gb, 3)}</td>
                <td className="px-2 py-1">{fmt(row.eps_z_max_udef, 2)}</td>
                <td className="px-2 py-1">{fmt(row.D_pf, 3)}</td>
                <td className="px-2 py-1">{fmt(row.Y_gb_m, 2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export default function SpecialLoadResults({ result, matrix, damage, scenarioLabel, mobile }) {
  const [sort, setSort] = useState({ key: damage ? 'dmax_20' : 'gb_cm', dir: 1 })
  const rows = matrix?.rows || []
  const sorted = useMemo(() => {
    const copy = [...rows]
    copy.sort((a, b) => {
      const av = a[sort.key]
      const bv = b[sort.key]
      if (av === bv) return 0
      return av > bv ? sort.dir : -sort.dir
    })
    return copy
  }, [rows, sort])

  function toggle(key) {
    setSort((prev) => (prev.key === key ? { key, dir: -prev.dir } : { key, dir: 1 }))
  }

  return (
    <div className="space-y-3">
      <MobileStudy mobile={mobile} />
      {mobile?.rows?.length ? null : (
      <div>
        <h3 className="text-[13px] font-bold text-[#003170]">Résultats charge spéciale</h3>
        <p className="text-[12px] font-semibold text-[#003170]">Résultat mécanique uniquement</p>
      </div>
      )}
      {mobile?.rows?.length ? null : result ? (
        <table className="w-full text-left text-[12px]">
          <tbody>
            {[
              ['Cas de charge', scenarioLabel || 'saisie'],
              ['εt principal max base GB (µdef)', fmt(result.eps_t?.udef)],
              ['X εt (m)', fmt(result.eps_t?.x_m, 3)],
              ['Y εt (m)', fmt(result.eps_t?.y_m, 3)],
              ['εx / εy / γxy (µdef)', `${fmt(result.eps_t?.eps_x_udef)} / ${fmt(result.eps_t?.eps_y_udef)} / ${fmt(result.eps_t?.gamma_xy_udef)}`],
              ['εz sommet PF (µdef)', fmt(result.eps_z?.udef)],
              ['X εz (m)', fmt(result.eps_z?.x_m, 3)],
              ['Y εz (m)', fmt(result.eps_z?.y_m, 3)],
              ['σz au sommet PF (MPa)', fmt(result.eps_z?.sigma_z_mpa, 3)],
              ['Temps calcul (s)', fmt(result.elapsed_s, 2)],
              ['Appels noyau', result.n_kernel_calls ?? '—'],
            ].map(([label, value]) => (
              <tr key={label} className="border-t border-[#e5e9f0]">
                <td className="px-2 py-1 text-text-muted">{label}</td>
                <td className="px-2 py-1 font-medium">{value}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="text-[12px] text-text-muted">Aucun calcul de charge spéciale pour cette fiche.</p>
      )}
      {damage ? (
        <div className="space-y-2">
          <h4 className="text-[12px] font-bold uppercase tracking-wide text-text-muted">Dommage spatial</h4>
          <p className="text-[12px] font-semibold text-[#003170]">{damage.message}</p>
          <p className="text-[12px]">Critère εz admissible : {damage.critere_eps_z_admissible}</p>
          <p className="text-[12px] text-text-muted">{damage.eps_t_note}</p>
          <p className="text-[12px] text-text-muted">{damage.linearite}</p>
          <p className="text-[12px] text-text-muted">{damage.f_note}</p>
          <table className="w-full text-left text-[12px]">
            <tbody>
              {[
                ['εt max états chargés (µdef)', fmt(damage.eps_t_max_charge_udef)],
                ['εt max états vides (µdef)', fmt(damage.eps_t_max_vide_udef)],
                ['εz max PF (µdef)', fmt(damage.eps_z_max_udef)],
                ['X εz / Y εz (m)', `${fmt(damage.x_eps_z_m, 3)} / ${fmt(damage.y_eps_z_m, 3)}`],
                ['kc', `${fmt(damage.loi?.kc, 3)} · ${damage.loi?.kc_source || '—'} ${damage.loi?.kc_source_detail || ''}`],
                ['risque % / u', `${fmt(damage.loi?.risque_pct, 3)} / ${fmt(damage.loi?.u, 3)}`],
                ['source u', damage.loi?.u_source || '—'],
                ['kr / δ', `${fmt(damage.loi?.kr, 4)} / ${fmt(damage.loi?.delta, 4)}`],
                ['ks', `${fmt(damage.loi?.ks, 3)} · ${damage.loi?.ks_status || '—'}`],
                ['source ks', damage.loi?.ks_rule || damage.loi?.ks_source || '—'],
                ['kθ', fmt(damage.loi?.ktheta, 4)],
                ['Sh (m)', `${fmt(damage.loi?.sh?.value_m, 4)} · ${damage.loi?.sh?.status || '—'}`],
                ['formule Sh', damage.loi?.sh?.formule || damage.loi?.sh?.source || '—'],
              ].map(([label, value]) => (
                <tr key={label} className="border-t border-[#e5e9f0]">
                  <td className="px-2 py-1 text-text-muted">{label}</td>
                  <td className="px-2 py-1 font-medium">{value}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <table className="w-full text-left text-[12px]">
            <thead className="bg-[#f1f5f9] text-[10px] uppercase tracking-wide text-text-muted">
              <tr>
                <th className="px-2 py-1">Durée</th>
                <th className="px-2 py-1">Dmax à f=1</th>
                <th className="px-2 py-1">Lecture</th>
                <th className="px-2 py-1">X</th>
                <th className="px-2 py-1">Y</th>
                <th className="px-2 py-1">fmax</th>
                <th className="px-2 py-1">Rotations trace max / an</th>
              </tr>
            </thead>
            <tbody>
              {(damage.durees || []).map((item) => (
                <tr key={item.annees} className="border-t border-[#e5e9f0]">
                  <td className="px-2 py-1">{fmt(item.annees, 0)} ans</td>
                  <td className="px-2 py-1">{fmt(item.dmax_f1, 4)}</td>
                  <td className="px-2 py-1">{item.lecture_f1}</td>
                  <td className="px-2 py-1">{fmt(item.x_m, 3)}</td>
                  <td className="px-2 py-1">{fmt(item.y_m, 3)}</td>
                  <td className="px-2 py-1">{fmt(item.fmax, 4)}</td>
                  <td className="px-2 py-1">{fmt(item.rotations_trace_max_par_an, 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {yearRow(damage, 10)?.f_utilisateur ? (
            <p className="text-[12px]">
              f saisi {fmt(yearRow(damage, 10).f_utilisateur.f, 3)} :
              Dmax 10 ans {fmt(yearRow(damage, 10).f_utilisateur.dmax, 4)} ({yearRow(damage, 10).f_utilisateur.lecture})
              {yearRow(damage, 20)?.f_utilisateur ? ` · Dmax 20 ans ${fmt(yearRow(damage, 20).f_utilisateur.dmax, 4)}` : ''}
            </p>
          ) : null}
          <table className="w-full text-left text-[12px]">
            <thead className="text-[10px] uppercase tracking-wide text-text-muted">
              <tr><th className="px-2 py-1">f</th><th className="px-2 py-1">Dmax / an à ce f</th><th className="px-2 py-1">Note</th></tr>
            </thead>
            <tbody>
              {(damage.scenarios_f || []).map((item) => (
                <tr key={`${item.f}-${item.note}`} className="border-t border-[#e5e9f0]">
                  <td className="px-2 py-1">{fmt(item.f, 2)}</td>
                  <td className="px-2 py-1">{fmt(item.dmax_par_an, 6)}</td>
                  <td className="px-2 py-1">{item.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : mobile?.rows?.length ? null : (
        <p className="text-[12px] text-text-muted">Dommage non calculé. Les résultats mécaniques ci-dessus restent utilisables.</p>
      )}
      {(result?.warnings || []).length ? (
        <ul className="space-y-1 text-[12px] text-amber-950">
          {result.warnings.map((warning) => <li key={warning}>{warning}</li>)}
        </ul>
      ) : null}
      {rows.length ? (
        <div>
          <h4 className="mb-1 text-[12px] font-bold uppercase tracking-wide text-text-muted">Matrice de sensibilité</h4>
          <p className="mb-1 text-[12px] text-[#003170]">{matrix?.message || 'Résultat mécanique uniquement'}</p>
          <table className="w-full text-left text-[12px]">
            <thead className="bg-[#f1f5f9] text-[10px] uppercase tracking-wide text-text-muted">
              <tr>
                {(rows[0]?.dmax_20 == null ? [
                  ['structure', 'Structure'],
                  ['eps_t_udef', 'εt µdef'],
                  ['x_eps_t_m', 'X εt'],
                  ['y_eps_t_m', 'Y εt'],
                  ['eps_z_udef', 'εz µdef'],
                  ['elapsed_s', 's'],
                ] : [
                  ['bitume_cm', 'Bitume cm'],
                  ['structure', 'Structure'],
                  ['eps_t_charge_udef', 'εt chargé'],
                  ['eps_t_vide_udef', 'εt vide'],
                  ['eps_z_udef', 'εz PF'],
                  ['dmax_10', 'Dmax 10'],
                  ['fmax_10', 'fmax 10'],
                  ['dmax_20', 'Dmax 20'],
                  ['fmax_20', 'fmax 20'],
                ]).map(([key, label]) => (
                  <th key={key} className="px-2 py-1">
                    <button type="button" className="font-semibold" onClick={() => toggle(key)}>{label}</button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {sorted.map((row) => (
                <tr key={row.structure} className="border-t border-[#e5e9f0]">
                  {row.dmax_20 == null ? (
                    <>
                      <td className="px-2 py-1">{row.structure}</td>
                      <td className="px-2 py-1">{fmt(row.eps_t_udef)}</td>
                      <td className="px-2 py-1">{fmt(row.x_eps_t_m, 3)}</td>
                      <td className="px-2 py-1">{fmt(row.y_eps_t_m, 3)}</td>
                      <td className="px-2 py-1">{fmt(row.eps_z_udef)}</td>
                      <td className="px-2 py-1">{fmt(row.elapsed_s, 2)}</td>
                    </>
                  ) : (
                    <>
                      <td className="px-2 py-1">{fmt(row.bitume_cm, 0)}</td>
                      <td className="px-2 py-1">{row.structure}</td>
                      <td className="px-2 py-1">{fmt(row.eps_t_charge_udef)}</td>
                      <td className="px-2 py-1">{fmt(row.eps_t_vide_udef)}</td>
                      <td className="px-2 py-1">{fmt(row.eps_z_udef)}</td>
                      <td className="px-2 py-1">{fmt(row.dmax_10, 4)}</td>
                      <td className="px-2 py-1">{fmt(row.fmax_10, 4)}</td>
                      <td className="px-2 py-1">{fmt(row.dmax_20, 4)}</td>
                      <td className="px-2 py-1">{fmt(row.fmax_20, 4)}</td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  )
}
