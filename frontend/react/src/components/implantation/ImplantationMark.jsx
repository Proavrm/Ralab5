import { resolveGraphicColors } from '@/lib/implantation/graphicStyle'
import { historicalGlyphStyle, labelStyle, symbolById } from '@/lib/implantation/symbolLibrary'

export default function ImplantationMark({
  symbol = 'cercle',
  color = '#003170',
  strokeColor = null,
  fillColor = null,
  textColor = null,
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
  labelBackdrop = true,
  realized = false,
  selected = false,
}) {
  const colors = resolveGraphicColors({ color, strokeColor, fillColor, textColor })
  const glyph = (
    <GlyphSvg
      symbol={symbol}
      stroke={colors.stroke}
      fill={colors.fill}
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
        className="pointer-events-none whitespace-nowrap rounded px-1 font-semibold"
        style={{
          ...labelStyle(labelPosition, labelOffset, textRotation),
          fontSize: textSize,
          color: colors.text,
          background: labelBackdrop ? 'rgba(255,255,255,0.95)' : 'transparent',
          boxShadow: labelBackdrop ? '0 1px 2px rgba(23,32,51,0.18)' : 'none',
        }}
      >
        {identification}
      </span>
    </span>
  )
}

function GlyphSvg({ symbol, stroke, fill, filled, size, strokeWidth, rotation, realized, selected }) {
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
          stroke={stroke}
          fill={shape.fill === false || !useFill ? 'none' : (selected ? '#ffffff' : fill)}
          strokeWidth={strokeWidth}
          dash={dash}
        />
      ))}
    </svg>
  )
}

function Shape({ shape, stroke, fill, strokeWidth, dash }) {
  const common = { fill, stroke, strokeWidth, strokeDasharray: dash }
  if (shape.type === 'rect') return <rect x={shape.x} y={shape.y} width={shape.width} height={shape.height} {...common} />
  if (shape.type === 'polygon') return <polygon points={shape.points} {...common} />
  if (shape.type === 'path') return <path d={shape.d} {...common} />
  return <circle cx={shape.cx} cy={shape.cy} r={shape.r} {...common} />
}
