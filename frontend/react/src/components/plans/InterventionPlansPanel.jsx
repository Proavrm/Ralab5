import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { ChevronDown } from 'lucide-react'
import Button from '@/components/ui/Button'
import { SectionCard } from '@/components/layout/FicheLayout'
import PlanImagesConsultSection from '@/components/plans/PlanImagesConsultSection'
import { buildPathWithReturnTo, navigateWithReturnTo } from '@/lib/detailNavigation'
import { buildImplantationAtelierPath } from '@/lib/implantation/atelierNavigation'
import { plansImplantationApi } from '@/services/api'
import {
    associateInterventionRepresentation,
    dissociateInterventionRepresentation,
    listInterventionRepresentations,
    listPublications,
} from '@/services/implantationApi'
import { publicationOptionLabel } from '@/lib/implantation/publicationLabel'

function buildPlanCreatePath({
    interventionId,
    demandeId,
    campagneId,
    interventionReference,
    demandeReference,
    campagneReference,
}) {
    const params = new URLSearchParams({
        scope: 'intervention',
        intervention_id: String(interventionId),
        demande_id: String(demandeId),
    })
    if (campagneId) params.set('campagne_id', String(campagneId))
    if (interventionReference) params.set('intervention_reference', interventionReference)
    if (demandeReference) params.set('demande_reference', demandeReference)
    if (campagneReference) params.set('campagne_reference', campagneReference)
    return `/plans-implantation/new?${params.toString()}`
}

function LinkPlanModal({ plans, onClose, onLink, linkingUid }) {
    const linkable = (plans || []).filter((plan) => !plan?.intervention_id)
    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
            <div className="w-full max-w-xl rounded-xl border border-border bg-surface shadow-xl">
                <div className="border-b border-border px-4 py-3">
                    <h3 className="text-sm font-semibold text-text">Lier un plan existant</h3>
                    <p className="mt-1 text-xs text-text-muted">
                        Plans de la demande sans intervention rattachée. L&apos;édition se fait ensuite dans le canevas.
                    </p>
                </div>
                <div className="max-h-[360px] overflow-y-auto p-3 flex flex-col gap-2">
                    {linkable.length === 0 ? (
                        <p className="text-sm text-text-muted px-1 py-2">Aucun plan disponible à lier.</p>
                    ) : linkable.map((plan) => (
                        <div key={plan.uid} className="flex items-center justify-between gap-3 rounded-lg border border-border bg-bg px-3 py-2.5">
                            <div className="min-w-0">
                                <div className="text-sm font-medium text-text truncate">{plan.reference || `PI #${plan.uid}`}</div>
                                <div className="text-xs text-text-muted truncate">{plan.titre || plan.zone || '—'}</div>
                            </div>
                            <Button
                                size="sm"
                                variant="primary"
                                disabled={linkingUid === plan.uid}
                                onClick={() => onLink(plan)}
                            >
                                {linkingUid === plan.uid ? '…' : 'Lier'}
                            </Button>
                        </div>
                    ))}
                </div>
                <div className="border-t border-border px-4 py-3 flex justify-end">
                    <Button size="sm" variant="secondary" onClick={onClose}>Fermer</Button>
                </div>
            </div>
        </div>
    )
}

