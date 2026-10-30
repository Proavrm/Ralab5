import GtrGranuloChart from '@/components/essais/GtrGranuloChart'
import TxTextureTriangleChart from '@/components/essais/TxTextureTriangleChart'
import RapportLaboObraSection, {
  RapportLaboEssaiMetaSection,
  RapportLaboNote,
} from '@/components/rapports/RapportLaboObraSection'
import { formatNumber, valueOrEmpty } from '@/components/rapports/RapportLaboShell'
import { computeCaResultats, unwrapCaResultats } from '@/lib/caEssai'
import {
  buildGtrChartCalcs,
  computeIdResultats,
  hydricLabel,
  unwrapIdResultats,
} from '@/lib/gtrEssai'
import { computeMoResultats, moBaseLabel, unwrapMoResultats } from '@/lib/moEssai'
import { computePhResultats, unwrapPhResultats } from '@/lib/phEssai'
import { TX_FRACTIONS, computeTxResultats, unwrapTxResultats } from '@/lib/txEssai'
import { parseRes } from '@/components/essais/essaiFormUi'

function ClassBlock({ title, code, lines, steps }) {
  return (
    <div>
      <div className="rapport-field-list">
        <div><span>{title}</span><strong>{valueOrEmpty(code)}</strong></div>
        {lines.map((line) => (
          <div key={line.label}><span>{line.label} :</span><strong>{valueOrEmpty(line.value)}</strong></div>
        ))}
      </div>
      {steps?.length ? (
        <ol className="rapport-essai-steps">
          {steps.map((step, index) => (
            <li key={`${index}-${step}`}>{step}</li>
          ))}
        </ol>
      ) : null}
    </div>
  )
}

function ObservationsSection({ number, text }) {
  if (!text) return null
  return (
    <section className="rapport-section">
      <h2>{number}/ <span>OBSERVATIONS</span></h2>
      <p className="rapport-essai-obs">{text}</p>
    </section>
  )
}

function RapportStepsSection({ number, title, steps = [] }) {
  if (!steps.length) return null
  return (
    <section className="rapport-section rapport-section-procedure">
      <h2>{number}/ <span>{title}</span></h2>
      <ol className="rapport-essai-steps">
        {steps.map((step, index) => (
          <li key={`${index}-${step}`}>{step}</li>
        ))}
      </ol>
    </section>
  )
}

function RapportMaterielSection({ number, items = [] }) {
  if (!items.length) return null
  const half = Math.ceil(items.length / 2)
  const columns = [items.slice(0, half), items.slice(half)]
  return (
    <section className="rapport-section rapport-section-materiel">
      <h2>{number}/ <span>MATERIEL ET REACTIFS</span></h2>
      <div className="rapport-general-grid">
        {columns.map((col, colIndex) => (
          <ul key={colIndex} className="rapport-materiel-grid">
            {col.map((item) => <li key={item}>{item}</li>)}
          </ul>
        ))}
      </div>
    </section>
  )
}

function RapportCalculSection({ number, lines = [] }) {
  if (!lines.length) return null
  return (
    <section className="rapport-section rapport-section-general">
      <h2>{number}/ <span>CALCUL DETAILLE</span></h2>
      <ol className="rapport-calcul-lines">
        {lines.map((line, index) => (
          <li key={`${index}-${line}`}>{line}</li>
        ))}
      </ol>
    </section>
  )
}

function RapportConditionsGrid({ number, rows = [] }) {
  if (!rows.length) return null
  return (
    <section className="rapport-section rapport-section-general">
      <h2>{number}/ <span>CONDITIONS DE TRAVAIL</span></h2>
      <div className="rapport-general-grid">
        <div className="rapport-field-list">
          {rows.slice(0, Math.ceil(rows.length / 2)).map((row) => (
            <div key={row.label}><span>{row.label} :</span><strong>{valueOrEmpty(row.value)}</strong></div>
          ))}
        </div>
        <div className="rapport-field-list">
          {rows.slice(Math.ceil(rows.length / 2)).map((row) => (
            <div key={row.label}><span>{row.label} :</span><strong>{valueOrEmpty(row.value)}</strong></div>
          ))}
        </div>
      </div>
    </section>
  )
}

