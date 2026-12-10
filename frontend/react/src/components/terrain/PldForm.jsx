import { useQuery } from '@tanstack/react-query'
import Input from '@/components/ui/Input'
import OperatorRoster from '@/components/terrain/OperatorRoster'
import EquipmentMultiSelect, { OperatorCompetenceNote } from '@/components/essais/EquipmentMultiSelect'
import PortancePointMeta from '@/components/terrain/PortancePointMeta'
import {
  PortanceCriteriaConclusion,
  PortanceField,
  PortanceIdentification,
  PortancePointsFrame,
  PortanceProduitChantier,
  PortanceStructureCard,
} from '@/components/terrain/portance/PortanceFrames'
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
import { focusNextPortanceField, markPendingPoint, nextPortancePointId, portanceRowTone, switchPortanceMode } from '@/lib/portanceModeSwitch'
import { feuillesTerrainApi } from '@/services/api'
import { presentStoredCalculations } from '@/lib/storedResults'
import {
  combineOperatorEntries,
  competenceLines,
  evaluationContext,
} from '@/lib/equipmentSelection'
import {
  applyPldCriterion,
  pldCriteriaRecords,
  pldEquipmentPatch,
  pldEquipmentValue,
  pldProduitValues,
  pldSignedRealisation,
} from '@/lib/pldSheetAlignment'
import {
  experimentalStdev,
  portanceDateHint,
  portanceZoneStats,
  provenanceCaption,
  repeatedValidity,
} from '@/lib/portance/commonSheet'
import { pmtPreparationNoticeVisible } from '@/lib/pmt/reportPresentation'
import { businessPointLabel } from '@/lib/pointMetier'
import { qualiteApi } from '@/services/api'

function labelOf(labels, value) {
  return labels[value] || ''
}

function formatStat(value, digits = 1) {
  if (value == null || Number.isNaN(Number(value))) return '—'
  return Number(value).toLocaleString('fr-FR', { maximumFractionDigits: digits })
}

