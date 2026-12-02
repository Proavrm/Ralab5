import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import GraphicViewport, { PointGlyph } from '@/components/implantation/GraphicViewport'
import { assemblyBounds, noteContentSize } from '@/lib/implantation/assemblyModel'
import { assemblyFromDocument } from '@/lib/implantation/assemblyPersistence'
import { readImplantationRestitution } from '@/services/implantationApi'
import { publicationOptionLabel } from '@/lib/implantation/publicationLabel'
import { publishedViewportLayers } from '@/lib/implantation/publishedView'

export default function PmtImplantationFigure({ feuilleId }) {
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
    enabled: Boolean(feuilleId),
    retry: false,
  })
  const [assembly, setAssembly] = useState(null)
  useEffect(() => {
    setAssembly(query.data ? assemblyFromDocument(query.data) : null)
  }, [query.data])
  const points = query.data?.restitution?.points || []
  if (!assembly || !points.length) return null
  const factor = assembly.calibration?.factor > 0 ? assembly.calibration.factor : null
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '2mm', height: '150mm' }}>
      <div style={{ fontSize: '8pt' }}>{String(query.data.publication_nom || '').trim() ? publicationOptionLabel(query.data) : `${query.data.nom} · révision publiée n° ${query.data.revision_numero}`}</div>
      <div style={{ display: 'flex', gap: '4mm', flex: 1, minHeight: 0 }}>
      <div style={{ position: 'relative', flex: 1, minWidth: 0 }}>
        <GraphicViewport
          presentation
          layers={publishedViewportLayers(assembly)}
          contentBounds={assemblyBounds(assembly)}
          autoFit
          tool="select"
          showNames={false}
          implantations={points}
          metricFactor={factor}
          onLayerContentSize={(id, width, height) => setAssembly((current) => (current ? noteContentSize(current, id, width, height) : current))}
        />
      </div>
      <aside style={{ width: '42mm', fontSize: '8pt', lineHeight: 1.4 }}>
        <strong>Légende</strong>
        {points.map((point) => (
          <div key={`${point.id}-${point.identification}`} style={{ display: 'flex', alignItems: 'center', gap: '1.5mm', marginTop: '1.5mm' }}>
            <PointGlyph symbol={point.symbole} color={point.couleur} realized={point.etat === 'realise'} />
            <span>{point.identification} · {point.etat === 'realise' ? 'réalisé' : 'prévisionnel'}</span>
          </div>
        ))}
      </aside>
      </div>
    </div>
  )
}
