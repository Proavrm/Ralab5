import RapportTerrainShell, { formatNumber, valueOrEmpty } from '@/components/rapports/RapportTerrainShell'
import { PORTANCE_METHODS } from '@/lib/portanceFamily'
import { PLD_CONFORMITE_LABELS, PLD_VALIDITE_LABELS, computePldResultats, unwrapPldPayload } from '@/lib/pldEssai'
import { pldContractCriteria } from '@/lib/pldSheetAlignment'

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
    >
      {({ payload }) => {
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
            </section>
          </>
        )
      }}
    </RapportTerrainShell>
  )
}