const PH_MATERIEL = [
  'pH-mètre numérique étalonné (2 points : 4,00 et 7,00)',
  'Électrode combinée glass / référence',
  'Agitateur magnétique et barreau PTFE',
  'Balance analytique (± 0,01 g)',
  'Eau déminéralisée (conductivité < 20 µS/cm)',
  'Solutions tampons pH 4,00 / 7,00 / 9,21',
  'Bécher 100 mL, entonnoir, spatule',
]

const PH_PROCEDURE = [
  'Étalonnage du pH-mètre avec tampons 4,00 et 7,00 (pente vérifiée).',
  'Préparation d’une suspension sol/eau (ratio 1:2,5 en masse) dans un bécher.',
  'Agitation lente 30 min à température ambiante, puis repos 30 min.',
  'Mesure en remuant légèrement l’électrode sans contact avec le fond.',
  'Lecture retenue après stabilisation (< 0,05 unité pH / 30 s).',
  'Rinçage soigneux de l’électrode entre chaque mesure.',
]

const MO_MATERIEL = [
  'Étuve ventilée (105 ± 5 °C)',
  'Four muffle (550 ± 10 °C)',
  'Balance analytique (± 0,001 g)',
  'Creuset porcelaine ou capsule aluminium numérotée',
  'Desiccateur avec déshydratant',
  'Pince creuset, gants et lunettes',
]

const MO_CONDITIONS = [
  { label: 'Séchage préalable', value: '105 ± 5 °C — 24 h (ou masse constante)' },
  { label: 'Calcination', value: '550 ± 10 °C — 2 h (ou masse constante)' },
  { label: 'Refroidissement', value: 'Desiccateur avant pesée M3' },
  { label: 'Base du résultat', value: 'Sur matière sèche (M2 − M1)' },
  { label: 'Nombre de répétitions', value: '1 prise d’essai (contrôle interne labo)' },
  { label: 'Formule', value: 'MO (%) = (M2 − M3) / (M2 − M1) × 100' },
]

const CA_MATERIEL = [
  'Balance analytique (± 0,001 g)',
  'Burette graduée 25 mL (0,05 mL)',
  'Agitateur magnétique, barreau PTFE',
  'Solution titrante HCl 0,1 mol/L',
  'Indicateur (phénolphtaléine ou méthylorange selon méthode)',
  'Erlenmeyer 250 mL, entonnoir, spatule',
  'Eau déminéralisée, flacon blanc de titrage',
]

const CA_PROCEDURE = [
  'Prise d’essai séchée et broyée, passant tamis 2 mm.',
  'Attaque acide contrôlée du calcaire actif (CO₂ libéré).',
  'Agitation continue pendant la réaction d’attaque.',
  'Titrage du excédent d’acide avec solution alcaline ou acide selon protocole retenu.',
  'Mesure du volume de titrant consommé (correction blanc).',
  'Calcul du pourcentage de calcaire actif à partir du volume net et du facteur de titre.',
]

const TX_PROCEDURE = [
  'Préparation de l’échantillon : séchage à l’air, broyage, passant tamis 2 mm.',
  'Tamisage sec sur colonne de tamis (50 µm, 200 µm, 2 mm) — masses cumulées.',
  'Sédimentométrie (pipette ou areomètre) pour fractions < 50 µm.',
  'Correction et normalisation des pourcentages sur la terre fine (< 2 mm).',
  'Calcul des limons totaux, sables totaux et classe texturale (triangle USDA / AFNOR).',
  'Contrôle de cohérence : somme des fractions ≈ 100 % sur la terre fine.',
]

