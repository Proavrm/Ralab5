import FeuilleTerrainPointsShell from '@/components/terrain/FeuilleTerrainPointsShell'
import PldForm from '@/components/terrain/PldForm'
import PldLifecycleBar from '@/components/terrain/PldLifecycleBar'
import {
  emptyPldPayload,
  serializePldPayload,
  unwrapPldPayload,
} from '@/lib/pldEssai'

export default function FeuillePldPage() {
  return (
    <FeuilleTerrainPointsShell
      code="PLD"
      title="Feuille PLD"
      subtitle="Portance Dynaplaque"
      defaultNorme="NF P 94-117-2"
      Form={PldForm}
      initialPayload={emptyPldPayload()}
      serializePayload={serializePldPayload}
      unwrapPayload={unwrapPldPayload}
      renderLifecycle={(context) => <PldLifecycleBar {...context} />}
      heroFromPayload={(payload) => (
        payload?.moyenne_module_dyn_mpa != null
          ? { value: String(payload.moyenne_module_dyn_mpa), label: 'Module Dynaplaque moy. (MPa)' }
          : null
      )}
    />
  )
}
