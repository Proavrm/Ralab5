import { ANNEX_CARTOUCHE_LABELS, annexDocumentClass } from '@/lib/concept03Annex'
import '@/styles/rapport-concept03.css'

function shown(value) {
  return value != null && String(value).trim() !== ''
}

function Field({ label, value }) {
  return <div className="field"><b>{label}</b><span>{shown(value) ? value : ''}</span></div>
}

export default function Concept03AnnexPage({
  orientation = 'portrait',
  essaiCode = '',
  reference = '',
  revisionLabel = '',
  affaire = '',
  chantier = '',
  surface = '',
  planReference = '',
  testDate = '',
  affaireRst = '',
  demande = '',
  signaturesPage = '',
  pageNumber = '',
  pageCount = '',
  planSrc = '',
  validatorName = '',
  validatorRole = '',
  official = true,
  draft = false,
  children = null,
}) {
  const reportValue = [reference, shown(revisionLabel) ? `Indice ${revisionLabel}` : ''].filter(Boolean).join(' · ')
  const signaturePlace = [signaturesPage, pageCount].every(shown) ? `${signaturesPage}/${pageCount}` : ''
  const methodLine = shown(essaiCode) ? `Rapport d’essai • ${essaiCode}` : 'Rapport d’essai'

  return (
    <section className={annexDocumentClass(orientation, official)} {...(official ? { 'data-report-sheet': '' } : { 'data-annex-preview': '' })}>
      {draft ? <div className="draft-mark">BROUILLON</div> : null}
      <div className="head">
        <img className="logo" alt="NGE" src="/assets/logos/nge-logo.png" />
        <div className="heading">
          <div className="head-ref">
            {reference}
            <span>{`Indice ${revisionLabel}`}</span>
          </div>
          <strong>PLAN D’IMPLANTATION</strong>
          <span>{methodLine}</span>
        </div>
      </div>
      <div className="plan">
        {children || (shown(planSrc) ? <img alt="" src={planSrc} /> : null)}
      </div>
      <div className="cartouche">
        <div className="fields">
          <Field label={ANNEX_CARTOUCHE_LABELS[0]} value={affaire} />
          <Field label={ANNEX_CARTOUCHE_LABELS[1]} value={chantier} />
          <Field label={ANNEX_CARTOUCHE_LABELS[2]} value={reportValue} />
          <Field label={ANNEX_CARTOUCHE_LABELS[3]} value={surface} />
          <Field label={ANNEX_CARTOUCHE_LABELS[4]} value={planReference} />
          <Field label={ANNEX_CARTOUCHE_LABELS[5]} value={testDate} />
        </div>
      </div>
      <div className="continuation">
        <div className="notice">
          <div>{`La validation du rapport figure en page ${signaturePlace}.`}</div>
          <div>Ce rapport ne peut être reproduit que dans son intégralité, sauf accord écrit du laboratoire.</div>
        </div>
        <div className="stamp">
          VISA DU
          <br />
          VALIDATEUR
          {shown(validatorName) ? <><br />{validatorName}</> : null}
          {shown(validatorRole) ? <><br />{validatorRole}</> : null}
        </div>
      </div>
      <div className="footer">
        <span>
          {`${reference} · Indice ${revisionLabel}`}
          <br />
          {`Affaire : ${affaireRst || ''} · Demande : ${demande || ''}`}
        </span>
        <span>{`Page ${pageNumber} / ${pageCount}`}</span>
      </div>
    </section>
  )
}