function buildMoCalculLines(computed) {
  const m1 = formatNumber(computed.m1)
  const m2 = formatNumber(computed.m2)
  const m3 = formatNumber(computed.m3)
  const lines = []
  if (computed.masse_seche != null) {
    lines.push(`Masse sèche (g) = M2 − M1 = ${m2} − ${m1} = ${formatNumber(computed.masse_seche)} g`)
  }
  if (computed.masse_residu != null) {
    lines.push(`Masse résiduelle (g) = M3 − M1 = ${m3} − ${m1} = ${formatNumber(computed.masse_residu)} g`)
  }
  if (computed.masse_perdue != null) {
    lines.push(`Perte au feu (g) = Masse sèche − Résidu = ${formatNumber(computed.masse_seche)} − ${formatNumber(computed.masse_residu)} = ${formatNumber(computed.masse_perdue)} g`)
  }
  if (computed.mo_pct != null) {
    lines.push(`MO (%) = (M2 − M3) / (M2 − M1) × 100 = ${formatNumber(computed.masse_perdue)} / ${formatNumber(computed.masse_seche)} × 100 = ${formatNumber(computed.mo_pct)} %`)
  }
  return lines
}

function buildCaCalculLines(computed) {
  const lines = []
  if (computed.volume_net != null) {
    lines.push(`Volume net (mL) = V titre − V blanc = ${formatNumber(computed.volume_titre_ml)} − ${formatNumber(computed.blanc_ml)} = ${formatNumber(computed.volume_net)} mL`)
  }
  if (computed.ca_pct != null) {
    lines.push(`Calcaire actif (%) = Volume net × Facteur / Prise = ${formatNumber(computed.volume_net)} × ${formatNumber(computed.facteur_titre)} / ${formatNumber(computed.prise_essai_g)} = ${formatNumber(computed.ca_pct)} %`)
  }
  return lines
}

export function RapportIdAnnexBody({ essai, obraContext = null }) {
  const computed = computeIdResultats(unwrapIdResultats(parseRes(essai?.resultats)))
  const ancienne = computed.gtr_ancienne || {}
  const nouvelle = computed.gtr_nouvelle || {}
  const euro = computed.eurocode || {}
  return (
    <>
      <RapportLaboObraSection essai={essai} context={obraContext} />
      <RapportLaboEssaiMetaSection
        essai={essai}
        computed={{}}
        sectionNumber={2}
        extraRight={[{ label: 'Norme', value: essai?.norme || 'NF P 11-300 / EN 16907-2 / ISO 14688-2' }]}
      />
      <section className="rapport-section rapport-section-general">
        <h2>3/ <span>DESCRIPTION VISUELLE</span></h2>
        <p className="rapport-essai-obs">{valueOrEmpty(computed.description_visuelle || essai?.designation)}</p>
      </section>
      <section className="rapport-section rapport-section-general">
        <h2>4/ <span>ESSAIS ASSOCIES — DONNÉES D&apos;ENTRÉE</span></h2>
        <div className="rapport-general-grid">
          <div className="rapport-field-list">
            <div><span>Wn :</span><strong>{valueOrEmpty(formatNumber(computed.wn))} %</strong></div>
            <div><span>Dmax :</span><strong>{valueOrEmpty(formatNumber(computed.dmax))} mm</strong></div>
            <div><span>P80 µm :</span><strong>{valueOrEmpty(formatNumber(computed.passant_80))} %</strong></div>
            <div><span>P2 mm :</span><strong>{valueOrEmpty(formatNumber(computed.passant_2))} %</strong></div>
            <div><span>P20 mm :</span><strong>{valueOrEmpty(formatNumber(computed.passant_20))} %</strong></div>
            <div><span>P50 mm :</span><strong>{valueOrEmpty(formatNumber(computed.passant_50))} %</strong></div>
          </div>
          <div className="rapport-field-list">
            <div><span>wL :</span><strong>{valueOrEmpty(formatNumber(computed.wl))} %</strong></div>
            <div><span>wP :</span><strong>{valueOrEmpty(formatNumber(computed.wp))} %</strong></div>
            <div><span>Ip :</span><strong>{valueOrEmpty(formatNumber(computed.ip))} %</strong></div>
            <div><span>VBS :</span><strong>{valueOrEmpty(formatNumber(computed.vbs))}</strong></div>
            <div><span>wOPN :</span><strong>{valueOrEmpty(formatNumber(computed.w_opn ?? computed.wOpn))} %</strong></div>
            <div><span>ES :</span><strong>{valueOrEmpty(formatNumber(computed.es))}</strong></div>
          </div>
        </div>
      </section>
      <section className="rapport-section">
        <h2>5/ <span>GRANULOMETRIE GTR</span></h2>
        <GtrGranuloChart calcs={buildGtrChartCalcs(computed)} />
      </section>
      <section className="rapport-section rapport-section-results">
        <h2>6/ <span>CLASSIFICATIONS</span></h2>
        <div className="rapport-general-grid">
          <ClassBlock
            title="GTR 1992 :"
            code={ancienne.code || ancienne.classe}
            lines={[
              { label: 'Norme', value: 'NF P 11-300:1992' },
              { label: 'Classe', value: ancienne.classe },
              { label: 'Description', value: ancienne.description },
              { label: 'État hydrique', value: ancienne.hydrique ? `${ancienne.hydrique} (${hydricLabel(ancienne.hydrique)})` : '' },
            ]}
            steps={ancienne.chemin}
          />
          <ClassBlock
            title="GTR 2022 / EN 16907-2 :"
            code={nouvelle.code}
            lines={[
              { label: 'Nature', value: nouvelle.nature },
              { label: 'Description', value: nouvelle.description },
              { label: 'Sensibilité à l’eau', value: nouvelle.sensibilite },
            ]}
            steps={nouvelle.chemin}
          />
        </div>
        <div className="rapport-class-block-stack">
          <ClassBlock
            title="Eurocode 7 / ISO 14688-2 :"
            code={euro.iso_14688}
            lines={[
              { label: 'Désignation', value: euro.description },
              { label: 'Équivalent USCS', value: euro.uscs },
            ]}
            steps={euro.chemin}
          />
        </div>
      </section>
      <ObservationsSection number={7} text={computed.commentaire} />
    </>
  )
}