export default function PldForm({ res = {}, onChange, readOnly = false, norme = 'NF P 94-117-2', interventionId = '', validatedBy = '', feuille = null }) {
  const method = PORTANCE_METHODS.PLD
  const computed = presentStoredCalculations(res, computePldResultats(unwrapPldPayload(res)), [
    'moyenne_module_dyn_mpa',
    'valeur_min_mpa',
    'valeur_max_mpa',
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
    queryKey: ['competency-situation', 'PLD', evaluation.onDate, evaluation.evaluationScope, emails.join('|')],
    queryFn: () => qualiteApi.competencySituation.get({
      method: 'PLD',
      onDate: evaluation.onDate,
      evaluationScope: evaluation.evaluationScope,
      emails,
    }),
    enabled: Boolean(feuille?.uid || feuille?.id || resolvedIntervention),
  })
  const rawMode = computed.mode_acquisition === 'mesures_brutes'
  const signedNames = pldSignedRealisation(computed)
  const criteriaRecords = pldCriteriaRecords(computed)
  const validitySummary = repeatedValidity(computed.points, (row) => labelOf(PLD_VALIDITE_LABELS, row.validite))
  const zoneStats = portanceZoneStats(computed.points, (row) => {
    const value = Number(row?.module_dyn_mpa)
    return Number.isFinite(value) ? value : null
  })
  const globalValues = (computed.points || [])
    .map((row) => Number(row?.module_dyn_mpa))
    .filter((value) => Number.isFinite(value))
  const statsItems = [
    { label: 'Mesures', value: String(globalValues.length || 0) },
    { label: 'Moyenne', value: formatStat(computed.moyenne_module_dyn_mpa) },
    { label: 'Mini', value: formatStat(computed.valeur_min_mpa) },
    { label: 'Maxi', value: formatStat(computed.valeur_max_mpa) },
    { label: 'Écart-type', value: formatStat(experimentalStdev(globalValues)) },
    { label: 'Conformes %', value: computed.taux_conformes_percent == null ? '—' : String(computed.taux_conformes_percent) },
  ]
  if (zoneStats.mixed) {
    statsItems.push({
      label: 'Zones',
      value: zoneStats.rows.map((row) => `${row.zone || 'sans zone'}: ${row.count}`).join(' · '),
    })
  }
  const alerts = []
  if (validitySummary.uniform) {
    alerts.push(`Validité technique : ${validitySummary.uniform}.`)
  }
  if (computed.avertissement_mode) alerts.push(computed.avertissement_mode)
  if (validatedBy) alerts.push(`Validation technique : ${validatedBy}.`)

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

  async function addPoint() {
    const point = markPendingPoint(emptyPldPoint(0))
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
      {pmtPreparationNoticeVisible({
        prepared: preparation.code === 'PLD',
        conformity: computed.conformite_contractuelle,
        status: feuille?.lifecycle_status,
      }) ? (
        <p className="text-[12px] text-text-muted">
          Préparation de la feuille. Les critères prévus ne sont pas encore évalués.
        </p>
      ) : null}

      <p className="text-[12px] text-text-muted">
        {PORTANCE_FAMILY}. Grandeur principale : {method.grandeurLabel} ({method.unit}). Ce n’est pas l’EV2 statique, ni Kw. Moteur {computed.moteur_pld || PLD_ENGINE.id} — aucune formule de module n’est appliquée.
      </p>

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
            value={pldEquipmentValue(computed)}
            interventionId={resolvedIntervention}
            demandeId={resolvedDemande}
            onDate={evaluation.onDate}
            evaluationScope={evaluation.evaluationScope}
            disabled={readOnly}
            placeholder="Ajouter une Dynaplaque du parc"
            onChange={(next) => emit({ ...computed, ...pldEquipmentPatch(next) })}
          />
        )}
        meteo={computed.conditions_meteo}
        onMeteo={(value) => setField('conditions_meteo', value)}
        section={computed.section_controlee}
        onSection={(value) => setField('section_controlee', value)}
        readOnly={readOnly}
      />

      <PortanceProduitChantier
        values={pldProduitValues(computed)}
        readOnly={readOnly}
        ftpHint="Un essai peut être réalisé sans FTP. La référence enregistrée n’est pas un critère de réception Dynaplaque."
        onChange={(key, value) => setField(key, value)}
      />

      <PortanceStructureCard title="Acquisition Dynaplaque" description="Particularités de saisie. Les deux modes restent distincts et ne convertissent aucune grandeur.">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <PortanceField label="Mode d'acquisition">
            <select
              className="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm outline-none focus:border-nge disabled:opacity-70"
              value={computed.mode_acquisition || 'resultats_mesures'}
              disabled={readOnly}
              onChange={(event) => emit(switchPortanceMode(computed, 'PLD', event.target.value))}
            >
              <option value="resultats_mesures">Résultats saisis</option>
              <option value="mesures_brutes">Mesures brutes</option>
            </select>
          </PortanceField>
          <PortanceField label="Diamètre plaque (mm)" hint="Paramètre descriptif de l’essai. Aucune conversion n’est dérivée.">
            <Input value={computed.diametre_plaque_mm || ''} disabled={readOnly} onChange={(event) => setField('diametre_plaque_mm', event.target.value)} />
          </PortanceField>
          <PortanceField label="Validité technique (feuille)">
            <span className="text-sm text-text">{labelOf(PLD_VALIDITE_LABELS, computed.validite) || '—'}</span>
          </PortanceField>
        </div>
      </PortanceStructureCard>

      <PortancePointsFrame
        title={rawMode ? 'Mesures brutes' : 'Points de mesure'}
        description={rawMode
          ? 'Les mesures restent dans leur unité d’origine. Le résultat retenu est celui de la seule sollicitation désignée, lorsqu’elle porte déjà un module saisi.'
          : 'Le module Dynaplaque est saisi. Une valeur saisie ne rend pas l’essai valide.'}
        right={<button type="button" className="text-xs font-semibold text-nge disabled:opacity-40" onClick={addPoint} disabled={readOnly}>+ Point</button>}
        points={computed.points}
        note={provenanceCaption(computed.mode_acquisition)}
        alerts={alerts}
        stats={statsItems}
      >
        <table className="w-full min-w-[720px] text-sm">
          <thead>
            <tr className="text-xs text-text-muted">
              <th className="px-2 py-2 text-left font-medium">N° essai</th>
              <th className="px-2 py-2 text-left font-medium">Localisation</th>
              {rawMode ? null : (
                <th className="px-2 py-2 text-left font-medium">Identification</th>
              )}
              <th className="px-2 py-2 text-right font-medium">
                {rawMode ? 'Résultat retenu (MPa)' : 'Module Dynaplaque (MPa)'}
              </th>
              <th className="px-2 py-2 text-left font-medium">Conformité</th>
              <th className="px-2 py-2 text-left font-medium">Zone</th>
              <th className="px-2 py-2 text-left font-medium">Statut</th>
              <th className="px-2 py-2 text-left font-medium">Observations</th>
              <th className="w-10 px-2 py-2" />
            </tr>
          </thead>
          <tbody>
            {computed.points.map((row, index) => {
              const storedPoint = row.point_no || ''
              const pointLabel = businessPointLabel({
                method: 'PLD',
                interventionReference: feuille?.intervention_reference || preparation.intervention_reference,
                point: storedPoint,
              })
              return (
                <tr key={row.id ?? index} className={`border-t border-border ${portanceRowTone(row)}`}>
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
                    <td className="px-2 py-1.5 align-middle">
                      <Input value={row.identification_mesure || ''} disabled={readOnly} onChange={(event) => setPoint(index, 'identification_mesure', event.target.value)} />
                    </td>
                  )}
                  <td className="px-2 py-1.5 align-middle">
                    <Input
                      value={row.module_dyn_mpa ?? ''}
                      inputMode="decimal"
                      disabled={readOnly || rawMode}
                      onChange={(event) => setPoint(index, 'module_dyn_mpa', event.target.value)}
                    />
                  </td>
                  <td className="px-2 py-1.5 text-[11px] text-text-muted">{labelOf(PLD_CONFORMITE_LABELS, row.conformite) || '—'}</td>
                  <PortancePointMeta
                    row={row}
                    zones={zones}
                    readOnly={readOnly}
                    onChange={(patch) => patchPoint(index, patch)}
                  />
                  <td className="px-2 py-1.5 align-middle">
                    <Input value={row.observation} disabled={readOnly} onChange={(event) => setPoint(index, 'observation', event.target.value)} />
                    {!rawMode ? (
                      <Input
                        className="mt-1"
                        value={row.validite_indiquee || ''}
                        disabled={readOnly}
                        placeholder="Indication de validité (facultatif)"
                        onChange={(event) => setPoint(index, 'validite_indiquee', event.target.value)}
                      />
                    ) : null}
                    {!validitySummary.uniform && row.validite ? (
                      <div className="mt-1 text-[11px] text-text-muted">{labelOf(PLD_VALIDITE_LABELS, row.validite)}</div>
                    ) : null}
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
        <PortanceStructureCard title="Sollicitations" description="Particularité Dynaplaque : une seule sollicitation retenue peut porter le module déjà déterminé. Aucune formule n’est appliquée.">
          {computed.points.length ? computed.points.map((row, pointIndex) => (
            <div key={row.id ?? pointIndex} className="mb-4 border-b border-border pb-3 last:mb-0 last:border-0 last:pb-0">
              <div className="mb-2 flex items-center justify-between">
                <strong className="text-[13px]">Point {row.point_no}</strong>
                <button
                  type="button"
                  className="text-xs font-semibold text-nge disabled:opacity-40"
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
                  <PortanceField label="Identification">
                    <Input value={sol.identification || ''} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { identification: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Dispositif">
                    <Input value={sol.dispositif || ''} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { dispositif: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Module déjà déterminé (MPa)">
                    <Input value={sol.module_dyn_mpa ?? ''} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { module_dyn_mpa: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Paramètres de cet équipement">
                    <Input value={typeof sol.parametres_equipement === 'string' ? sol.parametres_equipement : JSON.stringify(sol.parametres_equipement || '')} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { parametres_equipement: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Paramètres de traitement">
                    <Input value={typeof sol.parametres_traitement === 'string' ? sol.parametres_traitement : JSON.stringify(sol.parametres_traitement || '')} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { parametres_traitement: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Coefficient connu">
                    <Input value={sol.coefficients ?? ''} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { coefficients: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Retenue">
                    <select className="w-full rounded border border-border bg-bg px-2 py-1 text-[12px]" value={sol.retenue ? 'oui' : 'non'} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { retenue: event.target.value === 'oui' })}>
                      <option value="non">Non retenue</option>
                      <option value="oui">Retenue</option>
                    </select>
                  </PortanceField>
                  <PortanceField label="Justification si non retenue">
                    <Input value={sol.justification_non_retenue || ''} disabled={readOnly || sol.retenue} onChange={(event) => patchSollicitation(pointIndex, solIndex, { justification_non_retenue: event.target.value })} />
                  </PortanceField>
                  <PortanceField label="Écart de réalisation">
                    <Input value={sol.ecart || ''} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { ecart: event.target.value })} />
                  </PortanceField>
                  <div className="md:col-span-3">
                    <div className="mb-1 flex justify-between">
                      <span className="text-[11px] font-medium text-text-muted">Mesures d’origine</span>
                      <button
                        type="button"
                        className="text-xs font-semibold text-nge disabled:opacity-40"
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
          )) : (
            <p className="text-sm text-text-muted">Aucun point. Ajoutez un point avant de saisir des sollicitations.</p>
          )}
        </PortanceStructureCard>
      ) : null}

      <PortanceCriteriaConclusion
        records={criteriaRecords}
        onPatch={(id, patch) => emit(applyPldCriterion(computed, id, patch))}
        readOnly={readOnly}
        conclusion={computed.conformite_contractuelle || 'non_evaluee'}
        conclusionText={computed.conclusion_courte || ''}
        onConclusionText={(value) => setField('conclusion_courte', value)}
        comments={computed.conclusion || ''}
        onComments={(value) => setField('conclusion', value)}
        details={preparation.criteres?.objectif_module_dyn ? [`Préparation : module Dynaplaque ${preparation.criteres.objectif_module_dyn}`] : []}
      />
    </div>
  )
}
