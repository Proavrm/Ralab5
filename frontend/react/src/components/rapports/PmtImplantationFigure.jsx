import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import GraphicViewport, { PointGlyph } from '@/components/implantation/GraphicViewport'
import { assemblyBounds, noteContentSize } from '@/lib/implantation/assemblyModel'
import { assemblyFromDocument } from '@/lib/implantation/assemblyPersistence'
import { readImplantationRestitution } from '@/services/implantationApi'
import { publicationOptionLabel } from '@/lib/implantation/publicationLabel'
import { pointLegend, publishedViewportLayers } from '@/lib/implantation/publishedView'
import { planPointLabel } from '@/lib/pointMetier'

export function implantationPlanReference(document) {
  if (!document || typeof document !== 'object') return ''
  const publication = String(document.publication_nom || '').trim()
  const representation = String(document.nom || '').trim()
  const named = publicationOptionLabel(document)
  if (publication && named) return `${representation ? `${representation} · ` : ''}${named}`
  const number = document.revision_numero
  const hasNumber = number !== undefined && number !== null && number !== ''
  if (representation && hasNumber) return `${representation} · publication n° ${number}`
  return representation || named
}

export default function PmtImplantationFigure({
  feuilleId,
  restitution = null,
  onFrameOrientation = null,
  onPlanReference = null,
  reserveFrame = false,
}) {
  const frozen = restitution && typeof restitution === 'object'
  const absent = frozen && restitution.absent === true
  const query = useQuery({
    queryKey: ['implantation-restitution', feuilleId],
    queryFn: async () => {
      try {
        return await readImplantationRestitution(feuilleId)
      } catch (error) {
        if (error?.status === 404) return null
        throw error
      }
    },
    enabled: Boolean(feuilleId) && !frozen && !reserveFrame,
    retry: false,
  })
  const document = absent ? null : (frozen ? restitution : query.data)
  const [assembly, setAssembly] = useState(null)
  useEffect(() => {
    setAssembly(document ? assemblyFromDocument(document) : null)
  }, [document])
  useEffect(() => {
    const bounds = assembly ? assemblyBounds(assembly) : null
    if (!bounds || !onFrameOrientation) return
    const width = bounds.maxX - bounds.minX
    const height = bounds.maxY - bounds.minY
    if (!(width > 0) || !(height > 0)) return
    onFrameOrientation(width >= height ? 'landscape' : 'portrait')
  }, [assembly, onFrameOrientation])
  const planReference = implantationPlanReference(document)
  useEffect(() => {
    if (onPlanReference) onPlanReference(planReference)
  }, [onPlanReference, planReference])
  const points = (document?.restitution?.points || []).map((point) => ({
    ...point,
    libelle_visible: true,
    identification: frozen
      ? String(point.identification_metier || point.identification || '').trim()
      : planPointLabel(point.identification_metier || point.identification),
  }))
  if (!assembly || !points.length) {
    if (reserveFrame) {
      return (
        <div className="implantation-figure">
          <div style={{ display: 'flex', gap: '3mm', flex: 1, minHeight: 0 }}>
            <div style={{ position: 'relative', flex: 1, minWidth: 0, minHeight: 0 }} />
            <aside className="implantation-legend">
              <strong>Légende</strong>
            </aside>
          </div>
        </div>
      )
    }
    return (
      <p style={{ margin: '4mm', fontSize: '9pt' }}>
        {absent
          ? 'Cette révision ne contient pas de restitution d’implantation figée.'
          : 'La restitution du plan n’est pas encore préparée.'}
      </p>
    )
  }
  const factor = assembly.calibration?.factor > 0 ? assembly.calibration.factor : null
  const legend = pointLegend(points)
  return (
    <div className="implantation-figure">
      <div style={{ fontSize: '8pt', flex: '0 0 auto' }}>
        {planReference}
        {factor ? ` · échelle ${new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 3 }).format(factor)} m/px` : ''}
      </div>
      <div style={{ display: 'flex', gap: '3mm', flex: 1, minHeight: 0 }}>
        <div style={{ position: 'relative', flex: 1, minWidth: 0, minHeight: 0 }}>
          <div style={{ position: 'absolute', inset: 0 }}>
          <GraphicViewport
            presentation
            layers={publishedViewportLayers(assembly)}
            contentBounds={assemblyBounds(assembly)}
            autoFit
            labelAllowance={140}
            tool="select"
            showNames
            implantations={points}
            metricFactor={factor}
            onLayerContentSize={(id, width, height) => setAssembly((current) => (current ? noteContentSize(current, id, width, height) : current))}
          />
          </div>
        </div>
        <aside className="implantation-legend">
          <strong>Légende</strong>
          {legend.map((row) => (
            <div key={`${row.symbole}-${row.couleur}-${row.etat}`} style={{ display: 'flex', alignItems: 'center', gap: '1.5mm', marginTop: '1.5mm' }}>
              <PointGlyph symbol={row.symbole} color={row.couleur} realized={row.etat === 'realise'} />
              <span>{row.libelle}</span>
            </div>
          ))}
        </aside>
      </div>
    </div>
  )
}
