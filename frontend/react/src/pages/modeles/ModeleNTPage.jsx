import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import { api, demandesApi, interventionsApi, interventionCampaignsApi, passationsApi } from '@/services/api'
import { formatDate } from '@/lib/utils'
import { resolveReturnTo } from '@/lib/detailNavigation'
import { buildG3NotesTechniquesPath, buildModeleNTDocument } from '@/lib/modeleNTContent'
import {
  buildNoteTechniqueCreatePayload,
  buildNoteTechniqueLifecyclePayload,
  findNoteTechniqueIntervention,
  NOTE_TECHNIQUE_STATUTS,
  toDateInputValue,
} from '@/lib/noteTechniqueIntervention'

function MetaChip({ label, value }) {
  if (!value) return null
  return (
    <span className="inline-flex items-center rounded-full border border-[#dbe1ea] bg-[#f8fafc] px-2.5 py-1 text-[11px] font-semibold text-[#475569]">
      <span className="text-[#8a95a8] mr-1">{label}</span>
      {value}
    </span>
  )
}

function NtSection({ section }) {
  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-[15px] font-black uppercase tracking-[.08em] text-[#003170] border-b border-[#dbe1ea] pb-2">
        {section.title}
      </h2>
      {(section.paragraphs || []).map((paragraph) => (
        <p key={paragraph.slice(0, 48)} className="text-[14px] leading-7 text-[#1f2937] whitespace-pre-wrap">
          {paragraph}
        </p>
      ))}
      {section.bullets?.length ? (
        <ul className="list-disc pl-5 flex flex-col gap-1.5">
          {section.bullets.map((item) => (
            <li key={item} className="text-[13px] leading-6 text-[#334155]">{item}</li>
          ))}
        </ul>
      ) : null}
    </section>
  )
}

