import RapportLaboShell from '@/components/rapports/RapportLaboShell'
import { RapportPhAnnexBody } from '@/components/rapports/RapportEssaiAnnexBodies'
import { computePhResultats, unwrapPhResultats } from '@/lib/phEssai'

export default function RapportPhPage() {
  return (
    <RapportLaboShell
      code="PH"
      subtitle="pH"
      standardLabel={({ essai, res }) => {
        const norme = computePhResultats(unwrapPhResultats(res)).norme || essai?.norme
        return norme ? `(${norme})` : ''
      }}
      documentCode="DG-Q / RE PH"
    >
      {({ essai }) => <RapportPhAnnexBody essai={essai} />}
    </RapportLaboShell>
  )
}
