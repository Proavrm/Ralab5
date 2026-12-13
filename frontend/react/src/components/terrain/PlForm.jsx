import { useQuery } from '@tanstack/react-query'
import Concept03EvaluationMark from '@/components/rapports/Concept03EvaluationMark'
import Input from '@/components/ui/Input'
import OperatorRoster from '@/components/terrain/OperatorRoster'
import EquipmentMultiSelect, { OperatorCompetenceNote } from '@/components/essais/EquipmentMultiSelect'
import PortancePointMeta from '@/components/terrain/PortancePointMeta'
import { PortanceCriteriaConclusion, PortancePointsFrame, PortanceProduitChantier, PortanceTechnicalValidity } from '@/components/terrain/portance/PortanceFrames'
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
import { focusNextPortanceField, markPendingPoint, nextPortancePointId, portanceRowTone, switchPortanceMode } from '@/lib/portanceModeSwitch'
import { applyPlCriterion, availableRequirement, experimentalStdev, plCriteriaRecords, portanceMetaVisibility, portancePointCaption, portanceZoneStats, repeatedValidity, shownTechnicalValidity } from '@/lib/portance/commonSheet'
import { allocateBusinessPoint } from '@/lib/businessPointAllocation'
import { presentStoredCalculations } from '@/lib/storedResults'
import {
  combineOperatorEntries,
  competenceLines,
  evaluationContext,
} from '@/lib/equipmentSelection'
import { plEquipmentPatch, plEquipmentValue, plSignedRealisation } from '@/lib/plSheetAlignment'
import { pmtPreparationNoticeVisible } from '@/lib/pmt/reportPresentation'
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

