import RapportLaboShell from '@/components/rapports/RapportLaboShell'
import { RapportMoAnnexBody } from '@/components/rapports/RapportEssaiAnnexBodies'
import { computeMoResultats, unwrapMoResultats } from '@/lib/moEssai'

export default function RapportMoPage() {
  return (
    <RapportLaboShell
      code="MO"
      subtitle="MATIERE ORGANIQUE"
      standardLabel={({ essai, res }) => {
        const norme = computeMoResultats(unwrapMoResultats(res)).norme || essai?.norme
        return norme ? `(${norme})` : ''
      }}
      documentCode="DG-Q / RE MO"
    >
      {({ essai }) => <RapportMoAnnexBody essai={essai} />}
    </RapportLaboShell>
  )
}
