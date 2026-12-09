import { useQuery } from '@tanstack/react-query'
import Input from '@/components/ui/Input'
import OperatorRoster from '@/components/terrain/OperatorRoster'
import EquipmentMultiSelect, { OperatorCompetenceNote } from '@/components/essais/EquipmentMultiSelect'
import PortancePointMeta from '@/components/terrain/PortancePointMeta'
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
import {
  combineOperatorEntries,
  competenceLines,
  evaluationContext,
} from '@/lib/equipmentSelection'
import { wesContractCriteria, wesEquipmentPatch, wesEquipmentValue, wesSignedRealisation } from '@/lib/wesSheetAlignment'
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

export default function WesForm({ res = {}, onChange, readOnly = false, norme = 'NF P 94-117-3', interventionId = '', validatedBy = '', feuille = null }) {
  const method = PORTANCE_METHODS.WES
  const computed = presentStoredCalculations(res, computeWesResultats(unwrapWesPayload(res)), [
    'moyenne_kw',
    'valeur_min',
    'valeur_max',
  ])
  const criteria = wesContractCriteria(computed)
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
      {pmtPreparationNoticeVisible({
        prepared: preparation.code === 'WES',
        conformity: computed.conformite_contractuelle,
        status: feuille?.lifecycle_status,
      }) ? (
        <p className="text-[12px] text-text-muted">
          Préparation de la feuille. Les critères prévus ne sont pas encore évalués.
        </p>
      ) : null}

      <StructureCard title="Données communes" description="Identification, préparation transmise, opérateurs et matériel. Le cycle de vie et les signatures sont ceux de la feuille.">
        <p className="mb-3 text-[12px] text-text-muted">
          {PORTANCE_FAMILY}. Norme {norme || method.norme}. Grandeur principale : {method.grandeurLabel} ({method.unit}). Kw n’est ni l’EV2 statique, ni le module Dynaplaque, ni un module de Young.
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
              value={wesEquipmentValue(computed)}
              interventionId={resolvedIntervention}
              demandeId={resolvedDemande}
              onDate={evaluation.onDate}
              evaluationScope={evaluation.evaluationScope}
              disabled={readOnly}
              placeholder="Ajouter un dispositif Westergaard du parc"
              onChange={(next) => emit({ ...computed, ...wesEquipmentPatch(next) })}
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

      <StructureCard title="Préparation technique" description="Conditions propres au Westergaard. Les deux modes de saisie restent distincts. Aucune formule Kw n’est appliquée.">
        <p className="mb-3 text-[12px] text-text-muted">
          Moteur {computed.moteur_wes || WES_ENGINE.id}. Seules les conversions entre MPa/m, MN/m³, kN/m³ et N/mm³ sont appliquées. Aucune formule Westergaard n’est appliquée. Une valeur saisie ne rend pas l’essai valide. Les paramètres d’une réalisation ne sont pas enregistrés dans le parc.
        </p>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <FieldBox label="Partie d'ouvrage">
            <Input value={computed.partie_ouvrage || ''} disabled={readOnly} onChange={(event) => setField('partie_ouvrage', event.target.value)} />
          </FieldBox>
          <FieldBox label="Nature du matériau">
            <Input value={computed.nature_materiau || ''} disabled={readOnly} onChange={(event) => setField('nature_materiau', event.target.value)} />
          </FieldBox>
          <FieldBox label="Mode d'acquisition">
            <select
              className="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm outline-none focus:border-nge disabled:opacity-70"
              value={computed.mode_acquisition || 'resultats_mesures'}
              disabled={readOnly}
              onChange={(event) => emit(switchPortanceMode(computed, 'WES', event.target.value))}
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
          <FieldBox label="Kw mini (MPa/m)" hint={preparation.criteres?.objectif_kw ? `Préparation : ${preparation.criteres.objectif_kw}` : ''}>
            <Input value={criteria.kwMin} disabled={readOnly} onChange={(event) => setField('critere_kw_min', event.target.value)} />
          </FieldBox>
        </div>
      </StructureCard>

      <StructureCard title="Résultats calculés et validité technique" description="Moyennes descriptives et validité. Elles ne valident pas une formule Westergaard.">
        <div className="flex flex-wrap gap-3">
          <div className="rounded-lg border border-border bg-white px-5 py-3 text-center">
            <div className="text-[26px] font-bold leading-none text-text">{computed.moyenne_kw ?? '—'}</div>
            <div className="mt-1 text-[11px] font-medium text-text-muted">Kw moy. (MPa/m)</div>
          </div>
          <div className="rounded-lg border border-border bg-white px-5 py-3 text-center">
            <div className="text-[22px] font-bold leading-none">{computed.valeur_min ?? '—'}</div>
            <div className="mt-1 text-[11px] text-text-muted">Mini</div>
          </div>
          <div className="rounded-lg border border-border bg-white px-5 py-3 text-center">
            <div className="text-[22px] font-bold leading-none">{computed.valeur_max ?? '—'}</div>
            <div className="mt-1 text-[11px] text-text-muted">Maxi</div>
          </div>
          <div className="rounded-lg border border-border bg-white px-5 py-3 text-center">
            <div className="text-[22px] font-bold leading-none text-text">{computed.taux_conformes_percent ?? '—'}</div>
            <div className="mt-1 text-[11px] font-medium text-text-muted">Conformes %</div>
          </div>
          <div className="rounded-lg border border-border bg-white px-5 py-3 text-center">
            <div className="text-[13px] font-bold leading-tight">{labelOf(WES_VALIDITE_LABELS, computed.validite) || '—'}</div>
            <div className="mt-1 text-[11px] text-text-muted">Validité technique</div>
          </div>
          <div className="rounded-lg border border-border bg-white px-5 py-3 text-center">
            <div className="text-[13px] font-bold leading-tight">{labelOf(WES_CONFORMITE_LABELS, computed.conformite_contractuelle) || '—'}</div>
            <div className="mt-1 text-[11px] text-text-muted">Conformité contractuelle</div>
          </div>
        </div>
      </StructureCard>

      <StructureCard
        title={rawMode ? 'Mesures brutes' : 'Résultats saisis'}
        description={rawMode
          ? 'Charge, lecture, coefficient et enfoncement restent les mesures. Le Kw n’est jamais déduit : seule une valeur déjà déterminée peut être retenue.'
          : 'Kw saisi avec son unité d’origine. Seules les conversions d’unités connues sont appliquées.'}
        right={<button type="button" className="text-xs font-semibold text-nge disabled:opacity-40" onClick={addPoint} disabled={readOnly}>+ Point</button>}
      >
        <div className="overflow-x-auto">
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
                  method: 'WES',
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
                    <td className="px-2 py-1.5 text-[11px] text-text-muted">{row.provenance_kw === 'saisi' ? 'Saisi' : '—'}</td>
                    <td className="px-2 py-1.5 text-[11px] text-text-muted">{labelOf(WES_VALIDITE_LABELS, row.validite)}</td>
                    <td className="px-2 py-1.5 text-[11px] text-text-muted">{labelOf(WES_CONFORMITE_LABELS, row.conformite)}</td>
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
        <StructureCard title="Mesures et séquences de chargement" description="La lecture instrumentale reste distincte de l’enfoncement. Un coefficient n’est utilisé que s’il est saisi, et il ne produit pas de Kw. La charge n’est pas convertie en pression.">
          {computed.points.map((row, pointIndex) => (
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
                <FieldBox label="Diamètre plaque (mm)">
                  <Input value={row.diametre_mm ?? ''} disabled={readOnly} onChange={(event) => setPoint(pointIndex, 'diametre_mm', event.target.value)} />
                </FieldBox>
                <FieldBox label="Plaque et accessoires">
                  <Input value={row.caracteristiques_plaque || ''} disabled={readOnly} onChange={(event) => setPoint(pointIndex, 'caracteristiques_plaque', event.target.value)} />
                </FieldBox>
                <FieldBox label="Dispositif de chargement">
                  <Input value={row.dispositif_chargement || ''} disabled={readOnly} onChange={(event) => setPoint(pointIndex, 'dispositif_chargement', event.target.value)} />
                </FieldBox>
                <FieldBox label="Dispositif de mesure">
                  <Input value={row.dispositif_mesure || ''} disabled={readOnly} onChange={(event) => setPoint(pointIndex, 'dispositif_mesure', event.target.value)} />
                </FieldBox>
                <FieldBox label="Paramètres instrumentaux de cet essai">
                  <Input value={typeof row.parametres_instrumentaux === 'string' ? row.parametres_instrumentaux : ''} disabled={readOnly} onChange={(event) => setPoint(pointIndex, 'parametres_instrumentaux', event.target.value)} />
                </FieldBox>
              </div>
              {(row.sequences || []).length ? null : (
                <p className="text-[12px] text-text-muted">Aucune séquence. Le Kw du point n’est pas déduit des mesures.</p>
              )}
              {(row.sequences || []).map((sequence, sequenceIndex) => (
                <div key={sequence.id ?? sequenceIndex} className="mb-3 grid grid-cols-1 gap-2 rounded-lg border border-border p-2 md:grid-cols-3">
                  <FieldBox label="Charge">
                    <Input value={sequence.charge ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { charge: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Unité de charge">
                    <Input value={sequence.charge_unite || ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { charge_unite: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Pression">
                    <Input value={sequence.pression ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { pression: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Unité de pression">
                    <Input value={sequence.pression_unite || ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { pression_unite: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Lecture">
                    <Input value={sequence.lecture ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { lecture: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Unité de lecture">
                    <Input value={sequence.lecture_unite || ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { lecture_unite: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Coefficient instrumental explicite">
                    <Input value={sequence.coefficient_instrument ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { coefficient_instrument: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Enfoncement direct">
                    <Input value={sequence.enfoncement ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { enfoncement: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Unité d'enfoncement">
                    <Input value={sequence.enfoncement_unite || ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { enfoncement_unite: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Durée (s)">
                    <Input value={sequence.duree_s ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { duree_s: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Kw déjà déterminé">
                    <Input value={sequence.valeur_originale ?? ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { valeur_originale: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Unité du Kw">
                    <select className="w-full rounded border border-border bg-bg px-1 py-1 text-[12px]" value={sequence.unite_originale || ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { unite_originale: event.target.value })}>
                      <option value="">Unité</option>
                      {Object.entries(WES_KW_UNITS).map(([id, unit]) => (
                        <option key={id} value={id}>{unit.label}</option>
                      ))}
                    </select>
                  </FieldBox>
                  <FieldBox label="Séquence retenue">
                    <select className="w-full rounded border border-border bg-bg px-2 py-1 text-[12px]" value={sequence.retenue ? 'oui' : 'non'} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { retenue: event.target.value === 'oui' })}>
                      <option value="non">Non retenue</option>
                      <option value="oui">Retenue</option>
                    </select>
                  </FieldBox>
                  <FieldBox label="Justification si non retenue">
                    <Input value={sequence.justification_non_retenue || ''} disabled={readOnly || sequence.retenue} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { justification_non_retenue: event.target.value })} />
                  </FieldBox>
                  <FieldBox label="Écart de réalisation">
                    <Input value={sequence.ecart || ''} disabled={readOnly} onChange={(event) => patchSequence(pointIndex, sequenceIndex, { ecart: event.target.value })} />
                  </FieldBox>
                  <p className="md:col-span-3 text-[12px] text-text-muted">
                    Enfoncement utilisé : {sequence.enfoncement_conflit ? 'conflit, aucune valeur retenue' : (sequence.enfoncement_utilise ?? '—')} {sequence.enfoncement_utilise_unite || ''}
                  </p>
                </div>
              ))}
            </div>
          ))}
        </StructureCard>
      ) : null}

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
