import RapportLaboShell, { formatNumber, valueOrEmpty } from '@/components/rapports/RapportLaboShell'
import GRChart from '@/components/essais/GRChart'

function granulometryRows(res) {
  if (Array.isArray(res?.tamis_global) && res.tamis_global.length) return res.tamis_global
  if (Array.isArray(res?.tamis) && res.tamis.length) return res.tamis
  return []
}

export default function RapportGrPage() {
  return (
    <RapportLaboShell code="GR" subtitle="ANALYSE GRANULOMETRIQUE" standardLabel="(NF P 94-056 / NF EN 933-1)" documentCode="DG-Q / RE GR">
      {({ essai, res }) => (
        <>
          <section className="rapport-section rapport-section-general">
            <h2>1/ <span>RENSEIGNEMENTS GENERAUX</span></h2>
            <div className="rapport-general-grid">
              <div className="rapport-field-list">
                <div><span>Opérateur :</span><strong>{valueOrEmpty(essai?.operateur)}</strong></div>
                <div><span>Mode :</span><strong>{valueOrEmpty(res?.mode_preparation === 'coupures' ? 'Avec coupure(s)' : 'Directe')}</strong></div>
                <div><span>Modèle :</span><strong>{valueOrEmpty(res?.modele)}</strong></div>
              </div>
              <div className="rapport-field-list">
                <div><span>P80 µm :</span><strong>{valueOrEmpty(formatNumber(res?.passant_80))}</strong></div>
                <div><span>Dmax :</span><strong>{valueOrEmpty(formatNumber(res?.dmax))}</strong></div>
                <div><span>Coeff. C :</span><strong>{valueOrEmpty(formatNumber(res?.coeff_vbs))}</strong></div>
              </div>
            </div>
          </section>
          <section className="rapport-section rapport-section-results">
            <h2>2/ <span>RESULTATS</span></h2>
            <table className="rapport-table">
              <thead>
                <tr>
                  <th>Tamis (mm)</th>
                  <th>Refus (g)</th>
                  <th>Passant (%)</th>
                </tr>
              </thead>
              <tbody>
                {granulometryRows(res).map((row, index) => (
                  <tr key={row.d ?? index}>
                    <td>{formatNumber(row.d)}</td>
                    <td>{formatNumber(row.retained_g ?? row.r)}</td>
                    <td>{formatNumber(row.passant)}</td>
                  </tr>
                ))}
              </tbody>
              </table>
            </section>
          <section className="rapport-section rapport-gr-chart">
            <h2>3/ <span>COURBE GRANULOMETRIQUE</span></h2>
            <GRChart
              calcs={granulometryRows(res)}
              emptyLabel="Données granulométriques insuffisantes pour tracer la courbe."
            />
          </section>
          {Array.isArray(res?.equipment_snapshots?.tamis) && res.equipment_snapshots.tamis.length ? (
            <section className="rapport-section">
              <h2>4/ <span>MATERIEL UTILISE</span></h2>
              <table className="rapport-table">
                <thead>
                  <tr>
                    <th>Code</th>
                    <th>Famille</th>
                    <th>Ouverture</th>
                    <th>Cadre</th>
                  </tr>
                </thead>
                <tbody>
                  {res.equipment_snapshots.tamis.map((item) => (
                    <tr key={item.equipment_id || item.code}>
                      <td>{valueOrEmpty(item.code)}</td>
                      <td>{valueOrEmpty(item.equipment_type || item.family)}</td>
                      <td>{valueOrEmpty(item.opening_display)}</td>
                      <td>{valueOrEmpty(item.frame_diameter_display)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          ) : null}
        </>
      )}
    </RapportLaboShell>
  )
}
