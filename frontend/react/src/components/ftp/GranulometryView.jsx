import { useEffect, useState } from 'react'
import Input, { Select } from '@/components/ui/Input'

const COLORS = ['#5c6b7a', '#8a6a2f', '#3d6b4f', '#7a4e6a']
const GROUPS = {
  specification: { color: '#003170', dash: undefined, fill: 'rgba(0,49,112,0.12)' },
  tolerance: { color: '#8a6a2f', dash: '7 4', fill: 'rgba(138,106,47,0.12)' },
  fabrication: { color: '#1f6b4a', dash: '2 3', fill: 'rgba(31,107,74,0.12)' },
  moyenne: { color: '#003170', dash: undefined, fill: 'transparent' },
  enveloppe: { color: '#5c6b7a', dash: '1 3', fill: 'rgba(92,107,122,0.10)' },
}

function curvePaint(curve, index, principal) {
  if (curve.groupe && GROUPS[curve.groupe]) {
    const group = GROUPS[curve.groupe]
    return { color: group.color, dash: curve.groupe === 'moyenne' ? undefined : group.dash, width: curve.groupe === 'moyenne' ? 2.6 : 1.6 }
  }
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

function bandPath(curves, lowerTest, upperTest) {
  const lower = curves.find(lowerTest)
  const upper = curves.find(upperTest)
  if (!lower || !upper) return ''
  const shared = lower.samples.filter((sample) => upper.samples.some((item) => item.x === sample.x))
  if (shared.length < 2) return ''
  const forward = shared.map((sample) => `${sample.px},${sample.py}`)
  const backward = [...shared].reverse().map((sample) => {
    const other = upper.samples.find((item) => item.x === sample.x)
    return `${other.px},${other.py}`
  })
  return [...forward, ...backward].join(' ')
}

function markerSafe(value) {
  return String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
}

function principalMark(column, principal) {
  if (column.id !== principal || column.role === 'hors_courbe') return ''
  if (column.family === 'statistique') return ' · moyenne'
  if (column.family === 'limite') return ''
  return ' · formule'
}

function visibleIds(layout) {
  if (layout?.mode === 'granulats') return (layout.curves || []).map((curve) => curve.id)
  if (layout?.principalId) return [layout.principalId]
  const curves = layout?.curves || []
  return curves.length === 1 ? [curves[0].id] : []
}

export default function GranulometryView({ layout, caption = 'Passants cumulés', editing = false, onChoosePrincipal, onChange }) {
  const aggregate = layout?.mode === 'granulats'
  const [visible, setVisible] = useState(() => new Set(visibleIds(layout)))
  const [choice, setChoice] = useState(layout?.principalId || '')
  const signature = aggregate
    ? (layout?.curves || []).map((curve) => curve.id).join('|')
    : `${layout?.principalId || ''}|${layout?.uncertain ? '1' : '0'}`

  useEffect(() => {
    setChoice(layout?.principalId || '')
    setVisible(new Set(visibleIds(layout)))
  }, [signature])

  if (!layout) return null
  const principal = aggregate ? '' : (choice || layout.principalId)
  const drawn = (layout.curves || []).filter((curve) => visible.has(curve.id) && (curve.samples.length > 1 || curve.trace === 'marqueur'))
  const bands = aggregate ? [
    ['fabrication', (curve) => curve.trace !== 'marqueur' && curve.groupe === 'fabrication' && /xf-/i.test(markerSafe(curve.label)), (curve) => curve.trace !== 'marqueur' && curve.groupe === 'fabrication' && /xf\+/i.test(markerSafe(curve.label))],
    ['enveloppe', (curve) => curve.trace !== 'marqueur' && curve.groupe === 'enveloppe' && /min/i.test(markerSafe(curve.label)), (curve) => curve.trace !== 'marqueur' && curve.groupe === 'enveloppe' && /max/i.test(markerSafe(curve.label))],
  ] : []
  return (
    <div className="grid gap-3 lg:grid-cols-[minmax(0,1.5fr)_minmax(16rem,0.9fr)]">
      <div className="flex flex-wrap items-center gap-3 text-xs lg:col-span-2">
        {aggregate ? (layout.groupes || []).map((group) => {
          const members = (layout.curves || []).filter((curve) => curve.groupe === group.id)
          const shown = members.some((curve) => visible.has(curve.id))
          return (
            <label key={group.id} className="flex items-center gap-1">
              <input
                type="checkbox"
                checked={shown}
                onChange={() => setVisible((current) => {
                  const next = new Set(current)
                  for (const curve of members) {
                    if (shown) next.delete(curve.id)
                    else next.add(curve.id)
                  }
                  return next
                })}
              />
              <span style={{ color: GROUPS[group.id]?.color }}>{group.label}</span>
              {group.detail ? <span className="text-text-muted">· {group.detail}</span> : null}
            </label>
          )
        }) : (
          <>
            {layout.uncertain && !principal ? <span>Courbe de formulation à identifier.</span> : <span>{layout.curves.find((curve) => curve.id === principal)?.label || 'Courbe de formulation'}</span>}
            {(layout.curves || []).map((curve) => (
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
                const value = event.target.value
                setChoice(value)
                if (value) setVisible((current) => new Set([...current, value]))
                onChoosePrincipal?.(value)
              }}>
                <option value="">Identifier la courbe principale</option>
                {(layout.curves || []).map((curve) => <option key={curve.id || 'courbe'} value={curve.id}>{curve.label}</option>)}
              </Select>
            ) : null}
          </>
        )}
      </div>
      <svg viewBox={`0 0 ${layout.width} ${layout.height}`} className="h-[min(34rem,62vh)] min-h-[22rem] w-full" role="img" aria-label="Courbe granulométrique">
        {(layout.ticksYMinor || []).map((tick) => (
          <line key={`ym-${tick.value}`} x1={layout.left || 46} x2={layout.width - (layout.right || 18)} y1={tick.py} y2={tick.py} stroke="#eef2f6" />
        ))}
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
        <text x={layout.left || 46} y={layout.height - 28} textAnchor="start" fontSize="11" fill="#5c6b7a">Tamis (mm), échelle logarithmique</text>
        <text x="16" y={layout.top || 18} fontSize="11" fill="#5c6b7a" transform={`rotate(-90 16 ${(layout.top || 18) + 70})`}>Passant (%)</text>
        {bands.map(([id, lower, upper]) => {
          const active = (layout.curves || []).some((curve) => curve.groupe === id && visible.has(curve.id))
          const path = active ? bandPath(drawn, lower, upper) : ''
          if (!path) return null
          return <polygon key={id} points={path} fill={GROUPS[id].fill} stroke="none" />
        })}
        {drawn.map((curve, index) => {
          const paint = curvePaint(curve, index, principal)
          const path = curve.samples.map((item) => `${item.px},${item.py}`).join(' ')
          return (
            <g key={curve.id || 'courbe'}>
              {curve.trace === 'marqueur' ? null : <polyline fill="none" stroke={paint.color} strokeWidth={paint.width} strokeDasharray={paint.dash} points={path} />}
              {curve.samples.map((item) => (
                <circle key={`${curve.id}-${item.x}-${item.y}`} cx={item.px} cy={item.py} r={curve.trace === 'marqueur' ? 4.5 : 3} fill={paint.color}>
                  <title>{`${curve.label} · tamis ${item.x} mm · passant ${item.y} %`}</title>
                </circle>
              ))}
            </g>
          )
        })}
        <text x="46" y="14" fontSize="11" fill="#003170">{caption} · passants cumulés (%)</text>
      </svg>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-[#172033] lg:col-span-2">
        {drawn.map((curve, index) => {
          const paint = curvePaint(curve, index, principal)
          return (
            <span key={curve.id || `legende-${index}`} className="inline-flex items-center gap-1">
              <svg width="28" height="10" aria-hidden="true">
                <line x1="1" x2="18" y1="5" y2="5" stroke={paint.color} strokeWidth={paint.width} strokeDasharray={paint.dash || undefined} />
                <circle cx="22" cy="5" r="3" fill={paint.color} />
              </svg>
              {curve.label}
            </span>
          )
        })}
      </div>
      {layout.table ? (
        <div className="overflow-x-auto lg:max-h-[34rem]">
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
