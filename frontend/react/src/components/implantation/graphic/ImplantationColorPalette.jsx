import { normalizeHex } from '@/lib/implantation/graphicStyle'
import { COMMON_COLORS } from '@/lib/implantation/symbolLibrary'

export default function ImplantationColorPalette({ color, fallback = '#003170', inheritLabel = '', onChange }) {
  const explicit = normalizeHex(color)
  const shown = explicit || normalizeHex(fallback) || '#003170'
  return (
    <div className="flex flex-wrap items-center gap-2">
      {inheritLabel ? (
        <button
          type="button"
          aria-pressed={!explicit}
          className={`rounded border px-2 py-1 text-[11px] ${explicit ? 'border-border bg-white' : 'border-[#003170] bg-[#e7eef8] font-semibold'}`}
          onClick={() => onChange?.(null)}
        >
          {inheritLabel}
        </button>
      ) : null}
      {COMMON_COLORS.map((item) => (
        <button
          key={item}
          type="button"
          aria-label={item}
          aria-pressed={explicit === item.toLowerCase()}
          className="h-6 w-6 rounded-full border-2"
          style={{ background: item, borderColor: explicit === item.toLowerCase() ? '#ffcc00' : '#fff' }}
          onClick={() => onChange?.(item)}
        />
      ))}
      <label className="flex items-center gap-1 text-[12px] text-[#172033]">
        Personnalisée
        <input aria-label="Couleur personnalisée" type="color" value={shown} onChange={(event) => onChange?.(event.target.value)} />
      </label>
    </div>
  )
}
