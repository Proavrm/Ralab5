import { useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import { TrialEquipmentSelect } from '@/components/essais/TrialEquipmentSelect'
import EquipmentMultiSelect, { OperatorCompetenceNote } from '@/components/essais/EquipmentMultiSelect'
import OperatorRoster from '@/components/terrain/OperatorRoster'
import { affairesApi, plansImplantationApi, qualiteApi } from '@/services/api'
import { competenceLines, evaluationContext } from '@/lib/equipmentSelection'
import { TERRAIN_FABRICATION_SITE_SELECT_OPTIONS, renderTerrainSelectOptionExtras } from '@/lib/terrainEssaiSelectOptions'
import { PLANS_TYPE } from '@/lib/documentDropCatalog'
import { hasPositionCode, togglePositionCode } from '@/lib/positionCodes'
import { sanitizePmtNumberFieldInput } from '@/lib/pmt/compute'
import { PMT_CRITERION_SOURCES, PMT_RECOMMANDATION } from '@/lib/terrainPreparation'
import InterventionCreneauField from '@/components/interventions/InterventionCreneauField'
import { formatInterventionCreneau, programmationOutside } from '@/lib/interventionCreneau'
import { equipmentRoleForMethod, quantityLabelForMethod } from '@/lib/preparationForm'

function Field({ label, children }) {
  return (
    <label className="flex flex-col gap-1 text-[12px] text-slate-500">
      <span>{label}</span>
      {children}
    </label>
  )
}

const FTP_DOCUMENT_TYPE = 'FTP'

function positiveId(value) {
  const parsed = Number.parseInt(String(value || ''), 10)
  return Number.isInteger(parsed) && parsed > 0 ? parsed : 0
}

function ftpLabel(document) {
  const version = String(document?.version || '').trim()
  if (version) return version
  const name = String(document?.stored_path || '').split('/').filter(Boolean).pop()
  return name || String(document?.comment || '').trim() || 'FTP'
}

function sourceOptions(current) {
  const known = PMT_CRITERION_SOURCES.some((item) => item.value === current)
  return (
    <>
      <option value="">À préciser</option>
      {current && !known ? <option value={current}>{current}</option> : null}
      {PMT_CRITERION_SOURCES.map((item) => (
        <option key={item.value} value={item.value}>{item.label}</option>
      ))}
    </>
  )
}

export default function FeuilleCreationModal({
  open,
  title,
  subtitle,
  context = {},
  form,
  onChange,
  onCancel,
  onConfirm,
  confirming = false,
  interventionId = '',
  demandeId = '',
  affaireId = '',
  mode = 'creation',
  locked = false,
  code = 'PMT',
  ecarts = [],
  motif = '',
  saveError = '',
  onMotifChange,
  onDismissEcarts,
}) {
  const queryClient = useQueryClient()
  const ftpInputRef = useRef(null)
  const planInputRef = useRef(null)
  const [ftpBusy, setFtpBusy] = useState(false)
  const [planBusy, setPlanBusy] = useState(false)
  const [documentError, setDocumentError] = useState('')
  const intervention = positiveId(interventionId)
  const demande = positiveId(demandeId)
  const affaire = positiveId(affaireId)
  const technical = String(code).toUpperCase() === 'PMT'
  const planQuery = affaire
    ? { affaire_id: affaire }
    : (demande ? { demande_id: demande } : (intervention ? { intervention_id: intervention } : null))
  const { data: plans = [] } = useQuery({
    queryKey: ['plans-implantation', 'affaire', affaire, demande, intervention, 'creation'],
    queryFn: () => plansImplantationApi.list(planQuery),
    enabled: open && technical && Boolean(planQuery),
  })
  const { data: ftpDocuments = [] } = useQuery({
    queryKey: ['affaire-documents', affaire, FTP_DOCUMENT_TYPE],
    queryFn: async () => {
      const payload = await affairesApi.listDocuments(affaire, { document_type: FTP_DOCUMENT_TYPE })
      return Array.isArray(payload?.documents) ? payload.documents : []
    },
    enabled: open && technical && Boolean(affaire),
  })
  const technicalSheet = String(code).toUpperCase() === 'PMT'
  const evaluation = evaluationContext({ dateEssai: form?.date_essai, datePrevue: form?.date_prevue })
  const identityRows = Array.isArray(form?.techniciens_prevus_identites) ? form.techniciens_prevus_identites : []
  const competenceEmails = identityRows.map((item) => item.email).filter(Boolean)
  const { data: competence } = useQuery({
    queryKey: ['competency-situation', 'PMT', evaluation.onDate, evaluation.evaluationScope, competenceEmails.join('|'), 'modal'],
    queryFn: () => qualiteApi.competencySituation.get({
      method: 'PMT',
      onDate: evaluation.onDate,
      evaluationScope: evaluation.evaluationScope,
      emails: competenceEmails,
    }),
    enabled: open && technicalSheet,
  })
  if (!open || !form) return null

  const methodCode = String(code || '').trim().toUpperCase()
  const equipmentRole = equipmentRoleForMethod(methodCode)
  const count = Number.parseInt(form.nb_points_prevus, 10)
  const belowRecommendation = technical && Number.isInteger(count) && count > 0 && count < 4
  const criteres = form.criteres || {}
  const slot = context.interventionSlot || {}
  const interventionPeriode = formatInterventionCreneau(slot)
  const contextLine = [
    context.affaire ? `Affaire ${context.affaire}` : '',
    context.demande ? `Demande ${context.demande}` : '',
    context.intervention ? `Intervention ${context.intervention}` : '',
    interventionPeriode ? `Période ${interventionPeriode}` : '',
  ].filter(Boolean).join(' · ')
  const outside = programmationOutside(form, slot)

  function patch(next) {
    onChange?.({ ...form, ...next })
  }

  function patchCriterion(key, next) {
    const numericKeys = new Set(['pmt_min_mm', 'pmt_moyenne_min_mm', 'seuil_pmt_mm', 'proportion_min_pct'])
    const sanitized = { ...next }
    Object.entries(sanitized).forEach(([field, fieldValue]) => {
      if (numericKeys.has(field)) sanitized[field] = sanitizePmtNumberFieldInput(fieldValue)
    })
    patch({ criteres: { ...criteres, [key]: { ...criteres[key], ...sanitized } } })
  }

  async function addFtp(file) {
    if (!file || !affaire || !demande || locked) return
    setFtpBusy(true)
    setDocumentError('')
    try {
      const stored = await affairesApi.uploadDocument(affaire, file, { documentType: FTP_DOCUMENT_TYPE })
      const registered = await affairesApi.registerDocument(affaire, {
        demande_id: demande,
        document_type: FTP_DOCUMENT_TYPE,
        stored_path: stored?.stored_path || '',
        version: stored?.version || file.name,
      })
      await queryClient.invalidateQueries({ queryKey: ['affaire-documents', affaire, FTP_DOCUMENT_TYPE] })
      patch({
        nature_revetement: ftpLabel(registered),
        ftp_stored_path: registered?.stored_path || stored?.stored_path || '',
      })
    } catch (error) {
      setDocumentError(error?.message || "Le dépôt de la FTP a échoué")
    } finally {
      setFtpBusy(false)
    }
  }

  async function addPlan(file) {
    if (!file || !affaire || !demande || locked) return
    setPlanBusy(true)
    setDocumentError('')
    try {
      const stored = await affairesApi.uploadDocument(affaire, file, { documentType: PLANS_TYPE })
      const created = await plansImplantationApi.create({
        scope: 'demande',
        demande_id: demande,
        titre: file.name || "Plan d'implantation",
        fond_plan: stored?.stored_path || '',
      })
      await queryClient.invalidateQueries({ queryKey: ['plans-implantation'] })
      patch({
        plan_uid: created?.uid ? String(created.uid) : '',
        plan_reference: created?.reference || '',
      })
    } catch (error) {
      setDocumentError(error?.message || "Le dépôt du plan a échoué")
    } finally {
      setPlanBusy(false)
    }
  }

  const selectedFtp = ftpDocuments.find((item) => item.stored_path && item.stored_path === form.ftp_stored_path)
  const ftpValue = selectedFtp?.stored_path || ''
  const legacyProduct = !ftpValue && String(form.nature_revetement || '').trim()
  const canAttachDocuments = Boolean(affaire && demande) && !locked

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-slate-900/40 px-4 py-8">
      <div className="w-full max-w-3xl rounded-xl bg-white shadow-xl" role="dialog" aria-modal="true" aria-labelledby="feuille-creation-title">
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 px-5 py-4">
          <div>
            <h2 id="feuille-creation-title" className="text-[16px] font-semibold text-[#1d4e89]">{title}</h2>
            {subtitle ? <p className="mt-0.5 text-[12px] text-slate-500">{subtitle}</p> : null}
          </div>
          <button type="button" className="text-slate-400" onClick={onCancel} aria-label="Fermer">×</button>
        </div>

        <div className="flex flex-col gap-5 px-5 py-4">
          {(context.chantier || contextLine) ? (
            <div className="rounded-lg bg-slate-50 px-4 py-3 text-[13px]">
              {context.chantier ? <div className="font-semibold text-[#1d4e89]">{context.chantier}</div> : null}
              {contextLine ? <div className="mt-1 text-slate-600">{contextLine}</div> : null}
              {outside ? <div className="mt-1 text-[12px] text-amber-700">{outside}</div> : null}
            </div>
          ) : null}
          {locked ? (
            <p className="text-[12px] text-slate-500">Cette fiche est verrouillée. La préparation se consulte, elle ne s'enregistre pas.</p>
          ) : null}

          <section>
            <h3 className="mb-3 text-[14px] font-semibold text-[#1d4e89]">Organisation de l'essai</h3>
            <div className="grid gap-3 md:grid-cols-2">
              <div className="md:col-span-2">
                <Field label="Programmation prévue">
                  <InterventionCreneauField
                    showLabels
                    value={{
                      date_intervention: form.date_prevue,
                      date_fin: form.date_fin_prevue,
                      plusieurs_jours: form.plusieurs_jours,
                      heure_debut: form.heure_debut,
                      heure_fin: form.heure_fin,
                    }}
                    onChange={(next) => patch({
                      date_prevue: next.date_intervention,
                      date_fin_prevue: next.date_fin,
                      plusieurs_jours: next.plusieurs_jours,
                      heure_debut: next.heure_debut,
                      heure_fin: next.heure_fin,
                    })}
                  />
                </Field>
              </div>
              <Field label={quantityLabelForMethod(methodCode)}>
                <Input
                  value={form.nb_points_prevus}
                  placeholder={technical ? 'Nombre de mesures' : 'Si connu'}
                  disabled={Boolean(form.quantity_locked)}
                  onChange={(event) => patch({ nb_points_prevus: event.target.value.replace(/[^\d]/g, '') })}
                />
              </Field>
              <Field label="Techniciens prévus">
                <OperatorRoster
                  names={Array.isArray(form.techniciens_prevus) ? form.techniciens_prevus : []}
                  identities={form.techniciens_prevus_identites}
                  disabled={locked}
                  onChange={(identities) => patch({
                    techniciens_prevus: identities.map((item) => item.display_name).filter(Boolean),
                    technicien_prevu: identities.map((item) => item.display_name).filter(Boolean).join(', '),
                    techniciens_prevus_identites: identities,
                  })}
                />
                {technical ? <OperatorCompetenceNote lines={competenceLines(competence, identityRows)} /> : null}
              </Field>
              <Field label="Matériel prévu">
                {technical ? (
                  <EquipmentMultiSelect
                    role="macrotexture"
                    value={form.equipement_prevu || null}
                    interventionId={intervention || null}
                    demandeId={demande || null}
                    onDate={evaluation.onDate}
                    evaluationScope={evaluation.evaluationScope}
                    disabled={locked}
                    placeholder="Ajouter un kit ou un matériel du parc"
                    onChange={(next) => patch({ equipement_prevu: next || { exterieur: form.equipement_prevu?.exterieur || '' } })}
                  />
                ) : equipmentRole ? (
                  <TrialEquipmentSelect
                    role={equipmentRole}
                    value={form.equipement_prevu?.equipment_code || ''}
                    snapshot={form.equipement_prevu?.equipment_snapshot || null}
                    interventionId={intervention || null}
                    demandeId={demande || null}
                    placeholder="Sélectionner dans le parc"
                    onSelect={(candidate) => patch({
                      equipement_prevu: candidate ? {
                        equipment_id: candidate.equipment_id,
                        equipment_code: candidate.code,
                        materiel: [candidate.code, candidate.label].filter(Boolean).join(' — '),
                        exterieur: form.equipement_prevu?.exterieur || '',
                        equipment_snapshot: candidate.snapshot || {
                          equipment_id: candidate.equipment_id,
                          code: candidate.code,
                          label: candidate.label,
                          verdict: candidate.verdict,
                          metrology_situation: candidate.metrology_situation,
                          assessed_on: candidate.assessed_on,
                          valid_until: candidate.valid_until,
                        },
                      } : { exterieur: form.equipement_prevu?.exterieur || '' },
                    })}
                  />
                ) : (
                  <Input
                    value={form.equipement_prevu?.materiel || ''}
                    placeholder="À préciser"
                    onChange={(event) => patch({
                      equipement_prevu: event.target.value ? { materiel: event.target.value } : null,
                    })}
                  />
                )}
              </Field>
              <div className="md:col-span-2">
                <Field label="Instructions particulières">
                  <textarea
                    className="min-h-[72px] w-full rounded-lg border border-slate-200 px-3 py-2 text-[13px]"
                    value={form.instructions}
                    placeholder="Informations utiles au technicien..."
                    onChange={(event) => patch({ instructions: event.target.value })}
                  />
                </Field>
              </div>
            </div>
            {technical ? (
              <p className="mt-2 text-[12px] leading-5 text-slate-500">
                Ce nombre crée des lignes prévisionnelles sur cette feuille. Il ne crée pas d'autres feuilles.
                {belowRecommendation ? ` ${PMT_RECOMMANDATION.texte} Cette recommandation n'empêche pas la création.` : ''}
              </p>
            ) : null}
            {form.quantity_locked ? (
              <p className="mt-2 text-[12px] leading-5 text-slate-500">Ce total reprend les zones déjà préparées. Leur détail n'est pas recopié ici.</p>
            ) : null}
          </section>

          {technical ? <section>
            <h3 className="mb-3 text-[14px] font-semibold text-[#1d4e89]">Informations techniques connues</h3>
            <div className="grid gap-3 md:grid-cols-2">
              <Field label="Zone / Section">
                <Input value={form.identification} placeholder="À préciser" onChange={(event) => patch({ identification: event.target.value })} />
              </Field>
              <Field label="Couche">
                <Input value={form.couche} placeholder="À préciser" onChange={(event) => patch({ couche: event.target.value })} />
              </Field>
              <Field label="Lieu de fabrication">
                <Select value={form.lieu_fabrication || ''} onChange={(event) => patch({ lieu_fabrication: event.target.value })}>
                  <option value="">Sélectionner une centrale</option>
                  {renderTerrainSelectOptionExtras(TERRAIN_FABRICATION_SITE_SELECT_OPTIONS, form.lieu_fabrication)}
                </Select>
              </Field>
              <Field label="Numéro de formule">
                <Input
                  value={form.reference_formulation || ''}
                  placeholder="Référence formulation"
                  onChange={(event) => patch({ reference_formulation: event.target.value })}
                />
              </Field>
              <div className="md:col-span-2">
                <span className="mb-1 block text-[12px] text-slate-500">Produit contrôlé / FTP</span>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <Select
                    className="min-w-0 flex-1"
                    value={ftpValue}
                    onChange={(event) => {
                      const document = ftpDocuments.find((item) => item.stored_path === event.target.value)
                      patch({
                        ftp_stored_path: document?.stored_path || '',
                        nature_revetement: document ? ftpLabel(document) : '',
                      })
                    }}
                  >
                    <option value="">{legacyProduct || 'Sélectionner une FTP existante'}</option>
                    {ftpValue && !selectedFtp ? (
                      <option value={ftpValue}>{form.nature_revetement || 'FTP sélectionnée'}</option>
                    ) : null}
                    {ftpDocuments.map((document) => (
                      <option key={document.uid || document.stored_path} value={document.stored_path}>
                        {ftpLabel(document)}
                      </option>
                    ))}
                  </Select>
                  <button
                    type="button"
                    className="inline-flex shrink-0 items-center justify-center rounded-full border border-[#bfdbfe] px-3 py-1.5 text-[13px] font-medium text-[#1d4e89] disabled:opacity-50"
                    disabled={!canAttachDocuments || ftpBusy}
                    onClick={() => ftpInputRef.current?.click()}
                  >
                    {ftpBusy ? 'Dépôt…' : 'Ajouter une FTP'}
                  </button>
                  <input
                    ref={ftpInputRef}
                    type="file"
                    className="hidden"
                    onChange={(event) => {
                      const file = event.target.files?.[0]
                      event.target.value = ''
                      addFtp(file)
                    }}
                  />
                </div>
              </div>
              <div className="md:col-span-2">
                <span className="mb-1 block text-[12px] text-slate-500">Plan d'implantation</span>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <Select
                    className="min-w-0 flex-1"
                    value={form.plan_uid || ''}
                    onChange={(event) => {
                      const plan = (plans || []).find((item) => String(item.uid) === event.target.value)
                      patch({ plan_uid: event.target.value, plan_reference: plan?.reference || '' })
                    }}
                  >
                    <option value="">Sélectionner un plan existant</option>
                    {form.plan_uid && !(plans || []).some((plan) => String(plan.uid) === String(form.plan_uid)) ? (
                      <option value={form.plan_uid}>{form.plan_reference || `Plan ${form.plan_uid}`}</option>
                    ) : null}
                    {(plans || []).map((plan) => (
                      <option key={plan.uid} value={plan.uid}>{plan.reference || plan.titre || `Plan ${plan.uid}`}</option>
                    ))}
                  </Select>
                  <button
                    type="button"
                    className="inline-flex shrink-0 items-center justify-center rounded-full border border-[#bfdbfe] px-3 py-1.5 text-[13px] font-medium text-[#1d4e89] disabled:opacity-50"
                    disabled={!canAttachDocuments || planBusy}
                    onClick={() => planInputRef.current?.click()}
                  >
                    {planBusy ? 'Dépôt…' : 'Ajouter un plan'}
                  </button>
                  <input
                    ref={planInputRef}
                    type="file"
                    accept=".pdf,.png,.jpg,.jpeg,.webp,.tif,.tiff"
                    className="hidden"
                    onChange={(event) => {
                      const file = event.target.files?.[0]
                      event.target.value = ''
                      addPlan(file)
                    }}
                  />
                </div>
              </div>
              <Field label="Objectif PMT (mm)">
                <span className="flex gap-2">
                  <input
                    type="checkbox"
                    checked={Boolean(criteres.individuel.actif)}
                    disabled={locked}
                    onChange={(event) => patchCriterion('individuel', { actif: event.target.checked })}
                    aria-label="Activer le seuil individuel"
                  />
                  <Input
                    value={criteres.individuel.pmt_min_mm}
                    placeholder="Si connu"
                    onChange={(event) => patchCriterion('individuel', { pmt_min_mm: event.target.value })}
                  />
                </span>
              </Field>
              <Field label="Source de l'exigence">
                <Select value={criteres.individuel.source} onChange={(event) => patchCriterion('individuel', { source: event.target.value })}>
                  {sourceOptions(criteres.individuel.source)}
                </Select>
              </Field>
            </div>
            {form.seuil_historique && String(criteres.individuel.pmt_min_mm || '').trim() !== String(form.seuil_historique).trim() ? (
              <p className="mt-2 text-[12px] text-amber-800">Seuil historique conservé : {form.seuil_historique} mm. Il n'est pas évalué et il n'est pas supprimé.</p>
            ) : null}
            {documentError ? <p className="mt-2 text-[12px] text-red-700">{documentError}</p> : null}
            {!canAttachDocuments && !locked ? (
              <p className="mt-2 text-[12px] text-slate-500">Le dépôt d'une FTP ou d'un plan exige l'affaire et la demande déjà enregistrées.</p>
            ) : null}

            <details className="mt-3 rounded-lg border border-slate-200 px-3 py-2">
              <summary className="cursor-pointer text-[12px] font-semibold text-slate-600">Paramètres complémentaires</summary>
              <div className="mt-3 grid gap-3 md:grid-cols-2">
                <Field label="Type d'enrobé">
                  <Input value={form.type_enrobe} onChange={(event) => patch({ type_enrobe: event.target.value })} />
                </Field>
                <Field label="Date de mise en œuvre">
                  <Input
                    type={/^\d{4}-\d{2}-\d{2}$/.test(String(form.date_mise_en_oeuvre || '')) || !form.date_mise_en_oeuvre ? 'date' : 'text'}
                    value={form.date_mise_en_oeuvre}
                    onChange={(event) => patch({ date_mise_en_oeuvre: event.target.value })}
                  />
                </Field>
                <Field label="Profils prévus">
                  <Input value={form.profils_prevus} onChange={(event) => patch({ profils_prevus: event.target.value })} />
                </Field>
                <Field label="Positions prévues">
                  <span className="flex gap-3 py-2 text-[13px] text-slate-700">
                    {['G', 'A', 'D'].map((code) => (
                      <label key={code} className="inline-flex items-center gap-1">
                        <input
                          type="checkbox"
                          checked={hasPositionCode(form.positions_prevues, code)}
                          onChange={() => patch({ positions_prevues: togglePositionCode(form.positions_prevues, code) })}
                        />
                        {code}
                      </label>
                    ))}
                  </span>
                </Field>
                <Field label="Référence de l'exigence individuelle">
                  <Input value={criteres.individuel.reference} onChange={(event) => patchCriterion('individuel', { reference: event.target.value })} />
                </Field>
                <Field label="PMT moyenne minimale">
                  <span className="flex gap-2">
                    <input type="checkbox" checked={criteres.moyenne.actif} onChange={(event) => patchCriterion('moyenne', { actif: event.target.checked })} />
                    <Input value={criteres.moyenne.pmt_moyenne_min_mm} onChange={(event) => patchCriterion('moyenne', { pmt_moyenne_min_mm: event.target.value })} />
                  </span>
                </Field>
                <Field label="Source du critère sur la moyenne">
                  <Select value={criteres.moyenne.source} onChange={(event) => patchCriterion('moyenne', { source: event.target.value })}>
                    {sourceOptions(criteres.moyenne.source)}
                  </Select>
                </Field>
                <Field label="Référence du critère sur la moyenne">
                  <Input value={criteres.moyenne.reference} onChange={(event) => patchCriterion('moyenne', { reference: event.target.value })} />
                </Field>
                <Field label="Seuil statistique (mm)">
                  <span className="flex gap-2">
                    <input type="checkbox" checked={criteres.statistique.actif} onChange={(event) => patchCriterion('statistique', { actif: event.target.checked })} />
                    <Input value={criteres.statistique.seuil_pmt_mm} onChange={(event) => patchCriterion('statistique', { seuil_pmt_mm: event.target.value })} />
                  </span>
                </Field>
                <Field label="Proportion minimale (%)">
                  <Input value={criteres.statistique.proportion_min_pct} onChange={(event) => patchCriterion('statistique', { proportion_min_pct: event.target.value })} />
                </Field>
                <Field label="Source du critère statistique">
                  <Select value={criteres.statistique.source} onChange={(event) => patchCriterion('statistique', { source: event.target.value })}>
                    {sourceOptions(criteres.statistique.source)}
                  </Select>
                </Field>
                <Field label="Référence du critère statistique">
                  <Input value={criteres.statistique.reference} onChange={(event) => patchCriterion('statistique', { reference: event.target.value })} />
                </Field>
              </div>
            </details>
          </section> : null}
        </div>

        {saveError ? (
          <p className="mx-5 mb-3 text-[13px] text-red-700">{saveError}</p>
        ) : null}
        {ecarts.length ? (
          <div className="mx-5 mb-3 rounded-lg bg-amber-50 px-4 py-3 text-[13px] text-slate-700">
            <p>Cette programmation crée un écart de dates.</p>
            <ul className="mt-2 flex flex-col gap-1">
              {ecarts.map((item) => (
                <li key={`${item.chrono}-${item.message}`}>{item.message}</li>
              ))}
            </ul>
            <label className="mt-3 flex flex-col gap-1 text-[12px] text-slate-500">
              Motif
              <Input value={motif} onChange={(event) => onMotifChange?.(event.target.value)} />
            </label>
          </div>
        ) : null}

        <div className="flex justify-end gap-2 border-t border-slate-200 px-5 py-3">
          <Button variant="secondary" onClick={onCancel} disabled={confirming}>Annuler</Button>
          {ecarts.length ? (
            <Button variant="secondary" onClick={onDismissEcarts} disabled={confirming}>Corriger les dates</Button>
          ) : null}
          <Button variant="primary" onClick={onConfirm} disabled={confirming || locked || (ecarts.length > 0 && !String(motif || '').trim())}>
            {confirming ? 'Enregistrement…' : (ecarts.length ? 'Confirmer avec le motif' : (mode === 'modification' ? 'Enregistrer la préparation' : 'Créer la feuille'))}
          </Button>
        </div>
      </div>
    </div>
  )
}

