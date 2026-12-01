function RangeField({ label, value, min, max, onChange }) {
  return (
    <label className="flex flex-col gap-1 text-[12px] text-[#172033]">
      {label}
      <input type="range" min={min} max={max} step={1} value={value} aria-valuetext={String(value)} onChange={(event) => onChange?.(Number(event.target.value))} />
    </label>
  )
}

export default function ImplantationMarkSettings({ style, onChange }) {
  function patch(next) {
    onChange?.({ ...style, ...next })
  }
  return (
    <div className="grid grid-cols-2 gap-2">
      <RangeField label={`Taille ${style.size} px`} value={style.size} min={8} max={48} onChange={(size) => patch({ size })} />
      <RangeField label={`Trait ${style.strokeWidth}`} value={style.strokeWidth} min={1} max={4} onChange={(strokeWidth) => patch({ strokeWidth })} />
      <RangeField label={`Rotation ${style.rotation}°`} value={style.rotation} min={-180} max={180} onChange={(rotation) => patch({ rotation })} />
      <RangeField label={`Texte ${style.textSize} px`} value={style.textSize} min={8} max={24} onChange={(textSize) => patch({ textSize })} />
      <RangeField label={`Rotation du texte ${style.textRotation}°`} value={style.textRotation} min={-180} max={180} onChange={(textRotation) => patch({ textRotation })} />
      <RangeField label={`Décalage ${style.labelOffset} px`} value={style.labelOffset} min={0} max={24} onChange={(labelOffset) => patch({ labelOffset })} />
      <label className="flex items-center gap-2 text-[12px] text-[#172033]">
        <input type="checkbox" checked={style.filled !== false} onChange={(event) => patch({ filled: event.target.checked })} />
        Remplissage
      </label>
      <label className="flex items-center gap-2 text-[12px] text-[#172033]">
        <input type="checkbox" checked={Boolean(style.labelVisible)} onChange={(event) => patch({ labelVisible: event.target.checked })} />
        Libellé visible
      </label>
    </div>
  )
}
