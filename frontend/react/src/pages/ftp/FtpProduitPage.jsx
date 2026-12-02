import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import Button from '@/components/ui/Button'
import { FicheMain, FichePageShell, FicheTopbar, SectionCard } from '@/components/layout/FicheLayout'
import { useFtpAccess } from '@/lib/ftp/access'
import { toSheetModel } from '@/lib/ftp/publishedSheet'
import { sheetContent, visibleSections } from '@/lib/ftp/sections'
import { ftpDocumentApi } from '@/services/api'

const VERSION_LABEL = {
  publiee: 'Publiée',
  brouillon: 'Brouillon',
  a_verifier: 'À vérifier',
  archivee: 'Archivée',
  verifiee: 'Vérifiée',
}

function statusLabel(value) {
  return VERSION_LABEL[value] || value || '—'
}

export default function FtpProduitPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const access = useFtpAccess()
  const [payload, setPayload] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const model = useMemo(() => toSheetModel(payload), [payload])

  useEffect(() => {
    let cancelled = false
    setError('')
    ftpDocumentApi.product(id).then((loaded) => {
      if (!cancelled) setPayload(loaded)
    }).catch((reason) => {
      if (!cancelled) setError(reason?.message || 'La fiche publiée est indisponible.')
    })
    return () => { cancelled = true }
  }, [id])

  async function prepareVersion() {
    setBusy(true)
    setError('')
    try {
      const created = await ftpDocumentApi.prepareVersion(id)
      const loaded = await ftpDocumentApi.product(id)
      setPayload(loaded)
      setNotice(`Révision interne ${String(created.numero).padStart(2, '0')} préparée. Le numéro FTP n’a pas changé.`)
    } catch (reason) {
      setError(reason?.message || 'La nouvelle version n’a pas été préparée.')
    } finally {
      setBusy(false)
    }
  }

  if (!model) {
    return (
      <FichePageShell>
        <FicheTopbar eyebrow="Référentiels techniques" title="Fiche publiée" backLabel="Référentiel FTP" onBack={() => navigate('/ftp')} />
        <FicheMain>
          <p className="text-sm text-text-muted">{error || 'Ouverture de la fiche publiée.'}</p>
        </FicheMain>
      </FichePageShell>
    )
  }

  const { product, values } = model
  const documents = product.documents || []
  const frames = visibleSections(product, values)
  const content = sheetContent(product, values)
  const shown = new Set(frames.map((item) => item.id))
  const bothMeasures = content.characteristics.length > 0 && content.performances.length > 0

  return (
    <FichePageShell>
      <FicheTopbar
        eyebrow={`${product.familyLabel || product.familyCode} · ${product.categoryLabel || product.categoryCode}`}
        title={product.designation}
        subtitle={product.identifiant || 'Fiche technique'}
        backLabel="Référentiel FTP"
        onBack={() => navigate('/ftp')}
      >
        <span className="rounded-full bg-bg px-2 py-1 text-xs text-text">{statusLabel(product.status)}</span>
        <Button size="sm" disabled={!access.canUpdate || busy} onClick={prepareVersion}>Préparer une nouvelle version</Button>
      </FicheTopbar>
      <FicheMain>
        {error ? <p className="text-sm text-red-700">{error}</p> : null}
        {notice ? <p className="text-sm">{notice}</p> : null}
        {shown.has('identification') ? (
          <SectionCard title="Identification et acteurs">
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div><dt className="text-xs text-text-muted">Numéro FTP</dt><dd>{product.identifiant || '—'}</dd></div>
              <div><dt className="text-xs text-text-muted">Référence fabricant</dt><dd>{product.reference || '—'}</dd></div>
              <div><dt className="text-xs text-text-muted">Indice du document source</dt><dd>{product.sourceIndex || '—'}</dd></div>
              <div><dt className="text-xs text-text-muted">Famille</dt><dd>{product.familyLabel || product.familyCode}</dd></div>
              <div><dt className="text-xs text-text-muted">Catégorie</dt><dd>{product.categoryLabel || product.categoryCode}</dd></div>
              <div><dt className="text-xs text-text-muted">Fabricant</dt><dd><ActorLinks items={product.manufacturers} kind="organisations" navigate={navigate} /></dd></div>
              <div><dt className="text-xs text-text-muted">Fournisseurs</dt><dd><ActorLinks items={product.suppliers} kind="organisations" navigate={navigate} /></dd></div>
              <div><dt className="text-xs text-text-muted">Sites</dt><dd><ActorLinks items={product.productionSites} kind="sites" navigate={navigate} /></dd></div>
              {product.emitterName ? <div><dt className="text-xs text-text-muted">Émetteur</dt><dd>{product.emitterName}</dd></div> : null}
            </dl>
          </SectionCard>
        ) : null}

        {shown.has('formulation') ? (
          <SectionCard title="Formulation et composition">
            <div className="grid gap-4 lg:grid-cols-2">
              {content.formulation.formulations.length ? (
                <div>
                  <p className="mb-1 text-xs text-text-muted">Formulations</p>
                  {content.formulation.formulations.map((item) => (
                    <p key={item.id} className="text-sm">{item.label}</p>
                  ))}
                </div>
              ) : null}
              {content.formulation.composition.length ? (
                <div>
                  <p className="mb-1 text-xs text-text-muted">Constituants</p>
                  {content.formulation.composition.map((item) => (
                    <p key={item.label} className="text-sm">{item.label} · {item.value}</p>
                  ))}
                </div>
              ) : null}
            </div>
          </SectionCard>
        ) : null}

        {shown.has('mesures') ? (
          <SectionCard title="Caractéristiques techniques et performances">
            <div className={`grid gap-4 ${bothMeasures ? 'lg:grid-cols-2' : ''}`}>
              {content.characteristics.length ? (
                <div>
                  <p className="mb-2 text-xs text-text-muted">Caractéristiques techniques</p>
                  <ValueTable rows={content.characteristics} />
                </div>
              ) : null}
              {content.performances.length ? (
                <div>
                  <p className="mb-2 text-xs text-text-muted">Performances</p>
                  <ValueTable rows={content.performances} />
                </div>
              ) : null}
            </div>
          </SectionCard>
        ) : null}

        {shown.has('courbes') ? (
          <SectionCard title="Courbes et tableaux de résultats">
            {content.curves.map((item) => (
              <CurveBlock key={item.id || item.libelle} series={item} />
            ))}
          </SectionCard>
        ) : null}

        {shown.has('domaine') ? (
          <SectionCard title="Domaine d'emploi">
            <p className="text-sm">{product.domaineEmploi}</p>
          </SectionCard>
        ) : null}

        {product.complements?.length ? (
          <SectionCard title="Informations complémentaires">
            {product.complements.map((item, index) => (
              <p key={`${item.code}-${index}`} className="text-sm">{item.code} · {item.valeur || '—'} · {item.provenance} · {item.auteur}</p>
            ))}
          </SectionCard>
        ) : null}
        {shown.has('documents') ? (
          <SectionCard title="Documents sources">
            {documents.map((item) => (
              <p key={item.id} className="text-sm">{item.nom_original}{item.indice_texte ? ` · indice document ${item.indice_texte}` : ''}</p>
            ))}
          </SectionCard>
        ) : null}

        {shown.has('historique') ? (
          <SectionCard title="Historique des versions et utilisations">
            {product.versions?.length ? (
              <div className="border-b border-border py-2">
                <p className="text-sm font-medium">Révisions internes</p>
                {product.versions.map((item) => (
                  <p key={item.id} className="mt-1 text-sm text-text-muted">{item.label} · {statusLabel(item.status)} · {item.validFrom || '—'}</p>
                ))}
              </div>
            ) : null}
            {product.history?.map((item) => (
              <p key={item.id} className="mt-1 text-sm text-text-muted">{item.at} · {item.label}</p>
            ))}
          </SectionCard>
        ) : null}
      </FicheMain>
    </FichePageShell>
  )
}

