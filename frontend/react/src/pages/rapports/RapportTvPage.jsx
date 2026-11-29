import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import RapportConclusionBlock from '@/components/rapports/RapportConclusionBlock'
import RapportDossierAnnexPage from '@/components/rapports/RapportDossierAnnexPage'
import RapportFooter from '@/components/rapports/RapportFooter'
import RapportHeader from '@/components/rapports/RapportHeader'
import RapportToolbar from '@/components/rapports/RapportToolbar'
import RapportPageShell from '@/components/rapports/RapportPageShell'
import { formatDateFr, formatNumber, valueOrEmpty } from '@/components/rapports/RapportLaboShell'
import { parseRes } from '@/components/essais/essaiFormUi'
import { reportNavigationTargets, resolveReturnTo } from '@/lib/detailNavigation'
import { consultedReportIsApproved, officialReportSignature } from '@/lib/rapportOfficialActions'
import { getDossierRapportDef } from '@/lib/dossierRapports'
import { resolveEssaiCodeFromRecord } from '@/lib/essaiFeuilleRoutes'
import { computeCaResultats, unwrapCaResultats } from '@/lib/caEssai'
import { computeIdResultats, hydricLabel, unwrapIdResultats } from '@/lib/gtrEssai'
import { computeMoResultats, moBaseLabel, unwrapMoResultats } from '@/lib/moEssai'
import { computePhResultats, unwrapPhResultats } from '@/lib/phEssai'
import { TX_FRACTIONS, computeTxResultats, unwrapTxResultats } from '@/lib/txEssai'
import { buildLaboratoryHeaderLine, buildRapportSiteTitle } from '@/lib/rapportLabHeader'
import { buildRapportObraContext } from '@/lib/rapportObraContext'
import RapportLaboObraSection from '@/components/rapports/RapportLaboObraSection'
import { useReportAutoPrint, useRapportDossierExport } from '@/lib/reportAutoPrint'
import { echantillonsApi, essaisApi } from '@/services/api'
import RapportPrintMeta from '@/components/rapports/RapportPrintMeta'
import RapportRevisionBanner from '@/components/rapports/RapportRevisionBanner'
import RapportHistoricalUnavailable from '@/components/rapports/RapportHistoricalUnavailable'
import {
  buildValidationReportId,
  formatRevisionDateFr,
  hydrateTvFromRevision,
  isMissingHistoricalRevision,
  isUnvalidatedStatus,
  todayPrintDateFr,
  useHistoricalReport,
} from '@/lib/rapportRevision'
import '@/styles/rapport-nge.css'
import '@/styles/rapport-de.css'

const TV_DOSSIER = getDossierRapportDef('TV')
const TV_CODES = TV_DOSSIER?.annexCodes || ['ID', 'TX', 'PH', 'MO', 'CA']

function pickLatestByCode(essais = []) {
  const byCode = {}
  essais.forEach((essai) => {
    const code = resolveEssaiCodeFromRecord(essai)
    if (!TV_CODES.includes(code)) return
    const prev = byCode[code]
    if (!prev) {
      byCode[code] = essai
      return
    }
    const prevUid = Number(prev.uid || prev.id || 0)
    const nextUid = Number(essai.uid || essai.id || 0)
    if (nextUid >= prevUid) byCode[code] = essai
  })
  return byCode
}

function MissingNote({ code, label }) {
  return (
    <p className="text-[12px] italic text-text-muted">
      Essai {code} ({label}) non renseigné pour cet échantillon — section omise.
    </p>
  )
}