export default function InterventionPlansPanel({
    interventionUid,
    demandeId,
    affaireId = null,
    campagneId = '',
    interventionReference = '',
    demandeReference = '',
    campagneReference = '',
    returnTo,
    readOnly = false,
    implantation = false,
}) {
    const navigate = useNavigate()
    const queryClient = useQueryClient()
    const [linkModalOpen, setLinkModalOpen] = useState(false)
    const [linkingUid, setLinkingUid] = useState(null)
    const [representationModalOpen, setRepresentationModalOpen] = useState(false)
    const [associatingId, setAssociatingId] = useState(null)

    const hasIntervention = Number.isInteger(interventionUid) && interventionUid > 0
    const hasDemande = Number.isInteger(demandeId) && demandeId > 0

    const { data: linkedPlans = [], isLoading } = useQuery({
        queryKey: ['plans-implantation', 'intervention', interventionUid],
        queryFn: () => plansImplantationApi.list({ intervention_id: interventionUid }),
        enabled: hasIntervention && !implantation,
    })

    const { data: demandePlans = [] } = useQuery({
        queryKey: ['plans-implantation', 'demande', demandeId],
        queryFn: () => plansImplantationApi.list({ demande_id: demandeId }),
        enabled: hasDemande && linkModalOpen,
    })

    const hasAffaire = Number.isInteger(affaireId) && affaireId > 0
    const representationsQuery = useQuery({
        queryKey: ['implantation-intervention-representations', interventionUid],
        queryFn: () => listInterventionRepresentations(interventionUid),
        enabled: hasIntervention && implantation,
        retry: false,
    })
    const publicationsQuery = useQuery({
        queryKey: ['implantation-publications', affaireId],
        queryFn: () => listPublications(affaireId),
        enabled: hasAffaire && representationModalOpen,
    })

    const interventionsByUid = useMemo(
        () => new Map([[interventionUid, { uid: interventionUid, reference: interventionReference }]]),
        [interventionUid, interventionReference],
    )

    const linkMutation = useMutation({
        mutationFn: (plan) => plansImplantationApi.update(plan.uid, {
            scope: 'intervention',
            demande_id: demandeId,
            campagne_id: campagneId ? Number(campagneId) : null,
            intervention_id: interventionUid,
        }),
        onSuccess: async () => {
            setLinkModalOpen(false)
            setLinkingUid(null)
            await Promise.all([
                queryClient.invalidateQueries({ queryKey: ['plans-implantation', 'intervention', interventionUid] }),
                queryClient.invalidateQueries({ queryKey: ['plans-implantation', 'demande', demandeId] }),
                queryClient.invalidateQueries({ queryKey: ['nivellements', 'intervention', interventionUid] }),
            ])
        },
        onError: () => setLinkingUid(null),
    })

    const deletePlanMutation = useMutation({
        mutationFn: (planUid) => plansImplantationApi.delete(planUid),
        onSuccess: async () => {
            await Promise.all([
                queryClient.invalidateQueries({ queryKey: ['plans-implantation', 'intervention', interventionUid] }),
                queryClient.invalidateQueries({ queryKey: ['plans-implantation', 'demande', demandeId] }),
                queryClient.invalidateQueries({ queryKey: ['nivellements', 'intervention', interventionUid] }),
            ])
        },
    })

    function handleDeletePlan(planUid) {
        const plan = linkedPlans.find((item) => Number(item.uid) === Number(planUid))
        const label = plan?.reference || `PI #${planUid}`
        if (!window.confirm(
            `Supprimer le plan d'implantation ${label} ?\n\nLe canevas et les implantations planimétriques seront supprimés. Les points terrain (feuilles) et leurs coordonnées Z restent inchangés.`,
        )) return
        deletePlanMutation.mutate(planUid)
    }

    const associateMutation = useMutation({
        mutationFn: (representationId) => associateInterventionRepresentation(interventionUid, representationId),
        onSuccess: async () => {
            setRepresentationModalOpen(false)
            setAssociatingId(null)
            await Promise.all([
                queryClient.invalidateQueries({ queryKey: ['implantation-intervention-representations', interventionUid] }),
                queryClient.invalidateQueries({ queryKey: ['nivellements', 'intervention', interventionUid] }),
            ])
        },
        onError: () => setAssociatingId(null),
    })
    const dissociateMutation = useMutation({
        mutationFn: (representationId) => dissociateInterventionRepresentation(interventionUid, representationId),
        onSuccess: async () => {
            await queryClient.invalidateQueries({ queryKey: ['implantation-intervention-representations', interventionUid] })
        },
    })

    if (!hasIntervention || !hasDemande) return null

    const managementActions = (
        <>
            <Button size="sm" variant="secondary" onClick={() => setLinkModalOpen(true)}>
                Lier existant
            </Button>
            <Button
                size="sm"
                variant="primary"
                onClick={() => navigateWithReturnTo(
                    navigate,
                    buildPlanCreatePath({
                        interventionId: interventionUid,
                        demandeId,
                        campagneId,
                        interventionReference,
                        demandeReference,
                        campagneReference,
                    }),
                    returnTo,
                )}
            >
                Nouveau plan
            </Button>
        </>
    )

    const rowActions = (row) => {
        const planUid = row?.sources?.[0]?.planUid
        if (!planUid) return null
        return (
            <>
                <Button
                    size="sm"
                    variant="primary"
                    onClick={() => navigate(buildPathWithReturnTo(
                        `/plans-implantation/${planUid}/canvas`,
                        returnTo,
                    ))}
                >
                    Canevas
                </Button>
                <Button
                    size="sm"
                    variant="danger"
                    disabled={deletePlanMutation.isPending}
                    onClick={() => handleDeletePlan(planUid)}
                >
                    Supprimer
                </Button>
            </>
        )
    }

    return (
        <>
            {implantation ? null : (
            <PlanImagesConsultSection
                title="Plans d'implantation"
                subtitle={isLoading
                    ? 'Chargement…'
                    : undefined}
                plans={linkedPlans}
                interventionsByUid={interventionsByUid}
                includeUnusedImages={false}
                separateViewHref={buildPathWithReturnTo(`/interventions/${interventionUid}/plans`, returnTo)}
                extraActions={managementActions}
                rowActions={rowActions}
                defaultOpen={readOnly}
                alwaysShowToggle
                emptyMessage={readOnly
                    ? 'Aucun plan image rattaché à cette intervention.'
                    : 'Aucun plan rattaché à cette intervention. Créez un plan ou liez un plan existant de la demande, puis implantez les points dans le canevas.'}
            />
            )}

            {implantation ? (
            <RepresentationBlock
                ready={representationsQuery.data?.ready !== false}
                loading={representationsQuery.isLoading}
                error={representationsQuery.isError}
                affaireId={hasAffaire ? affaireId : null}
                representations={representationsQuery.data?.representations || []}
                returnTo={returnTo}
                navigate={navigate}
                onChoose={() => setRepresentationModalOpen(true)}
                onOpenPlans={() => {
                    const feuilleIds = [...new Set(
                        (representationsQuery.data?.representations || [])
                            .flatMap((item) => item.feuilles || [])
                            .map((feuille) => feuille.id)
                            .filter(Boolean),
                    )]
                    const search = new URLSearchParams({ affaire: String(affaireId) })
                    if (feuilleIds.length === 1) search.set('feuille', String(feuilleIds[0]))
                    navigateWithReturnTo(navigate, `/implantation/plans?${search}`, returnTo)
                }}
                onRemove={(representationId) => dissociateMutation.mutate(representationId)}
                removing={dissociateMutation.isPending}
            />
            ) : null}

            {representationModalOpen ? (
                <RepresentationModal
                    publications={publicationsQuery.data || []}
                    linkedIds={(representationsQuery.data?.representations || []).filter((item) => item.liee).map((item) => item.representation_id)}
                    associatingId={associatingId}
                    onClose={() => setRepresentationModalOpen(false)}
                    onAssociate={(representationId) => {
                        setAssociatingId(representationId)
                        associateMutation.mutate(representationId)
                    }}
                />
            ) : null}

            {linkModalOpen ? (
                <LinkPlanModal
                    plans={demandePlans}
                    linkingUid={linkingUid}
                    onClose={() => setLinkModalOpen(false)}
                    onLink={(plan) => {
                        setLinkingUid(plan.uid)
                        linkMutation.mutate(plan)
                    }}
                />
            ) : null}
        </>
    )
}

