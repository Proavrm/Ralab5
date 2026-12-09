import { useQuery } from '@tanstack/react-query'
import Input from '@/components/ui/Input'
import OperatorRoster from '@/components/terrain/OperatorRoster'
import EquipmentMultiSelect, { OperatorCompetenceNote } from '@/components/essais/EquipmentMultiSelect'
import PortancePointMeta from '@/components/terrain/PortancePointMeta'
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
import {
  combineOperatorEntries,
  competenceLines,
  evaluationContext,
} from '@/lib/equipmentSelection'
import { pldContractCriteria, pldEquipmentPatch, pldEquipmentValue, pldSignedRealisation } from '@/lib/pldSheetAlignment'
import { pmtPreparationNoticeVisible } from '@/lib/pmt/reportPresentation'
import { businessPointLabel } from '@/lib/pointMetier'
import { qualiteApi } from '@/services/api'

function StructureCard({ title, description, right, children }) {
  return (
    <div className="rounded-xl border border-border bg-surface shadow-sm overflow-hidden">
      <div className="flex items-start justify-between gap-3 border-b border-border bg-bg px-4 py-3">
        <div className="min-w-0">
          <div className="text-[11px] font-bold uppercase tracking-wide text-text-muted">{title}</div>
          {description ? <p className="mt-1 text-[11px] text-text-muted">{description}</p> : null}
        </div>
        {right ? <div className="shrink-0">{right}</div> : null}
      </div>
      <div className="p-4">{children}</div>
    </div>
  )
}

function FieldBox({ label, children, hint = '' }) {
  return (
    <div className="flex flex-col gap-1">
      <label className="text-[12px] text-text-muted">{label}</label>
      {children}
      {hint ? <span className="text-[11px] text-text-muted">{hint}</span> : null}
    </div>
  )
}

