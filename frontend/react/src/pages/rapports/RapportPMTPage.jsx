import { useState } from 'react'
import RapportTerrainShell, { valueOrEmpty } from '@/components/rapports/RapportTerrainShell'
import RapportConcept03Pmt from '@/components/rapports/RapportConcept03Pmt'
import Concept03AnnexPage from '@/components/rapports/Concept03AnnexPage'
import PmtImplantationFigure from '@/components/rapports/PmtImplantationFigure'
import { reportModelChoices } from '@/lib/reportModels'
import { hasPositionCode } from '@/lib/positionCodes'
import {
  formatStoredNumber,
  paginatePmtRows,
  pmtConclusion,
  presentPmtReport,
} from '@/lib/pmt/reportPresentation'

function hasStoredSummary(summary) {
  return [summary?.count, summary?.meanMm, summary?.conformityPercent, summary?.minMm, summary?.maxMm]
    .some((value) => value != null && String(value).trim() !== '')
}

export default function RapportPMTPage() {
  const [planReference, setPlanReference] = useState('')
  return (
    <RapportTerrainShell
      code="PMT"
      subtitle="MESURE DE LA PROFONDEUR DE MACROTEXTURE DE LA SURFACE D'UN REVETEMENT"
      standardLabel="(NF EN 13036-1)"
      documentCode="DG-Q / RE PMT"
      preserveFeuilleReturn
      resolveAffaireNumber={({ payload, feuille }) => presentPmtReport(payload, feuille).affaireNumber}
      resolveEditionDate={({ payload, feuille }) => presentPmtReport(payload, feuille).editionDate}
      resolveSiteTitle={({ payload, feuille }) => presentPmtReport(payload, feuille).siteTitle}
      conclusionFromPayload={pmtConclusion}
      modelChoices={reportModelChoices('PMT')}
      splitDocument={({ payload, feuille }) => paginatePmtRows(presentPmtReport(payload, feuille).rows)}
      renderAnnex={({ payload, feuille, signature, orientation, revisionNo, resultPageCount, pageNumber, pageCount, implantationRestitution, onFrameOrientation }) => {
        const annexReport = presentPmtReport(payload, feuille)
        const annexSurfaces = Array.isArray(payload?.preparation?.surfaces) ? payload.preparation.surfaces : []
        const annexSurface = annexSurfaces.map((item) => item?.libelle || item?.nom || '').filter(Boolean).join(', ')
        const annexIndice = Number.isInteger(Number(revisionNo)) && Number(revisionNo) > 0
          ? String(Number(revisionNo)).padStart(2, '0')
          : ''
        const validator = (annexReport.documentSignatures?.applicable?.validation || [])[0] || {}
        return (
          <Concept03AnnexPage
            orientation={orientation}
            essaiCode="PMT"
            reference={annexReport.reference}
            revisionLabel={annexIndice}
            affaire={annexReport.affaireNge}
            chantier={annexReport.chantier}
            testDate={annexReport.general.testDate}
            affaireRst={annexReport.affaireRst}
            demande={annexReport.demande}
            signaturesPage={String(resultPageCount || 1)}
            pageNumber={String(pageNumber)}
            pageCount={String(pageCount)}
            surface={annexReport.controlledSurface || annexSurface}
            planReference={planReference}
            planSrc=""
            validatorName={validator.signature_display_name || signature?.name || ''}
            validatorRole={validator.signature_role_title || signature?.functionName || ''}
          >
            <PmtImplantationFigure feuilleId={feuille?.uid || feuille?.id} restitution={implantationRestitution} onFrameOrientation={onFrameOrientation} onPlanReference={setPlanReference} />
          </Concept03AnnexPage>
        )
      }}
    >
      {({ payload, feuille, page, presentationModel, signature, revisionNo, validatedAt, unvalidated, planOrientation, implantationRestitution, onFrameOrientation }) => {
        const report = presentPmtReport(payload, feuille)
        if (presentationModel === 'concept03') {
          const indice = Number.isInteger(Number(revisionNo)) && Number(revisionNo) > 0
            ? String(Number(revisionNo)).padStart(2, '0')
            : ''
          return (
            <RapportConcept03Pmt
              report={report}
              feuilleId={feuille?.uid || feuille?.id}
              implantationRestitution={implantationRestitution}
              onFrameOrientation={onFrameOrientation}
              signature={signature}
              revisionLabel={indice}
              validatedAt={validatedAt}
              unvalidated={unvalidated}
              planOrientation={planOrientation}
            />
          )
        }
        const rows = page?.rows || []
        const showStatistics = page?.showStatistics !== false
        return (
          <>
            <section className="rapport-section rapport-section-general">
              <h2>1/ <span>RENSEIGNEMENTS GENERAUX</span></h2>
              <div className="rapport-general-grid">
                <div className="rapport-field-list">
                  <div><span>Opérateur :</span><strong>{valueOrEmpty(report.general.operators || report.general.operator)}</strong></div>
                  <div><span>Date de l'essai :</span><strong>{valueOrEmpty(report.general.testDate)}</strong></div>
                  <div><span>Couche :</span><strong>{valueOrEmpty(report.general.layer)}</strong></div>
                  <div><span>Date de mise en œuvre :</span><strong>{valueOrEmpty(report.general.implementationDate)}</strong></div>
                </div>
                <div className="rapport-field-list">
                  <div><span>Produit contrôlé :</span><strong>{valueOrEmpty(report.general.controlledProduct)}</strong></div>
                  <div><span>N° formule :</span><strong>{valueOrEmpty(report.general.formulaNumber)}</strong></div>
                  <div><span>Epaisseur de la couche :</span><strong>{valueOrEmpty(report.general.layerThickness)}</strong></div>
                  <div><span>Lieu de fabrication :</span><strong>{valueOrEmpty(report.general.manufacturingLocation)}</strong></div>
                  <div><span>Section contrôlée :</span><strong>{valueOrEmpty(report.general.controlledSection)}</strong></div>
                  <div><span>Conditions météorologiques :</span><strong>{valueOrEmpty(report.general.weatherConditions)}</strong></div>
                </div>
                <div className="rapport-field-full">
                  <span>Atelier de mise en œuvre :</span>
                  <strong>{valueOrEmpty(report.general.implementationWorkshop)}</strong>
                </div>
                {(report.constats || []).map((item, index) => (
                  <div className="rapport-field-full" key={`pmt-constat-${index}`}>
                    <span>{item.libelle ? `Surface ${item.libelle} :` : 'Constat visuel :'}</span>
                    <strong>
                      {[
                        item.description ? `Description ${item.description}` : '',
                        item.etatApparent ? `État apparent ${item.etatApparent}` : '',
                        item.anomalies ? `Anomalies ${item.anomalies}` : '',
                      ].filter(Boolean).join(' — ')}
                    </strong>
                  </div>
                ))}
              </div>
            </section>

            <section className="rapport-section rapport-section-criteria">
              <h2>2/ <span>CRITERES DE CONFORMITE</span></h2>
              <div className="rapport-criteria-grid">
                <div>
                  <span>Source des critères :</span>
                  <strong>{valueOrEmpty(report.criteria.source)}</strong>
                </div>
                <div>
                  <span>Définition des critères / objectifs :</span>
                  <strong>{valueOrEmpty(report.criteria.definition)}</strong>
                </div>
                <div>
                  <span>Référence normative renseignée :</span>
                  <strong>{valueOrEmpty(report.criteria.standard)}</strong>
                </div>
                {(report.criteria.active || []).map((item) => (
                  <div key={item.key}>
                    <span>{item.label} :</span>
                    <strong>
                      {[item.requirement, item.source, item.reference, item.state].filter(Boolean).join(' · ')}
                    </strong>
                  </div>
                ))}
              </div>
            </section>

            <section className="rapport-section rapport-section-results">
              <div className="rapport-section-title-row">
                <h2>3/ <span>RESULTATS DES ESSAIS</span></h2>
                {report.showPointVolumes ? null : (
                  <div>
                    <span>Volume de matériau utilisé :</span>
                    <strong>{formatStoredNumber(report.volumeMm3)}</strong>
                    {report.volumeMm3 != null && String(report.volumeMm3).trim() !== '' ? <span> mm³</span> : null}
                  </div>
                )}
              </div>
              <table className="rapport-results-table">
                <colgroup>
                  <col className="rapport-col-essai" />
                  <col className="rapport-col-profils" />
                  <col className="rapport-col-position" />
                  <col className="rapport-col-position" />
                  <col className="rapport-col-position" />
                  <col className="rapport-col-masse" />
                  <col className="rapport-col-compacite" />
                </colgroup>
                <thead>
                  <tr>
                    <th>N°<br />Essai</th>
                    <th>Profil</th>
                    <th>G</th>
                    <th>A</th>
                    <th>D</th>
                    {report.showPointVolumes ? <th>Volume<br />(mm³)</th> : null}
                    <th>Diamètre moyen de la tache<br />(mm)</th>
                    <th>Profondeurs de macrotexture<br />(mm)</th>
                  </tr>
                </thead>
                <tbody>
                  {(rows.length ? rows : [{}]).map((row, index) => {
                    return (
                      <tr key={`pmt-row-${index}`} className={row.point == null && row.depth == null ? 'rapport-empty-row' : ''}>
                        <td>{valueOrEmpty(row.point)}</td>
                        <td>{valueOrEmpty(row.profil)}</td>
                        <td>{hasPositionCode(row.positionCodes, 'G') ? 'X' : ''}</td>
                        <td>{hasPositionCode(row.positionCodes, 'A') ? 'X' : ''}</td>
                        <td>{hasPositionCode(row.positionCodes, 'D') ? 'X' : ''}</td>
                        {report.showPointVolumes ? <td>{formatStoredNumber(row.volume)}</td> : null}
                        <td>{formatStoredNumber(row.diameter)}</td>
                        <td>{formatStoredNumber(row.depth)}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
              {showStatistics ? (
                <>
                  {report.historical ? (
                    <div className="rapport-criteria-grid">
                      <div>
                        <span>Statistiques historiques importées :</span>
                        <strong>
                          {report.historical.count !== '' && report.historical.count != null
                            ? `${formatStoredNumber(report.historical.count)} mesures`
                            : ''}
                          {report.historical.meanMm !== '' && report.historical.meanMm != null
                            ? ` — moyenne ${formatStoredNumber(report.historical.meanMm)} mm`
                            : ''}
                        </strong>
                      </div>
                      <div>
                        <span>Pourcentage historique importé :</span>
                        <strong>
                          {report.historical.conformityPercent !== '' && report.historical.conformityPercent != null
                            ? `${formatStoredNumber(report.historical.conformityPercent)} %`
                            : ''}
                        </strong>
                      </div>
                      <div>
                        <span>Lecture :</span>
                        <strong>{valueOrEmpty(report.historical.note)}</strong>
                      </div>
                    </div>
                  ) : null}
                  {(report.surfaceSummaries || []).map((item) => (
                    <div className="rapport-criteria-grid" key={`surface-${item.id || item.libelle}`}>
                      <div>
                        <span>{item.libelle ? `Surface ${item.libelle} :` : 'Surface :'}</span>
                        <strong>
                          {[
                            item.count !== '' && item.count != null ? `${formatStoredNumber(item.count)} mesures` : '',
                            item.meanMm !== '' && item.meanMm != null ? `moyenne ${formatStoredNumber(item.meanMm)} mm` : '',
                            item.minMm !== '' && item.minMm != null ? `mini ${formatStoredNumber(item.minMm)} mm` : '',
                            item.maxMm !== '' && item.maxMm != null ? `maxi ${formatStoredNumber(item.maxMm)} mm` : '',
                            item.stdevMm !== '' && item.stdevMm != null ? `écart-type ${formatStoredNumber(item.stdevMm)} mm` : '',
                          ].filter(Boolean).join(' — ')}
                        </strong>
                      </div>
                    </div>
                  ))}
                  {hasStoredSummary(report.storedSummary) && (report.surfaceSummaries || []).length <= 1 ? (
                    <div className="rapport-criteria-grid">
                      <div>
                        <span>Résultats enregistrés sur la feuille :</span>
                        <strong>
                          {report.storedSummary.count !== '' && report.storedSummary.count != null
                            ? `${formatStoredNumber(report.storedSummary.count)} points`
                            : ''}
                          {report.storedSummary.meanMm !== '' && report.storedSummary.meanMm != null
                            ? ` — moyenne ${formatStoredNumber(report.storedSummary.meanMm)} mm`
                            : ''}
                          {report.storedSummary.minMm !== '' && report.storedSummary.minMm != null
                            ? ` — mini ${formatStoredNumber(report.storedSummary.minMm)} mm`
                            : ''}
                          {report.storedSummary.maxMm !== '' && report.storedSummary.maxMm != null
                            ? ` — maxi ${formatStoredNumber(report.storedSummary.maxMm)} mm`
                            : ''}
                        </strong>
                      </div>
                      <div>
                        <span>Pourcentage enregistré sur la feuille :</span>
                        <strong>
                          {report.storedSummary.conformityPercent !== '' && report.storedSummary.conformityPercent != null
                            ? `${formatStoredNumber(report.storedSummary.conformityPercent)} %`
                            : ''}
                        </strong>
                      </div>
                    </div>
                  ) : null}
                </>
              ) : null}
            </section>
          </>
        )
      }}
    </RapportTerrainShell>
  )
}
