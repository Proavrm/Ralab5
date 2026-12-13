import RapportTerrainShell, { formatNumber, valueOrEmpty } from '@/components/rapports/RapportTerrainShell'
import RapportConcept03Portance from '@/components/rapports/RapportConcept03Portance'
import { PORTANCE_METHODS } from '@/lib/portanceFamily'
import { PLD_CONFORMITE_LABELS, PLD_VALIDITE_LABELS, computePldResultats, unwrapPldPayload } from '@/lib/pldEssai'
import { pldContractCriteria, pldCriteriaRecords } from '@/lib/pldSheetAlignment'
import { conformityShareText, criterionEvaluationState, portanceConclusionLabel, portanceReportStats, shownTechnicalValidity } from '@/lib/portance/commonSheet'
import { portanceSheetIdentity } from '@/lib/portance/concept03Model'
import { reportModelChoices } from '@/lib/reportModels'

const method = PORTANCE_METHODS.PLD

export default function RapportPldPage() {
  return (
    <RapportTerrainShell
      code="PLD"
      subtitle="MODULE DYNAPLAQUE"
      standardLabel={`(${method.norme})`}
      documentCode="DG-Q / RE PLD"
      unwrapPayload={unwrapPldPayload}
      computePayload={computePldResultats}
      modelChoices={reportModelChoices('PLD')}
    >
      {({ payload, feuille, presentationModel, signature, revisionNo, validatedAt, unvalidated, planOrientation }) => {
        if (presentationModel === 'concept03') {
          const stats = portanceReportStats(payload.points || [], (row) => {
            const value = Number(row?.module_dyn_mpa)
            return Number.isFinite(value) ? value : null
          }, 'MPa')
          const indice = Number.isInteger(Number(revisionNo)) && Number(revisionNo) > 0
            ? String(Number(revisionNo)).padStart(2, '0')
            : ''
          const identity = portanceSheetIdentity(feuille, payload)
          const validity = shownTechnicalValidity(payload, PLD_VALIDITE_LABELS)
          const share = conformityShareText(payload.points)
          return (
            <RapportConcept03Portance
              signature={signature}
              revisionLabel={indice}
              validatedAt={validatedAt}
              unvalidated={unvalidated}
              planOrientation={planOrientation}
              rows={(payload.points || []).map((row) => ({
                point: row.point_no || row.point || '',
                place: row.localisation || '',
                module: row.module_dyn_mpa ?? '',
                observation: row.observation || '',
              }))}
              model={{
                method: 'PLD',
                methodTitle: 'Portance Dynaplaque',
                norm: payload.norme || method.norme,
                reference: feuille?.reference || '',
                ...identity,
                laboCode: feuille?.labo_code || '',
                equipment: payload.materiel || '',
                testDate: payload.date_essai || '',
                operators: payload.operateur || '',
                weather: payload.conditions_meteo || '',
                section: payload.section_controlee || '',
                productionSite: payload.lieu_production || '',
                ftp: payload.ftp_identifiant || '',
                ftpVersion: payload.ftp_version || '',
                product: payload.produit_controle || '',
                formula: payload.formulation_produit || '',
                material: payload.nature_materiau || '',
                grading: payload.granularite || '',
                structurePart: payload.partie_ouvrage || '',
                layer: payload.couche || '',
                plannedThickness: payload.epaisseur_prevue || '',
                actualThickness: payload.epaisseur_reelle || '',
                plateDiameter: payload.diametre_plaque_mm || '',
                implementationDate: payload.date_mise_en_oeuvre || '',
                criteria: pldCriteriaRecords(payload).map((row) => ({
                  ...row,
                  state: criterionEvaluationState(row, payload.points),
                })),
                conformityShare: share ? `Proportion de résultats conformes : ${share}` : '',
                technicalValidity: validity ? `Validité technique : ${validity}` : '',
                conclusionLabel: portanceConclusionLabel(payload.conformite_contractuelle),
                comments: [payload.conclusion_courte, payload.conclusion].filter(Boolean).join(' — '),
                documentSignatures: payload.document_signatures || null,
                implantationPages: payload.implantation_pages || payload.implantationPages || [],
                columns: [
                  { key: 'point', label: 'Point' },
                  { key: 'place', label: 'Localisation' },
                  { key: 'module', label: 'Module Dynaplaque (MPa)', align: 'center' },
                  { key: 'observation', label: 'Observation' },
                ],
                summary: stats.summary,
                surfaceStats: stats.surfaceStats,
              }}
            />
          )
        }

        const rows = payload.points?.length ? payload.points : [{}]
        const criteria = pldContractCriteria(payload)
        return (
          <>
            <section className="rapport-section rapport-section-general">
              <h2>1/ <span>RENSEIGNEMENTS GENERAUX</span></h2>
              <div className="rapport-general-grid">
                <div className="rapport-field-list">
                  <div><span>Opérateur :</span><strong>{valueOrEmpty(payload.operateur)}</strong></div>
                  <div><span>Date essai :</span><strong>{valueOrEmpty(payload.date_essai)}</strong></div>
                  <div><span>Matériel :</span><strong>{valueOrEmpty(payload.materiel)}</strong></div>
                </div>
                <div className="rapport-field-list">
                  <div><span>Partie d'ouvrage :</span><strong>{valueOrEmpty(payload.partie_ouvrage)}</strong></div>
                  <div><span>Nature du matériau :</span><strong>{valueOrEmpty(payload.nature_materiau)}</strong></div>
                  <div><span>Diamètre plaque :</span><strong>{valueOrEmpty(formatNumber(payload.diametre_plaque_mm))} mm</strong></div>
                  <div><span>Grandeur :</span><strong>{method.grandeurLabel} ({method.unit})</strong></div>
                  <div><span>Mode :</span><strong>{payload.mode_acquisition === 'mesures_brutes' ? 'Mesures brutes' : 'Résultats saisis'}</strong></div>
                  <div><span>Validité :</span><strong>{valueOrEmpty(PLD_VALIDITE_LABELS[payload.validite] || payload.validite)}</strong></div>
                  <div><span>Conformité :</span><strong>{valueOrEmpty(PLD_CONFORMITE_LABELS[payload.conformite_contractuelle] || payload.conformite_contractuelle)}</strong></div>
                </div>
              </div>
            </section>
            <section className="rapport-section rapport-section-criteria">
              <h2>2/ <span>CRITERES DE CONFORMITE</span></h2>
              <div className="rapport-criteria-grid">
                <div><span>Source :</span><strong>{valueOrEmpty(criteria.source)}</strong></div>
                <div><span>Module Dynaplaque mini :</span><strong>{valueOrEmpty(formatNumber(criteria.moduleDynMin))} MPa</strong></div>
              </div>
            </section>
            <section className="rapport-section rapport-section-results">
              <h2>3/ <span>RESULTATS DES ESSAIS</span></h2>
              <table className="rapport-table">
                <thead>
                  <tr>
                    <th>N° essai</th>
                    <th>Localisation</th>
                    <th>Module Dynaplaque (MPa)</th>
                    <th>Observations</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row, index) => (
                    <tr key={row.id ?? index}>
                      <td>{valueOrEmpty(row.point_no || row.point)}</td>
                      <td>{valueOrEmpty(row.localisation)}</td>
                      <td>{formatNumber(row.module_dyn_mpa)}</td>
                      <td>{valueOrEmpty(row.observation)}</td>
                    </tr>
                  ))}
                  <tr>
                    <td colSpan={2}><strong>Moyenne / mini / maxi</strong></td>
                    <td>
                      <strong>
                        {formatNumber(payload.moyenne_module_dyn_mpa)}
                        {' / '}
                        {formatNumber(payload.valeur_min_mpa)}
                        {' / '}
                        {formatNumber(payload.valeur_max_mpa)}
                      </strong>
                    </td>
                    <td><strong>{formatNumber(payload.taux_conformes_percent)} %</strong></td>
                  </tr>
                </tbody>
              </table>
              <p className="mt-1 text-[11px] text-text-muted">
                Le module Dynaplaque saisi n’est pas converti en EV2 ni en Kw.
              </p>
            </section>
          </>
        )
      }}
    </RapportTerrainShell>
  )
}
