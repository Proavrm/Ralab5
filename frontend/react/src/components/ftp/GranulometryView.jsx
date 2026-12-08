import { useEffect, useState } from 'react'
import Input, { Select } from '@/components/ui/Input'

const COLORS = ['#5c6b7a', '#8a6a2f', '#3d6b4f', '#7a4e6a']

function curvePaint(curve, index, principal) {
  if (curve.family === 'limite') return { color: '#8a6a2f', dash: '7 4', width: 1.6 }
  if (curve.family === 'statistique') {
    const mean = curve.id === principal
    return { color: mean ? '#003170' : '#1f6b4a', dash: mean ? undefined : '3 2', width: mean ? 2.6 : 1.5 }
  }
  return {
    color: curve.id === principal ? '#003170' : COLORS[index % COLORS.length],
    dash: curve.id === principal ? undefined : '4 3',
    width: curve.id === principal ? 2.4 : 1.4,
  }
}

function principalMark(column, principal) {
  if (column.id !== principal || column.role === 'hors_courbe') return ''
  if (column.family === 'statistique') return ' · moyenne'
  if (column.family === 'limite') return ''
  return ' · formule'
}

export default function GranulometryView({ layout, caption = 'Passants cumulés', editing = false, onChoosePrincipal, onChange }) {
  const [visible, setVisible] = useState(() => new Set(layout?.principalId ? [layout.principalId] : []))
  const [choice, setChoice] = useState(layout?.principalId || '')

  useEffect(() => {
    setChoice(layout?.principalId || '')
    setVisible(new Set(layout?.principalId ? [layout.principalId] : []))
  }, [layout?.principalId, layout?.uncertain])

  if (!layout) return null
  const principal = choice || layout.principalId
  const drawn = (layout.curves || []).filter((curve) => visible.has(curve.id) && curve.samples.length > 1)
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-3 text-xs">
        {layout.uncertain && !principal ? <span>Courbe principale à identifier.</span> : <span>Courbe principale : {layout.curves.find((curve) => curve.id === principal)?.label || '—'}</span>}
        {(layout.curves || []).filter((curve) => curve.id !== principal).map((curve) => (
          <label key={curve.id} className="flex items-center gap-1">
            <input
              type="checkbox"
              checked={visible.has(curve.id)}
              onChange={() => setVisible((current) => {
                const next = new Set(current)
                if (next.has(curve.id)) next.delete(curve.id)
                else next.add(curve.id)
                return next
              })}
            />
            {curve.label}
          </label>
        ))}
        {(layout.curves || []).length > 1 ? (
          <Select aria-label="Courbe principale" value={principal} onChange={(event) => {
            setChoice(event.target.value)
            setVisible(new Set(event.target.value ? [event.target.value] : []))
            onChoosePrincipal?.(event.target.value)
          }}>
            <option value="">Identifier la courbe principale</option>
            {(layout.curves || []).map((curve) => <option key={curve.id || 'courbe'} value={curve.id}>{curve.label}</option>)}
          </Select>
        ) : null}
      </div>
      <svg viewBox={`0 0 ${layout.width} ${layout.height}`} className="h-[min(34rem,62vh)] min-h-[22rem] w-full" role="img" aria-label="Courbe granulométrique">
        {layout.ticksY.map((tick) => (
          <g key={`y-${tick.value}`}>
            <line x1={layout.left || 46} x2={layout.width - (layout.right || 18)} y1={tick.py} y2={tick.py} stroke="#d5dbe4" />
            <text x={(layout.left || 46) - 6} y={tick.py + 3} textAnchor="end" fontSize="12" fill="#5c6b7a">{tick.value}</text>
          </g>
        ))}
        {layout.ticksX.map((tick) => (
          <g key={`x-${tick.value}`}>
            <line x1={tick.px} x2={tick.px} y1={layout.top || 18} y2={layout.height - (layout.bottom || 36)} stroke="#e6ebf1" />
            <text x={tick.px} y={layout.height - 16} textAnchor="middle" fontSize="12" fill="#5c6b7a">{tick.value}</text>
          </g>
        ))}
        {(layout.curves || []).some((curve) => curve.family) ? (
          <text x={layout.left || 46} y={layout.height - 4} fontSize="11" fill="#5c6b7a">Limites normatives en ocre. Courbes statistiques en vert. Moyenne en bleu continu.</text>
        ) : null}
        {drawn.map((curve, index) => {
          const paint = curvePaint(curve, index, principal)
          const path = curve.samples.map((item) => `${item.px},${item.py}`).join(' ')
          return (
            <g key={curve.id || 'courbe'}>
              <polyline fill="none" stroke={paint.color} strokeWidth={paint.width} strokeDasharray={paint.dash} points={path} />
              {curve.samples.map((item) => <circle key={`${curve.id}-${item.x}-${item.y}`} cx={item.px} cy={item.py} r="3" fill={paint.color} />)}
            </g>
          )
        })}
        <text x="46" y="14" fontSize="11" fill="#003170">{caption} · passants cumulés (%)</text>
      </svg>
      {layout.table ? (
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs text-text-muted">
                <th className="py-1 pr-2 font-medium">Tamis</th>
                {layout.table.columns.map((column) => (
                  <th key={column.id || 'courbe'} className={`py-1 pr-2 font-medium ${column.id === principal ? 'text-[#003170]' : ''}`}>
                    {column.label}{principalMark(column, principal)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {layout.table.rows.map((row) => (
                <tr key={row.sieve} className="border-b border-border">
                  <td className="py-1 pr-2">{row.sieve}</td>
                  {layout.table.columns.map((column) => {
                    const cell = row.cells[column.id]
                    const shown = cell?.absent || cell?.y == null ? (column.family || column.role === 'hors_courbe' ? '' : '—') : cell.y
                    return (
                      <td key={column.id || 'courbe'} className={`py-1 pr-2 ${column.id === principal ? 'bg-[#f4f7fb] font-medium' : ''}`}>
                        {editing && cell?.cle ? (
                          <Input aria-label={`${column.label} ${row.sieve}`} value={cell.y ?? ''} placeholder="—" onChange={(event) => onChange?.(cell.cle, event.target.value)} />
                        ) : shown}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  )
}
