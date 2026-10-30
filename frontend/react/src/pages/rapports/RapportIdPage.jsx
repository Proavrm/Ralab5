import RapportLaboShell from '@/components/rapports/RapportLaboShell'
import { RapportIdAnnexBody } from '@/components/rapports/RapportEssaiAnnexBodies'

export default function RapportIdPage() {
  return (
    <RapportLaboShell
      code="ID"
      subtitle="IDENTIFICATION GTR"
      standardLabel="(NF P 11-300 / EN 16907-2 / ISO 14688-2)"
      documentCode="DG-Q / RE ID"
    >
      {({ essai }) => <RapportIdAnnexBody essai={essai} />}
    </RapportLaboShell>
  )
}