export function RapportTxAnnexBody({ essai, obraContext = null }) {
  const computed = computeTxResultats(unwrapTxResultats(parseRes(essai?.resultats)))
  const obsNum = computed.observations ? 6 : null
  return (
    <>
      <RapportLaboObraSection essai={essai} context={obraContext} />
      <RapportLaboEssaiMetaSection essai={essai} computed={computed} sectionNumber={2} />
      <RapportStepsSection number={3} title="MODE OPERATOIRE" steps={TX_PROCEDURE} />
      <RapportMaterielSection
        number={4}
        items={[
          'Colonne de tamis (2 mm, 200 µm, 50 µm)',
          'Balance précision (± 0,01 g)',
          'Agitateur mécanique tamisage sec',
          'Matériel sédimentométrie (pipette Robinson / areomètre)',
          'Thermomètre, eau déminéralisée, désagrégant si nécessaire',
          'Triangle des textures (classe USDA / AFNOR)',
        ]}
      />
      <section className="rapport-section rapport-section-results">
        <h2>5/ <span>FRACTIONS GRANULOMETRIQUES</span></h2>
        <RapportLaboNote>
          Saisie des pourcentages massiques par tamisage / sédimentométrie. Limons totaux, sables totaux
          et classe texturale sont calculés automatiquement ; le triangle des textures utilise A / L / S normalisés à 100&nbsp;%.
        </RapportLaboNote>
        <div className="rapport-tx-split">
          <table className="rapport-table">
            <thead>
              <tr>
                <th>Fraction</th>
                <th>Résultat (%)</th>
              </tr>
            </thead>
            <tbody>
              {TX_FRACTIONS.map((row) => (
                <tr key={row.key}>
                  <td>{row.label}</td>
                  <td>{formatNumber(computed[row.key])}</td>
                </tr>
              ))}
              <tr>
                <td><strong>Limons totaux</strong></td>
                <td><strong>{formatNumber(computed.limons_totaux)}</strong></td>
              </tr>
              <tr>
                <td><strong>Sables totaux</strong></td>
                <td><strong>{formatNumber(computed.sables_totaux)}</strong></td>
              </tr>
              <tr className="rapport-table-highlight">
                <td><strong>Classe texturale</strong></td>
                <td><strong>{valueOrEmpty(computed.classe_texture)}</strong></td>
              </tr>
            </tbody>
          </table>
          <div className="tx-triangle-wrap">
            <TxTextureTriangleChart
              argilesPct={computed.texture_argiles_pct}
              limonsPct={computed.texture_limons_pct}
              sablesPct={computed.texture_sables_pct}
              classeTexture={computed.classe_texture}
              compact
            />
          </div>
        </div>
      </section>
      <section className="rapport-section rapport-section-general">
        <h2>6/ <span>SYNTHESE TEXTURE</span></h2>
        <div className="rapport-general-grid">
          <div className="rapport-field-list">
            <div><span>Argiles (&lt; 2 µm) :</span><strong>{valueOrEmpty(formatNumber(computed.texture_argiles_pct ?? computed.argiles_lt_2um))} %</strong></div>
            <div><span>Limons (texture) :</span><strong>{valueOrEmpty(formatNumber(computed.texture_limons_pct))} %</strong></div>
            <div><span>Sables (texture) :</span><strong>{valueOrEmpty(formatNumber(computed.texture_sables_pct))} %</strong></div>
          </div>
          <div className="rapport-field-list">
            <div><span>Limons totaux :</span><strong>{valueOrEmpty(formatNumber(computed.limons_totaux))} %</strong></div>
            <div><span>Sables totaux :</span><strong>{valueOrEmpty(formatNumber(computed.sables_totaux))} %</strong></div>
            <div><span>Classe texturale :</span><strong>{valueOrEmpty(computed.classe_texture)}</strong></div>
          </div>
        </div>
      </section>
      <ObservationsSection number={obsNum || 6} text={computed.observations} />
    </>
  )
}

