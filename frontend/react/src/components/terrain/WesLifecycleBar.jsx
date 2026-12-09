import { useQuery } from '@tanstack/react-query'
import EssaiLifecycleBar from '@/components/essais/EssaiLifecycleBar'
import {
  combineOperatorEntries,
  evaluationContext,
  submissionWarnings,
} from '@/lib/equipmentSelection'
import { wesEquipmentValue, wesSignedRealisation } from '@/lib/wesSheetAlignment'
import { qualiteApi } from '@/services/api'

function operatorRows(payload) {
  const identities = Array.isArray(payload?.operateur_identites) ? payload.operateur_identites : []
  return combineOperatorEntries(String(payload?.operateur || '').split(','), identities)
    .map((item) => ({ ...item, display_name: item.label }))
}

export default function WesLifecycleBar({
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
    queryKey: ['competency-situation', 'WES', evaluation.onDate, evaluation.evaluationScope, emails.join('|')],
    queryFn: () => qualiteApi.competencySituation.get({
      method: 'WES',
      onDate: evaluation.onDate,
      evaluationScope: evaluation.evaluationScope,
      emails,
    }),
    enabled: Boolean(reportId),
  })
  const { data: candidates = [] } = useQuery({
    queryKey: ['equipment-candidates', 'westergaard', '', null, interventionId, demandeId, evaluation.onDate || '', evaluation.evaluationScope || ''],
    queryFn: () => qualiteApi.equipmentCandidates.list('westergaard', {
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
      signedRealisation={wesSignedRealisation(payload)}
      beforeSubmit={async () => {
        const warnings = submissionWarnings(wesEquipmentValue(payload), candidates, competence, rows)
        if (!warnings.length) return true
        return window.confirm(`${warnings.join('\n')}\n\nSoumettre quand même à validation ?`)
      }}
    />
  )
}
