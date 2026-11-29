import { useQuery } from '@tanstack/react-query'
import Input, { Select } from '@/components/ui/Input'
import { TrialEquipmentSelect } from '@/components/essais/TrialEquipmentSelect'
import { PORTANCE_METHODS } from '@/lib/portanceFamily'
import {
  PORTANCE_POINT_STATUTS,
  emptyPortanceZone,
  normalizePortancePreparation,
  qualificationGap,
} from '@/lib/portancePreparation'
import { adminApi, plansImplantationApi } from '@/services/api'

const CODES = ['PL', 'PLD', 'WES']

function text(value) {
  return String(value || '').trim()
}

function Field({ label, children }) {
  return (
    <label className="flex flex-col gap-1 text-[12px] text-text-muted">
      <span>{label}</span>
      {children}
    </label>
  )
}

function criteriaPatch(preparation, code, key, value) {
  return {
    ...preparation,
    criteres: {
      ...preparation.criteres,
      [code]: { ...preparation.criteres[code], [key]: value },
    },
  }
}

export default function PortancePreparationPanel({
  value,
  onChange,
  editing = false,
  interventionId = '',
  technicien = '',
  validateur = '',
}) {
  const preparation = normalizePortancePreparation(value)
  const intervention = Number.parseInt(interventionId || '', 10)
  const ready = Number.isInteger(intervention) && intervention > 0
  const email = text(technicien).includes('@') ? text(technicien) : ''
  const { data: plans = [] } = useQuery({
    queryKey: ['plans-implantation', 'intervention', intervention],
    queryFn: () => plansImplantationApi.list({ intervention_id: intervention }),
    enabled: ready,
  })
  const { data: assessments = [], isError: competencyError } = useQuery({
    queryKey: ['competencies-current', email],
    queryFn: () => adminApi.users.currentCompetencies(email),
    enabled: Boolean(email),
    retry: false,
  })

  function update(next) {
    onChange?.(normalizePortancePreparation(next))
  }

  function updateZone(index, patch) {
    update({
      ...preparation,
      zones: preparation.zones.map((zone, zoneIndex) => (zoneIndex === index ? { ...zone, ...patch } : zone)),
    })
  }

  const summary = editing ? null : (
    <div className="grid gap-2 text-[13px] text-text">
      {CODES.map((code) => {
        const method = PORTANCE_METHODS[code]
        const criteria = preparation.criteres[code]
        const objective = criteria.objectif_ev2 || criteria.objectif_module_dyn || criteria.objectif_kw
        return (
          <div key={code}>
            {method.label} : {objective ? `${objective} ${method.unit}` : 'pas de seuil contractuel'}
            {criteria.reference ? ` — ${criteria.reference}` : ''}
          </div>
        )
      })}
      <div>{preparation.zones.length ? `${preparation.zones.length} zone(s)` : 'Aucune zone spécifique'}</div>
    </div>
  )

  return (
    <div className="col-span-2 mt-4 rounded-lg border border-border bg-bg px-3 py-3">
      <div className="mb-2 text-[12px] font-semibold text-text">Portance et déformabilité</div>
      <p className="mb-3 text-[12px] leading-5 text-text-muted">
        Technicien prévu : {technicien || '—'}. Validation technique : {validateur || '—'}.
        L’opérateur réel et le matériel utilisé se saisissent sur la feuille. Un seuil vide n’entraîne aucune conformité.
      </p>
      <div className="mb-3 flex flex-wrap gap-2 text-[12px]">
        {CODES.map((code) => {
          const gap = email && !competencyError ? qualificationGap(assessments, code) : { label: 'Qualification non vérifiée' }
          return <span key={code} className="rounded border border-border px-2 py-1">{code} — {gap.label}</span>
        })}
      </div>
      {summary}
      {editing ? (
        <div className="flex flex-col gap-4">
          <div className="grid gap-3 md:grid-cols-3">
            <Field label="Objectif EV2 (MPa)">
              <Input value={preparation.criteres.PL.objectif_ev2} onChange={(event) => update(criteriaPatch(preparation, 'PL', 'objectif_ev2', event.target.value))} />
            </Field>
            <Field label="EV2/EV1 max, si prescrit">
              <Input value={preparation.criteres.PL.rapport_ev2_ev1_max} onChange={(event) => update(criteriaPatch(preparation, 'PL', 'rapport_ev2_ev1_max', event.target.value))} />
            </Field>
            <Field label="Référence du critère PL">
              <Input value={preparation.criteres.PL.reference} onChange={(event) => update(criteriaPatch(preparation, 'PL', 'reference', event.target.value))} />
            </Field>
            <Field label="Objectif module Dynaplaque (MPa)">
              <Input value={preparation.criteres.PLD.objectif_module_dyn} onChange={(event) => update(criteriaPatch(preparation, 'PLD', 'objectif_module_dyn', event.target.value))} />
            </Field>
            <Field label="Référence du critère PLD">
              <Input value={preparation.criteres.PLD.reference} onChange={(event) => update(criteriaPatch(preparation, 'PLD', 'reference', event.target.value))} />
            </Field>
            <Field label="Objectif Kw (MPa/m)">
              <Input value={preparation.criteres.WES.objectif_kw} onChange={(event) => update(criteriaPatch(preparation, 'WES', 'objectif_kw', event.target.value))} />
            </Field>
            <Field label="Référence du critère WES">
              <Input value={preparation.criteres.WES.reference} onChange={(event) => update(criteriaPatch(preparation, 'WES', 'reference', event.target.value))} />
            </Field>
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            {CODES.map((code) => (
              <Field key={code} label={`Matériel prévu — ${PORTANCE_METHODS[code].label}`}>
                <TrialEquipmentSelect
                  role={PORTANCE_METHODS[code].equipmentRole}
                  value={preparation.equipements_prevus[code]?.equipment_code || ''}
                  snapshot={preparation.equipements_prevus[code]?.equipment_snapshot || null}
                  interventionId={ready ? intervention : null}
                  placeholder="Parc, ou matériel extérieur ci-dessous"
                  onSelect={(candidate) => update({
                    ...preparation,
                    equipements_prevus: {
                      ...preparation.equipements_prevus,
                      [code]: candidate ? {
                        ...(preparation.equipements_prevus[code] || {}),
                        equipment_id: candidate.equipment_id,
                        equipment_code: candidate.code,
                        materiel: [candidate.code, candidate.label].filter(Boolean).join(' — '),
                        equipment_snapshot: {
                          equipment_id: candidate.equipment_id,
                          code: candidate.code,
                          label: candidate.label,
                          verdict: candidate.verdict,
                          metrology_situation: candidate.metrology_situation,
                          assessed_on: candidate.assessed_on,
                          valid_until: candidate.valid_until,
                        },
                      } : { exterieur: preparation.equipements_prevus[code]?.exterieur || '' },
                    },
                  })}
                />
                <Input
                  className="mt-1"
                  value={preparation.equipements_prevus[code]?.exterieur || ''}
                  placeholder="Matériel extérieur, hors parc"
                  onChange={(event) => update({
                    ...preparation,
                    equipements_prevus: {
                      ...preparation.equipements_prevus,
                      [code]: {
                        ...(preparation.equipements_prevus[code] || {}),
                        exterieur: event.target.value,
                      },
                    },
                  })}
                />
              </Field>
            ))}
          </div>
          <div className="flex items-center justify-between">
            <div className="text-[12px] font-semibold text-text">Zones de contrôle</div>
            <button
              type="button"
              className="text-[12px] font-semibold text-nge"
              onClick={() => update({ ...preparation, zones: [...preparation.zones, emptyPortanceZone(preparation.zones.length)] })}
            >
              + Zone
            </button>
          </div>
          {preparation.zones.map((zone, index) => (
            <div key={zone.id} className="grid gap-2 rounded-lg border border-border p-3 md:grid-cols-3">
              <Field label="Identification">
                <Input value={zone.identification} onChange={(event) => updateZone(index, { identification: event.target.value })} />
              </Field>
              <Field label="Méthode">
                <Select value={zone.methode} onChange={(event) => updateZone(index, { methode: event.target.value })}>
                  <option value="">Les trois, ou à préciser</option>
                  {CODES.map((code) => <option key={code} value={code}>{PORTANCE_METHODS[code].label}</option>)}
                </Select>
              </Field>
              <Field label="Plan associé">
                <Select
                  value={zone.plan_uid}
                  onChange={(event) => {
                    const plan = (plans || []).find((item) => String(item.uid) === event.target.value)
                    updateZone(index, { plan_uid: event.target.value, plan_reference: plan?.reference || zone.plan_reference })
                  }}
                >
                  <option value="">—</option>
                  {(plans || []).map((plan) => (
                    <option key={plan.uid} value={plan.uid}>{plan.reference || `Plan ${plan.uid}`}</option>
                  ))}
                </Select>
              </Field>
              <Field label="Partie d'ouvrage">
                <Input value={zone.partie_ouvrage} onChange={(event) => updateZone(index, { partie_ouvrage: event.target.value })} />
              </Field>
              <Field label="Couche">
                <Input value={zone.couche} onChange={(event) => updateZone(index, { couche: event.target.value })} />
              </Field>
              <Field label="Matériau">
                <Input value={zone.nature_materiau} onChange={(event) => updateZone(index, { nature_materiau: event.target.value })} />
              </Field>
              <Field label="Épaisseur">
                <Input value={zone.epaisseur} onChange={(event) => updateZone(index, { epaisseur: event.target.value })} />
              </Field>
              <Field label="Objectif de la zone">
                <Input value={zone.objectif} onChange={(event) => updateZone(index, { objectif: event.target.value })} />
              </Field>
              <Field label="EV2/EV1 max de la zone">
                <Input value={zone.rapport_ev2_ev1_max} onChange={(event) => updateZone(index, { rapport_ev2_ev1_max: event.target.value })} />
              </Field>
              <Field label="Fréquence">
                <Input value={zone.frequence} onChange={(event) => updateZone(index, { frequence: event.target.value })} />
              </Field>
              <Field label="Points prévus">
                <Input value={zone.nb_points_prevus} onChange={(event) => updateZone(index, { nb_points_prevus: event.target.value })} />
              </Field>
              <Field label="Référence documentaire">
                <Input value={zone.critere_reference} onChange={(event) => updateZone(index, { critere_reference: event.target.value })} />
              </Field>
              <Field label="Observations">
                <Input value={zone.observations} onChange={(event) => updateZone(index, { observations: event.target.value })} />
              </Field>
              <div className="md:col-span-3">
                <div className="mb-1 flex justify-between text-[12px]">
                  <span>Points prévisionnels</span>
                  <button
                    type="button"
                    className="font-semibold text-nge"
                    onClick={() => updateZone(index, {
                      points: [...zone.points, { id: `${zone.id}-${zone.points.length + 1}`, code: String(zone.points.length + 1), statut: 'previsionnel' }],
                    })}
                  >
                    + Point
                  </button>
                </div>
                {zone.points.map((point, pointIndex) => (
                  <div key={point.id} className="mb-1 grid grid-cols-[1fr_180px] gap-2">
                    <Input
                      value={point.code}
                      onChange={(event) => updateZone(index, {
                        points: zone.points.map((item, itemIndex) => (itemIndex === pointIndex ? { ...item, code: event.target.value } : item)),
                      })}
                    />
                    <Select
                      value={point.statut}
                      onChange={(event) => updateZone(index, {
                        points: zone.points.map((item, itemIndex) => (itemIndex === pointIndex ? { ...item, statut: event.target.value } : item)),
                      })}
                    >
                      {PORTANCE_POINT_STATUTS.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
                    </Select>
                  </div>
                ))}
              </div>
              <div className="md:col-span-3 text-right">
                <button
                  type="button"
                  className="text-[12px] font-semibold text-[#a32d2d]"
                  onClick={() => update({ ...preparation, zones: preparation.zones.filter((_, zoneIndex) => zoneIndex !== index) })}
                >
                  Retirer la zone
                </button>
              </div>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  )
}
