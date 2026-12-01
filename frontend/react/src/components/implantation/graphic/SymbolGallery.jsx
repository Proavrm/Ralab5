import { SYMBOL_CATEGORIES, symbolsByCategory } from '@/lib/implantation/symbolLibrary'
import ImplantationMark from '@/components/implantation/ImplantationMark'

export default function SymbolGallery({ symbol, onChange }) {
  return (
    <div className="flex flex-col gap-3">
      {SYMBOL_CATEGORIES.map((category) => (
        <section key={category.id}>
          <h3 className="mb-1 text-[12px] font-semibold text-[#172033]">{category.label}</h3>
          <div className="flex flex-wrap gap-1">
            {symbolsByCategory(category.id).map((item) => {
              const active = item.id === symbol
              return (
                <button
                  key={item.id}
                  type="button"
                  title={item.label}
                  aria-pressed={active}
                  className={`flex w-16 flex-col items-center gap-1 rounded border px-1 py-1 ${active ? 'border-[#003170] bg-[#e7eef8]' : 'border-border bg-white'}`}
                  onClick={() => onChange?.(item.id)}
                >
                  <ImplantationMark symbol={item.id} filled={item.filled} realized size={16} />
                  <span className="w-full truncate text-center text-[10px] text-[#172033]">{item.label}</span>
                </button>
              )
            })}
          </div>
        </section>
      ))}
    </div>
  )
}
