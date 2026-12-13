import RapportTerrainShell, { formatNumber, valueOrEmpty } from '@/components/rapports/RapportTerrainShell'
import RapportConcept03Portance from '@/components/rapports/RapportConcept03Portance'
import { PORTANCE_METHODS } from '@/lib/portanceFamily'
import { conformityShareText, criterionEvaluationState, portanceConclusionLabel, portanceReportStats, shownTechnicalValidity } from '@/lib/portance/commonSheet'
import { portanceSheetIdentity } from '@/lib/portance/concept03Model'
import { reportModelChoices } from '@/lib/reportModels'
import {
  WES_CONFORMITE_LABELS,
  WES_VALIDITE_LABELS,
  computeWesResultats,
  unwrapWesPayload,
} from '@/lib/wesEssai'
import { wesContractCriteria, wesCriteriaRecords } from '@/lib/wesSheetAlignment'

const method = PORTANCE_METHODS.WES

export default function RapportWesPage() {
  return (
    <RapportTerrainShell
      code="WES"
      subtitle="COEFFICIENT DE WESTERGAARD"
      standardLabel={`(${method.norme})`}
      documentCode="DG-Q / RE WES"
      unwrapPayload={unwrapWesPayload}
      computePayload={computeWesResultats}
      modelChoices={reportModelChoices('WES')}
    >
      {({ payload, feuille, presentationModel, signature, revisionNo, validatedAt, unvalidated, planOrientation }) => {
        if (presentationModel === 'concept03') {
          const stats = portanceReportStats(payload.points || [], (row) => {
            const value = Number(row?.kw_mpa_m)
            return Number.isFinite(value) ? value : null
          }, 'MPa/m')
          const indice = Number.isInteger(Number(revisionNo)) && Number(revisionNo) > 0
            ? String(Number(revisionNo)).padStart(2, '0')
            : ''
          const identity = portanceSheetIdentity(feuille, payload)
          const validity = shownTechnicalValidity(payload, WES_VALIDITE_LABELS)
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
                kw: row.kw_mpa_m ?? '',
                observation: row.observation || '',
              }))}
              model={{
                method: 'WES',
                methodTitle: 'Coefficient de Westergaard',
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
                implementationDate: payload.date_mise_en_oeuvre || '',
                criteria: wesCriteriaRecords(payload).map((row) => ({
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
                  { key: 'kw', label: 'Kw (MPa/m)', align: 'center' },
                  { key: 'observation', label: 'Observation' },
                ],
                summary: stats.summary,
                surfaceStats: stats.surfaceStats,
              }}
            />
          )
        }
        const rows = payload.points?.length ? payload.points : [{}]
        const criteria = wesContractCriteria(payload)
        const rawMode = payload.mode_acquisition === 'mesures_brutes'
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
                  <div><span>Grandeur :</span><strong>{method.grandeurLabel} ({method.unit})</strong></div>
                  <div><span>Mode :</span><strong>{rawMode ? 'Mesures brutes' : 'Résultats saisis'}</strong></div>
                  <div><span>Unité de référence :</span><strong>{valueOrEmpty(payload.unite_reference || method.unit)}</strong></div>
                  <div><span>Validité :</span><strong>{valueOrEmpty(WES_VALIDITE_LABELS[payload.validite] || payload.validite)}</strong></div>
                  <div><span>Conformité :</span><strong>{valueOrEmpty(WES_CONFORMITE_LABELS[payload.conformite_contractuelle] || payload.conformite_contractuelle)}</strong></div>
                </div>
              </div>
            </section>
            <section className="rapport-section rapport-section-criteria">
              <h2>2/ <span>CRITERES DE CONFORMITE</span></h2>
              <div className="rapport-criteria-grid">
                <div><span>Source :</span><strong>{valueOrEmpty(criteria.source)}</strong></div>
                <div><span>Kw mini :</span><strong>{valueOrEmpty(formatNumber(criteria.kwMin))} {method.unit}</strong></div>
              </div>
            </section>
            <section className="rapport-section rapport-section-results">
              <h2>3/ <span>RESULTATS DES ESSAIS</span></h2>
              <table className="rapport-table">
                <thead>
                  <tr>
                    <th>N° essai</th>
                    <th>Localisation</th>
                    <th>Kw (MPa/m)</th>
                    <th>Observations</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row, index) => (
                    <tr key={row.id ?? index}>
                      <td>{valueOrEmpty(row.point_no || row.point)}</td>
                      <td>{valueOrEmpty(row.localisation)}</td>
                      <td>{formatNumber(row.kw_mpa_m)}</td>
                      <td>{valueOrEmpty(row.observation)}</td>
                    </tr>
                  ))}
                  <tr>
                    <td colSpan={2}><strong>Moyenne / mini / maxi</strong></td>
                    <td>
                      <strong>
                        {formatNumber(payload.moyenne_kw)}
                        {' / '}
                        {formatNumber(payload.valeur_min)}
                        {' / '}
                        {formatNumber(payload.valeur_max)}
                      </strong>
                    </td>
                    <td><strong>{formatNumber(payload.taux_conformes_percent)} %</strong></td>
                  </tr>
                </tbody>
              </table>
              <p className="mt-1 text-[11px] text-text-muted">
                Seules les conversions entre MPa/m, MN/m³, kN/m³ et N/mm³ sont utilisées. Kw n’est ni l’EV2 statique, ni le module Dynaplaque.
              </p>
            </section>
          </>
        )
      }}
    </RapportTerrainShell>
  )
}
