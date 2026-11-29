import { useSearchParams } from 'react-router-dom'
import Concept03AnnexPage from '@/components/rapports/Concept03AnnexPage'

export default function RapportAnnexePreviewPage() {
  const [params, setParams] = useSearchParams()
  const orientation = params.get('orientation') === 'landscape' ? 'landscape' : 'portrait'

  function choose(next) {
    const updated = new URLSearchParams(params)
    updated.set('orientation', next)
    setParams(updated, { replace: true })
  }

  return (
    <div className="concept03">
      <div className="toolbar">
        <strong>Prévisualisation du plan d’implantation</strong>
        <span>Le plan figure dans le rapport officiel. Cette vue n’est pas enregistrée et n’est pas une impression séparée.</span>
        <button type="button" onClick={() => choose('portrait')}>Portrait</button>
        <button type="button" onClick={() => choose('landscape')}>Paysage</button>
      </div>
      <Concept03AnnexPage
        orientation={orientation}
        essaiCode={params.get('code') || ''}
        reference={params.get('reference') || ''}
        revisionLabel={params.get('indice') || ''}
        affaire={params.get('affaire') || ''}
        chantier={params.get('chantier') || ''}
        surface={params.get('surface') || ''}
        planReference={params.get('plan') || ''}
        testDate={params.get('date') || ''}
        affaireRst={params.get('rst') || ''}
        demande={params.get('demande') || ''}
        signaturesPage={params.get('signatures') || ''}
        pageNumber={params.get('page') || ''}
        pageCount={params.get('total') || ''}
      />
    </div>
  )
}