export default function PlForm({ res = {}, onChange, readOnly = false, norme = 'NF P 94-117-1', interventionId = '', validatedBy = '', feuille = null }) {
  const method = PORTANCE_METHODS.PL
  const computed = presentStoredCalculations(res, computePlResultats(unwrapPlPayload(res)), [
    'moyenne_ev1_mpa',
    'moyenne_ev2_mpa',
    'moyenne_rapport_ev2_ev1',
    'valeur_min_mpa',
    'valeur_max_mpa',
  ])
  const preparation = computed.preparation && typeof computed.preparation === 'object' ? computed.preparation : {}
  const zones = Array.isArray(preparation.zones) ? preparation.zones : []
  const pointMeta = portanceMetaVisibility(computed.points, zones)
  const criteriaRecords = plCriteriaRecords(computed)
  const validitySummary = repeatedValidity(computed.points, (row) => PL_VALIDITE_LABELS[row.validite] || '')
  const ev2Values = (computed.points || []).map((row) => Number(row?.ev2_mpa)).filter((value) => Number.isFinite(value))
  const zoneStats = portanceZoneStats(computed.points, (row) => {
    const value = Number(row?.ev2_mpa)
    return Number.isFinite(value) ? value : null
  })
  const statsItems = [
    { label: 'Mesures EV2', value: String(ev2Values.length || 0) },
    { label: 'EV1 moy.', value: shown(computed.moyenne_ev1_mpa) },
    { label: 'EV2 moy.', value: shown(computed.moyenne_ev2_mpa) },
    { label: 'Mini', value: shown(computed.valeur_min_mpa) },
    { label: 'Maxi', value: shown(computed.valeur_max_mpa) },
    { label: 'Écart-type', value: ev2Values.length < 2 ? '—' : experimentalStdev(ev2Values).toLocaleString('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) },
    { label: 'EV2/EV1 moy.', value: shown(computed.moyenne_rapport_ev2_ev1) },
    { label: 'Conformes %', value: shown(computed.taux_conformes_percent) },
  ]
  if (zoneStats.mixed) {
    statsItems.push({ label: 'Zones', value: zoneStats.rows.map((row) => `${row.zone || 'sans zone'}: ${row.count}`).join(' · ') })
  }
  const alerts = []
  ;(computed.points || []).forEach((row) => {
    if (row.validite === 'essai_non_valide') alerts.push(`Point ${row.point_no || ''} : essai non valide.`)
  })
  const requirement = availableRequirement(computed, ['objectif_ev2'])
  const canRecover = Boolean(requirement.seuil || requirement.reference)
    && (!String(computed.critere_ev2_min_mpa || '').trim() || !String(computed.critere_reference || '').trim())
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
    queryKey: ['competency-situation', 'PL', evaluation.onDate, evaluation.evaluationScope, emails.join('|')],
    queryFn: () => qualiteApi.competencySituation.get({
      method: 'PL',
      onDate: evaluation.onDate,
      evaluationScope: evaluation.evaluationScope,
      emails,
    }),
    enabled: Boolean(feuille?.uid || feuille?.id || resolvedIntervention),
  })
  const rawMode = computed.mode_acquisition === 'mesures_brutes'
  const signedNames = plSignedRealisation(computed)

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

  async function addPoint() {
    const point = await allocateBusinessPoint(feuille, markPendingPoint(emptyPlPoint(0)))
    point.id = nextPortancePointId(computed.points)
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
      {pmtPreparationNoticeVisible({
        prepared: preparation.code === 'PL',
        conformity: computed.conformite_contractuelle,
        status: feuille?.lifecycle_status,
      }) ? (
        <p className="text-[12px] text-text-muted">
          Préparation de la feuille. Les critères prévus ne sont pas encore évalués.
        </p>
      ) : null}

      <StructureCard title="Données communes" description="Identification, préparation transmise, opérateurs et matériel. Le cycle de vie et les signatures sont ceux de la feuille.">
        <p className="mb-3 text-[12px] text-text-muted">
          {PORTANCE_FAMILY}. Norme {norme || method.norme}. Grandeur principale : {method.grandeurLabel} ({method.unit}). Aucune conversion vers le module Dynaplaque ni vers Kw.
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
          <FieldBox label="Matériel utilisé">
            <EquipmentMultiSelect
              role={method.equipmentRole}
              value={plEquipmentValue(computed)}
              interventionId={resolvedIntervention}
              demandeId={resolvedDemande}
              onDate={evaluation.onDate}
              evaluationScope={evaluation.evaluationScope}
              disabled={readOnly}
              placeholder="Ajouter une plaque du parc"
              onChange={(next) => emit({ ...computed, ...plEquipmentPatch(next) })}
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
              {` · ${(zone.points || []).length} point(s)`}
            </div>
          )) : 'Aucune zone transmise.'}
          {validatedBy ? ` Validation technique : ${validatedBy}.` : ''}
        </div>
      </StructureCard>

      <PortanceProduitChantier
        profile="pl"
        values={computed}
        readOnly={readOnly}
        onChange={(key, value) => setField(key, value)}
        onApply={(patch) => emit({ ...computed, ...patch })}
      />

      <PortancePointsFrame
        title={rawMode ? 'Mesures brutes' : 'Résultats saisis'}
        description={rawMode
          ? 'z2, pression, lecture et coefficient restent les mesures. EV2 affiché est le résultat calculé du moteur actuel.'
          : 'EV1 et EV2 sont saisis. Le rapport EV2/EV1 est calculé seulement lorsque les deux valeurs sont présentes.'}
        right={<button type="button" className="text-xs font-semibold text-nge disabled:opacity-40" onClick={addPoint} disabled={readOnly}>+ Point</button>}
        points={computed.points}
        note={`Le calcul du second chargement n’est appliqué que pour une plaque de ${PL_ENGINE.diameterMm} mm et une pression de ${PL_ENGINE.pressureMpa} MPa.`}
        alerts={[...(computed.avertissement_mode ? [computed.avertissement_mode] : []), ...alerts]}
        stats={statsItems}
        toolbar={(
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <FieldBox label="Diamètre plaque (mm)">
              <Input value={computed.diametre_plaque_mm || ''} disabled={readOnly} onChange={(event) => setField('diametre_plaque_mm', event.target.value)} />
            </FieldBox>
            <FieldBox label="Heure">
              <Input type="time" value={computed.heure_essai || ''} disabled={readOnly} onChange={(event) => setField('heure_essai', event.target.value)} />
            </FieldBox>
            <FieldBox label="État du support">
              <Input value={computed.etat_support || ''} disabled={readOnly} onChange={(event) => setField('etat_support', event.target.value)} />
            </FieldBox>
            <FieldBox label="Mode d'acquisition">
              <select
                className="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm outline-none focus:border-nge disabled:opacity-70"
                value={computed.mode_acquisition || 'resultats_mesures'}
                disabled={readOnly}
                onChange={(event) => emit(switchPortanceMode(computed, 'PL', event.target.value))}
              >
                <option value="resultats_mesures">Résultats saisis</option>
                <option value="mesures_brutes">Mesures brutes</option>
              </select>
            </FieldBox>
            <PortanceTechnicalValidity
              labels={PL_VALIDITE_LABELS}
              documented={computed.validite_documentee || ''}
              computedLabel={shownTechnicalValidity({ validite: computed.validite }, PL_VALIDITE_LABELS)}
              readOnly={readOnly}
              onDocument={(value) => setField('validite_documentee', value)}
            />
          </div>
        )}
      >
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-sm">
            <thead>
              <tr className="text-xs text-text-muted">
                <th className="px-2 py-2 text-left font-medium">N° essai</th>
                <th className="px-2 py-2 text-left font-medium">Localisation</th>
                <th className="px-2 py-2 text-right font-medium">EV1 saisi (MPa)</th>
                {rawMode ? (
                  <>
                    <th className="px-2 py-2 text-right font-medium">z2 plaque (mm)</th>
                    <th className="px-2 py-2 text-right font-medium">Pression 2 (MPa)</th>
                    <th className="px-2 py-2 text-right font-medium">Lecture</th>
                    <th className="px-2 py-2 text-right font-medium">Coef.</th>
                    <th className="px-2 py-2 text-left font-medium">Stabilisation</th>
                    <th className="px-2 py-2 text-left font-medium">Écart</th>
                  </>
                ) : null}
                <th className="px-2 py-2 text-right font-medium">{rawMode ? 'EV2 calculé (MPa)' : 'EV2 saisi (MPa)'}</th>
                <th className="px-2 py-2 text-right font-medium">EV2/EV1 (*)</th>
                <th className="px-2 py-2 text-left font-medium">Conformité</th>
                {pointMeta.showZone ? <th className="px-2 py-2 text-left font-medium">Zone</th> : null}
                {pointMeta.showStatut ? <th className="px-2 py-2 text-left font-medium">Statut</th> : null}
                <th className="px-2 py-2 text-left font-medium">Observations</th>
                <th className="w-10 px-2 py-2" />
              </tr>
            </thead>
            <tbody>
              {computed.points.map((row, index) => {
                const storedPoint = portancePointCaption(row, {
                  method: 'PL',
                  interventionReference: feuille?.intervention_reference || '',
                })
                return (
                  <tr key={row.id ?? index} className={`border-t border-border ${portanceRowTone(row)}`}>
                    <td className="px-2 py-1.5 align-middle whitespace-nowrap text-[12px] font-semibold">{storedPoint || '—'}</td>
                    <td className="px-2 py-1.5 align-middle">
                      <Input value={row.localisation} disabled={readOnly} onChange={(event) => setPoint(index, 'localisation', event.target.value)} />
                    </td>
                    <td className="px-2 py-1.5 align-middle">
                      <Input value={row.ev1_mpa} inputMode="decimal" disabled={readOnly} onChange={(event) => setPoint(index, 'ev1_mpa', event.target.value)} />
                    </td>
                    {rawMode ? (
                      <>
                        <td className="px-2 py-1.5 align-middle">
                          <Input value={row.z2_enfoncement_mm} inputMode="decimal" disabled={readOnly} onChange={(event) => setPoint(index, 'z2_enfoncement_mm', event.target.value)} />
                        </td>
                        <td className="px-2 py-1.5 align-middle">
                          <Input value={row.pression_cycle2_mpa} disabled={readOnly} onChange={(event) => setPoint(index, 'pression_cycle2_mpa', event.target.value)} />
                        </td>
                        <td className="px-2 py-1.5 align-middle">
                          <Input value={row.lecture_cycle2_mm} disabled={readOnly} onChange={(event) => setPoint(index, 'lecture_cycle2_mm', event.target.value)} />
                        </td>
                        <td className="px-2 py-1.5 align-middle">
                          <Input value={row.coefficient_instrument} disabled={readOnly} onChange={(event) => setPoint(index, 'coefficient_instrument', event.target.value)} />
                        </td>
                        <td className="px-2 py-1.5 align-middle">
                          <select className="w-full rounded border border-border bg-bg px-1 py-1 text-[12px]" value={row.stabilisation_atteinte || ''} disabled={readOnly} onChange={(event) => setPoint(index, 'stabilisation_atteinte', event.target.value)}>
                            <option value="">Non renseignée</option>
                            <option value="oui">Constatée</option>
                            <option value="non">Non atteinte</option>
                          </select>
                        </td>
                        <td className="px-2 py-1.5 align-middle">
                          <Input value={row.ecart_protocole || ''} disabled={readOnly} onChange={(event) => setPoint(index, 'ecart_protocole', event.target.value)} />
                        </td>
                      </>
                    ) : null}
                    <td className="px-2 py-1.5 align-middle">
                      <Input value={row.ev2_mpa ?? ''} inputMode="decimal" disabled={readOnly || rawMode} onChange={(event) => setPoint(index, 'ev2_mpa', event.target.value)} />
                    </td>
                    <td className="px-3 py-1.5 text-right font-bold text-text">{row.rapport_ev2_ev1 ?? '—'}</td>
                    <td className="px-2 py-1.5 text-sm"><Concept03EvaluationMark state={row.conformite} /></td>
                    <PortancePointMeta
                      row={row}
                      zones={zones}
                      readOnly={readOnly}
                      showZone={pointMeta.showZone}
                      showStatut={pointMeta.showStatut}
                      onChange={(patch) => patchPoint(index, patch)}
                    />
                    <td className="px-2 py-1.5 align-middle">
                      <Input value={row.observation} disabled={readOnly} onChange={(event) => setPoint(index, 'observation', event.target.value)} />
                      {!validitySummary.uniform && row.validite ? (
                        <div className="mt-1 text-[11px] text-text-muted">{PL_VALIDITE_LABELS[row.validite] || ''}</div>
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
        </div>
        <p className="mt-2 text-[11px] italic text-text-muted">(*) {PL_EV2_EV1_NOTE}</p>
      </PortancePointsFrame>

      <PortanceCriteriaConclusion
        records={criteriaRecords}
        onPatch={(id, patch) => emit(applyPlCriterion(computed, id, patch))}
        readOnly={readOnly}
        conclusion={computed.conformite_contractuelle || 'non_evaluee'}
        conclusionText={computed.conclusion_courte || ''}
        onConclusionText={(value) => setField('conclusion_courte', value)}
        comments={computed.conclusion || ''}
        onComments={(value) => setField('conclusion', value)}
        onRecover={canRecover ? () => emit(applyPlCriterion(computed, 'ev2', {
          seuil: String(computed.critere_ev2_min_mpa || '').trim() || requirement.seuil,
          reference: String(computed.critere_reference || '').trim() || requirement.reference,
          actif: true,
        })) : null}
      />
    </div>
  )
}
