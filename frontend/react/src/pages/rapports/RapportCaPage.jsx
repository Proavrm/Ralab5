import RapportLaboShell from '@/components/rapports/RapportLaboShell'
import { RapportCaAnnexBody } from '@/components/rapports/RapportEssaiAnnexBodies'
import { computeCaResultats, unwrapCaResultats } from '@/lib/caEssai'

export default function RapportCaPage() {
  return (
    <RapportLaboShell
      code="CA"
      subtitle="CALCAIRE ACTIF"
      standardLabel={({ essai, res }) => {
        const norme = computeCaResultats(unwrapCaResultats(res)).norme || essai?.norme
        return norme ? `(${norme})` : ''
      }}
      documentCode="DG-Q / RE CA"
    >
      {({ essai }) => <RapportCaAnnexBody essai={essai} />}
    </RapportLaboShell>
  )
}