function buildTvConclusion({ idRes, txRes, phRes, moRes, caRes }) {
  const parts = []
  if (idRes?.gtr_ancienne?.code || idRes?.gtr_ancienne?.classe) {
    const code = idRes.gtr_ancienne.code || idRes.gtr_ancienne.classe
    const hyd = idRes.gtr_ancienne.hydrique
      ? ` (${idRes.gtr_ancienne.hydrique}${hydricLabel(idRes.gtr_ancienne.hydrique) ? ` — ${hydricLabel(idRes.gtr_ancienne.hydrique)}` : ''})`
      : ''
    parts.push(`classification GTR 1992 ${code}${hyd}`)
  }
  if (txRes?.limons_totaux != null) {
    parts.push(`texture limoneuse (limons totaux ${formatNumber(txRes.limons_totaux)} %, sables totaux ${formatNumber(txRes.sables_totaux)} %)`)
  }
  if (phRes?.resultat != null || phRes?.ph_eau != null) {
    parts.push(`pH eau ${formatNumber(phRes.resultat ?? phRes.ph_eau)}`)
  }
  if (moRes?.mo_pct != null) {
    parts.push(`matière organique ${formatNumber(moRes.mo_pct)} % (${moBaseLabel(moRes.base_resultat).toLowerCase()})`)
  }
  if (caRes?.ca_pct != null) {
    parts.push(`calcaire actif ${formatNumber(caRes.ca_pct)} %`)
  }
  if (!parts.length) {
    return 'Caractérisation terre végétale / substrat à compléter.'
  }
  return `Le substrat terreux présente ${parts.join(', ')}.`
}

