import RapportPageShell from '@/components/rapports/RapportPageShell'
import RapportRevisionBanner from '@/components/rapports/RapportRevisionBanner'
import RapportToolbar from '@/components/rapports/RapportToolbar'

export default function RapportHistoricalUnavailable({
  error = '',
  revisionNo = null,
  reportReference = '',
  feuilleTarget = '',
  toolbar = null,
}) {
  const message = error || (
    revisionNo
      ? `La version ${revisionNo} est introuvable.`
      : 'Révision introuvable.'
  )
  return (
    <RapportPageShell
      toolbar={toolbar || (
        <RapportToolbar
          reportReference={reportReference}
          feuilleTarget={feuilleTarget}
          printDisabled
        />
      )}
    >
      <RapportRevisionBanner error={message} />
    </RapportPageShell>
  )
}