function NtLifecyclePanel({
  lifecycle,
  onChange,
  onSave,
  saving,
  saveError,
  saveInfo,
}) {
  return (
    <section className="rounded-[16px] border border-[#dbe1ea] bg-white p-4">
      <div className="text-[11px] font-black uppercase tracking-[.1em] text-[#8a95a8]">Suivi & dates</div>
      <div className="mt-3 grid grid-cols-1 gap-3">
        <label className="flex flex-col gap-1">
          <span className="text-[10px] font-bold uppercase tracking-[.06em] text-[#8a95a8]">Date début</span>
          <Input
            type="date"
            value={lifecycle.dateDebut}
            onChange={(event) => onChange('dateDebut', event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-[10px] font-bold uppercase tracking-[.06em] text-[#8a95a8]">Statut</span>
          <Select
            value={lifecycle.statut}
            onChange={(event) => onChange('statut', event.target.value)}
            className="w-full"
          >
            {NOTE_TECHNIQUE_STATUTS.map((value) => (
              <option key={value} value={value}>{value}</option>
            ))}
          </Select>
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-[10px] font-bold uppercase tracking-[.06em] text-[#8a95a8]">Date fin</span>
          <Input
            type="date"
            value={lifecycle.dateFin}
            onChange={(event) => onChange('dateFin', event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-[10px] font-bold uppercase tracking-[.06em] text-[#8a95a8]">Date envoi</span>
          <Input
            type="date"
            value={lifecycle.dateEnvoi}
            onChange={(event) => onChange('dateEnvoi', event.target.value)}
          />
        </label>
      </div>
      {saveError ? (
        <p className="mt-3 text-[12px] text-[#a32d2d]">{saveError}</p>
      ) : null}
      {saveInfo ? (
        <p className="mt-3 text-[12px] text-[#0f6e56]">{saveInfo}</p>
      ) : null}
      <div className="mt-3">
        <Button size="sm" variant="primary" onClick={onSave} disabled={saving}>
          {saving ? 'Enregistrement…' : 'Enregistrer le suivi'}
        </Button>
      </div>
    </section>
  )
}

export default function ModeleNTPage() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [searchParams] = useSearchParams()
  const demandeIdParam = String(searchParams.get('demande_id') || '').trim()
  const demandeRefParam = String(searchParams.get('demande_ref') || '').trim()
  const interventionId = String(searchParams.get('intervention_id') || '').trim()
  const campaignId = String(searchParams.get('campaign_id') || '').trim()
  const returnTo = resolveReturnTo(searchParams.get('return_to'), '/g3/notes-techniques')
  const [createError, setCreateError] = useState('')
  const [creating, setCreating] = useState(false)
  const [lifecycle, setLifecycle] = useState({
    dateDebut: '',
    statut: 'Planifiée',
    dateFin: '',
    dateEnvoi: '',
  })
  const [savingLifecycle, setSavingLifecycle] = useState(false)
  const [lifecycleError, setLifecycleError] = useState('')
  const [lifecycleInfo, setLifecycleInfo] = useState('')

  const { data: demandeByRef } = useQuery({
    queryKey: ['demande-by-ref', demandeRefParam],
    queryFn: async () => {
      const rows = await demandesApi.list({ search: demandeRefParam, limit: 1 })
      return Array.isArray(rows) ? rows[0] : null
    },
    enabled: !demandeIdParam && Boolean(demandeRefParam),
  })

  const resolvedDemandeId = demandeIdParam
    || String(demandeByRef?.uid || demandeByRef?.id || '').trim()

  const { data: intervention } = useQuery({
    queryKey: ['modele-nt-intervention', interventionId],
    queryFn: () => interventionsApi.get(interventionId),
    enabled: Boolean(interventionId),
  })

  const interventionDemandeId = String(intervention?.demande_id || '').trim()
  const activeDemandeId = resolvedDemandeId || interventionDemandeId

  const { data: nav, isLoading: navLoading, error: navError } = useQuery({
    queryKey: ['demande-nav', activeDemandeId],
    queryFn: () => api.get(`/demandes_rst/${activeDemandeId}/navigation`),
    enabled: Boolean(activeDemandeId),
  })

  const passationUid = nav?.passation_uid || null

  const { data: passation } = useQuery({
    queryKey: ['modele-nt-passation', passationUid],
    queryFn: () => passationsApi.get(passationUid),
    enabled: Boolean(passationUid),
  })

  const resolvedCampaignId = campaignId
    || String(intervention?.campagne_id || intervention?.campaign_id || '').trim()

  const { data: campaign } = useQuery({
    queryKey: ['modele-nt-campaign', resolvedCampaignId],
    queryFn: () => interventionCampaignsApi.get(resolvedCampaignId),
    enabled: Boolean(resolvedCampaignId),
  })

  const noteTechnique = useMemo(
    () => findNoteTechniqueIntervention({
      campaigns: nav?.campagnes || [],
      interventions: nav?.interventions || [],
    }),
    [nav],
  )

  const activeInterventionId = interventionId || String(noteTechnique?.uid || '')

  const { data: activeIntervention } = useQuery({
    queryKey: ['modele-nt-active-intervention', activeInterventionId],
    queryFn: () => interventionsApi.get(activeInterventionId),
    enabled: Boolean(activeInterventionId),
  })

  const lifecycleSource = activeIntervention || intervention || noteTechnique

  useEffect(() => {
    if (!lifecycleSource?.uid) return
    setLifecycle({
      dateDebut: toDateInputValue(lifecycleSource.date_intervention),
      statut: lifecycleSource.statut || 'Planifiée',
      dateFin: toDateInputValue(lifecycleSource.date_fin),
      dateEnvoi: toDateInputValue(lifecycleSource.date_envoi),
    })
  }, [
    lifecycleSource?.uid,
    lifecycleSource?.date_intervention,
    lifecycleSource?.statut,
    lifecycleSource?.date_fin,
    lifecycleSource?.date_envoi,
  ])

  const document = useMemo(() => buildModeleNTDocument({
    nav,
    passation,
    intervention: lifecycleSource,
    campaign,
  }), [nav, passation, lifecycleSource, campaign])

  const loading = (Boolean(activeDemandeId) && navLoading)
    || (Boolean(interventionId) && !intervention && !navError)
    || (Boolean(demandeRefParam) && !demandeIdParam && !demandeByRef && !navError)
  const missingContext = !activeDemandeId

  async function handleSaveLifecycle() {
    if (!activeInterventionId) return
    setLifecycleError('')
    setLifecycleInfo('')
    setSavingLifecycle(true)
    try {
      await interventionsApi.update(activeInterventionId, buildNoteTechniqueLifecyclePayload(lifecycle))
      await qc.invalidateQueries({ queryKey: ['modele-nt-active-intervention', activeInterventionId] })
      await qc.invalidateQueries({ queryKey: ['modele-nt-intervention', interventionId] })
      await qc.invalidateQueries({ queryKey: ['demande-nav', activeDemandeId] })
      await qc.invalidateQueries({ queryKey: ['notes-techniques'] })
      await qc.invalidateQueries({ queryKey: ['preparation-planning', activeDemandeId] })
      setLifecycleInfo('Suivi enregistré')
    } catch (error) {
      setLifecycleError(error.message || 'Erreur lors de l\'enregistrement')
    } finally {
      setSavingLifecycle(false)
    }
  }

  function handleLifecycleChange(field, value) {
    setLifecycle((current) => ({ ...current, [field]: value }))
    setLifecycleInfo('')
  }

  async function handleCreateNoteTechnique() {
    if (!activeDemandeId || noteTechnique?.uid) return
    setCreateError('')
    setCreating(true)
    try {
      const demande = nav?.demande || {}
      const preparation = nav?.preparation || {}
      const created = await interventionsApi.create(buildNoteTechniqueCreatePayload({
        demandeUid: activeDemandeId,
        preparation,
        demande,
      }))
      await qc.invalidateQueries({ queryKey: ['demande-nav', activeDemandeId] })
      await qc.invalidateQueries({ queryKey: ['preparation-planning', activeDemandeId] })
      await qc.invalidateQueries({ queryKey: ['notes-techniques'] })
      navigate(buildG3NotesTechniquesPath({
        demandeUid: activeDemandeId,
        interventionUid: created.uid,
        returnTo,
      }), { replace: true })
    } catch (error) {
      setCreateError(error.message || 'Erreur lors de la création de la note technique')
    } finally {
      setCreating(false)
    }
  }

  return (
    <div
      className="flex flex-col h-full -m-6 overflow-y-auto"
      style={{ background: 'linear-gradient(180deg, #f8fafc 0%, #f3f6fb 42%, #eef3fa 100%)' }}
    >
      <div className="sticky top-0 z-10 border-b border-[#dbe1ea] bg-white/95 backdrop-blur px-6 py-3 flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => navigate(returnTo)}
          className="px-3 py-2 rounded-xl text-[#69758a] text-[13px] font-bold hover:bg-[#f3f6fb]"
        >
          ← Retour
        </button>
        <div className="flex-1 min-w-[220px]">
          <div className="text-[10px] font-black uppercase tracking-[.12em] text-[#8a95a8]">G3 · Notes techniques</div>
          <div className="text-[15px] font-black text-[#003170]">
            {document?.meta?.intervention || noteTechnique?.reference || 'NOTE TECHNIQUE SYNTHÉTIQUE'}
          </div>
        </div>
        <span className="inline-flex items-center rounded-full border border-[#f6d365] bg-[#fff6cf] px-2.5 py-1 text-[11px] font-bold text-[#8A6410]">
          Mockup — édition définitive lundi
        </span>
        {!noteTechnique && activeDemandeId ? (
          <Button size="sm" onClick={handleCreateNoteTechnique} disabled={creating}>
            {creating ? 'Création…' : 'Créer note technique'}
          </Button>
        ) : null}
        <Button size="sm" variant="secondary" disabled title="Disponible après validation du modèle">
          Imprimer
        </Button>
      </div>

      <div className="mx-auto w-full max-w-[1180px] px-6 py-6 grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_300px] gap-5">
        <div className="flex flex-col gap-5">
          {missingContext ? (
            <div className="rounded-[18px] border border-[#f2c6c6] bg-[#fcebeb] px-5 py-4 text-[13px] text-[#a32d2d]">
              Indiquez une demande depuis l&apos;espace G3 (<code className="font-mono">demande_id</code> ou référence).
            </div>
          ) : null}

          {createError ? (
            <div className="rounded-[18px] border border-[#f2c6c6] bg-[#fcebeb] px-5 py-4 text-[13px] text-[#a32d2d]">
              {createError}
            </div>
          ) : null}

          {loading ? (
            <div className="rounded-[18px] border border-[#dbe1ea] bg-white px-5 py-8 text-center text-[13px] text-[#69758a]">
              Chargement du dossier…
            </div>
          ) : null}

          {navError ? (
            <div className="rounded-[18px] border border-[#f2c6c6] bg-[#fcebeb] px-5 py-4 text-[13px] text-[#a32d2d]">
              {navError.message || 'Erreur de chargement du dossier'}
            </div>
          ) : null}

          {!loading && !missingContext && !noteTechnique && !creating ? (
            <div className="rounded-[18px] border border-[#dbe1ea] bg-white px-5 py-5 text-[13px] text-[#475569]">
              Aucune note technique pour cette demande. Utilisez « Créer note technique » pour générer la référence
              (ex. 2026-RA-NT0001). Elle apparaîtra ensuite sur le planning de préparation.
            </div>
          ) : null}

          {!loading && !missingContext && document && (noteTechnique || intervention) ? (
            <article className="overflow-hidden rounded-[18px] border border-[#dbe1ea] bg-white shadow-[0_6px_22px_rgba(0,49,112,0.06)]">
              <header
                className="border-b border-[#e5e9f0] px-6 py-5"
                style={{ background: 'linear-gradient(90deg, #f8fafc 0%, #f8fafc 78%, #fff6cf 100%)' }}
              >
                <div className="text-[11px] font-black uppercase tracking-[.14em] text-[#003170]">
                  Note technique synthétique
                </div>
                <h1 className="mt-2 text-[22px] font-black leading-tight text-[#003170]">
                  {document.title}
                </h1>
                <p className="mt-2 text-[14px] font-semibold text-[#475569]">{document.subtitle}</p>
                <div className="mt-4 flex flex-wrap gap-2">
                  <MetaChip label="Affaire" value={document.meta.affaire} />
                  <MetaChip label="Demande" value={document.meta.demande} />
                  <MetaChip label="Passation" value={document.meta.passation} />
                  <MetaChip label="Réf. NT" value={document.meta.intervention} />
                  <MetaChip label="Début" value={formatDate(document.meta.dateDebut)} />
                  <MetaChip label="Statut" value={document.meta.statut} />
                  <MetaChip label="Fin" value={formatDate(document.meta.dateFin)} />
                  <MetaChip label="Envoi" value={formatDate(document.meta.dateEnvoi)} />
                  {document.meta.comparisonGroup ? (
                    <MetaChip label="Comparaison" value={document.meta.comparisonGroup} />
                  ) : null}
                </div>
              </header>

              <div className="px-6 py-6 flex flex-col gap-8">
                {document.sections.map((section) => (
                  <NtSection key={section.id} section={section} />
                ))}
              </div>
            </article>
          ) : null}
        </div>

        <aside className="flex flex-col gap-4">
          {activeInterventionId && (noteTechnique || intervention || activeIntervention) ? (
            <NtLifecyclePanel
              lifecycle={lifecycle}
              onChange={handleLifecycleChange}
              onSave={handleSaveLifecycle}
              saving={savingLifecycle}
              saveError={lifecycleError}
              saveInfo={lifecycleInfo}
            />
          ) : null}

          <section className="rounded-[16px] border border-[#dbe1ea] bg-white p-4">
            <div className="text-[11px] font-black uppercase tracking-[.1em] text-[#8a95a8]">Sources dossier</div>
            <div className="mt-3 flex flex-col gap-2">
              {(document?.sources || []).map((item) => (
                <div key={item.label} className="rounded-lg border border-[#eef2f7] bg-[#f8fafc] px-3 py-2">
                  <div className="text-[10px] font-bold uppercase tracking-[.06em] text-[#8a95a8]">{item.label}</div>
                  <div className="text-[12px] font-semibold text-[#003170]">{item.value}</div>
                </div>
              ))}
            </div>
          </section>

          {document?.meta?.responsables ? (
            <section className="rounded-[16px] border border-[#dbe1ea] bg-white p-4">
              <div className="text-[11px] font-black uppercase tracking-[.1em] text-[#8a95a8]">Responsables</div>
              <dl className="mt-3 flex flex-col gap-2 text-[12px]">
                {Object.entries(document.meta.responsables).map(([key, value]) => (
                  value ? (
                    <div key={key} className="flex flex-col gap-0.5">
                      <dt className="text-[10px] font-bold uppercase tracking-[.06em] text-[#8a95a8]">{key}</dt>
                      <dd className="text-[#334155]">{value}</dd>
                    </div>
                  ) : null
                ))}
              </dl>
            </section>
          ) : null}

          {document?.campaigns?.length ? (
            <section className="rounded-[16px] border border-[#dbe1ea] bg-white p-4">
              <div className="text-[11px] font-black uppercase tracking-[.1em] text-[#8a95a8]">Campagnes lues</div>
              <div className="mt-3 flex flex-col gap-2">
                {document.campaigns.map((item) => (
                  <div key={item.uid} className="rounded-lg border border-[#eef2f7] px-3 py-2">
                    <div className="text-[12px] font-bold text-[#003170]">{item.reference || item.code}</div>
                    <div className="text-[11px] text-[#69758a]">{item.label}</div>
                    {item.zone_type ? (
                      <div className="text-[10px] font-semibold text-[#1d9e75] mt-1">{item.zone_type}</div>
                    ) : null}
                  </div>
                ))}
              </div>
            </section>
          ) : null}

          <section className="rounded-[16px] border border-[#dbe1ea] bg-[#fff6cf] p-4 text-[12px] leading-6 text-[#8A6410]">
            Rédaction G3 — le planning affiche la note technique comme repère sur toutes les campagnes,
            sans permettre l&apos;édition du document depuis le planning.
          </section>
        </aside>
      </div>
    </div>
  )
}
