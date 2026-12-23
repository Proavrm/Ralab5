import { CONCEP04_PMT_DOCUMENT_FOOTER } from '@/lib/concep04Document'
import '@/styles/rapport-concep04.css'

function shown(value) {
  return value != null && String(value).trim() !== ''
}

export default function Concep04AnnexPage({
  orientation = 'portrait',
  reference = '',
  revisionLabel = '',
  affaire = '',
  chantier = '',
  surface = '',
  planReference = '',
  testDate = '',
  affaireRst = '',
  demande = '',
  pageNumber = '',
  pageCount = '',
  laboratoryName = '',
  laboratoryAddress = '',
  validatorName = '',
  validatorRole = '',
  unvalidated = false,
  draft = false,
  children = null,
}) {
  const landscape = orientation === 'landscape'
  const indice = shown(revisionLabel) ? `Indice ${revisionLabel}` : ''
  return (
    <article
      className={landscape ? 'pd-sheet pd-landscape' : 'pd-sheet pd-portrait'}
      data-report-sheet=""
      data-plan={landscape ? 'landscape' : 'portrait'}
    >
      <header className="pd-header">
        <div className="pd-logo"><img src="/assets/logos/nge-logo.png" alt="NGE" /></div>
        <div className="pd-heading">
          <div>
            <h1>PLAN D’IMPLANTATION</h1>
            <div className="pd-subtitle">Rapport d’essai · PMT</div>
          </div>
          <div className="pd-docref">
            <small>RÉFÉRENCE RAPPORT</small>
            <b>{reference}</b>
            <span>{indice}</span>
          </div>
        </div>
      </header>
      <div className="pd-lab">
        <b>{laboratoryName || 'LABORATOIRE'}</b>
        <span>{laboratoryAddress}</span>
      </div>
      {unvalidated ? (
        <div className="pd-draft">
          <strong>DOCUMENT NON VALIDÉ</strong>
          <span>Prévisualisation — Ce rapport n’est pas un document techniquement approuvé.</span>
        </div>
      ) : null}
      <section className="pd-identification" aria-label="Identification du plan">
        <div className="pd-field"><b>Affaire :</b><span>{affaire}</span></div>
        <div className="pd-field"><b>Chantier :</b><span>{chantier}</span></div>
        <div className="pd-field"><b>Section :</b><span>{surface}</span></div>
        <div className="pd-field"><b>Date d’essai :</b><span>{testDate}</span></div>
        <div className="pd-field pd-planref"><b>Plan :</b><span>{planReference}</span></div>
      </section>
      <div className="pd-plan" aria-label="Zone réservée au plan">
        {children}
      </div>
      <div className="pd-endnote">
        <div className="pd-legal">
          La validation du rapport couvre le plan d’implantation.
          <br />
          Ce rapport ne peut être reproduit que dans son intégralité, sauf accord écrit du laboratoire.
          {shown(validatorName) ? <><br />{validatorName}{shown(validatorRole) ? ` · ${validatorRole}` : ''}</> : null}
        </div>
        <div className="pd-visa">VISA DU VALIDATEUR</div>
      </div>
      <footer className="pd-footer">
        <div className="pd-trace">
          <span>{`Affaire : ${affaireRst || ''}`}</span>
          <span>{`Demande : ${demande || ''}`}</span>
        </div>
        <div className="pd-model">
          <b>{CONCEP04_PMT_DOCUMENT_FOOTER}</b>
          <span>Édité par RaLab</span>
        </div>
        <div className="pd-page-number">{`Page ${pageNumber} / ${pageCount}`}</div>
      </footer>
      {draft ? <div className="watermark">BROUILLON</div> : null}
    </article>
  )
}
