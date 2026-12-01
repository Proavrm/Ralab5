export default function GraphicStyleList({ styles, activeLabel, onApply }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-[12px] font-semibold text-[#172033]">Styles de démonstration</span>
      <div className="flex flex-wrap gap-1">
        {styles.map((style) => (
          <button
            key={style.label}
            type="button"
            aria-pressed={style.label === activeLabel}
            className={`rounded border px-2 py-1 text-[12px] ${style.label === activeLabel ? 'border-[#003170] bg-[#e7eef8] font-semibold' : 'border-border bg-white'}`}
            onClick={() => onApply?.(style)}
          >
            {style.label}
          </button>
        ))}
      </div>
    </div>
  )
}