export function RapportPhAnnexBody({ essai, obraContext = null }) {
  const computed = computePhResultats(unwrapPhResultats(parseRes(essai?.resultats)))
  const phVal = computed.resultat ?? computed.ph_eau
  const obsNum = computed.observations ? 8 : null
  return (
    <>
      <RapportLaboObraSection essai={essai} context={obraContext} />
      <RapportLaboEssaiMetaSection essai={essai} computed={computed} sectionNumber={2} />
      <RapportMaterielSection number={3} items={PH_MATERIEL} />
      <RapportStepsSection number={4} title="MODE OPERATOIRE" steps={PH_PROCEDURE} />
      <section className="rapport-section rapport-section-results">
        <h2>5/ <span>MESURES ET CONDITIONS</span></h2>
        <table className="rapport-table rapport-table-labo">
          <thead>
            <tr>
              <th>Grandeur</th>
              <th>Valeur</th>
              <th>Unité</th>
            </tr>
          </thead>
          <tbody>
            <tr><td>Température de mesure</td><td>{formatNumber(computed.temperature_c)}</td><td>°C</td></tr>
            <tr><td>Ratio sol / eau</td><td>{valueOrEmpty(computed.ratio_sol_eau || '1 / 2,5')}</td><td>—</td></tr>
            <tr><td>Temps de stabilisation</td><td>≥ 30</td><td>s</td></tr>
            <tr><td>Étalonnage pH-mètre</td><td>Tampons 4,00 / 7,00</td><td>—</td></tr>
            <tr><td>pH eau</td><td><strong>{formatNumber(phVal)}</strong></td><td>—</td></tr>
            <tr><td>pH KCl (optionnel)</td><td>{formatNumber(computed.ph_kcl_num ?? computed.ph_kcl)}</td><td>—</td></tr>
          </tbody>
        </table>
      </section>
      <section className="rapport-section rapport-section-general">
        <h2>6/ <span>RESULTAT</span></h2>
        <div className="rapport-result-highlight">
          pH eau = <strong>{valueOrEmpty(formatNumber(phVal))}</strong>
        </div>
        <RapportLaboNote>
          Mesure directe sur suspension sol/eau après stabilisation — valeur retenue pour la caractérisation terre végétale.
        </RapportLaboNote>
      </section>
      <section className="rapport-section rapport-section-general">
        <h2>7/ <span>INTERPRETATION INDICATIVE</span></h2>
        <table className="rapport-table">
          <thead>
            <tr>
              <th>Plage pH eau</th>
              <th>Interprétation (substrat / terre végétale)</th>
            </tr>
          </thead>
          <tbody>
            <tr><td>&lt; 6,0</td><td>Acide — vérifier compatibilité végétale et lessivage</td></tr>
            <tr><td>6,0 — 7,5</td><td>Neutre à légèrement acide — favorable ensemencement</td></tr>
            <tr><td>7,5 — 8,5</td><td>Basique — disponibilité éléments pouvant être limitée</td></tr>
            <tr><td>&gt; 8,5</td><td>Très basique / calcaire — contrôle calcaire actif recommandé</td></tr>
          </tbody>
        </table>
      </section>
      <ObservationsSection number={obsNum || 8} text={computed.observations} />
    </>
  )
}