export default function RapportTvPage() {
  const [searchParams] = useSearchParams()
  const echantillonId = String(
    searchParams.get('echantillon_id')
      || searchParams.get('source_uid')
      || '',
  ).trim()
  const reportId = buildValidationReportId({ kind: 'tv', code: 'TV', subjectId: echantillonId })
  const historicalState = useHistoricalReport(searchParams, reportId)
  const navigation = reportNavigationTargets(
    searchParams,
    echantillonId ? `/echantillons/${encodeURIComponent(echantillonId)}` : '/labo/workbench?tab=echantillons',
  )
  const returnTo = navigation.returnTarget || resolveReturnTo(searchParams, '')

  const [echantillon, setEchantillon] = useState(null)
  const [byCode, setByCode] = useState({})
  const [labs, setLabs] = useState([])
  const [loading, setLoading] = useState(Boolean(echantillonId && /^\d+$/.test(echantillonId)))
  const [error, setError] = useState('')

  useReportAutoPrint(searchParams, !loading && !error, { dossier: true })
  useRapportDossierExport()

  useEffect(() => {
    let cancelled = false
    async function load() {
      if (historicalState.historical) {
        if (historicalState.loading) {
          setLoading(true)
          return
        }
        if (historicalState.error || !historicalState.revision) {
          setLoading(false)
          setError(historicalState.error || 'Version historique introuvable pour TV.')
          return
        }
        const hydrated = hydrateTvFromRevision(historicalState.revision)
        setEchantillon(hydrated.echantillon)
        setByCode(pickLatestByCode(hydrated.essais))
        setLabs([])
        setError('')
        setLoading(false)
        return
      }

      if (!echantillonId || !/^\d+$/.test(echantillonId)) {
        setLoading(false)
        setError('Identifiant d’échantillon manquant (echantillon_id).')
        return
      }
      setLoading(true)
      setError('')
      try {
        const [ech, essaisRaw, labsRaw] = await Promise.all([
          echantillonsApi.get(echantillonId),
          essaisApi.list({ echantillon_id: echantillonId }),
          fetch('/api/admin/labs', {
            headers: {
              Authorization: `Bearer ${localStorage.getItem('ralab_token') || ''}`,
            },
          }).then(async (response) => {
            if (!response.ok) return []
            const payload = await response.json()
            return payload?.laboratoires || payload || []
          }).catch(() => []),
        ])
        if (cancelled) return
        const list = Array.isArray(essaisRaw) ? essaisRaw : (essaisRaw?.items || essaisRaw?.data || [])
        setEchantillon(ech)
        setByCode(pickLatestByCode(list))
        setLabs(Array.isArray(labsRaw) ? labsRaw : [])
      } catch (err) {
        if (cancelled) return
        setError(err?.message || 'Impossible de charger le rapport regroupé TV.')
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    load()
    return () => { cancelled = true }
  }, [echantillonId, historicalState.historical, historicalState.loading, historicalState.error, historicalState.revision])

  const freeze = historicalState.historical
  const idRes = useMemo(
    () => {
      if (!byCode.ID) return null
      const parsed = unwrapIdResultats(parseRes(byCode.ID.resultats))
      return freeze ? parsed : computeIdResultats(parsed)
    },
    [byCode.ID, freeze],
  )
  const txRes = useMemo(
    () => {
      if (!byCode.TX) return null
      const parsed = unwrapTxResultats(parseRes(byCode.TX.resultats))
      return freeze ? parsed : computeTxResultats(parsed)
    },
    [byCode.TX, freeze],
  )
  const phRes = useMemo(
    () => {
      if (!byCode.PH) return null
      const parsed = unwrapPhResultats(parseRes(byCode.PH.resultats))
      return freeze ? parsed : computePhResultats(parsed)
    },
    [byCode.PH, freeze],
  )
  const moRes = useMemo(
    () => {
      if (!byCode.MO) return null
      const parsed = unwrapMoResultats(parseRes(byCode.MO.resultats))
      return freeze ? parsed : computeMoResultats(parsed)
    },
    [byCode.MO, freeze],
  )
  const caRes = useMemo(
    () => {
      if (!byCode.CA) return null
      const parsed = unwrapCaResultats(parseRes(byCode.CA.resultats))
      return freeze ? parsed : computeCaResultats(parsed)
    },
    [byCode.CA, freeze],
  )

  const metaEssai = byCode.TX || byCode.ID || byCode.PH || byCode.MO || byCode.CA || null
  const obraContext = useMemo(
    () => buildRapportObraContext({ echantillon, essai: metaEssai }),
    [echantillon, metaEssai],
  )
  const siteTitle = buildRapportSiteTitle({
    chantier: metaEssai?.chantier,
    localisation: echantillon?.localisation,
    designation: echantillon?.designation,
    reference: echantillon?.reference,
  })
  const laboratory = buildLaboratoryHeaderLine(
    echantillon?.labo_code || metaEssai?.labo_code || 'AUV',
    freeze ? [] : labs,
  )
  const operateur = metaEssai?.operateur || 'COSTA PEREIRA Marco'
  const conclusion = useMemo(
    () => buildTvConclusion({ idRes, txRes, phRes, moRes, caRes }),
    [idRes, txRes, phRes, moRes, caRes],
  )
  const gtr2022 = idRes?.gtr_nouvelle?.code
    ? `${idRes.gtr_nouvelle.code}${idRes.gtr_nouvelle.hydrique ? ` (${idRes.gtr_nouvelle.hydrique})` : ''}`
    : ''
  const annexEssais = useMemo(
    () => TV_CODES.map((code) => ({ code, essai: byCode[code] })).filter((row) => row.essai),
    [byCode],
  )
  if (!loading && isMissingHistoricalRevision(historicalState)) {
    return (
      <RapportHistoricalUnavailable
        error={historicalState.error || error}
        revisionNo={historicalState.revisionNo}
        reportReference={echantillonId ? `TV-${echantillonId}` : 'TV'}
        feuilleTarget={returnTo}
      />
    )
  }

  return (
    <RapportPageShell
      toolbar={(
        <RapportToolbar
          reportReference={echantillonId ? `TV-${echantillonId}` : 'TV'}
          returnTarget={navigation.returnTarget}
          feuilleTarget={navigation.feuilleTarget}
          dossierPrint
          distributionAllowed={consultedReportIsApproved({
            historical: historicalState.historical,
            revision: historicalState.revision,
            status: echantillon?.lifecycle_status,
          })}
        />
      )}
    >
      <div className="rapport-de-paper-stack rapport-dossier-stack">
        {loading ? <div className="rapport-de-inline-alert">Chargement du rapport TV…</div> : null}
        {error ? <div className="rapport-de-inline-alert rapport-de-inline-alert-warning">{error}</div> : null}
        <RapportRevisionBanner
          historical={historicalState.historical}
          unvalidated={!historicalState.historical && isUnvalidatedStatus(echantillon?.lifecycle_status)}
          revisionNo={historicalState.revisionNo}
          validatedAt={historicalState.revision?.validated_at}
          validatedBy={historicalState.revision?.validated_by_label || historicalState.revision?.validated_by_email}
          limitations={historicalState.limitations}
          error={historicalState.error}
        />
        <main className="rapport-page rapport-page-a4 rapport-de-page" id="rapport-tv-printable">
          <div className="rapport-print-frame rapport-de-frame">
            <RapportHeader
              reportTypeLabel="TV n°"
              reportNumber={echantillon?.reference || echantillonId}
              chronoNumber={echantillon?.reference || echantillonId}
              affaireNumber={echantillon?.affaire_ref || echantillon?.affaire_reference || echantillon?.demande_ref}
              editionDate={formatDateFr(echantillon?.date_reception || echantillon?.created_at)}
              siteTitle={siteTitle}
              laboratory={laboratory}
              subtitle="TERRE VEGETALE / SUBSTRAT — RAPPORT REGROUPE"
              standardLabel="(identification, texture, pH, matière organique, calcaire actif)"
            />

            <RapportLaboObraSection context={obraContext} />

            <section className="rapport-section rapport-section-general">
              <h2>2/ <span>IDENTIFICATION</span></h2>
              {idRes ? (
                <div className="rapport-general-grid">
                  <div className="rapport-field-list">
                    <div><span>Description :</span><strong>{valueOrEmpty(idRes.description_visuelle || byCode.ID?.designation || echantillon?.designation)}</strong></div>
                    <div><span>Opérateur ID :</span><strong>{valueOrEmpty(byCode.ID?.operateur)}</strong></div>
                    <div><span>Norme ID :</span><strong>{valueOrEmpty(byCode.ID?.norme)}</strong></div>
                  </div>
                  <div className="rapport-field-list">
                    <div><span>GTR 1992 :</span><strong>{valueOrEmpty(idRes.gtr_ancienne?.code || idRes.gtr_ancienne?.classe)}</strong></div>
                    <div><span>GTR 2022 :</span><strong>{valueOrEmpty(gtr2022)}</strong></div>
                    <div><span>ISO 14688 :</span><strong>{valueOrEmpty(idRes.eurocode?.iso_14688)}</strong></div>
                  </div>
                </div>
              ) : (
                <MissingNote code="ID" label="Identification GTR" />
              )}
            </section>

            <section className="rapport-section rapport-section-results">
              <h2>3/ <span>TEXTURE (TX)</span></h2>
              {txRes ? (
                <>
                  <div className="rapport-field-list mb-3">
                    <div><span>Méthode :</span><strong>{valueOrEmpty(txRes.methode)}</strong></div>
                    <div><span>Norme :</span><strong>{valueOrEmpty(txRes.norme || byCode.TX?.norme)}</strong></div>
                  </div>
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
                          <td>{formatNumber(txRes[row.key])}</td>
                        </tr>
                      ))}
                      <tr>
                        <td><strong>Limons totaux</strong></td>
                        <td><strong>{formatNumber(txRes.limons_totaux)}</strong></td>
                      </tr>
                      <tr>
                        <td><strong>Sables totaux</strong></td>
                        <td><strong>{formatNumber(txRes.sables_totaux)}</strong></td>
                      </tr>
                    </tbody>
                  </table>
                </>
              ) : (
                <MissingNote code="TX" label="Texture" />
              )}
            </section>

            <section className="rapport-section rapport-section-results">
              <h2>4/ <span>PHYSICO-CHIMIE</span></h2>
              <div className="rapport-general-grid">
                <div>
                  <h3 className="mb-2 text-[12px] font-bold uppercase tracking-wide">pH (PH)</h3>
                  {phRes ? (
                    <div className="rapport-field-list">
                      <div><span>Méthode :</span><strong>{valueOrEmpty(phRes.methode)}</strong></div>
                      <div><span>Norme :</span><strong>{valueOrEmpty(phRes.norme || byCode.PH?.norme)}</strong></div>
                      <div><span>Température :</span><strong>{valueOrEmpty(formatNumber(phRes.temperature_c))} °C</strong></div>
                      <div><span>Ratio sol / eau :</span><strong>{valueOrEmpty(phRes.ratio_sol_eau)}</strong></div>
                      <div><span>pH eau :</span><strong>{valueOrEmpty(formatNumber(phRes.resultat ?? phRes.ph_eau))}</strong></div>
                      <div><span>pH KCl :</span><strong>{valueOrEmpty(formatNumber(phRes.ph_kcl_num ?? phRes.ph_kcl))}</strong></div>
                    </div>
                  ) : (
                    <MissingNote code="PH" label="pH" />
                  )}
                </div>
                <div>
                  <h3 className="mb-2 text-[12px] font-bold uppercase tracking-wide">Matière organique (MO)</h3>
                  {moRes ? (
                    <div className="rapport-field-list">
                      <div><span>Méthode :</span><strong>{valueOrEmpty(moRes.methode)}</strong></div>
                      <div><span>Norme :</span><strong>{valueOrEmpty(moRes.norme || byCode.MO?.norme)}</strong></div>
                      <div><span>Base :</span><strong>{moBaseLabel(moRes.base_resultat)}</strong></div>
                      <div><span>MO :</span><strong>{valueOrEmpty(formatNumber(moRes.mo_pct))} %</strong></div>
                    </div>
                  ) : (
                    <MissingNote code="MO" label="Matière organique" />
                  )}
                </div>
              </div>
              <div className="mt-4">
                <h3 className="mb-2 text-[12px] font-bold uppercase tracking-wide">Calcaire actif (CA)</h3>
                {caRes ? (
                  <div className="rapport-field-list">
                    <div><span>Méthode :</span><strong>{valueOrEmpty(caRes.methode)}</strong></div>
                    <div><span>Norme :</span><strong>{valueOrEmpty(caRes.norme || byCode.CA?.norme)}</strong></div>
                    <div><span>Calcaire actif :</span><strong>{valueOrEmpty(formatNumber(caRes.ca_pct))} %</strong></div>
                  </div>
                ) : (
                  <MissingNote code="CA" label="Calcaire actif" />
                )}
              </div>
            </section>

            <RapportConclusionBlock
              controlLabel="Contrôle"
              conformityLabel="Résultats transmis"
              name={officialReportSignature({
                historical: historicalState.historical,
                revision: historicalState.revision,
                status: echantillon?.lifecycle_status,
                validatedBy: echantillon?.validated_by,
              }).name}
              functionName=""
              visa=""
              comments={conclusion}
              conclusionTitle="5/ CONCLUSIONS"
              commentsTitle="6/ COMMENTAIRES"
            />
            <RapportFooter documentCode="DG-Q / RE TV" />
          </div>
        </main>

        {annexEssais.map(({ code, essai }) => (
          <RapportDossierAnnexPage
            key={`${code}-${essai.id || essai.uid}`}
            code={code}
            essai={essai}
            obraContext={obraContext}
            labs={labs}
            laboratory={laboratory}
            signature={officialReportSignature({
              historical: historicalState.historical,
              revision: historicalState.revision,
              status: echantillon?.lifecycle_status,
              validatedBy: echantillon?.validated_by,
            })}
            subtitle={TV_DOSSIER?.annexLabels?.[code]}
            documentCode={`DG-Q / RE ${code}`}
          />
        ))}
      </div>
    </RapportPageShell>
  )
}