function atelierPath(affaireId, representation) {
    const feuilles = representation.feuilles || []
    const feuille = feuilles.length === 1 ? feuilles[0] : null
    return buildImplantationAtelierPath({
        affaireId,
        representationId: representation.representation_id,
        revisionId: feuille?.revision_id || representation.revision_id,
        feuilleId: feuille?.id || null,
    })
}

function RepresentationBlock({
    ready,
    loading,
    error,
    affaireId,
    representations,
    returnTo,
    navigate,
    onChoose,
    onOpenPlans,
    onRemove,
    removing,
}) {
    const [open, setOpen] = useState(true)
    const subtitle = loading
        ? 'Chargement…'
        : representations.length
            ? `${representations.length} représentation${representations.length > 1 ? 's' : ''}`
            : 'Aucune représentation publiée'
    return (
        <SectionCard
            title="Plans d'implantation"
            subtitle={subtitle}
            actions={(
                <>
                    <Button size="sm" variant="secondary" disabled={!affaireId} onClick={onOpenPlans}>Plans & Calage</Button>
                    <Button size="sm" variant="primary" disabled={!ready || !affaireId || loading} onClick={onChoose}>Associer</Button>
                    <button
                        type="button"
                        onClick={() => setOpen((value) => !value)}
                        className="inline-flex items-center justify-center rounded-lg border border-[#dbe1ea] bg-white p-1.5 text-[#69758a] transition-colors hover:bg-[#eef3f9] hover:text-[#003170]"
                        title={open ? 'Masquer les plans' : 'Afficher les plans'}
                        aria-expanded={open}
                    >
                        <ChevronDown className={`h-4 w-4 transition-transform ${open ? 'rotate-180' : ''}`} />
                    </button>
                </>
            )}
        >
            {open ? (
                <>
                    {!ready ? (
                        <p className="text-[13px] text-[#69758a]">La relation n’est pas encore installée. Les plans historiques restent disponibles.</p>
                    ) : null}
                    {error ? (
                        <p className="text-[13px] text-red-700">Les représentations de l’intervention n’ont pas pu être lues.</p>
                    ) : null}
                    {ready && !loading && !error && representations.length === 0 ? (
                        <div className="rounded-[14px] border border-dashed border-[#dbe1ea] bg-[#f8fafc] px-4 py-4 text-[13px] text-[#69758a] leading-6">
                            Aucune représentation publiée n’est associée à cette intervention ni utilisée par ses feuilles.
                        </div>
                    ) : null}
                    {representations.length > 0 ? (
                        <ul>
                            {representations.map((item) => (
                                <li key={item.representation_id} className="flex flex-wrap items-center justify-between gap-2 border-b border-[#e5e9f0] py-2.5 last:border-b-0">
                                    <div className="min-w-0">
                                        <div className="text-[13px] font-medium text-text">{item.nom || `Représentation ${item.representation_id}`}</div>
                                        <div className="text-[11px] text-text-muted">
                                            {item.revision_numero ? publicationOptionLabel(item) : 'Sans révision publiée'}
                                            {` · ${item.etat === 'publiee' ? 'Publiée' : item.etat}`}
                                            {item.liee ? '' : ' · utilisée par une feuille'}
                                            {item.feuilles?.length ? ` · ${item.feuilles.map((feuille) => feuille.reference || feuille.code).filter(Boolean).join(', ')}` : ''}
                                        </div>
                                    </div>
                                    <div className="flex flex-wrap gap-2">
                                        <Button
                                            size="sm"
                                            variant="primary"
                                            disabled={!affaireId || !item.revision_id}
                                            onClick={() => navigate(buildPathWithReturnTo(atelierPath(affaireId, item), returnTo))}
                                        >
                                            Ouvrir l’implantation
                                        </Button>
                                        {item.liee ? (
                                            <Button size="sm" variant="secondary" disabled={removing} onClick={() => onRemove(item.representation_id)}>
                                                Retirer
                                            </Button>
                                        ) : null}
                                    </div>
                                </li>
                            ))}
                        </ul>
                    ) : null}
                </>
            ) : null}
        </SectionCard>
    )
}

