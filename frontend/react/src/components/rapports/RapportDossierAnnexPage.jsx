import RapportConclusionBlock from '@/components/rapports/RapportConclusionBlock'
import { getRapportAnnexBody } from '@/components/rapports/RapportEssaiAnnexBodies'
import RapportFooter from '@/components/rapports/RapportFooter'
import RapportHeader from '@/components/rapports/RapportHeader'
import { formatDateFr, valueOrEmpty } from '@/components/rapports/RapportLaboShell'
import { parseRes } from '@/components/essais/essaiFormUi'
import { buildRapportSiteTitle } from '@/lib/rapportLabHeader'

function resolveAnnexNorme(essai, res) {
  const fromRes = String(res?.norme || '').trim()
  if (fromRes) return fromRes
  return String(essai?.norme || '').trim()
}

/**
 * Une page A4 d’annexe (rapport d’essai individuel) pour impression dossier.
 * Pas de toolbar / shell — destinée à être empilée après la synthèse.
 */
export default function RapportDossierAnnexPage({
  code,
  essai,
  laboratory = '',
  subtitle = '',
  standardLabel = '',
  documentCode = '',
  obraContext = null,
  signature = null,
}) {
  const Body = getRapportAnnexBody(code)
  if (!essai || !Body) return null

  const res = parseRes(essai.resultats)
  const siteTitle = buildRapportSiteTitle({
    chantier: essai.chantier,
    localisation: essai.localisation || essai.echantillon_localisation,
    designation: essai.designation,
    reference: essai.ech_ref || essai.echantillon_reference || essai.reference,
  })
  const comments = valueOrEmpty(essai.observations || res?.observations)
  const signatureName = signature?.name || ''
  const signatureFunction = signature?.functionName || ''
  const signatureVisa = signature?.visa || ''
  const reportNumber = essai.reference || essai.ech_ref || essai.id || essai.uid
  const norme = resolveAnnexNorme(essai, res)
  const resolvedStandardLabel = standardLabel || (norme ? `(${norme})` : '')

  return (
    <main
      className="rapport-page rapport-page-a4 rapport-de-page rapport-dossier-annex"
      id={`rapport-annex-${String(code).toLowerCase()}-printable`}
      data-essai-code={code}
    >
      <div className="rapport-print-frame rapport-de-frame rapport-annex-frame">
        <RapportHeader
          reportTypeLabel={`${code} n°`}
          reportNumber={reportNumber}
          chronoNumber={reportNumber}
          affaireNumber={essai.affaire_ref || essai.affaire_reference || essai.demande_ref}
          editionDate={formatDateFr(essai.date_fin || essai.date_debut)}
          siteTitle={siteTitle}
          laboratory={laboratory}
          subtitle={subtitle || `ANNEXE — ESSAI ${code}`}
          standardLabel={resolvedStandardLabel}
        />
        <div className="rapport-annex-body">
          <Body essai={essai} obraContext={obraContext} />
        </div>
        <RapportConclusionBlock
          controlLabel="Contrôle"
          conformityLabel="Résultats transmis"
          name={signatureName}
          functionName={signatureFunction}
          visa={signatureVisa}
          comments={comments}
          conclusionTitle="8/ CONCLUSIONS"
          commentsTitle="9/ COMMENTAIRES"
        />
        <RapportFooter documentCode={documentCode || `DG-Q / RE ${code}`} />
      </div>
    </main>
  )
}
