import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import Input from '@/components/ui/Input'
import OperatorRoster from '@/components/terrain/OperatorRoster'
import EquipmentMultiSelect, { OperatorCompetenceNote } from '@/components/essais/EquipmentMultiSelect'
import {
  PortanceCriteriaConclusion,
  PortanceField,
  PortanceIdentification,
  PortancePointsFrame,
  PortanceProduitChantier,
  PortanceStructureCard,
} from '@/components/terrain/portance/PortanceFrames'
import { PORTANCE_METHODS } from '@/lib/portanceFamily'
import { PORTANCE_POINT_STATUTS } from '@/lib/portancePreparation'
import {
  experimentalStdev,
  portanceDateHint,
  portanceZoneStats,
  provenanceCaption,
  repeatedValidity,
} from '@/lib/portance/commonSheet'
import { focusNextPortanceField, markPendingPoint, nextPortancePointId, portanceRowTone, switchPortanceMode } from '@/lib/portanceModeSwitch'
import { feuillesTerrainApi } from '@/services/api'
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
import {
  combineOperatorEntries,
  competenceLines,
  evaluationContext,
} from '@/lib/equipmentSelection'
import {
  applyWesCriterion,
  wesCriteriaRecords,
  wesEquipmentPatch,
  wesEquipmentValue,
  wesProduitValues,
  wesSignedRealisation,
} from '@/lib/wesSheetAlignment'
import { pmtPreparationNoticeVisible } from '@/lib/pmt/reportPresentation'
import { businessPointLabel } from '@/lib/pointMetier'
import { qualiteApi } from '@/services/api'

function labelOf(labels, value) {
  return labels[value] || ''
}

function formatStat(value, digits = 1) {
  if (value == null || !Number.isFinite(Number(value))) return '—'
  return Number(value).toLocaleString('fr-FR', { maximumFractionDigits: digits })
}

function WesPointAttachment({ row, zones, readOnly, onChange }) {
  const [open, setOpen] = useState(false)
  const zone = zones.find((item) => item.id === row.zone_id)
  const statut = PORTANCE_POINT_STATUTS.find((item) => item.id === (row.statut_point || 'previsionnel'))
  const summary = [zone?.identification || zone?.id, statut?.label].filter(Boolean).join(' · ') || 'Non rattaché'
  return (
    <td className="px-2 py-1.5 align-middle text-[11px] text-text-muted">
      <button type="button" className="text-left font-medium text-nge disabled:opacity-60" disabled={readOnly && !summary} onClick={() => setOpen((value) => !value)}>
        {summary}
      </button>
      {open ? (
        <div className="mt-2 flex min-w-[12rem] flex-col gap-2">
          <select
            className="w-full rounded border border-border bg-bg px-2 py-1 text-[12px]"
            value={row.zone_id || ''}
            disabled={readOnly || !zones.length}
            onChange={(event) => {
              const next = zones.find((item) => item.id === event.target.value)
              onChange?.({
                zone_id: event.target.value,
                localisation: row.localisation || next?.identification || '',
                zone_objectif: next?.objectif || '',
                zone_critere_reference: next?.critere_reference || '',
              })
            }}
          >
            <option value="">{zones.length ? 'Zone' : '—'}</option>
            {zones.map((item) => (
              <option key={item.id} value={item.id}>{item.identification || item.id}</option>
            ))}
          </select>
          <select
            className="w-full rounded border border-border bg-bg px-2 py-1 text-[12px]"
            value={row.statut_point || 'previsionnel'}
            disabled={readOnly}
            onChange={(event) => onChange?.({ statut_point: event.target.value })}
          >
            {PORTANCE_POINT_STATUTS.map((item) => (
              <option key={item.id} value={item.id}>{item.label}</option>
            ))}
          </select>
        </div>
      ) : null}
    </td>
  )
}

