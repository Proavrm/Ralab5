import { useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ExternalLink } from 'lucide-react'
import { api } from '@/services/api'
import {
  ESSAIS_CONSIGNES_FIELD,
  getCatalogItem,
  getEssaiDisplayParts,
  parseConsignesSelection,
} from '@/lib/consignesCatalog'
import { buildEssaiOpenPath, resolveEssaiCodeFromRecord } from '@/lib/essaiFeuilleRoutes'
import { buildPathWithReturnTo } from '@/lib/detailNavigation'

function buildConsignesRows(rawValue, essaisGroups, rstCodeCatalog) {
  const parsed = parseConsignesSelection(ESSAIS_CONSIGNES_FIELD, rawValue, essaisGroups)
  const rows = []

  for (const code of parsed.codes) {
    const item = getCatalogItem(ESSAIS_CONSIGNES_FIELD, code, essaisGroups)
    if (item) {
      const parts = getEssaiDisplayParts(item, rstCodeCatalog)
      rows.push({
        key: `item-${code}`,
        code: parts.code || code,
        essai: parts.title || parts.label || '—',
        reference: parts.reference || parts.label || '—',
      })
      continue
    }
    rows.push({
      key: `code-${code}`,
      code,
      essai: '—',
      reference: '—',
    })
  }

  for (const token of parsed.unknown) {
    rows.push({
      key: `unknown-${token}`,
      code: token,
      essai: 'Hors catalogue',
      reference: '—',
    })
  }

  return rows
}

export default function PreparationEssaisTable({
  preparation = {},
  preparationHref = '',
  essais = [],
  returnTo = '',
}) {
  const navigate = useNavigate()
  const { data: essaisCatalog, isLoading } = useQuery({
    queryKey: ['consignes-essais-catalog'],
    queryFn: () => api.get('/demandes_rst/configuration/consignes-essais-catalog'),
    staleTime: 5 * 60 * 1000,
  })

  const essaisGroups = essaisCatalog?.groups || []
  const rstCodeCatalog = essaisCatalog?.rst_codes || []

  const consignesRows = useMemo(
    () => buildConsignesRows(preparation?.types_essais_prevus, essaisGroups, rstCodeCatalog),
    [preparation?.types_essais_prevus, essaisGroups, rstCodeCatalog],
  )

  const realEssais = useMemo(
    () => (Array.isArray(essais) ? essais : []).filter((item) => item?.uid || item?.id),
    [essais],
  )

  function openEssai(essai) {
    const path = buildEssaiOpenPath(essai, returnTo)
      || buildPathWithReturnTo(`/essais/${encodeURIComponent(String(essai.uid || essai.id))}`, returnTo)
    if (path) navigate(path)
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="rounded-[10px] border border-[#dbe1ea] bg-[#f8fafc] px-4 py-3 text-[12px] leading-relaxed text-[#69758a]">
        Essais créés sur la demande — cliquez une ligne pour ouvrir la feuille / fiche.
        La préparation sert à cadrer et créer les essais.
      </div>

      {realEssais.length ? (
        <div className="overflow-x-auto rounded-[14px] border border-[#dbe1ea]">
          <table className="w-full min-w-[640px] border-collapse text-xs">
            <thead>
              <tr className="border-b border-[#dbe1ea] bg-[#f8fafc] text-left">
                <th className="px-3 py-2 font-bold uppercase tracking-[.06em] text-[#69758a]">Référence</th>
                <th className="px-3 py-2 font-bold uppercase tracking-[.06em] text-[#69758a]">Code</th>
                <th className="px-3 py-2 font-bold uppercase tracking-[.06em] text-[#69758a]">Essai</th>
                <th className="px-3 py-2 font-bold uppercase tracking-[.06em] text-[#69758a]">Statut</th>
                <th className="px-3 py-2 font-bold uppercase tracking-[.06em] text-[#69758a]">Échantillon</th>
              </tr>
            </thead>
            <tbody>
              {realEssais.map((essai) => {
                const code = resolveEssaiCodeFromRecord(essai) || '—'
                const uid = essai.uid || essai.id
                return (
                  <tr
                    key={uid}
                    className="border-b border-[#edf1f7] last:border-b-0 cursor-pointer hover:bg-[#f3f6fb]"
                    onClick={() => openEssai(essai)}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter' || event.key === ' ') {
                        event.preventDefault()
                        openEssai(essai)
                      }
                    }}
                    tabIndex={0}
                    role="link"
                  >
                    <td className="px-3 py-2.5 font-black text-[#003170]">
                      {essai.reference || `Essai #${uid}`}
                    </td>
                    <td className="px-3 py-2.5 font-bold text-[#003170]">{code}</td>
                    <td className="px-3 py-2.5 text-[#172033]">{essai.type_essai || code}</td>
                    <td className="px-3 py-2.5 text-[#69758a]">{essai.statut || '—'}</td>
                    <td className="px-3 py-2.5 text-[#69758a]">
                      {essai.echantillon_reference || '—'}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="rounded-[14px] border border-dashed border-[#dbe1ea] bg-[#f8fafc] px-4 py-6 text-center text-[13px] text-[#69758a]">
          Aucun essai créé pour cette demande pour l&apos;instant.
          {preparationHref ? (
            <>
              {' '}
              Passez par la préparation pour en créer.
            </>
          ) : null}
        </div>
      )}

      {isLoading ? (
        <p className="text-[12px] text-[#69758a]">Chargement des consignes…</p>
      ) : consignesRows.length ? (
        <details className="rounded-[12px] border border-[#edf1f7] bg-white px-3 py-2">
          <summary className="cursor-pointer select-none text-[11px] font-bold uppercase tracking-[.06em] text-[#69758a]">
            Types retenus en préparation ({consignesRows.length})
          </summary>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full min-w-[480px] border-collapse text-xs">
              <thead>
                <tr className="border-b border-[#edf1f7] text-left">
                  <th className="px-2 py-1.5 font-bold text-[#69758a]">Code RST</th>
                  <th className="px-2 py-1.5 font-bold text-[#69758a]">Essai</th>
                  <th className="px-2 py-1.5 font-bold text-[#69758a]">Norme / référence</th>
                </tr>
              </thead>
              <tbody>
                {consignesRows.map((row) => (
                  <tr key={row.key} className="border-b border-[#f3f6fb] last:border-b-0">
                    <td className="px-2 py-1.5 font-bold text-[#003170]">{row.code || '—'}</td>
                    <td className="px-2 py-1.5 text-[#172033]">{row.essai}</td>
                    <td className="px-2 py-1.5 text-[#69758a]">{row.reference}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      ) : null}

      {preparationHref ? (
        <p className="text-[11px] text-text-muted">
          <a
            href={preparationHref}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 font-bold text-[#003170] hover:underline"
          >
            Ouvrir la préparation
            <ExternalLink size={11} />
          </a>
          {' '}
          (cadrage / création)
        </p>
      ) : null}
    </div>
  )
}
