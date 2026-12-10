import { useQuery } from '@tanstack/react-query'
import Input from '@/components/ui/Input'
import OperatorRoster from '@/components/terrain/OperatorRoster'
import EquipmentMultiSelect, { OperatorCompetenceNote } from '@/components/essais/EquipmentMultiSelect'
import PortancePointMeta from '@/components/terrain/PortancePointMeta'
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
import { feuillesTerrainApi } from '@/services/api'
import { presentStoredCalculations } from '@/lib/storedResults'
import {
  combineOperatorEntries,
  competenceLines,
  evaluationContext,
} from '@/lib/equipmentSelection'
import { plContractCriteria, plEquipmentPatch, plEquipmentValue, plSignedRealisation } from '@/lib/plSheetAlignment'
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

export default function PlForm({ res = {}, onChange, readOnly = false, norme = 'NF P 94-117-1', interventionId = '', validatedBy = '', feuille = null }) {
  const method = PORTANCE_METHODS.PL
  const computed = presentStoredCalculations(res, computePlResultats(unwrapPlPayload(res)), [
    'moyenne_ev1_mpa',
    'moyenne_ev2_mpa',
    'moyenne_rapport_ev2_ev1',
    'valeur_min_mpa',
    'valeur_max_mpa',
  ])
  const criteria = plContractCriteria(computed)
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
    const point = markPendingPoint(emptyPlPoint(0))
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
          <FieldBox label="Matériel utilisé" hint="Le parc et les contrôles métrologiques sont ceux déjà utilisés pour la PMT.">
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
              {` · ${(zone.points || []).length} point(s) prévisionnel(s)`}
            </div>
          )) : 'Aucune zone transmise.'}
          {validatedBy ? ` Validation technique : ${validatedBy}.` : ''}
        </div>
      </StructureCard>

      <StructureCard title="Préparation technique" description="Conditions propres à la plaque statique. Les deux modes de saisie restent distincts.">
        <p className="mb-3 text-[12px] text-text-muted">
          Moteur {computed.moteur_pl || PL_ENGINE.id}. Le calcul du second chargement n’est appliqué que pour une plaque de {PL_ENGINE.diameterMm} mm et une pression de {PL_ENGINE.pressureMpa} MPa. z2 est l’enfoncement de la plaque, en mm. Une lecture de comparateur n’est pas convertie sans coefficient saisi. EV1 n’est pas calculé. L’édition {PL_ENGINE.edition2026} n’est pas codée : son texte n’est pas disponible ici. Les résultats ne sont pas présentés comme validés selon cette édition.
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
        </div>
        {computed.avertissement_mode ? (
          <p className="mt-3 rounded-lg border border-[#e7c98a] bg-[#fff8e6] px-3 py-2 text-[12px] text-[#6b4e16]">
            {computed.avertissement_mode}
          </p>
        ) : null}
      </StructureCard>

      <StructureCard title="Critères contractuels" description="Seuils transmis par la préparation. Un seuil vide n’entraîne aucune conformité.">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <FieldBox label="Source des critères">
            <Input value={criteria.source} disabled={readOnly} onChange={(event) => setField('source_criteres', event.target.value)} />
          </FieldBox>
          <FieldBox label="EV2 mini (MPa)" hint={preparation.criteres?.objectif_ev2 ? `Préparation : ${preparation.criteres.objectif_ev2}` : ''}>
            <Input value={criteria.ev2Min} disabled={readOnly} onChange={(event) => setField('critere_ev2_min_mpa', event.target.value)} />
          </FieldBox>
          <FieldBox label="EV2/EV1 max" hint={preparation.criteres?.rapport_ev2_ev1_max ? `Préparation : ${preparation.criteres.rapport_ev2_ev1_max}` : 'Restitué seulement s’il a été prescrit.'}>
            <Input value={criteria.ratioMax} disabled={readOnly} onChange={(event) => setField('critere_rapport_ev2_ev1_max', event.target.value)} />
          </FieldBox>
        </div>
      </StructureCard>

      <StructureCard title="Résultats calculés et validité technique" description="Moyennes et validité produites par le moteur actuel. Elles ne valident pas l’édition 2026.">
        <div className="flex flex-wrap gap-3">
          <div className="rounded-lg border border-border bg-white px-5 py-3 text-center">
            <div className="text-[22px] font-bold leading-none">{computed.moyenne_ev1_mpa ?? '—'}</div>
            <div className="mt-1 text-[11px] text-text-muted">EV1 moy. (MPa)</div>
          </div>
          <div className="rounded-lg border border-border bg-white px-5 py-3 text-center">
            <div className="text-[26px] font-bold leading-none text-text">{computed.moyenne_ev2_mpa ?? '—'}</div>
            <div className="mt-1 text-[11px] font-medium text-text-muted">EV2 moy. (MPa)</div>
          </div>
          <div className="rounded-lg border border-border bg-white px-5 py-3 text-center">
            <div className="text-[22px] font-bold leading-none text-text">{computed.moyenne_rapport_ev2_ev1 ?? '—'}</div>
            <div className="mt-1 text-[11px] font-medium text-text-muted">EV2/EV1 moy. (indicatif)</div>
          </div>
          <div className="rounded-lg border border-border bg-white px-5 py-3 text-center">
            <div className="text-[22px] font-bold leading-none text-text">{computed.taux_conformes_percent ?? '—'}</div>
            <div className="mt-1 text-[11px] font-medium text-text-muted">Conformes %</div>
          </div>
          <div className="rounded-lg border border-border bg-white px-5 py-3 text-center">
            <div className="text-[13px] font-bold leading-tight">{PL_VALIDITE_LABELS[computed.validite] || '—'}</div>
            <div className="mt-1 text-[11px] text-text-muted">Validité technique</div>
          </div>
        </div>
      </StructureCard>

      <StructureCard
        title={rawMode ? 'Mesures brutes' : 'Résultats saisis'}
        description={rawMode
          ? 'z2, pression, lecture et coefficient restent les mesures. EV2 affiché est le résultat calculé du moteur actuel.'
          : 'EV1 et EV2 sont saisis. Le rapport EV2/EV1 est calculé seulement lorsque les deux valeurs sont présentes.'}
        right={<button type="button" className="text-xs font-semibold text-nge disabled:opacity-40" onClick={addPoint} disabled={readOnly}>+ Point</button>}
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
                    <th className="px-2 py-2 text-left font-medium">Stabilisation</th>
                    <th className="px-2 py-2 text-left font-medium">Écart</th>
                  </>
                ) : null}
                <th className="px-2 py-2 text-right font-medium">{rawMode ? 'EV2 calculé (MPa)' : 'EV2 saisi (MPa)'}</th>
                <th className="px-2 py-2 text-right font-medium">EV2/EV1 (*)</th>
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
                  method: 'PL',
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
                    <td className="px-2 py-1.5 text-[11px] text-text-muted">{row.provenance_ev2 === 'calcule_ralab' ? 'Calculé' : row.provenance_ev2 === 'saisi' ? 'Saisi' : '—'}</td>
                    <td className="px-2 py-1.5 text-[11px] text-text-muted">{PL_VALIDITE_LABELS[row.validite] || (row.validite ? '' : 'Sans mesure')}</td>
                    <td className="px-2 py-1.5 text-[11px] text-text-muted">{row.conformite === 'conforme' ? 'Conforme' : row.conformite === 'non_conforme' ? 'Non conforme' : row.conformite === 'non_evaluee' ? 'Non évaluée' : '—'}</td>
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
        <p className="mt-2 text-[11px] italic text-text-muted">(*) {PL_EV2_EV1_NOTE}</p>
      </StructureCard>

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