export default function WesForm({ res = {}, onChange, readOnly = false, norme = 'NF P 94-117-3', interventionId = '', validatedBy = '', feuille = null }) {
  const method = PORTANCE_METHODS.WES
  const computed = presentStoredCalculations(res, computeWesResultats(unwrapWesPayload(res)), [
    'moyenne_kw',
    'valeur_min',
    'valeur_max',
  ])
  const preparation = computed.preparation && typeof computed.preparation === 'object' ? computed.preparation : {}
  const zones = Array.isArray(preparation.zones) ? preparation.zones : []
  const identities = Array.isArray(computed.operateur_identites) ? computed.operateur_identites : []
  const operatorRows = combineOperatorEntries(String(computed.operateur || '').split(','), identities)
    .map((item) => ({ ...item, display_name: item.label }))
  const evaluation = evaluationContext({
    dateEssai: computed.date_essai,
    datePrevue: preparation.date_prevue,
  })
  const emails = operatorRows.map((item) => item.email).filter(Boolean)
  const resolvedIntervention = Number(interventionId || feuille?.intervention_id || computed.intervention_id) || null
  const resolvedDemande = Number(feuille?.demande_id || computed.demande_id) || null
  const { data: competence } = useQuery({
    queryKey: ['competency-situation', 'WES', evaluation.onDate, evaluation.evaluationScope, emails.join('|')],
    queryFn: () => qualiteApi.competencySituation.get({
      method: 'WES',
      onDate: evaluation.onDate,
      evaluationScope: evaluation.evaluationScope,
      emails,
    }),
    enabled: Boolean(feuille?.uid || feuille?.id || resolvedIntervention),
  })
  const rawMode = computed.mode_acquisition === 'mesures_brutes'
  const signedNames = wesSignedRealisation(computed)
  const criteriaRecords = wesCriteriaRecords(computed)
  const zoneStats = portanceZoneStats(computed.points || [], (row) => {
    const value = Number(row?.kw_mpa_m)
    return Number.isFinite(value) ? value : null
  })
  const validity = repeatedValidity(computed.points || [], (row) => labelOf(WES_VALIDITE_LABELS, row.validite))
  const alerts = []
  if (validity.uniform) alerts.push(`Validité technique commune : ${validity.uniform}.`)
  if (computed.avertissement_mode) alerts.push(computed.avertissement_mode)
  ;(computed.points || []).forEach((row) => {
    if (row.validite === 'essai_non_valide') alerts.push(`Point ${row.point_no || ''} : essai non valide.`)
    if ((row.donnees_manquantes || []).length) alerts.push(`Point ${row.point_no || ''} : ${(row.donnees_manquantes || []).join(', ')}.`)
  })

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

  async function addPoint() {
    const point = markPendingPoint(emptyWesPoint(0))
    point.id = nextPortancePointId(computed.points)
    point.statut_point = 'supplementaire'
    const uid = feuille?.uid || feuille?.id
    if (uid) {
      try {
        const allocated = await feuillesTerrainApi.allocateBusinessNumber(uid)
        point.point_no = allocated.point
        point.point = allocated.point
        point.numero_permanent = allocated.numero
        delete point.allocation
      } catch {
        point.allocation = 'pending'
      }
    }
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

  const flatValues = (computed.points || [])
    .map((row) => Number(row.kw_mpa_m))
    .filter((value) => Number.isFinite(value))
  const statsItems = zoneStats.mixed
    ? zoneStats.rows.map((row) => ({
      label: row.zone ? `Zone ${row.zone}` : 'Population',
      value: `${row.count} · moy. ${formatStat(row.mean)} · min ${formatStat(row.min)} · max ${formatStat(row.max)}${row.stdev != null ? ` · s ${formatStat(row.stdev)}` : ''}`,
    }))
    : [
      { label: 'n', value: String(flatValues.length || '—') },
      { label: 'Moyenne', value: formatStat(computed.moyenne_kw) },
      { label: 'Mini', value: formatStat(computed.valeur_min) },
      { label: 'Maxi', value: formatStat(computed.valeur_max) },
      { label: 's', value: formatStat(experimentalStdev(flatValues)) },
      { label: 'Conformes %', value: computed.taux_conformes_percent == null ? '—' : String(computed.taux_conformes_percent) },
    ]

  return (
    <div className="flex flex-col gap-4" data-portance-entry onKeyDown={focusNextPortanceField}>
      {pmtPreparationNoticeVisible({
        prepared: preparation.code === 'WES',
        conformity: computed.conformite_contractuelle,
        status: feuille?.lifecycle_status,
      }) ? (
        <p className="text-[12px] text-text-muted">
          Préparation de la feuille. Les critères prévus ne sont pas encore évalués.
        </p>
      ) : null}

      <PortanceIdentification
        norme={norme || method.norme}
        dateEssai={computed.date_essai}
        dateHint={portanceDateHint(computed.date_essai, preparation.date_prevue)}
        onDate={(value) => setField('date_essai', value)}
        operators={(
          <>
            <OperatorRoster
              names={String(computed.operateur || '').split(',')}
              identities={identities}
              disabled={readOnly}
              plannedNames={computed.technicien_prevu || preparation.technicien_prevu}
              signedNames={signedNames}
              onChange={(nextIdentities) => emit({
                ...computed,
                operateur: nextIdentities.map((item) => item.display_name).filter(Boolean).join(', '),
                operateur_identites: nextIdentities,
              })}
            />
            <OperatorCompetenceNote lines={competenceLines(competence, operatorRows)} />
          </>
        )}
        equipment={(
          <EquipmentMultiSelect
            role={method.equipmentRole}
            value={wesEquipmentValue(computed)}
            interventionId={resolvedIntervention}
            demandeId={resolvedDemande}
            onDate={evaluation.onDate}
            evaluationScope={evaluation.evaluationScope}
            disabled={readOnly}
            placeholder="Ajouter un dispositif Westergaard du parc"
            onChange={(next) => emit({ ...computed, ...wesEquipmentPatch(next) })}
          />
        )}
        meteo={computed.conditions_meteo || ''}
        onMeteo={(value) => setField('conditions_meteo', value)}
        section={computed.section_controlee || ''}
        onSection={(value) => setField('section_controlee', value)}
        readOnly={readOnly}
      />

      <PortanceProduitChantier
        values={wesProduitValues(computed)}
        readOnly={readOnly}
        onChange={(key, value) => setField(key, value)}
        ftpHint="La FTP enregistrée n’est pas convertie en critère de réception de plateforme."
      />

      <PortanceStructureCard title="Préparation technique" description="Particularités Westergaard. Les deux modes de saisie restent distincts. Aucune formule Kw n’est appliquée.">
        <p className="mb-3 text-[12px] text-text-muted">
          Moteur {computed.moteur_wes || WES_ENGINE.id}. Seules les conversions entre MPa/m, MN/m³, kN/m³ et N/mm³ sont appliquées. Aucune formule Westergaard n’est appliquée. Kw n’est ni l’EV2 statique, ni le module Dynaplaque, ni un module de Young.
          {validatedBy ? ` Validation technique : ${validatedBy}.` : ''}
        </p>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <PortanceField label="Mode d'acquisition">
            <select
              className="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm outline-none focus:border-nge disabled:opacity-70"
              value={computed.mode_acquisition || 'resultats_mesures'}
              disabled={readOnly}
              onChange={(event) => emit(switchPortanceMode(computed, 'WES', event.target.value))}
            >
              <option value="resultats_mesures">Résultats saisis</option>
              <option value="mesures_brutes">Mesures brutes</option>
            </select>
          </PortanceField>
        </div>
      </PortanceStructureCard>

      <PortancePointsFrame
        title={rawMode ? 'Mesures brutes' : 'Points de mesure'}
        description={rawMode
          ? 'Charge, lecture, coefficient et enfoncement restent les mesures. Le Kw n’est jamais déduit : seule une valeur déjà déterminée peut être retenue.'
          : 'Kw saisi avec son unité d’origine. Seules les conversions d’unités connues sont appliquées.'}
        right={<button type="button" className="text-xs font-semibold text-nge disabled:opacity-40" onClick={addPoint} disabled={readOnly}>+ Point</button>}
        points={computed.points}
        note={provenanceCaption(computed.mode_acquisition)}
        alerts={[...new Set(alerts)].slice(0, 6)}
        stats={statsItems}
      >
        <table className="w-full min-w-[720px] text-sm">
          <thead>
            <tr className="text-xs text-text-muted">
              <th className="px-2 py-2 text-left font-medium">N° essai</th>
              <th className="px-2 py-2 text-left font-medium">Localisation</th>
              {rawMode ? null : (
                <>
                  <th className="px-2 py-2 text-right font-medium">Valeur originale</th>
                  <th className="px-2 py-2 text-left font-medium">Unité</th>
                </>
              )}
              <th className="px-2 py-2 text-right font-medium">Kw (MPa/m)</th>
              <th className="px-2 py-2 text-left font-medium">Rattachement</th>
              <th className="px-2 py-2 text-left font-medium">Observations</th>
              <th className="w-10 px-2 py-2" />
            </tr>
          </thead>
          <tbody>
            {computed.points.map((row, index) => {
              const storedPoint = row.point_no || ''
              const pointLabel = businessPointLabel({
                method: 'WES',
                interventionReference: feuille?.intervention_reference || preparation.intervention_reference,
                point: storedPoint,
              })
              return (
                <tr key={row.id ?? index} className={`border-t border-border ${portanceRowTone(row)}`} title={labelOf(WES_CONFORMITE_LABELS, row.conformite) || undefined}>
                  <td className="px-2 py-1.5 align-middle">
                    {pointLabel && pointLabel !== storedPoint ? (
                      <div className="whitespace-nowrap text-[12px] font-semibold text-[#172033]">{pointLabel}</div>
                    ) : null}
                    <Input value={storedPoint} disabled={readOnly} onChange={(event) => setPoint(index, 'point_no', event.target.value)} className="min-w-[4.5rem]" />
                  </td>
                  <td className="px-2 py-1.5 align-middle">
                    <Input value={row.localisation} disabled={readOnly} onChange={(event) => setPoint(index, 'localisation', event.target.value)} />
                  </td>
                  {rawMode ? null : (
                    <>
                      <td className="px-2 py-1.5 align-middle">
                        <Input value={row.valeur_originale ?? ''} inputMode="decimal" disabled={readOnly} onChange={(event) => setPoint(index, 'valeur_originale', event.target.value)} />
                      </td>
                      <td className="px-2 py-1.5 align-middle">
                        <select className="w-full rounded border border-border bg-bg px-1 py-1 text-[12px]" value={row.unite_originale || ''} disabled={readOnly} onChange={(event) => setPoint(index, 'unite_originale', event.target.value)}>
                          <option value="">Unité</option>
                          {Object.entries(WES_KW_UNITS).map(([id, unit]) => (
                            <option key={id} value={id}>{unit.label}</option>
                          ))}
                        </select>
                      </td>
                    </>
                  )}
                  <td className="px-3 py-1.5 text-right font-bold text-text">{row.kw_mpa_m === '' || row.kw_mpa_m == null ? '—' : row.kw_mpa_m}</td>
                  <WesPointAttachment
                    row={row}
                    zones={zones}
                    readOnly={readOnly}
                    onChange={(patch) => patchPoint(index, patch)}
                  />
                  <td className="px-2 py-1.5 align-middle">
                    <Input value={row.observation} disabled={readOnly} onChange={(event) => setPoint(index, 'observation', event.target.value)} />
                  </td>
                  <td className="px-2 py-1.5 text-center align-middle">
                    <button type="button" className="text-[12px] font-bold text-[#a32d2d] disabled:opacity-40" disabled={readOnly} onClick={() => removePoint(index)} aria-label="Retirer le point">Retirer</button>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </PortancePointsFrame>

      {rawMode ? (
        <PortanceStructureCard title="Mesures et séquences de chargement" description="La lecture instrumentale reste distincte de l’enfoncement. Un coefficient n’est utilisé que s’il est saisi, et il ne produit pas de Kw. La charge n’est pas convertie en pression.">
          {computed.points.length ? computed.points.map((row, pointIndex) => (
            <div key={row.id ?? pointIndex} className="mb-4 border-b border-border pb-3 last:mb-0 last:border-b-0 last:pb-0">
              <div className="mb-2 flex items-center justify-between">
                <strong className="text-[13px]">Point {row.point_no}</strong>
                <button
                  type="button"
                  className="text-xs font-semibold text-nge disabled:opacity-40"
                  disabled={readOnly}
                  onClick={() => patchPoint(pointIndex, {
                    sequences: [...(row.sequences || []), emptyWesSequence((row.sequences || []).length)],
                  })}
                >
                  + Séquence
                </button>
              </div>
              <div className="mb-2 grid grid-cols-1 gap-2 md:grid-cols-3">
                <PortanceField label="Diamètre plaque (mm)">
                  <Input value={row.diametre_mm ?? ''} disabled={readOnly} onChange={(event) => setPoint(pointIndex, 'diametre_mm', event.target.value)} />
                </PortanceField>
                <PortanceField label="Plaque et accessoires">
                  <Input value={row.caracteristiques_plaque || ''} disabled={readOnly} onChange={(event) => setPoint(pointIndex, 'caracteristiques_plaque', event.target.value)} />
                </PortanceField>
                <PortanceField label="Dispositif de chargement">
                  <Input value={row.dispositif_chargement || ''} disabled={readOnly} onChange={(event) => setPoint(pointIndex, 'dispositif_chargement', event.target.value)} />
                </PortanceField>
                <PortanceField label="Dispositif de mesure">
                  <Input value={row.dispositif_mesure || ''} disabled={readOnly} onChange={(event) => setPoint(pointIndex, 'dispositif_mesure', event.target.value)} />
                </PortanceField>
                <PortanceField label="Paramètres instrumentaux de cet essai">
                  <Input value={typeof row.parametres_instrumentaux === 'string' ? row.parametres_instrumentaux : ''} disabled={readOnly} onChange={(event) => setPoint(pointIndex, 'parametres_instrumentaux', event.target.value)} />
                </PortanceField>
              </div>
              {(row.sequences || []).length ? null : (
                <p className="text-[12px] text-text-muted">Aucune séquence. Le Kw du point n’est pas déduit des mesures.</p>
              )}
              {(row.sequences || []).map((sequence, sequenceIndex) => (
                <div key={sequence.id ?? sequenceIndex} className="mb-3 grid grid-cols-1 gap-2 rounded-lg border border-border p-2 md:grid-cols-3">
                  <PortanceField label="Charge">
                    <Input value={sequence.charge ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { charge: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Unité de charge">
                    <Input value={sequence.charge_unite || ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { charge_unite: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Pression">
                    <Input value={sequence.pression ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { pression: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Unité de pression">
                    <Input value={sequence.pression_unite || ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { pression_unite: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Lecture">
                    <Input value={sequence.lecture ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { lecture: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Unité de lecture">
                    <Input value={sequence.lecture_unite || ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { lecture_unite: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Coefficient instrumental explicite">
                    <Input value={sequence.coefficient_instrument ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { coefficient_instrument: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Enfoncement direct">
                    <Input value={sequence.enfoncement ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { enfoncement: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Unité d'enfoncement">
                    <Input value={sequence.enfoncement_unite || ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { enfoncement_unite: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Durée (s)">
                    <Input value={sequence.duree_s ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { duree_s: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Kw déjà déterminé">
                    <Input value={sequence.valeur_originale ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { valeur_originale: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Unité du Kw">
                    <select className="w-full rounded border border-border bg-bg px-1 py-1 text-[12px]" value={sequence.unite_originale || ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { unite_originale: event.target.value })}>
                      <option value="">Unité</option>
                      {Object.entries(WES_KW_UNITS).map(([id, unit]) => (
                        <option key={id} value={id}>{unit.label}</option>
                      ))}
                    </select>
                  </PortanceField>
                  <PortanceField label="Séquence retenue">
                    <select className="w-full rounded border border-border bg-bg px-2 py-1 text-[12px]" value={sequence.retenue ? 'oui' : 'non'} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { retenue: event.target.value === 'oui' })}>
                      <option value="non">Non retenue</option>
                      <option value="oui">Retenue</option>
                    </select>
                  </PortanceField>
                  <PortanceField label="Justification si non retenue">
                    <Input value={sequence.justification_non_retenue || ''} disabled={readOnly || sequence.retenue} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { justification_non_retenue: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Écart de réalisation">
                    <Input value={sequence.ecart || ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { ecart: event.target.value })} />
                  </PortanceField>
                  <p className="md:col-span-3 text-[12px] text-text-muted">
                    Enfoncement utilisé : {sequence.enfoncement_conflit ? 'conflit, aucune valeur retenue' : (sequence.enfoncement_utilise ?? '—')} {sequence.enfoncement_utilise_unite || ''}
                  </p>
                </div>
              ))}
            </div>
          )) : (
            <p className="text-sm text-text-muted">Aucun point.</p>
          )}
        </PortanceStructureCard>
      ) : null}

      <PortanceCriteriaConclusion
        records={criteriaRecords}
        onPatch={(id, patch) => emit(applyWesCriterion(computed, id, patch))}
        readOnly={readOnly}
        conclusion={computed.conformite_contractuelle || 'non_evaluee'}
        conclusionText={computed.conclusion_courte || ''}
        onConclusionText={(value) => setField('conclusion_courte', value)}
        comments={computed.conclusion || ''}
        onComments={(value) => setField('conclusion', value)}
        details={[
          `Validité technique : ${labelOf(WES_VALIDITE_LABELS, computed.validite) || '—'}`,
          'La conformité contractuelle reste distincte de la validité technique.',
        ]}
      />
    </div>
  )
}
