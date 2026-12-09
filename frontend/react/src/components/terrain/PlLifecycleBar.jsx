import { useQuery } from '@tanstack/react-query'
import EssaiLifecycleBar from '@/components/essais/EssaiLifecycleBar'
import {
  combineOperatorEntries,
  evaluationContext,
  submissionWarnings,
} from '@/lib/equipmentSelection'
import { plEquipmentValue, plSignedRealisation } from '@/lib/plSheetAlignment'
import { qualiteApi } from '@/services/api'

function operatorRows(payload) {
  const identities = Array.isArray(payload?.operateur_identites) ? payload.operateur_identites : []
  return combineOperatorEntries(String(payload?.operateur || '').split(','), identities)
    .map((item) => ({ ...item, display_name: item.label }))
}

export default function PlLifecycleBar({
  payload,
  feuille,
  validation,
  hasUnsavedChanges = false,
  reload,
  reportId = '',
}) {
  const rows = operatorRows(payload)
  const evaluation = evaluationContext({
    dateEssai: payload?.date_essai,
    datePrevue: payload?.preparation?.date_prevue,
  })
  const emails = rows.map((item) => item.email).filter(Boolean)
  const interventionId = Number(feuille?.intervention_id || payload?.intervention_id) || null
  const demandeId = Number(feuille?.demande_id || payload?.demande_id) || null
  const { data: competence } = useQuery({
    queryKey: ['competency-situation', 'PL', evaluation.onDate, evaluation.evaluationScope, emails.join('|')],
    queryFn: () => qualiteApi.competencySituation.get({
      method: 'PL',
      onDate: evaluation.onDate,
      evaluationScope: evaluation.evaluationScope,
      emails,
    }),
    enabled: Boolean(reportId),
  })
  const { data: candidates = [] } = useQuery({
    queryKey: ['equipment-candidates', 'plaque_statique', '', null, interventionId, demandeId, evaluation.onDate || '', evaluation.evaluationScope || ''],
    queryFn: () => qualiteApi.equipmentCandidates.list('plaque_statique', {
      interventionId,
      demandeId,
      onDate: evaluation.onDate,
      evaluationScope: evaluation.evaluationScope,
    }),
    enabled: Boolean(interventionId || demandeId),
    staleTime: 60 * 1000,
  })

  return (
    <EssaiLifecycleBar
      placement="bar"
      validation={validation}
      lifecycle={feuille}
      reportId={reportId}
      onReload={reload}
      enableDocumentSignatures
      dirty={hasUnsavedChanges}
      designatedRedacteur={payload?.document_signatures?.redacteur?.email || payload?.redacteur?.email || ''}
      signedRealisation={plSignedRealisation(payload)}
      beforeSubmit={async () => {
        const warnings = submissionWarnings(plEquipmentValue(payload), candidates, competence, rows)
        if (!warnings.length) return true
        return window.confirm(`${warnings.join('\n')}\n\nSoumettre quand même à validation ?`)
      }}
    />
  )
}