function ActorLinks({ items = [], kind, navigate }) {
  if (!items.length) return '—'
  return items.map((item) => item.id ? (
    <button key={`${kind}-${item.id}`} type="button" className="mr-2 text-nge" onClick={() => navigate(`/ftp/${kind}/${item.id}`)}>{item.libelle || item.nom}</button>
  ) : <span key={item.nom} className="mr-2">{item.libelle || item.nom}</span>)
}

function CurveBlock({ series }) {
  const points = series.points || []
  const title = series.libelle || series.famille_serie || 'Série'
  return (
    <div className="mb-3">
      <p className="mb-1 text-xs text-text-muted">{title}</p>
      {series.chart ? <GranulometryChart layout={series.chart} caption={title} /> : null}
      {points.length ? (
        <table className="w-full text-sm">
          <tbody>
            {points.map((point, index) => (
              <tr key={point.id || index} className="border-b border-border">
                <td className="py-1 pr-2">{point.x ?? point.libelle ?? index + 1}</td>
                <td className="py-1">{point.valeur ?? '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : <p className="text-sm">{title}</p>}
    </div>
  )
}

function GranulometryChart({ layout, caption }) {
  const path = layout.samples.map((item) => `${item.px},${item.py}`).join(' ')
  return (
    <svg viewBox={`0 0 ${layout.width} ${layout.height}`} className="mb-2 h-72 w-full" role="img" aria-label="Courbe granulométrique">
      {layout.ticksY.map((tick) => (
        <g key={`y-${tick.value}`}>
          <line x1="46" x2={layout.width - 18} y1={tick.py} y2={tick.py} stroke="#d5dbe4" />
          <text x="40" y={tick.py + 3} textAnchor="end" fontSize="10" fill="#5c6b7a">{tick.value}</text>
        </g>
      ))}
      {layout.ticksX.map((tick) => (
        <g key={`x-${tick.value}`}>
          <line x1={tick.px} x2={tick.px} y1="18" y2={layout.height - 36} stroke="#e6ebf1" />
          <text x={tick.px} y={layout.height - 18} textAnchor="middle" fontSize="10" fill="#5c6b7a">{tick.value}</text>
        </g>
      ))}
      <polyline fill="none" stroke="#003170" strokeWidth="2" points={path} />
      {layout.samples.map((item) => <circle key={`${item.x}-${item.y}`} cx={item.px} cy={item.py} r="3.5" fill="#003170" />)}
      <text x="46" y="14" fontSize="11" fill="#003170">{caption} · passants cumulés (%)</text>
    </svg>
  )
}

function ValueTable({ rows }) {
  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="border-b border-border text-left text-xs text-text-muted">
          <th className="py-1 pr-2 font-medium">Paramètre</th>
          <th className="py-1 pr-2 font-medium">Valeur</th>
          <th className="py-1 pr-2 font-medium">Unité</th>
          <th className="py-1 font-medium">Conditions</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((item) => (
          <tr key={item.id} className="border-b border-border">
            <td className="py-2 pr-2">{item.label}</td>
            <td className="py-2 pr-2">{item.value == null ? 'Absent' : item.originalValue || item.value}</td>
            <td className="py-2 pr-2">{item.originalUnit || '—'}</td>
            <td className="py-2">{item.conditions || '—'}{item.method ? ` · ${item.method}` : ''}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
