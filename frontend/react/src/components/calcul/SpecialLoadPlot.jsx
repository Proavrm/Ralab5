import { useState } from 'react'

function num(value) {
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

function axleBands(wheels) {
  const groups = new Map()
  wheels.forEach((wheel) => {
    const y = num(wheel.y_m)
    if (y == null) return
    const key = y.toFixed(2)
    if (!groups.has(key)) groups.set(key, [])
    groups.get(key).push(wheel)
  })
  return [...groups.entries()].sort((a, b) => Number(a[0]) - Number(b[0]))
}

function heatColor(ratio) {
  const t = Math.min(1, Math.max(0, ratio))
  const red = Math.round(40 + 200 * t)
  const green = Math.round(90 + 40 * (1 - Math.abs(t - 0.5) * 2))
  const blue = Math.round(180 * (1 - t))
  return `rgb(${red}, ${green}, ${blue})`
}

function seriesFor(carte, mode, state) {
  if (!carte) return null
  if (mode === 'et') return carte.eps_t?.[state] || null
  if (mode === 'ez') return carte.eps_z?.[state] || null
  if (mode === 'd10') return carte.damage_f1?.['10'] || carte.damage_f1?.[10] || null
  if (mode === 'd20') return carte.damage_f1?.['20'] || carte.damage_f1?.[20] || null
  return null
}

const MODES = [
  ['roues', 'roues'],
  ['et', 'εt'],
  ['ez', 'εz'],
  ['d10', 'dommage 10 ans'],
  ['d20', 'dommage 20 ans'],
]

export default function SpecialLoadPlot({ wheels = [], grid, peakT, peakZ, fatigue }) {
  const [mode, setMode] = useState('roues')
  const carte = fatigue?.carte
  const states = Object.keys(carte?.eps_t || {})
  const [state, setState] = useState(states[0] || '')
  const activeState = states.includes(state) ? state : (states[0] || '')
  const values = seriesFor(carte, mode, activeState)
  const drawn = (wheels || []).filter((wheel) => num(wheel.x_m) != null && num(wheel.y_m) != null)
  if (!drawn.length && !values) {
    return <p className="text-[12px] text-text-muted">Aucune roue à dessiner.</p>
  }

  const xs = drawn.map((wheel) => num(wheel.x_m))
  const ys = drawn.map((wheel) => num(wheel.y_m))
  if (grid) {
    ;[grid.x_min, grid.x_max].forEach((value) => { if (num(value) != null) xs.push(num(value)) })
    ;[grid.y_min, grid.y_max].forEach((value) => { if (num(value) != null) ys.push(num(value)) })
  }
  if (num(peakT?.x_m) != null) {
    xs.push(num(peakT.x_m))
    ys.push(num(peakT.y_m))
  }
  if (num(peakZ?.x_m) != null) {
    xs.push(num(peakZ.x_m))
    ys.push(num(peakZ.y_m))
  }
  ;(carte?.x_m || []).forEach((value) => { if (num(value) != null) xs.push(num(value)) })
  ;(carte?.y_m || []).forEach((value) => { if (num(value) != null) ys.push(num(value)) })
  const rawMinX = Math.min(...xs)
  const rawMaxX = Math.max(...xs)
  const rawMinY = Math.min(...ys)
  const rawMaxY = Math.max(...ys)
  const spanX = Math.max(rawMaxX - rawMinX, 1)
  const spanY = Math.max(rawMaxY - rawMinY, 1)
  const padX = Math.max(spanX * 0.15, 0.5)
  const padY = Math.max(spanY * 0.25, 0.8)
  const minX = rawMinX - padX
  const maxX = rawMaxX + padX
  const minY = rawMinY - padY
  const maxY = rawMaxY + padY
  const width = 560
  const height = 300
  const left = 36
  const right = 16
  const top = 16
  const bottom = 28
  const pxPerM = Math.min((width - left - right) / (maxX - minX), (height - top - bottom) / (maxY - minY))
  const sx = (x) => left + (x - minX) * pxPerM
  const sy = (y) => height - bottom - (y - minY) * pxPerM
  const bands = axleBands(drawn)
  const finite = (values || []).map((value) => Number(value)).filter((value) => Number.isFinite(value))
  const vmin = finite.length ? Math.min(...finite) : 0
  const vmax = finite.length ? Math.max(...finite) : 1
  let hotIndex = -1
  if (finite.length) {
    hotIndex = finite.reduce((best, value, index) => (value > finite[best] ? index : best), 0)
  }
  const stride = values && values.length > 2500 ? Math.ceil(values.length / 2500) : 1

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-1">
        {MODES.filter(([id]) => (id !== 'd10' && id !== 'd20') || carte).map(([id, label]) => (
          <button
            key={id}
            type="button"
            className={`rounded border px-2 py-1 text-[11px] ${mode === id ? 'border-[#003170] bg-[#003170] text-white' : 'border-[#dbe1ea] text-[#003170]'}`}
            onClick={() => setMode(id)}
          >
            {label}
          </button>
        ))}
        {mode === 'et' || mode === 'ez' ? (
          <select className="rounded border border-[#dbe1ea] px-2 text-[11px]" value={activeState} onChange={(event) => setState(event.target.value)}>
            {states.length ? states.map((item) => <option key={item} value={item}>{item}</option>) : <option value="">aucun champ</option>}
          </select>
        ) : null}
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="xMidYMid meet" className="h-[300px] w-full shrink-0 rounded border border-[#dbe1ea] bg-white">
        <line x1={sx(minX)} y1={sy(0)} x2={sx(maxX)} y2={sy(0)} stroke="#94a3b8" strokeWidth="1" />
        <line x1={sx(0)} y1={sy(minY)} x2={sx(0)} y2={sy(maxY)} stroke="#94a3b8" strokeWidth="1" />
        <text x={sx(maxX) - 8} y={sy(0) - 4} fontSize="10" fill="#64748b">X</text>
        <text x={sx(0) + 4} y={sy(maxY) + 12} fontSize="10" fill="#64748b">Y</text>
        {num(grid?.x_min) != null && num(grid?.y_min) != null ? (
          <rect
            x={Math.min(sx(num(grid.x_min)), sx(num(grid.x_max)))}
            y={Math.min(sy(num(grid.y_min)), sy(num(grid.y_max)))}
            width={Math.abs(sx(num(grid.x_max)) - sx(num(grid.x_min)))}
            height={Math.abs(sy(num(grid.y_max)) - sy(num(grid.y_min)))}
            fill="#003170"
            opacity="0.06"
            stroke="#003170"
            strokeDasharray="4 3"
          />
        ) : null}
        {values && carte?.x_m ? values.map((value, index) => {
          if (index % stride !== 0) return null
          const amount = Number(value)
          if (!Number.isFinite(amount)) return null
          const ratio = vmax === vmin ? 0.5 : (amount - vmin) / (vmax - vmin)
          return (
            <circle
              key={`h-${index}`}
              cx={sx(Number(carte.x_m[index]))}
              cy={sy(Number(carte.y_m[index]))}
              r="3.2"
              fill={heatColor(ratio)}
              opacity="0.9"
            />
          )
        }) : null}
        {bands.map(([key, group]) => {
          const y = Number(key)
          const x1 = Math.min(...group.map((wheel) => num(wheel.x_m)))
          const x2 = Math.max(...group.map((wheel) => num(wheel.x_m)))
          return (
            <g key={key}>
              <line x1={sx(x1)} y1={sy(y)} x2={sx(x2)} y2={sy(y)} stroke="#003170" strokeWidth="1.2" />
              <text x={sx(x2) + 6} y={sy(y) + 3} fontSize="9" fill="#003170">essieu Y={key} m</text>
            </g>
          )
        })}
        {drawn.map((wheel, index) => {
          const x = num(wheel.x_m)
          const y = num(wheel.y_m)
          const radius = Math.max(num(wheel.radius_m) || 0, 0) * pxPerM
          return (
            <g key={wheel.id || index}>
              <circle cx={sx(x)} cy={sy(y)} r={Math.max(radius, 4)} fill="#e8eef6" stroke="#003170" strokeWidth="1.4" opacity={mode === 'roues' ? 1 : 0.45} />
              <text x={sx(x)} y={sy(y) + 3} textAnchor="middle" fontSize="9" fill="#003170">{wheel.id || index + 1}</text>
            </g>
          )
        })}
        {mode === 'roues' && num(peakT?.x_m) != null ? (
          <g>
            <circle cx={sx(num(peakT.x_m))} cy={sy(num(peakT.y_m))} r="5" fill="#b45309" />
            <text x={sx(num(peakT.x_m)) + 7} y={sy(num(peakT.y_m)) - 6} fontSize="9" fill="#b45309">εt max</text>
          </g>
        ) : null}
        {mode === 'roues' && num(peakZ?.x_m) != null ? (
          <g>
            <rect x={sx(num(peakZ.x_m)) - 4} y={sy(num(peakZ.y_m)) - 4} width="8" height="8" fill="#0f766e" />
            <text x={sx(num(peakZ.x_m)) + 7} y={sy(num(peakZ.y_m)) + 12} fontSize="9" fill="#0f766e">εz max</text>
          </g>
        ) : null}
        {hotIndex >= 0 && carte?.x_m ? (
          <g>
            <circle cx={sx(Number(carte.x_m[hotIndex]))} cy={sy(Number(carte.y_m[hotIndex]))} r="5" fill="none" stroke="#111827" strokeWidth="1.4" />
            <text x={sx(Number(carte.x_m[hotIndex])) + 8} y={sy(Number(carte.y_m[hotIndex])) - 6} fontSize="9" fill="#111827">
              {`X ${Number(carte.x_m[hotIndex]).toFixed(3)}  Y ${Number(carte.y_m[hotIndex]).toFixed(3)}  ${Number(values[hotIndex]).toFixed(3)}`}
            </text>
          </g>
        ) : null}
      </svg>
      {mode !== 'roues' && !values ? (
        <p className="text-[12px] text-text-muted">Aucun champ calculé pour ce mode. Le dommage spatial n&apos;est pas encore lancé.</p>
      ) : null}
    </div>
  )
}