export function RapportMoAnnexBody({ essai, obraContext = null }) {
  const computed = computeMoResultats(unwrapMoResultats(parseRes(essai?.resultats)))
  const moConditions = MO_CONDITIONS.map((row) => (
    row.label === 'Base du résultat'
      ? { ...row, value: moBaseLabel(computed.base_resultat) }
      : row
  ))
  const obsNum = computed.observations ? 8 : null
  return (
    <>
      <RapportLaboObraSection essai={essai} context={obraContext} />
      <RapportLaboEssaiMetaSection
        essai={essai}
        computed={computed}
        sectionNumber={2}
        extraRight={[
          { label: 'Base du résultat', value: moBaseLabel(computed.base_resultat) },
          { label: 'N° boîte / creuset', value: computed.boite },
        ]}
      />
      <RapportMaterielSection number={3} items={MO_MATERIEL} />
      <RapportConditionsGrid number={4} rows={moConditions} />
      <section className="rapport-section rapport-section-results">
        <h2>5/ <span>PESÉES — PERTE AU FEU</span></h2>
        <RapportLaboNote>
          M1 = récipient vide · M2 = récipient + échantillon sec · M3 = après calcination.
          Masse sèche = M2 − M1 · Perte = M2 − M3 · MO (%) = (M2 − M3) / (M2 − M1) × 100.
        </RapportLaboNote>
        <table className="rapport-table rapport-table-labo">
          <thead>
            <tr>
              <th>N° boîte</th>
              <th>M1 vide (g)</th>
              <th>M2 + sol sec (g)</th>
              <th>M3 après calcination (g)</th>
              <th>Masse sèche (g)</th>
              <th>Résidu (g)</th>
              <th>Perte (g)</th>
              <th>MO (%)</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>{valueOrEmpty(computed.boite)}</td>
              <td>{formatNumber(computed.m1)}</td>
              <td>{formatNumber(computed.m2)}</td>
              <td>{formatNumber(computed.m3)}</td>
              <td>{formatNumber(computed.masse_seche)}</td>
              <td>{formatNumber(computed.masse_residu)}</td>
              <td>{formatNumber(computed.masse_perdue)}</td>
              <td><strong>{formatNumber(computed.mo_pct)}</strong></td>
            </tr>
          </tbody>
        </table>
        <table className="rapport-table rapport-table-labo">
          <thead>
            <tr>
              <th>Grandeur intermédiaire</th>
              <th>Valeur</th>
              <th>Unité</th>
            </tr>
          </thead>
          <tbody>
            <tr><td>Masse sèche (M2 − M1)</td><td>{formatNumber(computed.masse_seche)}</td><td>g</td></tr>
            <tr><td>Masse résiduelle (M3 − M1)</td><td>{formatNumber(computed.masse_residu)}</td><td>g</td></tr>
            <tr><td>Perte au feu (M2 − M3)</td><td>{formatNumber(computed.masse_perdue)}</td><td>g</td></tr>
          </tbody>
        </table>
      </section>
      <RapportCalculSection number={6} lines={buildMoCalculLines(computed)} />
      <section className="rapport-section rapport-section-general">
        <h2>7/ <span>RESULTAT</span></h2>
        <div className="rapport-result-highlight">
          Matière organique = <strong>{valueOrEmpty(formatNumber(computed.mo_pct))} %</strong>
          {' '}({moBaseLabel(computed.base_resultat).toLowerCase()})
        </div>
        <RapportLaboNote>
          Valeur exprimée sur matière sèche — perte au feu à 550 °C (matière organique + carbonates partiels selon nature du sol).
        </RapportLaboNote>
      </section>
      <ObservationsSection number={obsNum || 8} text={computed.observations} />
    </>
  )
}

