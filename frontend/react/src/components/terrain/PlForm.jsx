import Input from '@/components/ui/Input'
import OperatorRoster from '@/components/terrain/OperatorRoster'
import { Card, FG } from '@/components/essais/essaiFormUi'
import PortanceEquipmentField from '@/components/terrain/PortanceEquipmentField'
import PortancePointMeta from '@/components/terrain/PortancePointMeta'
import PortanceSheetFrame from '@/components/terrain/PortanceSheetFrame'
import {
  PL_ENGINE,
  PL_EV2_EV1_NOTE,
  PL_VALIDITE_LABELS,
  computePlResultats,
  emptyPlPoint,
  serializePlPayload,
  unwrapPlPayload,
} from '@/lib/plEssai'
import { PORTANCE_FAMILY, PORTANCE_METHODS } from '@/lib/portanceFamily'
import { focusNextPortanceField, nextPortancePointId, portanceRowTone, switchPortanceMode } from '@/lib/portanceModeSwitch'
import { presentStoredCalculations } from '@/lib/storedResults'

export default function PlForm({ res = {}, onChange, readOnly = false, norme = 'NF P 94-117-1', interventionId = '', validatedBy = '', feuille = null }) {
  const method = PORTANCE_METHODS.PL
  const computed = presentStoredCalculations(res, computePlResultats(unwrapPlPayload(res)), [
    'moyenne_ev1_mpa',
    'moyenne_ev2_mpa',
    'moyenne_rapport_ev2_ev1',
    'valeur_min_mpa',
    'valeur_max_mpa',
  ])

  function emit(next) {
    onChange?.(serializePlPayload(next))
  }

  function setField(key, value) {
    emit({ ...computed, [key]: value })
  }

  function setPoint(index, key, value) {
    const points = computed.points.map((row, rowIndex) => (
      rowIndex === index ? { ...row, [key]: value } : row
    ))
    emit({ ...computed, points })
  }

  function patchPoint(index, patch) {
    const points = computed.points.map((row, rowIndex) => (
      rowIndex === index ? { ...row, ...patch } : row
    ))
    emit({ ...computed, points })
  }

  function addPoint() {
    const point = emptyPlPoint(computed.points.length)
    point.id = nextPortancePointId(computed.points)
    point.statut_point = 'supplementaire'
    emit({ ...computed, points: [...computed.points, point] })
  }

  function removePoint(index) {
    const row = computed.points[index]
    const filled = [row?.ev1_mpa, row?.ev2_mpa, row?.z2_enfoncement_mm, row?.lecture_cycle2_mm, row?.observation].some((value) => String(value || '').trim())
    if (filled && !window.confirm('Retirer ce point du brouillon ? Ses mesures quitteront la feuille non verrouillée.')) return
    emit({ ...computed, points: computed.points.filter((_, rowIndex) => rowIndex !== index) })
  }

  return (
    <div className="flex flex-col gap-4" data-portance-entry onKeyDown={focusNextPortanceField}>
      <PortanceSheetFrame
        method={method}
        computed={computed}
        feuille={feuille}
        readOnly={readOnly}
        norme={norme}
        onField={setField}
        onMode={(mode) => emit(switchPortanceMode(computed, 'PL', mode))}
      >
      <Card title="Renseignements généraux">
        <p className="mb-3 text-[12px] text-text-muted">
          {PORTANCE_FAMILY}. Norme {norme || method.norme}. Grandeur principale : {method.grandeurLabel} ({method.unit}). EV1 et le rapport EV2/EV1 sont complémentaires. Aucune conversion vers le module Dynaplaque ni vers Kw.
        </p>
        <p className="mb-3 text-[12px] text-text-muted">Validation technique : {validatedBy || '—'}.</p>
        <p className="mb-3 text-[12px] text-text-muted">
          Moteur {computed.moteur_pl}. Le calcul du second chargement n’est appliqué que pour une plaque de {PL_ENGINE.diameterMm} mm et une pression de {PL_ENGINE.pressureMpa} MPa. z2 est l’enfoncement de la plaque, en mm. Une lecture de comparateur n’est pas convertie sans coefficient saisi. EV1 n’est pas calculé. L’édition {PL_ENGINE.edition2026} n’est pas codée : son texte n’est pas disponible ici.
        </p>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <FG label="Opérateur">
            <OperatorRoster
              names={String(computed.operateur || '').split(',')}
              identities={computed.operateur_identites}
              disabled={readOnly}
              plannedNames={computed.technicien_prevu}
              onChange={(identities) => emit({
                ...computed,
                operateur: identities.map((item) => item.display_name).filter(Boolean).join(', '),
                operateur_identites: identities,
              })}
            />
          </FG>
          <FG label="Date essai">
            <Input type="date" value={computed.date_essai} disabled={readOnly} onChange={(event) => setField('date_essai', event.target.value)} />
          </FG>
          <PortanceEquipmentField
            role={method.equipmentRole}
            computed={computed}
            readOnly={readOnly}
            interventionId={interventionId}
            onChange={(patch) => emit({ ...computed, ...patch })}
          />
          <FG label="Partie d'ouvrage">
            <Input value={computed.partie_ouvrage} disabled={readOnly} onChange={(event) => setField('partie_ouvrage', event.target.value)} />
          </FG>
          <FG label="Nature du matériau">
            <Input value={computed.nature_materiau} disabled={readOnly} onChange={(event) => setField('nature_materiau', event.target.value)} />
          </FG>
          <FG label="Diamètre plaque (mm)">
            <Input value={computed.diametre_plaque_mm} disabled={readOnly} onChange={(event) => setField('diametre_plaque_mm', event.target.value)} />
          </FG>
        </div>
      </Card>

      <Card title="Critères de conformité">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <FG label="Source des critères">
            <Input value={computed.source_criteres} disabled={readOnly} onChange={(event) => setField('source_criteres', event.target.value)} />
          </FG>
          <FG label="EV2 mini (MPa)">
            <Input value={computed.critere_ev2_min_mpa} disabled={readOnly} onChange={(event) => setField('critere_ev2_min_mpa', event.target.value)} />
          </FG>
        </div>
      </Card>

      <div className="flex flex-wrap gap-3">
        <div className="rounded-lg border border-[#dbe1ea] bg-white px-5 py-3 text-center">
          <div className="text-[22px] font-bold leading-none">{computed.moyenne_ev1_mpa ?? '—'}</div>
          <div className="mt-1 text-[11px] text-text-muted">EV1 moy. (MPa)</div>
        </div>
        <div className="rounded-lg border border-[#b5d88a] bg-[#eaf3de] px-5 py-3 text-center">
          <div className="text-[26px] font-bold leading-none text-[#3b6d11]">{computed.moyenne_ev2_mpa ?? '—'}</div>
          <div className="mt-1 text-[11px] font-medium text-[#5a8f30]">EV2 moy. (MPa)</div>
        </div>
        <div className="rounded-lg border border-[#90bfe8] bg-[#e6f1fb] px-5 py-3 text-center">
          <div className="text-[22px] font-bold leading-none text-[#185fa5]">{computed.moyenne_rapport_ev2_ev1 ?? '—'}</div>
          <div className="mt-1 text-[11px] font-medium text-[#185fa5]">EV2/EV1 moy. (indicatif)</div>
        </div>
        <div className="rounded-lg border border-[#90bfe8] bg-[#e6f1fb] px-5 py-3 text-center">
          <div className="text-[22px] font-bold leading-none text-[#185fa5]">{computed.taux_conformes_percent ?? '—'}</div>
          <div className="mt-1 text-[11px] font-medium text-[#185fa5]">Conformes %</div>
        </div>
        <div className="rounded-lg border border-[#dbe1ea] bg-white px-5 py-3 text-center">
          <div className="text-[13px] font-bold leading-tight">{PL_VALIDITE_LABELS[computed.validite] || '—'}</div>
          <div className="mt-1 text-[11px] text-text-muted">Validité technique</div>
        </div>
      </div>

      <Card title="Points de mesure">
        <div className="mb-3 flex justify-end">
          <button type="button" className="text-xs font-semibold text-nge" onClick={addPoint} disabled={readOnly}>+ Point</button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-border bg-bg">
                <th className="px-2 py-2 text-left text-[11px] font-medium text-text-muted">N° essai</th>
                <th className="px-2 py-2 text-left text-[11px] font-medium text-text-muted">Localisation</th>
                <th className="px-2 py-2 text-right text-[11px] font-medium text-text-muted">EV1 (MPa)</th>
                {computed.mode_acquisition === 'mesures_brutes' ? (
                  <>
                    <th className="px-2 py-2 text-right text-[11px] font-medium text-text-muted">z2 plaque (mm)</th>
                    <th className="px-2 py-2 text-right text-[11px] font-medium text-text-muted">Pression 2 (MPa)</th>
                    <th className="px-2 py-2 text-right text-[11px] font-medium text-text-muted">Lecture</th>
                    <th className="px-2 py-2 text-right text-[11px] font-medium text-text-muted">Coef.</th>
                    <th className="px-2 py-2 text-left text-[11px] font-medium text-text-muted">Stabilisation</th>
                    <th className="px-2 py-2 text-left text-[11px] font-medium text-text-muted">Écart</th>
                  </>
                ) : null}
                <th className="px-2 py-2 text-right text-[11px] font-medium text-text-muted">EV2 (MPa)</th>
                <th className="px-2 py-2 text-right text-[11px] font-medium text-text-muted">EV2/EV1 (*)</th>
                <th className="px-2 py-2 text-left text-[11px] font-medium text-text-muted">Provenance</th>
                <th className="px-2 py-2 text-left text-[11px] font-medium text-text-muted">Validité</th>
                <th className="px-2 py-2 text-left text-[11px] font-medium text-text-muted">Conformité</th>
                <th className="px-2 py-2 text-left text-[11px] font-medium text-text-muted">Zone</th>
                <th className="px-2 py-2 text-left text-[11px] font-medium text-text-muted">Statut</th>
                <th className="px-2 py-2 text-left text-[11px] font-medium text-text-muted">Observations</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {computed.points.map((row, index) => (
                <tr key={row.id ?? index} className={`border-b border-border ${portanceRowTone(row)}`}>
                  <td className="px-1 py-1.5">
                    <Input value={row.point_no} disabled={readOnly} onChange={(event) => setPoint(index, 'point_no', event.target.value)} />
                  </td>
                  <td className="px-1 py-1.5">
                    <Input value={row.localisation} disabled={readOnly} onChange={(event) => setPoint(index, 'localisation', event.target.value)} />
                  </td>
                  <td className="px-1 py-1.5">
                    <Input value={row.ev1_mpa} inputMode="decimal" disabled={readOnly} onChange={(event) => setPoint(index, 'ev1_mpa', event.target.value)} />
                  </td>
                  {computed.mode_acquisition === 'mesures_brutes' ? (
                    <>
                      <td className="px-1 py-1.5">
                        <Input value={row.z2_enfoncement_mm} inputMode="decimal" disabled={readOnly} onChange={(event) => setPoint(index, 'z2_enfoncement_mm', event.target.value)} />
                      </td>
                      <td className="px-1 py-1.5">
                        <Input value={row.pression_cycle2_mpa} disabled={readOnly} onChange={(event) => setPoint(index, 'pression_cycle2_mpa', event.target.value)} />
                      </td>
                      <td className="px-1 py-1.5">
                        <Input value={row.lecture_cycle2_mm} disabled={readOnly} onChange={(event) => setPoint(index, 'lecture_cycle2_mm', event.target.value)} />
                      </td>
                      <td className="px-1 py-1.5">
                        <Input value={row.coefficient_instrument} disabled={readOnly} onChange={(event) => setPoint(index, 'coefficient_instrument', event.target.value)} />
                      </td>
                      <td className="px-1 py-1.5">
                        <select className="w-full rounded border border-border bg-bg px-1 py-1 text-[12px]" value={row.stabilisation_atteinte || ''} disabled={readOnly} onChange={(event) => setPoint(index, 'stabilisation_atteinte', event.target.value)}>
                          <option value="">Non renseignée</option>
                          <option value="oui">Constatée</option>
                          <option value="non">Non atteinte</option>
                        </select>
                      </td>
                      <td className="px-1 py-1.5">
                        <Input value={row.ecart_protocole || ''} disabled={readOnly} onChange={(event) => setPoint(index, 'ecart_protocole', event.target.value)} />
                      </td>
                    </>
                  ) : null}
                  <td className="px-1 py-1.5">
                    <Input value={row.ev2_mpa ?? ''} inputMode="decimal" disabled={readOnly || computed.mode_acquisition === 'mesures_brutes'} onChange={(event) => setPoint(index, 'ev2_mpa', event.target.value)} />
                  </td>
                  <td className="px-3 py-1.5 text-right font-bold text-nge">{row.rapport_ev2_ev1 ?? '—'}</td>
                  <td className="px-2 py-1.5 text-[11px] text-text-muted">{row.provenance_ev2 === 'calcule_ralab' ? 'Calculé' : row.provenance_ev2 === 'saisi' ? 'Saisi' : '—'}</td>
                  <td className="px-2 py-1.5 text-[11px] text-text-muted">{PL_VALIDITE_LABELS[row.validite] || (row.validite ? '' : 'Sans mesure')}</td>
                  <td className="px-2 py-1.5 text-[11px] text-text-muted">{row.conformite === 'conforme' ? 'Conforme' : row.conformite === 'non_conforme' ? 'Non conforme' : row.conformite === 'non_evaluee' ? 'Non évaluée' : '—'}</td>
                  <PortancePointMeta
                    row={row}
                    zones={computed.preparation?.zones || []}
                    readOnly={readOnly}
                    onChange={(patch) => patchPoint(index, patch)}
                  />
                  <td className="px-1 py-1.5">
                    <Input value={row.observation} disabled={readOnly} onChange={(event) => setPoint(index, 'observation', event.target.value)} />
                  </td>
                  <td className="px-2 py-1.5">
                    <button type="button" className="text-[12px] font-bold text-[#a32d2d]" disabled={readOnly} onClick={() => removePoint(index)}>Retirer</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-[11px] italic text-text-muted">(*) {PL_EV2_EV1_NOTE}</p>
      </Card>

      <Card title="Conclusion">
        <textarea
          rows={3}
          disabled={readOnly}
          value={computed.conclusion || ''}
          onChange={(event) => setField('conclusion', event.target.value)}
          className="w-full resize-y rounded-lg border border-border bg-bg px-3 py-2 text-sm outline-none focus:border-nge"
        />
      </Card>
      </PortanceSheetFrame>
    </div>
  )
}
