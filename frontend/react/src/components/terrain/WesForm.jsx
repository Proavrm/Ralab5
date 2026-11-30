import Input from '@/components/ui/Input'
import OperatorRoster from '@/components/terrain/OperatorRoster'
import { Card, FG } from '@/components/essais/essaiFormUi'
import PortanceEquipmentField from '@/components/terrain/PortanceEquipmentField'
import PortancePointMeta from '@/components/terrain/PortancePointMeta'
import PortanceSheetFrame from '@/components/terrain/PortanceSheetFrame'
import { PORTANCE_FAMILY, PORTANCE_METHODS } from '@/lib/portanceFamily'
import { focusNextPortanceField, nextPortancePointId, portanceRowTone, switchPortanceMode } from '@/lib/portanceModeSwitch'
import {
  WES_CONFORMITE_LABELS,
  WES_ENGINE,
  WES_KW_UNITS,
  WES_VALIDITE_LABELS,
  computeWesResultats,
  emptyWesPoint,
  emptyWesSequence,
  serializeWesPayload,
  unwrapWesPayload,
} from '@/lib/wesEssai'
import { presentStoredCalculations } from '@/lib/storedResults'

function labelOf(labels, value) {
  return labels[value] || ''
}

export default function WesForm({ res = {}, onChange, readOnly = false, norme = 'NF P 94-117-3', interventionId = '', validatedBy = '', feuille = null }) {
  const method = PORTANCE_METHODS.WES
  const computed = presentStoredCalculations(res, computeWesResultats(unwrapWesPayload(res)), [
    'moyenne_kw',
    'valeur_min',
    'valeur_max',
  ])
  const rawMode = computed.mode_acquisition === 'mesures_brutes'
  const snapshot = computed.equipment_snapshot || null

  function emit(next) {
    onChange?.(serializeWesPayload(next))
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
    const point = emptyWesPoint(computed.points.length)
    point.id = nextPortancePointId(computed.points)
    point.statut_point = 'supplementaire'
    emit({ ...computed, points: [...computed.points, point] })
  }

  function removePoint(index) {
    const row = computed.points[index]
    const filled = [row?.kw_mpa_m, row?.valeur_originale, row?.observation].some((value) => String(value || '').trim()) || (row?.sequences || []).length > 0
    if (filled && !window.confirm('Retirer ce point du brouillon ? Ses mesures quitteront la feuille non verrouillée.')) return
    emit({ ...computed, points: computed.points.filter((_, rowIndex) => rowIndex !== index) })
  }

  function patchSequence(pointIndex, sequenceIndex, patch) {
    patchPoint(pointIndex, {
      sequences: (computed.points[pointIndex].sequences || []).map((item, index) => (
        index === sequenceIndex ? { ...item, ...patch } : item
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
        onMode={(mode) => emit(switchPortanceMode(computed, 'WES', mode))}
      >
      <Card title="Renseignements généraux">
        <p className="mb-3 text-[12px] text-text-muted">
          {PORTANCE_FAMILY}. Norme {norme || method.norme}. Grandeur principale : {method.grandeurLabel} ({method.unit}). Kw n’est ni l’EV2 statique, ni le module Dynaplaque, ni un module de Young.
        </p>
        <p className="mb-3 text-[12px] text-text-muted">
          Moteur {computed.moteur_wes || WES_ENGINE.id}. Seules les conversions entre MPa/m, MN/m³, kN/m³ et N/mm³ sont appliquées. Aucune formule Westergaard n’est appliquée. Une valeur saisie ne rend pas l’essai valide. Les paramètres d’une réalisation ne sont pas enregistrés dans le parc.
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
        </div>
        {snapshot ? (
          <p className="mt-3 text-[12px] text-text-muted">
            Équipement utilisé : {[snapshot.code, snapshot.label].filter(Boolean).join(' — ') || '—'}.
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
          <FG label="Kw mini (MPa/m)">
            <Input value={computed.critere_kw_min} disabled={readOnly} onChange={(event) => setField('critere_kw_min', event.target.value)} />
          </FG>
        </div>
      </Card>

      <div className="flex flex-wrap gap-3">
        <div className="rounded-lg border border-[#b5d88a] bg-[#eaf3de] px-5 py-3 text-center">
          <div className="text-[26px] font-bold leading-none text-[#3b6d11]">{computed.moyenne_kw ?? '—'}</div>
          <div className="mt-1 text-[11px] font-medium text-[#5a8f30]">Kw moy. (MPa/m)</div>
        </div>
        <div className="rounded-lg border border-[#dbe1ea] bg-white px-5 py-3 text-center">
          <div className="text-[22px] font-bold leading-none">{computed.valeur_min ?? '—'}</div>
          <div className="mt-1 text-[11px] text-text-muted">Mini</div>
        </div>
        <div className="rounded-lg border border-[#dbe1ea] bg-white px-5 py-3 text-center">
          <div className="text-[22px] font-bold leading-none">{computed.valeur_max ?? '—'}</div>
          <div className="mt-1 text-[11px] text-text-muted">Maxi</div>
        </div>
        <div className="rounded-lg border border-[#90bfe8] bg-[#e6f1fb] px-5 py-3 text-center">
          <div className="text-[22px] font-bold leading-none text-[#185fa5]">{computed.taux_conformes_percent ?? '—'}</div>
          <div className="mt-1 text-[11px] font-medium text-[#185fa5]">Conformes %</div>
        </div>
        <div className="rounded-lg border border-[#dbe1ea] bg-white px-5 py-3 text-center">
          <div className="text-[13px] font-bold leading-tight">{labelOf(WES_VALIDITE_LABELS, computed.validite) || '—'}</div>
          <div className="mt-1 text-[11px] text-text-muted">Validité technique</div>
        </div>
        <div className="rounded-lg border border-[#dbe1ea] bg-white px-5 py-3 text-center">
          <div className="text-[13px] font-bold leading-tight">{labelOf(WES_CONFORMITE_LABELS, computed.conformite_contractuelle) || '—'}</div>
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
                  <>
                    <th className="px-2 py-2 text-right text-[11px] font-medium text-text-muted">Valeur originale</th>
                    <th className="px-2 py-2 text-left text-[11px] font-medium text-text-muted">Unité</th>
                  </>
                )}
                <th className="px-2 py-2 text-right text-[11px] font-medium text-text-muted">Kw (MPa/m)</th>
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
                    <>
                      <td className="px-1 py-1.5">
                        <Input value={row.valeur_originale ?? ''} inputMode="decimal" disabled={readOnly} onChange={(event) => setPoint(index, 'valeur_originale', event.target.value)} />
                      </td>
                      <td className="px-1 py-1.5">
                        <select className="w-full rounded border border-border bg-bg px-1 py-1 text-[12px]" value={row.unite_originale || ''} disabled={readOnly} onChange={(event) => setPoint(index, 'unite_originale', event.target.value)}>
                          <option value="">Unité</option>
                          {Object.entries(WES_KW_UNITS).map(([id, unit]) => (
                            <option key={id} value={id}>{unit.label}</option>
                          ))}
                        </select>
                      </td>
                    </>
                  )}
                  <td className="px-2 py-1.5 text-right font-bold text-nge">{row.kw_mpa_m === '' || row.kw_mpa_m == null ? '—' : row.kw_mpa_m}</td>
                  <td className="px-2 py-1.5 text-[11px] text-text-muted">{row.provenance_kw === 'saisi' ? 'Saisi' : '—'}</td>
                  <td className="px-2 py-1.5 text-[11px] text-text-muted">{labelOf(WES_VALIDITE_LABELS, row.validite)}</td>
                  <td className="px-2 py-1.5 text-[11px] text-text-muted">{labelOf(WES_CONFORMITE_LABELS, row.conformite)}</td>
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
        <Card title="Mesures et séquences de chargement">
          <p className="mb-3 text-[12px] text-text-muted">
            La lecture instrumentale reste distincte de l’enfoncement. Un coefficient n’est utilisé que s’il est saisi, et il ne produit pas de Kw. La charge n’est pas convertie en pression.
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
                    sequences: [...(row.sequences || []), emptyWesSequence((row.sequences || []).length)],
                  })}
                >
                  + Séquence
                </button>
              </div>
              <div className="mb-2 grid grid-cols-1 gap-2 md:grid-cols-3">
                <FG label="Diamètre plaque (mm)">
                  <Input value={row.diametre_mm ?? ''} disabled={readOnly} onChange={(event) => setPoint(pointIndex, 'diametre_mm', event.target.value)} />
                </FG>
                <FG label="Plaque et accessoires">
                  <Input value={row.caracteristiques_plaque || ''} disabled={readOnly} onChange={(event) => setPoint(pointIndex, 'caracteristiques_plaque', event.target.value)} />
                </FG>
                <FG label="Dispositif de chargement">
                  <Input value={row.dispositif_chargement || ''} disabled={readOnly} onChange={(event) => setPoint(pointIndex, 'dispositif_chargement', event.target.value)} />
                </FG>
                <FG label="Dispositif de mesure">
                  <Input value={row.dispositif_mesure || ''} disabled={readOnly} onChange={(event) => setPoint(pointIndex, 'dispositif_mesure', event.target.value)} />
                </FG>
                <FG label="Paramètres instrumentaux de cet essai">
                  <Input value={typeof row.parametres_instrumentaux === 'string' ? row.parametres_instrumentaux : ''} disabled={readOnly} onChange={(event) => setPoint(pointIndex, 'parametres_instrumentaux', event.target.value)} />
                </FG>
              </div>
              {(row.sequences || []).length ? null : (
                <p className="text-[12px] text-text-muted">Aucune séquence. Le Kw du point n’est pas déduit des mesures.</p>
              )}
              {(row.sequences || []).map((sequence, sequenceIndex) => (
                <div key={sequence.id ?? sequenceIndex} className="mb-3 grid grid-cols-1 gap-2 rounded-lg border border-border p-2 md:grid-cols-3">
                  <FG label="Charge">
                    <Input value={sequence.charge ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { charge: event.target.value })} />
                  </FG>
                  <FG label="Unité de charge">
                    <Input value={sequence.charge_unite || ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { charge_unite: event.target.value })} />
                  </FG>
                  <FG label="Pression">
                    <Input value={sequence.pression ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { pression: event.target.value })} />
                  </FG>
                  <FG label="Unité de pression">
                    <Input value={sequence.pression_unite || ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { pression_unite: event.target.value })} />
                  </FG>
                  <FG label="Lecture">
                    <Input value={sequence.lecture ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { lecture: event.target.value })} />
                  </FG>
                  <FG label="Unité de lecture">
                    <Input value={sequence.lecture_unite || ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { lecture_unite: event.target.value })} />
                  </FG>
                  <FG label="Coefficient instrumental explicite">
                    <Input value={sequence.coefficient_instrument ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { coefficient_instrument: event.target.value })} />
                  </FG>
                  <FG label="Enfoncement direct">
                    <Input value={sequence.enfoncement ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { enfoncement: event.target.value })} />
                  </FG>
                  <FG label="Unité d'enfoncement">
                    <Input value={sequence.enfoncement_unite || ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { enfoncement_unite: event.target.value })} />
                  </FG>
                  <FG label="Durée (s)">
                    <Input value={sequence.duree_s ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { duree_s: event.target.value })} />
                  </FG>
                  <FG label="Kw déjà déterminé">
                    <Input value={sequence.valeur_originale ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { valeur_originale: event.target.value })} />
                  </FG>
                  <FG label="Unité du Kw">
                    <select className="w-full rounded border border-border bg-bg px-1 py-1 text-[12px]" value={sequence.unite_originale || ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { unite_originale: event.target.value })}>
                      <option value="">Unité</option>
                      {Object.entries(WES_KW_UNITS).map(([id, unit]) => (
                        <option key={id} value={id}>{unit.label}</option>
                      ))}
                    </select>
                  </FG>
                  <FG label="Séquence retenue">
                    <select className="w-full rounded border border-border bg-bg px-2 py-1 text-[12px]" value={sequence.retenue ? 'oui' : 'non'} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { retenue: event.target.value === 'oui' })}>
                      <option value="non">Non retenue</option>
                      <option value="oui">Retenue</option>
                    </select>
                  </FG>
                  <FG label="Justification si non retenue">
                    <Input value={sequence.justification_non_retenue || ''} disabled={readOnly || sequence.retenue} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { justification_non_retenue: event.target.value })} />
                  </FG>
                  <FG label="Écart de réalisation">
                    <Input value={sequence.ecart || ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { ecart: event.target.value })} />
                  </FG>
                  <p className="md:col-span-3 text-[12px] text-text-muted">
                    Enfoncement utilisé : {sequence.enfoncement_conflit ? 'conflit, aucune valeur retenue' : (sequence.enfoncement_utilise ?? '—')} {sequence.enfoncement_utilise_unite || ''}
                  </p>
                </div>
              ))}
            </div>
          ))}
        </Card>
      ) : null}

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
