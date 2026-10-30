import { useMemo } from 'react'

const NGE = '#003170'
const MUTED = '#69758a'
const GRID = '#d7dee8'
const INK = '#172033'
const PAPER = '#ffffff'
const POINT = '#c45c00'

/** Vertices: argile (haut), sables (bas gauche), limons (bas droit). */
function ternaryToXy(argile, limon, sable, width, height, pad) {
  const a = Math.max(0, Number(argile) || 0) / 100
  const l = Math.max(0, Number(limon) || 0) / 100
  const s = Math.max(0, Number(sable) || 0) / 100
  const top = { x: width / 2, y: pad }
  const bl = { x: pad, y: height - pad }
  const br = { x: width - pad, y: height - pad }
  return {
    x: top.x * a + br.x * l + bl.x * s,
    y: top.y * a + br.y * l + bl.y * s,
  }
}

function gridPolyline(kind, pct, width, height, pad) {
  // kind: 'A' constant argile, 'L' constant limon, 'S' constant sable
  const t = pct
  if (kind === 'A') {
    const p1 = ternaryToXy(t, 100 - t, 0, width, height, pad)
    const p2 = ternaryToXy(t, 0, 100 - t, width, height, pad)
    return `${p1.x},${p1.y} ${p2.x},${p2.y}`
  }
  if (kind === 'L') {
    const p1 = ternaryToXy(100 - t, t, 0, width, height, pad)
    const p2 = ternaryToXy(0, t, 100 - t, width, height, pad)
    return `${p1.x},${p1.y} ${p2.x},${p2.y}`
  }
  const p1 = ternaryToXy(100 - t, 0, t, width, height, pad)
  const p2 = ternaryToXy(0, 100 - t, t, width, height, pad)
  return `${p1.x},${p1.y} ${p2.x},${p2.y}`
}

