import { useMemo } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { FicheMain, FichePageShell, FicheTopbar, SectionCard } from '@/components/layout/FicheLayout'
import {
  categoryLabel,
  familyLabel,
  parameterByCode,
  statusLabel,
} from '@/lib/ftp/demoData'
import { useFtpDemo } from '@/lib/ftp/FtpDemoProvider'
import { sheetContent, visibleSections } from '@/lib/ftp/sections'

function names(list, ids = [], fallback = '') {
  const found = ids.map((id) => list.find((item) => item.id === id)?.name).filter(Boolean)
  if (found.length) return found.join(', ')
  return fallback || '—'
}

export default function FtpProduitPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const demo = useFtpDemo()
  const product = demo.products.find((item) => item.id === id) || null
  const values = useMemo(() => (
    demo.values
      .filter((item) => item.productId === id)
      .map((item) => ({
        ...item,
        nature: parameterByCode(item.parameterCode)?.nature || (item.parameterCode === 'teneur_liant' ? 'composition' : 'caracteristique'),
        label: parameterByCode(item.parameterCode)?.label || item.label || item.parameterCode,
      }))
  ), [demo.values, id])
  const documents = demo.documents.filter((item) => item.productIds?.includes(id) || product?.documentIds?.includes(item.id))
  const uses = demo.uses.filter((item) => item.productId === id)
  const viewed = product ? { ...product, documents, uses } : null
  const frames = visibleSections(viewed, values)
  const content = sheetContent(viewed, values)
  const shown = new Set(frames.map((item) => item.id))

  if (!product) {
    return (
      <FichePageShell>
        <FicheTopbar eyebrow="Référentiels techniques" title="Produit introuvable" backLabel="Retour" onBack={() => navigate('/ftp')} />
        <FicheMain>
          <p className="text-sm text-text-muted">Cette fiche ne fait pas partie du jeu d’illustration.</p>
        </FicheMain>
      </FichePageShell>
    )
  }

  const bothMeasures = content.characteristics.length > 0 && content.performances.length > 0

  return (
    <FichePageShell>
      <FicheTopbar
        eyebrow={`${familyLabel(product.familyCode)} · ${categoryLabel(product.categoryCode)}`}
        title={product.designation}
        subtitle="Fiche technique"
        backLabel="Référentiel FTP"
        onBack={() => navigate('/ftp')}
      >
        <span className="rounded-full bg-bg px-2 py-1 text-xs text-text">{statusLabel(product.status)}</span>
      </FicheTopbar>
      <FicheMain>
        {shown.has('identification') ? (
          <SectionCard title="Identification et acteurs">
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div><dt className="text-xs text-text-muted">Référence</dt><dd>{product.reference}</dd></div>
              <div><dt className="text-xs text-text-muted">Famille</dt><dd>{familyLabel(product.familyCode)}</dd></div>
              <div><dt className="text-xs text-text-muted">Catégorie</dt><dd>{categoryLabel(product.categoryCode)}</dd></div>
              {content.hasActors ? (
                <>
                  <div><dt className="text-xs text-text-muted">Fabricant</dt><dd>{product.manufacturerName || names(demo.manufacturers, [product.manufacturerId])}</dd></div>
                  <div><dt className="text-xs text-text-muted">Fournisseurs</dt><dd>{product.supplierName || names(demo.suppliers, product.supplierIds)}</dd></div>
                  <div><dt className="text-xs text-text-muted">Sites</dt><dd>{product.siteNames?.join(', ') || names(demo.sites, product.siteIds)}</dd></div>
                </>
              ) : null}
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
                    <p key={item.id} className="text-sm">{item.label} · sites {names(demo.sites, item.siteIds)}</p>
                  ))}
                </div>
              ) : null}
              {content.formulation.composition.length || content.formulation.values.length ? (
                <div>
                  <p className="mb-1 text-xs text-text-muted">Composition</p>
                  {content.formulation.composition.map((item) => (
                    <p key={item.label} className="text-sm">{item.label} · {item.value}</p>
                  ))}
                  {content.formulation.values.map((item) => (
                    <p key={item.id} className="text-sm">{item.label} · {item.value == null ? 'Absent' : item.originalValue || item.value} {item.originalUnit || ''}</p>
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
              <CurveBlock key={item.id || item.libelle || item.label} series={item} />
            ))}
            {content.compositionAsTable ? (
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border text-left text-xs text-text-muted">
                    <th className="py-1 pr-2 font-medium">Repère</th>
                    <th className="py-1 font-medium">Valeur</th>
                  </tr>
                </thead>
                <tbody>
                  {content.formulation.composition.map((item) => (
                    <tr key={item.label} className="border-b border-border">
                      <td className="py-2 pr-2">{item.label}</td>
                      <td className="py-2">{item.value}</td>
                    </tr>
                  ))}
                  {content.formulation.values.map((item) => (
                    <tr key={item.id} className="border-b border-border">
                      <td className="py-2 pr-2">{item.label}</td>
                      <td className="py-2">{item.value == null ? 'Absent' : item.originalValue || item.value} {item.originalUnit || ''}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : null}
          </SectionCard>
        ) : null}

        {shown.has('domaine') ? (
          <SectionCard title="Domaine d'emploi">
            <p className="text-sm">{product.domaineEmploi}</p>
          </SectionCard>
        ) : null}

        {shown.has('documents') ? (
          <SectionCard title="Documents sources">
            {documents.map((item) => (
              <button key={item.id} type="button" className="block text-left text-sm text-nge" onClick={() => navigate(`/ftp/documents/${item.id}`)}>
                {item.fileName} · révision {item.revision || '—'} · {statusLabel(item.status)}
              </button>
            ))}
          </SectionCard>
        ) : null}

        {shown.has('historique') ? (
          <SectionCard title="Historique des versions et utilisations">
            {product.versions?.length ? (
              <details open className="border-b border-border py-2">
                <summary className="cursor-pointer text-sm font-medium">Versions</summary>
                {product.versions.map((item) => (
                  <p key={item.id} className="mt-1 text-sm text-text-muted">{item.label} · {statusLabel(item.status)} · {item.validFrom || '—'}</p>
                ))}
              </details>
            ) : null}
            {product.history?.length ? (
              <details open className="border-b border-border py-2">
                <summary className="cursor-pointer text-sm font-medium">Événements</summary>
                {product.history.map((item) => (
                  <p key={item.id} className="mt-1 text-sm text-text-muted">{item.at} · {item.label}</p>
                ))}
              </details>
            ) : null}
            {uses.length ? (
              <details className="py-2">
                <summary className="cursor-pointer text-sm font-medium">Utilisations</summary>
                <p className="mt-1 text-xs text-text-muted">Les valeurs capturées ne suivent pas une correction ultérieure du référentiel.</p>
                {uses.map((item) => (
                  <div key={item.id} className="mt-2 text-sm">
                    <p>{item.label} · {item.capturedAt} · version {product.versions.find((version) => version.id === item.versionId)?.label}</p>
                    {item.values.map((value) => (
                      <p key={value.parameterCode} className="text-text-muted">Valeur utilisée : {value.value} {value.unit}. Valeur actuelle : {values.find((entry) => entry.parameterCode === value.parameterCode)?.value ?? '—'} {values.find((entry) => entry.parameterCode === value.parameterCode)?.normalizedUnit || ''}</p>
                    ))}
                  </div>
                ))}
              </details>
            ) : null}
          </SectionCard>
        ) : null}
      </FicheMain>
    </FichePageShell>
  )
}

function CurveBlock({ series }) {
  const points = series.points || series.rows || []
  const title = series.libelle || series.label || series.famille_serie || 'Série'
  if (!points.length) {
    return <p className="text-sm">{title}</p>
  }
  return (
    <div className="mb-3">
      <p className="mb-1 text-xs text-text-muted">{title}</p>
      <table className="w-full text-sm">
        <tbody>
          {points.map((point, index) => (
            <tr key={point.id || index} className="border-b border-border">
              <td className="py-1 pr-2">{point.x ?? point.libelle ?? point.label ?? index + 1}</td>
              <td className="py-1">{point.y ?? point.valeur ?? point.value ?? '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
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
          <th className="py-1 pr-2 font-medium">Conditions</th>
          <th className="py-1 font-medium">Provenance</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((item) => (
          <tr key={item.id} className="border-b border-border">
            <td className="py-2 pr-2">{item.label}</td>
            <td className="py-2 pr-2">{item.value == null ? 'Absent' : item.originalValue || item.value}</td>
            <td className="py-2 pr-2">{item.originalUnit}{item.normalizedUnit && item.normalizedUnit !== item.originalUnit ? ` → ${item.normalizedUnit}` : ''}</td>
            <td className="py-2 pr-2">{item.conditions || '—'} · {item.method || '—'}</td>
            <td className="py-2">p. {item.page ?? '—'} · {item.location || '—'} · confiance {item.confidence ?? '—'}, non validante · {statusLabel(item.status)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
