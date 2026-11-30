import Input from '@/components/ui/Input'
import OperatorRoster from '@/components/terrain/OperatorRoster'
import { Card, FG } from '@/components/essais/essaiFormUi'
import PortanceEquipmentField from '@/components/terrain/PortanceEquipmentField'
import PortancePointMeta from '@/components/terrain/PortancePointMeta'
import PortanceSheetFrame from '@/components/terrain/PortanceSheetFrame'
import {
  PLD_CONFORMITE_LABELS,
  PLD_ENGINE,
  PLD_VALIDITE_LABELS,
  computePldResultats,
  emptyPldMeasure,
  emptyPldPoint,
  emptyPldSollicitation,
  serializePldPayload,
  unwrapPldPayload,
} from '@/lib/pldEssai'
import { PORTANCE_FAMILY, PORTANCE_METHODS } from '@/lib/portanceFamily'
import { focusNextPortanceField, nextPortancePointId, portanceRowTone, switchPortanceMode } from '@/lib/portanceModeSwitch'
import { presentStoredCalculations } from '@/lib/storedResults'

function labelOf(labels, value) {
  return labels[value] || ''
}

export default function PldForm({ res = {}, onChange, readOnly = false, norme = 'NF P 94-117-2', interventionId = '', validatedBy = '', feuille = null }) {
  const method = PORTANCE_METHODS.PLD
  const computed = presentStoredCalculations(res, computePldResultats(unwrapPldPayload(res)), [
    'moyenne_module_dyn_mpa',
    'valeur_min_mpa',
    'valeur_max_mpa',
  ])
  const rawMode = computed.mode_acquisition === 'mesures_brutes'
  const snapshot = computed.equipment_snapshot || null

  function emit(next) {
    onChange?.(serializePldPayload(next))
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
    const point = emptyPldPoint(computed.points.length)
    point.id = nextPortancePointId(computed.points)
    point.statut_point = 'supplementaire'
    emit({ ...computed, points: [...computed.points, point] })
  }

  function removePoint(index) {
    const row = computed.points[index]
    const filled = [row?.module_dyn_mpa, row?.identification_mesure, row?.observation].some((value) => String(value || '').trim()) || (row?.sollicitations || []).length > 0
    if (filled && !window.confirm('Retirer ce point du brouillon ? Ses mesures quitteront la feuille non verrouillée.')) return
    emit({ ...computed, points: computed.points.filter((_, rowIndex) => rowIndex !== index) })
  }

  function patchSollicitation(pointIndex, solIndex, patch) {
    patchPoint(pointIndex, {
      sollicitations: (computed.points[pointIndex].sollicitations || []).map((item, index) => (
        index === solIndex ? { ...item, ...patch } : item
      )),
    })
  }

  function patchMeasure(pointIndex, solIndex, measureIndex, patch) {
    const sollicitation = computed.points[pointIndex].sollicitations[solIndex]
    patchSollicitation(pointIndex, solIndex, {
      mesures: (sollicitation.mesures || []).map((item, index) => (
        index === measureIndex ? { ...item, ...patch } : item
      )),
    })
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
        onMode={(mode) => emit(switchPortanceMode(computed, 'PLD', mode))}
      >
      <Card title="Renseignements généraux">
        <p className="mb-3 text-[12px] text-text-muted">
          {PORTANCE_FAMILY}. Norme {norme || method.norme}. Grandeur principale : {method.grandeurLabel} ({method.unit}). Ce n’est pas l’EV2 statique de la NF P 94-117-1, ni la plaque dynamique légère, ni un module de Young, ni un Kw.
        </p>
        <p className="mb-3 text-[12px] text-text-muted">
          Moteur {computed.moteur_pld || PLD_ENGINE.id}. Aucune formule de module n’est appliquée. Une valeur saisie ne rend pas l’essai valide. Le matériel prévu reste distinct du matériel utilisé. Les paramètres ci-dessous décrivent cet essai, pas l’ensemble du parc.
        </p>
        <p className="mb-3 text-[12px] text-text-muted">Validation technique : {validatedBy || '—'}.</p>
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
        {snapshot ? (
          <p className="mt-3 text-[12px] text-text-muted">
            Caractéristiques disponibles de l’équipement utilisé : {[snapshot.code, snapshot.label].filter(Boolean).join(' — ') || '—'}.
            Métrologie : {snapshot.metrology_situation || 'non renseignée'}.
            {snapshot.valid_until ? ` Valide jusqu’au ${snapshot.valid_until}.` : ''}
          </p>
        ) : null}
      </Card>

      <Card title="Critères de conformité">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <FG label="Source des critères">
            <Input value={computed.source_criteres} disabled={readOnly} onChange={(event) => setField('source_criteres', event.target.value)} />
          </FG>
          <FG label="Module Dynaplaque mini (MPa)">
            <Input value={computed.critere_module_dyn_min_mpa} disabled={readOnly} onChange={(event) => setField('critere_module_dyn_min_mpa', event.target.value)} />
          </FG>
        </div>
      </Card>

      <div className="flex flex-wrap gap-3">
        <div className="rounded-lg border border-[#b5d88a] bg-[#eaf3de] px-5 py-3 text-center">
          <div className="text-[26px] font-bold leading-none text-[#3b6d11]">{computed.moyenne_module_dyn_mpa ?? '—'}</div>
          <div className="mt-1 text-[11px] font-medium text-[#5a8f30]">Module Dynaplaque moy. (MPa)</div>
        </div>
        <div className="rounded-lg border border-[#dbe1ea] bg-white px-5 py-3 text-center">
          <div className="text-[22px] font-bold leading-none">{computed.valeur_min_mpa ?? '—'}</div>
          <div className="mt-1 text-[11px] text-text-muted">Mini</div>
        </div>
        <div className="rounded-lg border border-[#dbe1ea] bg-white px-5 py-3 text-center">
          <div className="text-[22px] font-bold leading-none">{computed.valeur_max_mpa ?? '—'}</div>
          <div className="mt-1 text-[11px] text-text-muted">Maxi</div>
        </div>
        <div className="rounded-lg border border-[#90bfe8] bg-[#e6f1fb] px-5 py-3 text-center">
          <div className="text-[22px] font-bold leading-none text-[#185fa5]">{computed.taux_conformes_percent ?? '—'}</div>
          <div className="mt-1 text-[11px] font-medium text-[#185fa5]">Conformes %</div>
        </div>
        <div className="rounded-lg border border-[#dbe1ea] bg-white px-5 py-3 text-center">
          <div className="text-[13px] font-bold leading-tight">{labelOf(PLD_VALIDITE_LABELS, computed.validite) || '—'}</div>
          <div className="mt-1 text-[11px] text-text-muted">Validité technique</div>
        </div>
        <div className="rounded-lg border border-[#dbe1ea] bg-white px-5 py-3 text-center">
          <div className="text-[13px] font-bold leading-tight">{labelOf(PLD_CONFORMITE_LABELS, computed.conformite_contractuelle) || '—'}</div>
          <div className="mt-1 text-[11px] text-text-muted">Conformité contractuelle</div>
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
                {rawMode ? null : (
                  <th className="px-2 py-2 text-left text-[11px] font-medium text-text-muted">Identification</th>
                )}
                <th className="px-2 py-2 text-right text-[11px] font-medium text-text-muted">
                  {rawMode ? 'Résultat retenu (MPa)' : 'Module Dynaplaque (MPa)'}
                </th>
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
                  {rawMode ? null : (
                    <td className="px-1 py-1.5">
                      <Input value={row.identification_mesure || ''} disabled={readOnly} onChange={(event) => setPoint(index, 'identification_mesure', event.target.value)} />
                    </td>
                  )}
                  <td className="px-1 py-1.5">
                    <Input
                      value={row.module_dyn_mpa ?? ''}
                      inputMode="decimal"
                      disabled={readOnly || rawMode}
                      onChange={(event) => setPoint(index, 'module_dyn_mpa', event.target.value)}
                    />
                  </td>
                  <td className="px-2 py-1.5 text-[11px] text-text-muted">{row.provenance_module === 'saisi' ? 'Saisi' : '—'}</td>
                  <td className="px-2 py-1.5 text-[11px] text-text-muted">{labelOf(PLD_VALIDITE_LABELS, row.validite)}</td>
                  <td className="px-2 py-1.5 text-[11px] text-text-muted">{labelOf(PLD_CONFORMITE_LABELS, row.conformite)}</td>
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
      </Card>

      {rawMode ? (
        <Card title="Sollicitations">
          <p className="mb-3 text-[12px] text-text-muted">
            Les mesures restent dans leur unité d’origine. Aucun coefficient n’est appliqué. Le résultat retenu est celui de la seule sollicitation désignée, lorsqu’elle porte déjà un module saisi.
          </p>
          {computed.points.map((row, pointIndex) => (
            <div key={row.id ?? pointIndex} className="mb-4 border-b border-border pb-3">
              <div className="mb-2 flex items-center justify-between">
                <strong className="text-[13px]">Point {row.point_no}</strong>
                <button
                  type="button"
                  className="text-xs font-semibold text-nge"
                  disabled={readOnly}
                  onClick={() => patchPoint(pointIndex, {
                    sollicitations: [...(row.sollicitations || []), emptyPldSollicitation((row.sollicitations || []).length)],
                  })}
                >
                  + Sollicitation
                </button>
              </div>
              {(row.sollicitations || []).length ? null : (
                <p className="text-[12px] text-text-muted">Aucune sollicitation. Le module n’est pas déduit du point.</p>
              )}
              {(row.sollicitations || []).map((sol, solIndex) => (
                <div key={sol.id ?? solIndex} className="mb-3 grid grid-cols-1 gap-2 rounded-lg border border-border p-2 md:grid-cols-3">
                  <FG label="Identification">
                    <Input value={sol.identification || ''} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { identification: event.target.value })} />
                  </FG>
                  <FG label="Dispositif">
                    <Input value={sol.dispositif || ''} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { dispositif: event.target.value })} />
                  </FG>
                  <FG label="Module déjà déterminé (MPa)">
                    <Input value={sol.module_dyn_mpa ?? ''} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { module_dyn_mpa: event.target.value })} />
                  </FG>
                  <FG label="Paramètres de cet équipement">
                    <Input value={typeof sol.parametres_equipement === 'string' ? sol.parametres_equipement : JSON.stringify(sol.parametres_equipement || '')} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { parametres_equipement: event.target.value })} />
                  </FG>
                  <FG label="Paramètres de traitement">
                    <Input value={typeof sol.parametres_traitement === 'string' ? sol.parametres_traitement : JSON.stringify(sol.parametres_traitement || '')} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { parametres_traitement: event.target.value })} />
                  </FG>
                  <FG label="Coefficient connu">
                    <Input value={sol.coefficients ?? ''} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { coefficients: event.target.value })} />
                  </FG>
                  <FG label="Retenue">
                    <select className="w-full rounded border border-border bg-bg px-2 py-1 text-[12px]" value={sol.retenue ? 'oui' : 'non'} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { retenue: event.target.value === 'oui' })}>
                      <option value="non">Non retenue</option>
                      <option value="oui">Retenue</option>
                    </select>
                  </FG>
                  <FG label="Justification si non retenue">
                    <Input value={sol.justification_non_retenue || ''} disabled={readOnly || sol.retenue} onChange={(event) => patchSollicitation(pointIndex, solIndex, { justification_non_retenue: event.target.value })} />
                  </FG>
                  <FG label="Écart de réalisation">
                    <Input value={sol.ecart || ''} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { ecart: event.target.value })} />
                  </FG>
                  <div className="md:col-span-3">
                    <div className="mb-1 flex justify-between">
                      <span className="text-[11px] font-medium text-text-muted">Mesures d’origine</span>
                      <button
                        type="button"
                        className="text-xs font-semibold text-nge"
                        disabled={readOnly}
                        onClick={() => patchSollicitation(pointIndex, solIndex, { mesures: [...(sol.mesures || []), emptyPldMeasure()] })}
                      >
                        + Mesure
                      </button>
                    </div>
                    {(sol.mesures || []).map((measure, measureIndex) => (
                      <div key={measureIndex} className="mb-1 grid grid-cols-3 gap-2">
                        <Input value={measure.grandeur || ''} disabled={readOnly} placeholder="Grandeur" onChange={(event) => patchMeasure(pointIndex, solIndex, measureIndex, { grandeur: event.target.value })} />
                        <Input value={measure.valeur ?? ''} disabled={readOnly} placeholder="Valeur" onChange={(event) => patchMeasure(pointIndex, solIndex, measureIndex, { valeur: event.target.value })} />
                        <Input value={measure.unite || ''} disabled={readOnly} placeholder="Unité" onChange={(event) => patchMeasure(pointIndex, solIndex, measureIndex, { unite: event.target.value })} />
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          ))}
        </Card>
      ) : (
        <Card title="Indication de validité">
          <p className="mb-3 text-[12px] text-text-muted">Cette indication est conservée. Elle ne remplace pas la validité technique du RaLab5.</p>
          {computed.points.map((row, index) => (
            <FG key={row.id ?? index} label={`Point ${row.point_no}`}>
              <Input value={row.validite_indiquee || ''} disabled={readOnly} onChange={(event) => setPoint(index, 'validite_indiquee', event.target.value)} />
            </FG>
          ))}
        </Card>
      )}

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
