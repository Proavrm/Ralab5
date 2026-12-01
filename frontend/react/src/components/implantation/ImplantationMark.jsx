import { historicalGlyphStyle, labelStyle, symbolById } from '@/lib/implantation/symbolLibrary'

export default function ImplantationMark({
  symbol = 'cercle',
  color = '#003170',
  filled = null,
  size = historicalGlyphStyle().size,
  strokeWidth = historicalGlyphStyle().strokeWidth,
  rotation = 0,
  identification = '',
  labelVisible = false,
  textSize = historicalGlyphStyle().textSize,
  labelPosition = 'est',
  labelOffset = 4,
  textRotation = 0,
  realized = false,
  selected = false,
}) {
  const glyph = (
    <GlyphSvg
      symbol={symbol}
      color={color}
      filled={filled}
      size={size}
      strokeWidth={strokeWidth}
      rotation={rotation}
      realized={realized}
      selected={selected}
    />
  )
  if (!labelVisible || !identification) return glyph
  return (
    <span className="relative inline-block align-middle">
      {glyph}
      <span
        className="pointer-events-none whitespace-nowrap rounded bg-white/95 px-1 font-semibold text-[#172033] shadow-sm"
        style={{ ...labelStyle(labelPosition, labelOffset, textRotation), fontSize: textSize }}
      >
        {identification}
      </span>
    </span>
  )
}

function GlyphSvg({ symbol, color, filled, size, strokeWidth, rotation, realized, selected }) {
  const definition = symbolById(symbol)
  const useFill = filled == null ? definition.filled : Boolean(filled)
  const dash = realized ? undefined : '2 2'
  const turn = Number(rotation) || 0
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      aria-hidden="true"
      style={turn ? { transform: `rotate(${turn}deg)`, transformOrigin: 'center' } : undefined}
    >
      {definition.shapes.map((shape, index) => (
        <Shape
          key={`${definition.id}-${index}`}
          shape={shape}
          color={color}
          filled={shape.fill === false ? false : useFill}
          selected={selected}
          strokeWidth={strokeWidth}
          dash={dash}
        />
      ))}
    </svg>
  )
}

function Shape({ shape, color, filled, selected, strokeWidth, dash }) {
  const paint = filled ? (selected ? '#ffffff' : color) : 'none'
  const common = { fill: paint, stroke: color, strokeWidth, strokeDasharray: dash }
  if (shape.type === 'rect') return <rect x={shape.x} y={shape.y} width={shape.width} height={shape.height} {...common} />
  if (shape.type === 'polygon') return <polygon points={shape.points} {...common} />
  if (shape.type === 'path') return <path d={shape.d} {...common} />
  return <circle cx={shape.cx} cy={shape.cy} r={shape.r} {...common} />
}
