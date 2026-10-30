import RapportLaboShell from '@/components/rapports/RapportLaboShell'
import { RapportTxAnnexBody } from '@/components/rapports/RapportEssaiAnnexBodies'
import { computeTxResultats, unwrapTxResultats } from '@/lib/txEssai'

export default function RapportTxPage() {
  return (
    <RapportLaboShell
      code="TX"
      subtitle="TEXTURE / GRANULOMETRIE PEDOLOGIQUE"
      standardLabel={({ essai, res }) => {
        const norme = computeTxResultats(unwrapTxResultats(res)).norme || essai?.norme
        return norme ? `(${norme})` : ''
      }}
      documentCode="DG-Q / RE TX"
    >
      {({ essai }) => <RapportTxAnnexBody essai={essai} />}
    </RapportLaboShell>
  )
}
