import { LABEL_POSITIONS } from '@/lib/implantation/symbolLibrary'

export default function LabelPositionControl({ position, onChange }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-[12px] text-[#172033]">Position du libellé</span>
      <div className="grid grid-cols-4 gap-1">
        {LABEL_POSITIONS.map((item) => (
          <button
            key={item.id}
            type="button"
            aria-pressed={item.id === position}
            className={`rounded border px-1 py-1 text-[11px] ${item.id === position ? 'border-[#003170] bg-[#e7eef8] font-semibold' : 'border-border bg-white'}`}
            onClick={() => onChange?.(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>
    </div>
  )
}
