import { useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { FicheMain, FichePageShell, FicheTopbar, SectionCard } from '@/components/layout/FicheLayout'
import {
  categoryLabel,
  familyLabel,
  parameterByCode,
  statusLabel,
} from '@/lib/ftp/demoData'
import { useFtpDemo } from '@/lib/ftp/FtpDemoProvider'
import { visibleSections } from '@/lib/ftp/sections'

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
  const sections = visibleSections(
    product ? { ...product, documents, uses } : null,
    values,
  )
  const [active, setActive] = useState(sections[0]?.id || 'identification')
  const shown = sections.some((item) => item.id === active) ? active : sections[0]?.id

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

  const characteristics = values.filter((item) => item.nature !== 'performance')
  const performances = values.filter((item) => item.nature === 'performance')

  return (
    <FichePageShell>
      <FicheTopbar
        eyebrow={`${familyLabel(product.familyCode)} · ${categoryLabel(product.categoryCode)}`}
        title={product.designation}
        backLabel="Référentiel FTP"
        onBack={() => navigate('/ftp')}
      >
        <span className="rounded-full bg-bg px-2 py-1 text-xs text-text">{statusLabel(product.status)}</span>
      </FicheTopbar>
      <FicheMain>
        <p className="text-xs text-text-muted">Jeu d’illustration. Les sections vides pour cette famille ne sont pas affichées.</p>
        <div className="flex flex-wrap gap-2">
          {sections.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-pressed={shown === item.id}
              className={`rounded border px-2 py-1 text-xs ${shown === item.id ? 'border-nge bg-nge text-white' : 'border-border bg-surface'}`}
              onClick={() => setActive(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>

        {shown === 'identification' ? (
          <SectionCard title="Identification">
            <dl className="grid gap-2 text-sm sm:grid-cols-2">
              <div><dt className="text-xs text-text-muted">Référence</dt><dd>{product.reference}</dd></div>
              <div><dt className="text-xs text-text-muted">Famille</dt><dd>{familyLabel(product.familyCode)}</dd></div>
              <div><dt className="text-xs text-text-muted">Catégorie</dt><dd>{categoryLabel(product.categoryCode)}</dd></div>
              <div><dt className="text-xs text-text-muted">Versions</dt><dd>{product.versions.map((item) => item.label).join(', ')}</dd></div>
            </dl>
          </SectionCard>
        ) : null}

        {shown === 'acteurs' ? (
          <SectionCard title="Fabricants, fournisseurs et sites">
            <dl className="grid gap-2 text-sm sm:grid-cols-2">
              <div><dt className="text-xs text-text-muted">Fabricant</dt><dd>{product.manufacturerName || names(demo.manufacturers, [product.manufacturerId])}</dd></div>
              <div><dt className="text-xs text-text-muted">Fournisseurs</dt><dd>{product.supplierName || names(demo.suppliers, product.supplierIds)}</dd></div>
              <div><dt className="text-xs text-text-muted">Sites</dt><dd>{product.siteNames?.join(', ') || names(demo.sites, product.siteIds)}</dd></div>
            </dl>
          </SectionCard>
        ) : null}

        {shown === 'formulations' ? (
          <SectionCard title="Formulations">
            {product.formulations.map((item) => (
              <p key={item.id} className="text-sm">{item.label} · sites {names(demo.sites, item.siteIds)}</p>
            ))}
          </SectionCard>
        ) : null}

        {shown === 'composition' ? (
          <SectionCard title="Composition">
            {product.composition.map((item) => (
              <p key={item.label} className="text-sm">{item.label} · {item.value}</p>
            ))}
          </SectionCard>
        ) : null}

        {shown === 'caracteristiques' || shown === 'performances' ? (
          <SectionCard title={shown === 'performances' ? 'Performances' : 'Caractéristiques techniques'}>
            <ValueTable rows={shown === 'performances' ? performances : characteristics} />
          </SectionCard>
        ) : null}

        {shown === 'domaine' ? (
          <SectionCard title="Domaine d'emploi">
            <p className="text-sm">{product.domaineEmploi}</p>
          </SectionCard>
        ) : null}

        {shown === 'documents' ? (
          <SectionCard title="Documents">
            {documents.map((item) => (
              <button key={item.id} type="button" className="block text-left text-sm text-nge" onClick={() => navigate(`/ftp/documents/${item.id}`)}>
                {item.fileName} · révision {item.revision || '—'} · {statusLabel(item.status)}
              </button>
            ))}
          </SectionCard>
        ) : null}

        {shown === 'historique' ? (
          <SectionCard title="Historique">
            {product.history.map((item) => (
              <p key={item.id} className="text-sm">{item.at} · {item.label}</p>
            ))}
          </SectionCard>
        ) : null}

        {shown === 'utilisations' ? (
          <SectionCard title="Utilisations" subtitle="Les valeurs capturées ne suivent pas une correction ultérieure du référentiel.">
            {uses.map((item) => (
              <div key={item.id} className="text-sm">
                <p>{item.label} · {item.capturedAt} · version {product.versions.find((version) => version.id === item.versionId)?.label}</p>
                {item.values.map((value) => (
                  <p key={value.parameterCode} className="text-text-muted">Valeur utilisée : {value.value} {value.unit}. Valeur actuelle : {values.find((entry) => entry.parameterCode === value.parameterCode)?.value ?? '—'} {values.find((entry) => entry.parameterCode === value.parameterCode)?.normalizedUnit || ''}</p>
                ))}
              </div>
            ))}
          </SectionCard>
        ) : null}
      </FicheMain>
    </FichePageShell>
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