function shown(value) {
  const text = value == null ? '' : String(value).trim()
  return text || '—'
}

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
  const criteria = pldContractCriteria(computed)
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
      {pmtPreparationNoticeVisible({
        prepared: preparation.code === 'PLD',
        conformity: computed.conformite_contractuelle,
        status: feuille?.lifecycle_status,
      }) ? (
        <p className="text-[12px] text-text-muted">
          Préparation de la feuille. Les critères prévus ne sont pas encore évalués.
        </p>
      ) : null}

      <StructureCard title="Données communes" description="Identification, préparation transmise, opérateurs et matériel. Le cycle de vie et les signatures sont ceux de la feuille.">
        <p className="mb-3 text-[12px] text-text-muted">
          {PORTANCE_FAMILY}. Norme {norme || method.norme}. Grandeur principale : {method.grandeurLabel} ({method.unit}). Ce n’est pas l’EV2 statique de la NF P 94-117-1, ni la plaque dynamique légère, ni un module de Young, ni un Kw.
        </p>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div className="flex flex-col gap-1">
            <span className="text-[12px] text-text-muted">Norme</span>
            <span className="text-sm text-text">{norme || method.norme}</span>
          </div>
          <div className="flex flex-col gap-1">
            <span className="text-[12px] text-text-muted">Feuille</span>
            <span className="text-sm text-text">{shown(feuille?.reference)}</span>
          </div>
          <div className="flex flex-col gap-1">
            <span className="text-[12px] text-text-muted">Affaire</span>
            <span className="text-sm text-text">{shown(preparation.affaire_reference || feuille?.affaire_reference)}</span>
          </div>
          <div className="flex flex-col gap-1">
            <span className="text-[12px] text-text-muted">Demande</span>
            <span className="text-sm text-text">{shown(preparation.demande_reference || feuille?.demande_reference)}</span>
          </div>
          <div className="flex flex-col gap-1">
            <span className="text-[12px] text-text-muted">Campagne</span>
            <span className="text-sm text-text">{shown(preparation.campagne_reference || feuille?.campagne_reference || preparation.campagne_designation)}</span>
          </div>
          <div className="flex flex-col gap-1">
            <span className="text-[12px] text-text-muted">Intervention</span>
            <span className="text-sm text-text">{shown(preparation.intervention_reference || feuille?.intervention_reference)}</span>
          </div>
          <FieldBox label="Date essai">
            <Input type="date" value={computed.date_essai || ''} disabled={readOnly} onChange={(event) => setField('date_essai', event.target.value)} />
          </FieldBox>
          <FieldBox label="Opérateurs" hint={preparation.technicien_prevu ? `Technicien prévu : ${preparation.technicien_prevu}` : ''}>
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
          </FieldBox>
          <FieldBox label="Matériel utilisé" hint="Le parc et les contrôles métrologiques sont ceux déjà utilisés pour la PMT.">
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
          </FieldBox>
          <FieldBox label="Conditions météorologiques">
            <Input value={computed.conditions_meteo || ''} disabled={readOnly} onChange={(event) => setField('conditions_meteo', event.target.value)} />
          </FieldBox>
        </div>
        <div className="mt-3 text-[12px] text-text-muted">
          {zones.length ? zones.map((zone) => (
            <div key={zone.id}>
              Zone {zone.identification || zone.id}
              {zone.objectif ? ` · objectif ${zone.objectif}` : ' · sans objectif'}
              {zone.plan_reference ? ` · plan transmis ${zone.plan_reference}` : ''}
              {` · ${(zone.points || []).length} point(s) prévisionnel(s)`}
            </div>
          )) : 'Aucune zone transmise.'}
          {validatedBy ? ` Validation technique : ${validatedBy}.` : ''}
        </div>
      </StructureCard>

      <StructureCard title="Préparation technique" description="Conditions propres à la Dynaplaque. Les deux modes de saisie restent distincts. Aucune formule de module n’est appliquée.">
        <p className="mb-3 text-[12px] text-text-muted">
          Moteur {computed.moteur_pld || PLD_ENGINE.id}. Une valeur saisie ne rend pas l’essai valide. Le matériel prévu reste distinct du matériel utilisé. Les paramètres ci-dessous décrivent cet essai, pas l’ensemble du parc.
        </p>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <FieldBox label="Partie d'ouvrage">
            <Input value={computed.partie_ouvrage || ''} disabled={readOnly} onChange={(event) => setField('partie_ouvrage', event.target.value)} />
          </FieldBox>
          <FieldBox label="Nature du matériau">
            <Input value={computed.nature_materiau || ''} disabled={readOnly} onChange={(event) => setField('nature_materiau', event.target.value)} />
          </FieldBox>
          <FieldBox label="Diamètre plaque (mm)">
            <Input value={computed.diametre_plaque_mm || ''} disabled={readOnly} onChange={(event) => setField('diametre_plaque_mm', event.target.value)} />
          </FieldBox>
          <FieldBox label="Mode d'acquisition">
            <select
              className="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm outline-none focus:border-nge disabled:opacity-70"
              value={computed.mode_acquisition || 'resultats_mesures'}
              disabled={readOnly}
              onChange={(event) => emit(switchPortanceMode(computed, 'PLD', event.target.value))}
            >
              <option value="resultats_mesures">Résultats saisis</option>
              <option value="mesures_brutes">Mesures brutes</option>
            </select>
          </FieldBox>
        </div>
        {computed.avertissement_mode ? (
          <p className="mt-3 rounded-lg border border-[#e7c98a] bg-[#fff8e6] px-3 py-2 text-[12px] text-[#6b4e16]">
            {computed.avertissement_mode}
          </p>
        ) : null}
      </StructureCard>

      <StructureCard title="Critères contractuels" description="Seuils transmis par la préparation. Un seuil vide n’entraîne aucune conformité.">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <FieldBox label="Source des critères">
            <Input value={criteria.source} disabled={readOnly} onChange={(event) => setField('source_criteres', event.target.value)} />
          </FieldBox>
          <FieldBox
            label="Module Dynaplaque mini (MPa)"
            hint={preparation.criteres?.objectif_module_dyn ? `Préparation : ${preparation.criteres.objectif_module_dyn}` : ''}
          >
            <Input value={criteria.moduleDynMin} disabled={readOnly} onChange={(event) => setField('critere_module_dyn_min_mpa', event.target.value)} />
          </FieldBox>
        </div>
      </StructureCard>

      <StructureCard title="Résultats descriptifs et validité technique" description="Moyennes descriptives seulement. Aucune formule physique Dynaplaque n’est implémentée.">
        <div className="flex flex-wrap gap-3">
          <div className="rounded-lg border border-border bg-white px-5 py-3 text-center">
            <div className="text-[26px] font-bold leading-none text-text">{computed.moyenne_module_dyn_mpa ?? '—'}</div>
            <div className="mt-1 text-[11px] font-medium text-text-muted">Module Dynaplaque moy. (MPa)</div>
          </div>
          <div className="rounded-lg border border-border bg-white px-5 py-3 text-center">
            <div className="text-[22px] font-bold leading-none">{computed.valeur_min_mpa ?? '—'}</div>
            <div className="mt-1 text-[11px] text-text-muted">Mini</div>
          </div>
          <div className="rounded-lg border border-border bg-white px-5 py-3 text-center">
            <div className="text-[22px] font-bold leading-none">{computed.valeur_max_mpa ?? '—'}</div>
            <div className="mt-1 text-[11px] text-text-muted">Maxi</div>
          </div>
          <div className="rounded-lg border border-border bg-white px-5 py-3 text-center">
            <div className="text-[22px] font-bold leading-none text-text">{computed.taux_conformes_percent ?? '—'}</div>
            <div className="mt-1 text-[11px] font-medium text-text-muted">Conformes %</div>
          </div>
          <div className="rounded-lg border border-border bg-white px-5 py-3 text-center">
            <div className="text-[13px] font-bold leading-tight">{labelOf(PLD_VALIDITE_LABELS, computed.validite) || '—'}</div>
            <div className="mt-1 text-[11px] text-text-muted">Validité technique</div>
          </div>
          <div className="rounded-lg border border-border bg-white px-5 py-3 text-center">
            <div className="text-[13px] font-bold leading-tight">{labelOf(PLD_CONFORMITE_LABELS, computed.conformite_contractuelle) || '—'}</div>
            <div className="mt-1 text-[11px] text-text-muted">Conformité contractuelle</div>
          </div>
        </div>
      </StructureCard>

      <StructureCard
        title={rawMode ? 'Mesures brutes' : 'Résultats saisis'}
        description={rawMode
          ? 'Les mesures restent dans leur unité d’origine. Aucun coefficient n’est appliqué. Le résultat retenu est celui de la seule sollicitation désignée, lorsqu’elle porte déjà un module saisi.'
          : 'Le module Dynaplaque est saisi. Une valeur saisie ne rend pas l’essai valide.'}
        right={<button type="button" className="text-xs font-semibold text-nge disabled:opacity-40" onClick={addPoint} disabled={readOnly}>+ Point</button>}
      >
        <div className="overflow-x-auto">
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
                <th className="px-2 py-2 text-left font-medium">Provenance</th>
                <th className="px-2 py-2 text-left font-medium">Validité</th>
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
                    <td className="px-2 py-1.5 text-[11px] text-text-muted">{row.provenance_module === 'saisi' ? 'Saisi' : '—'}</td>
                    <td className="px-2 py-1.5 text-[11px] text-text-muted">{labelOf(PLD_VALIDITE_LABELS, row.validite) || (row.validite ? '' : 'Sans mesure')}</td>
                    <td className="px-2 py-1.5 text-[11px] text-text-muted">{labelOf(PLD_CONFORMITE_LABELS, row.conformite) || '—'}</td>
                    <PortancePointMeta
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
        </div>
      </StructureCard>

      {rawMode ? (
        <StructureCard title="Sollicitations" description="Particularité Dynaplaque : une seule sollicitation retenue peut porter le module déjà déterminé. Aucune formule n’est appliquée.">
          {computed.points.map((row, pointIndex) => (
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
                  <FieldBox label="Identification">
                    <Input value={sol.identification || ''} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { identification: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Dispositif">
                    <Input value={sol.dispositif || ''} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { dispositif: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Module déjà déterminé (MPa)">
                    <Input value={sol.module_dyn_mpa ?? ''} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { module_dyn_mpa: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Paramètres de cet équipement">
                    <Input value={typeof sol.parametres_equipement === 'string' ? sol.parametres_equipement : JSON.stringify(sol.parametres_equipement || '')} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { parametres_equipement: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Paramètres de traitement">
                    <Input value={typeof sol.parametres_traitement === 'string' ? sol.parametres_traitement : JSON.stringify(sol.parametres_traitement || '')} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { parametres_traitement: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Coefficient connu">
                    <Input value={sol.coefficients ?? ''} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { coefficients: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Retenue">
                    <select className="w-full rounded border border-border bg-bg px-2 py-1 text-[12px]" value={sol.retenue ? 'oui' : 'non'} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { retenue: event.target.value === 'oui' })}>
                      <option value="non">Non retenue</option>
                      <option value="oui">Retenue</option>
                    </select>
                  </FieldBox>
                  <FieldBox label="Justification si non retenue">
                    <Input value={sol.justification_non_retenue || ''} disabled={readOnly || sol.retenue} onChange={(event) => patchSollicitation(pointIndex, solIndex, { justification_non_retenue: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Écart de réalisation">
                    <Input value={sol.ecart || ''} disabled={readOnly} onChange={(event) => patchSollicitation(pointIndex, solIndex, { ecart: event.target.value })} />
                  </FieldBox>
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
          ))}
        </StructureCard>
      ) : (
        <StructureCard title="Indication de validité" description="Cette indication est conservée. Elle ne remplace pas la validité technique du RaLab5.">
          {computed.points.map((row, index) => (
            <FieldBox key={row.id ?? index} label={`Point ${row.point_no}`}>
              <Input value={row.validite_indiquee || ''} disabled={readOnly} onChange={(event) => setPoint(index, 'validite_indiquee', event.target.value)} />
            </FieldBox>
          ))}
        </StructureCard>
      )}

      <StructureCard title="Observations et conclusion">
        <textarea
          rows={3}
          disabled={readOnly}
          value={computed.conclusion || ''}
          onChange={(event) => setField('conclusion', event.target.value)}
          className="w-full resize-y rounded-lg border border-border bg-bg px-3 py-2 text-sm outline-none focus:border-nge"
        />
      </StructureCard>
    </div>
  )
}
