import RapportTerrainShell, { formatNumber, valueOrEmpty } from '@/components/rapports/RapportTerrainShell'
import RapportConcept03Portance from '@/components/rapports/RapportConcept03Portance'
import { PL_ENGINE, PL_EV2_EV1_NOTE, PL_VALIDITE_LABELS, computePlResultats, unwrapPlPayload } from '@/lib/plEssai'
import { plContractCriteria } from '@/lib/plSheetAlignment'
import { conformityShareText, criterionEvaluationState, plCriteriaRecords, portanceConclusionLabel, portanceReportStats, shownTechnicalValidity } from '@/lib/portance/commonSheet'
import { portanceSheetIdentity } from '@/lib/portance/concept03Model'
import { reportModelChoices } from '@/lib/reportModels'

export default function RapportPlPage() {
  return (
    <RapportTerrainShell
      code="PL"
      subtitle="PORTANCE A LA PLAQUE"
      standardLabel="(NF P 94-117-1)"
      documentCode="DG-Q / RE PL"
      unwrapPayload={unwrapPlPayload}
      computePayload={computePlResultats}
      modelChoices={reportModelChoices('PL')}
    >
      {({ payload, feuille, presentationModel, signature, revisionNo, validatedAt, unvalidated, planOrientation }) => {
        if (presentationModel === 'concept03') {
          const stats = portanceReportStats(payload.points || [], (row) => {
            const value = Number(row?.ev2_mpa)
            return Number.isFinite(value) ? value : null
          }, 'MPa')
          const indice = Number.isInteger(Number(revisionNo)) && Number(revisionNo) > 0
            ? String(Number(revisionNo)).padStart(2, '0')
            : ''
          const identity = portanceSheetIdentity(feuille, payload)
          const validity = shownTechnicalValidity(payload, PL_VALIDITE_LABELS)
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
                ev1: row.ev1_mpa ?? '',
                ev2: row.ev2_mpa ?? '',
                ratio: row.rapport_ev2_ev1 ?? '',
                observation: row.observation || '',
              }))}
              model={{
                method: 'PL',
                methodTitle: 'Portance à la plaque',
                norm: payload.norme || 'NF P 94-117-1',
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
                criteria: plCriteriaRecords(payload).map((row) => ({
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
                  { key: 'ev1', label: 'EV1 (MPa)', align: 'center' },
                  { key: 'ev2', label: 'EV2 (MPa)', align: 'center' },
                  { key: 'ratio', label: 'EV2/EV1', align: 'center' },
                  { key: 'observation', label: 'Observation' },
                ],
                summary: stats.summary,
                surfaceStats: stats.surfaceStats,
              }}
            />
          )
        }
        const rows = payload.points?.length ? payload.points : [{}]
        const criteria = plContractCriteria(payload)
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
                  <div><span>Diamètre plaque :</span><strong>{valueOrEmpty(formatNumber(payload.diametre_plaque_mm))} mm</strong></div>
                  <div><span>Mode :</span><strong>{payload.mode_acquisition === 'mesures_brutes' ? 'Mesures brutes' : 'Résultats saisis'}</strong></div>
                  <div><span>Validité :</span><strong>{valueOrEmpty(PL_VALIDITE_LABELS[payload.validite] || payload.validite)}</strong></div>
                </div>
              </div>
            </section>
            <section className="rapport-section rapport-section-criteria">
              <h2>2/ <span>CRITERES DE CONFORMITE</span></h2>
              <div className="rapport-criteria-grid">
                <div><span>Source :</span><strong>{valueOrEmpty(criteria.source)}</strong></div>
                <div><span>EV2 mini :</span><strong>{valueOrEmpty(formatNumber(criteria.ev2Min))} MPa</strong></div>
                <div><span>EV2/EV1 max :</span><strong>{criteria.ratioMax ? formatNumber(criteria.ratioMax) : '—'}</strong></div>
              </div>
            </section>
            <section className="rapport-section rapport-section-results">
              <h2>3/ <span>RESULTATS DES ESSAIS</span></h2>
              <table className="rapport-table">
                <thead>
                  <tr>
                    <th>N° essai</th>
                    <th>Localisation</th>
                    <th>EV1 (MPa)</th>
                    <th>{rawMode ? 'EV2 calculé (MPa)' : 'EV2 saisi (MPa)'}</th>
                    <th>EV2/EV1 (*)</th>
                    <th>Provenance</th>
                    <th>Observations</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row, index) => (
                    <tr key={row.id ?? index}>
                      <td>{valueOrEmpty(row.point_no || row.point)}</td>
                      <td>{valueOrEmpty(row.localisation)}</td>
                      <td>{formatNumber(row.ev1_mpa)}</td>
                      <td>{formatNumber(row.ev2_mpa)}</td>
                      <td>{formatNumber(row.rapport_ev2_ev1)}</td>
                      <td>{row.provenance_ev2 === 'calcule_ralab' ? 'Calculé' : row.provenance_ev2 === 'saisi' ? 'Saisi' : '—'}</td>
                      <td>{valueOrEmpty(row.observation)}</td>
                    </tr>
                  ))}
                  <tr>
                    <td colSpan={2}><strong>Moyennes</strong></td>
                    <td><strong>{formatNumber(payload.moyenne_ev1_mpa)}</strong></td>
                    <td><strong>{formatNumber(payload.moyenne_ev2_mpa)}</strong></td>
                    <td><strong>{formatNumber(payload.moyenne_rapport_ev2_ev1)}</strong></td>
                    <td />
                    <td><strong>{formatNumber(payload.taux_conformes_percent)} %</strong></td>
                  </tr>
                </tbody>
              </table>
              <p className="mt-2 text-[11px] italic">(*) {PL_EV2_EV1_NOTE}</p>
              <p className="mt-1 text-[11px] text-text-muted">
                L’édition {PL_ENGINE.edition2026} n’est pas appliquée. EV1 n’est pas calculé. Le rapport EV2/EV1 reste indicatif.
              </p>
            </section>
          </>
        )
      }}
    </RapportTerrainShell>
  )
}
