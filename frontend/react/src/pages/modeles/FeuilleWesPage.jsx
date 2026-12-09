import FeuilleTerrainPointsShell from '@/components/terrain/FeuilleTerrainPointsShell'
import WesForm from '@/components/terrain/WesForm'
import WesLifecycleBar from '@/components/terrain/WesLifecycleBar'
import { PORTANCE_METHODS } from '@/lib/portanceFamily'
import {
  emptyWesPayload,
  serializeWesPayload,
  unwrapWesPayload,
} from '@/lib/wesEssai'

const method = PORTANCE_METHODS.WES

export default function FeuilleWesPage() {
  return (
    <FeuilleTerrainPointsShell
      code="WES"
      title="Feuille WES"
      subtitle="Coefficient de Westergaard"
      defaultNorme={method.norme}
      Form={WesForm}
      initialPayload={emptyWesPayload()}
      serializePayload={serializeWesPayload}
      unwrapPayload={unwrapWesPayload}
      heroFromPayload={(payload) => (
        payload?.moyenne_kw != null
          ? { value: String(payload.moyenne_kw), label: 'Kw moy. (MPa/m)' }
          : null
      )}
      renderLifecycle={(context) => <WesLifecycleBar {...context} />}
    />
  )
}
