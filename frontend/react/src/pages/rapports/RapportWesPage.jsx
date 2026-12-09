import RapportTerrainShell, { formatNumber, valueOrEmpty } from '@/components/rapports/RapportTerrainShell'
import { PORTANCE_METHODS } from '@/lib/portanceFamily'
import {
  WES_CONFORMITE_LABELS,
  WES_ENGINE,
  WES_VALIDITE_LABELS,
  computeWesResultats,
  unwrapWesPayload,
} from '@/lib/wesEssai'
import { wesContractCriteria } from '@/lib/wesSheetAlignment'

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
    >
      {({ payload }) => {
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
                    <th>Provenance</th>
                    <th>Observations</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row, index) => (
                    <tr key={row.id ?? index}>
                      <td>{valueOrEmpty(row.point_no || row.point)}</td>
                      <td>{valueOrEmpty(row.localisation)}</td>
                      <td>{formatNumber(row.kw_mpa_m)}</td>
                      <td>{row.provenance_kw === 'saisi' ? 'Saisi' : '—'}</td>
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
                    <td />
                    <td><strong>{formatNumber(payload.taux_conformes_percent)} %</strong></td>
                  </tr>
                </tbody>
              </table>
              <p className="mt-1 text-[11px] text-text-muted">
                Moteur {payload.moteur_wes || WES_ENGINE.id}. Aucune formule Westergaard n’est appliquée. Seules les conversions d’unités connues sont utilisées.
              </p>
            </section>
          </>
        )
      }}
    </RapportTerrainShell>
  )
}
