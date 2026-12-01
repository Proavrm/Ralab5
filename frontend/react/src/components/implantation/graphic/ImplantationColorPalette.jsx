import { COMMON_COLORS } from '@/lib/implantation/symbolLibrary'

export default function ImplantationColorPalette({ color, onChange }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      {COMMON_COLORS.map((item) => (
        <button
          key={item}
          type="button"
          aria-label={item}
          aria-pressed={item.toLowerCase() === String(color || '').toLowerCase()}
          className="h-6 w-6 rounded-full border-2"
          style={{ background: item, borderColor: item.toLowerCase() === String(color || '').toLowerCase() ? '#ffcc00' : '#fff' }}
          onClick={() => onChange?.(item)}
        />
      ))}
      <label className="flex items-center gap-1 text-[12px] text-[#172033]">
        Personnalisée
        <input aria-label="Couleur personnalisée" type="color" value={normalizeColor(color)} onChange={(event) => onChange?.(event.target.value)} />
      </label>
    </div>
  )
}

function normalizeColor(color) {
  return /^#[0-9a-fA-F]{6}$/.test(String(color || '')) ? color : '#003170'
}