export default function TxTextureTriangleChart({
  argilesPct = null,
  limonsPct = null,
  sablesPct = null,
  classeTexture = '',
  compact = false,
}) {
  const W = compact ? 300 : 640
  const H = compact ? 270 : 560
  const PAD = compact ? 34 : 56
  const labelFs = compact ? 9 : 12
  const pointR = compact ? 5 : 7

  const top = { x: W / 2, y: PAD }
  const bl = { x: PAD, y: H - PAD }
  const br = { x: W - PAD, y: H - PAD }
  const outline = `${top.x},${top.y} ${br.x},${br.y} ${bl.x},${bl.y}`

  const ready = [argilesPct, limonsPct, sablesPct].every((v) => Number.isFinite(Number(v)))
  const point = useMemo(() => {
    if (!ready) return null
    return ternaryToXy(argilesPct, limonsPct, sablesPct, W, H, PAD)
  }, [ready, argilesPct, limonsPct, sablesPct, W, H, PAD])

  const ticks = [20, 40, 60, 80]

  return (
    <div className={`w-full rounded-[10px] border border-border bg-white ${compact ? 'p-1.5' : 'p-3'}`}>
      <div className={`mb-1 flex flex-wrap items-baseline justify-between gap-1 ${compact ? 'px-0.5' : ''}`}>
        <div className={`font-black uppercase tracking-[.06em] text-[#003170] ${compact ? 'text-[9px]' : 'text-[12px]'}`}>
          Triangle des textures
        </div>
        {classeTexture ? (
          <div className={`font-bold text-[#172033] ${compact ? 'text-[9px]' : 'text-[12px]'}`}>
            Classe : <span className="text-[#003170]">{classeTexture}</span>
          </div>
        ) : null}
      </div>

      <svg
        viewBox={`0 0 ${W} ${H}`}
        className={`mx-auto block w-full ${compact ? 'max-w-[300px]' : 'max-w-[640px]'}`}
        role="img"
        aria-label="Triangle des textures"
      >
        <rect x="0" y="0" width={W} height={H} fill={PAPER} />

        {ticks.map((pct) => (
          <g key={`grid-${pct}`}>
            <polyline points={gridPolyline('A', pct, W, H, PAD)} fill="none" stroke={GRID} strokeWidth="0.8" />
            <polyline points={gridPolyline('L', pct, W, H, PAD)} fill="none" stroke={GRID} strokeWidth="0.8" />
            <polyline points={gridPolyline('S', pct, W, H, PAD)} fill="none" stroke={GRID} strokeWidth="0.8" />
          </g>
        ))}

        <polygon points={outline} fill="rgba(0,49,112,0.03)" stroke={NGE} strokeWidth="1.4" />

        <text x={top.x} y={top.y - 10} textAnchor="middle" fontSize={labelFs} fontWeight="700" fill={NGE}>
          Argiles
        </text>
        <text x={bl.x - 2} y={bl.y + 16} textAnchor="start" fontSize={labelFs} fontWeight="700" fill={NGE}>
          Sables
        </text>
        <text x={br.x + 2} y={br.y + 16} textAnchor="end" fontSize={labelFs} fontWeight="700" fill={NGE}>
          Limons
        </text>

        <text x={(top.x + bl.x) / 2 - 12} y={(top.y + bl.y) / 2} fontSize="8" fill={MUTED}>50</text>
        <text x={(top.x + br.x) / 2 + 6} y={(top.y + br.y) / 2} fontSize="8" fill={MUTED}>50</text>
        <text x={(bl.x + br.x) / 2} y={bl.y + 14} textAnchor="middle" fontSize="8" fill={MUTED}>50</text>

        {point ? (
          <g>
            <circle cx={point.x} cy={point.y} r={pointR} fill={POINT} stroke="#fff" strokeWidth="1.5" />
            <circle cx={point.x} cy={point.y} r={pointR + 4} fill="none" stroke={POINT} strokeWidth="1" opacity="0.4" />
            {!compact ? (
              <>
                <text x={point.x + 12} y={point.y - 8} fontSize="11" fontWeight="700" fill={INK}>
                  {Number(argilesPct).toFixed(1)} / {Number(limonsPct).toFixed(1)} / {Number(sablesPct).toFixed(1)}
                </text>
                <text x={point.x + 12} y={point.y + 4} fontSize="9" fill={MUTED}>
                  A / L / S (%)
                </text>
              </>
            ) : null}
          </g>
        ) : (
          <text x={W / 2} y={H / 2} textAnchor="middle" fontSize={compact ? 9 : 12} fill={MUTED} fontStyle="italic">
            Saisir A / L / S pour positionner le point.
          </text>
        )}
      </svg>

      {ready && !compact ? (
        <div className="mt-2 grid grid-cols-3 gap-2 text-center text-[11px]">
          <div className="rounded-lg border border-[#edf1f7] bg-[#f8fafc] px-2 py-1.5">
            <div className="text-[#69758a]">Argiles</div>
            <div className="font-black text-[#003170]">{Number(argilesPct).toFixed(1)} %</div>
          </div>
          <div className="rounded-lg border border-[#edf1f7] bg-[#f8fafc] px-2 py-1.5">
            <div className="text-[#69758a]">Limons</div>
            <div className="font-black text-[#003170]">{Number(limonsPct).toFixed(1)} %</div>
          </div>
          <div className="rounded-lg border border-[#edf1f7] bg-[#f8fafc] px-2 py-1.5">
            <div className="text-[#69758a]">Sables</div>
            <div className="font-black text-[#003170]">{Number(sablesPct).toFixed(1)} %</div>
          </div>
        </div>
      ) : null}

      {ready && compact ? (
        <div className="mt-1 text-center text-[8px] text-[#69758a]">
          A {Number(argilesPct).toFixed(1)} % · L {Number(limonsPct).toFixed(1)} % · S {Number(sablesPct).toFixed(1)} %
        </div>
      ) : null}
    </div>
  )
}