function RepresentationModal({ publications, linkedIds, associatingId, onClose, onAssociate }) {
    const groups = new Map()
    publications.forEach((item) => {
        const current = groups.get(item.representation_id)
        if (!current || Number(item.numero) > Number(current.numero)) groups.set(item.representation_id, item)
    })
    const rows = [...groups.values()]
    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
            <div className="w-full max-w-xl rounded-xl border border-border bg-surface shadow-xl">
                <div className="border-b border-border px-4 py-3">
                    <h3 className="text-sm font-semibold text-text">Associer une représentation publiée</h3>
                </div>
                <div className="max-h-[360px] overflow-y-auto p-3 flex flex-col gap-2">
                    {rows.length === 0 ? (
                        <p className="px-1 py-2 text-sm text-text-muted">Aucune représentation publiée pour cette affaire.</p>
                    ) : rows.map((item) => {
                        const linked = linkedIds.includes(item.representation_id)
                        return (
                            <div key={item.representation_id} className="flex items-center justify-between gap-3 rounded-lg border border-border bg-bg px-3 py-2.5">
                                <div className="min-w-0">
                                    <div className="truncate text-sm font-medium text-text">{item.nom}</div>
                                    <div className="text-xs text-text-muted">{publicationOptionLabel(item)}</div>
                                </div>
                                <Button
                                    size="sm"
                                    variant="primary"
                                    disabled={linked || associatingId === item.representation_id}
                                    onClick={() => onAssociate(item.representation_id)}
                                >
                                    {linked ? 'Associée' : (associatingId === item.representation_id ? '…' : 'Associer')}
                                </Button>
                            </div>
                        )
                    })}
                </div>
                <div className="flex justify-end border-t border-border px-4 py-3">
                    <Button size="sm" variant="secondary" onClick={onClose}>Fermer</Button>
                </div>
            </div>
        </div>
    )
}