export function RapportCaAnnexBody({ essai, obraContext = null }) {
  const computed = computeCaResultats(unwrapCaResultats(parseRes(essai?.resultats)))
  const obsNum = computed.observations ? 8 : null
  return (
    <>
      <RapportLaboObraSection essai={essai} context={obraContext} />
      <RapportLaboEssaiMetaSection
        essai={essai}
        computed={computed}
        sectionNumber={2}
        extraRight={[
          { label: "Prise d'essai", value: computed.prise_essai_g != null ? `${formatNumber(computed.prise_essai_g)} g` : '' },
          { label: 'Facteur de titre', value: formatNumber(computed.facteur_titre) },
        ]}
      />
      <RapportMaterielSection number={3} items={CA_MATERIEL} />
      <RapportStepsSection number={4} title="MODE OPERATOIRE" steps={CA_PROCEDURE} />
      <section className="rapport-section rapport-section-results">
        <h2>5/ <span>TITRAGE — CALCAIRE ACTIF</span></h2>
        <RapportLaboNote>
          Résultat (%) = (V titre − V blanc) × facteur / prise d&apos;essai.
          Volume net = V titre − blanc.
        </RapportLaboNote>
        <table className="rapport-table rapport-table-labo">
          <thead>
            <tr>
              <th>Prise d&apos;essai (g)</th>
              <th>Volume titré (mL)</th>
              <th>Blanc (mL)</th>
              <th>Volume net (mL)</th>
              <th>Facteur de titre</th>
              <th>Calcaire actif (%)</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>{formatNumber(computed.prise_essai_g)}</td>
              <td>{formatNumber(computed.volume_titre_ml)}</td>
              <td>{formatNumber(computed.blanc_ml)}</td>
              <td>{formatNumber(computed.volume_net)}</td>
              <td>{formatNumber(computed.facteur_titre)}</td>
              <td><strong>{formatNumber(computed.ca_pct)}</strong></td>
            </tr>
          </tbody>
        </table>
      </section>
      <RapportCalculSection number={6} lines={buildCaCalculLines(computed)} />
      <section className="rapport-section rapport-section-general">
        <h2>7/ <span>RESULTAT</span></h2>
        <div className="rapport-result-highlight">
          Calcaire actif = <strong>{valueOrEmpty(formatNumber(computed.ca_pct))} %</strong>
        </div>
        <RapportLaboNote>
          Résultat exprimé en % de CaCO₃ actif — titrage après attaque acide, correction du blanc de réactifs.
        </RapportLaboNote>
      </section>
      <ObservationsSection number={obsNum || 8} text={computed.observations} />
    </>
  )
}

const ANNEX_BODIES = {
  ID: RapportIdAnnexBody,
  TX: RapportTxAnnexBody,
  PH: RapportPhAnnexBody,
  MO: RapportMoAnnexBody,
  CA: RapportCaAnnexBody,
}

export function getRapportAnnexBody(code) {
  return ANNEX_BODIES[String(code || '').trim().toUpperCase()] || null
}
