import { SCREEN_LIMITS } from '@/lib/implantation/graphicStyle'
import ImplantationColorPalette from '@/components/implantation/graphic/ImplantationColorPalette'

function RangeField({ label, value, min, max, onChange }) {
  return (
    <label className="flex flex-col gap-1 text-[12px] text-[#172033]">
      {label}
      <input type="range" min={min} max={max} step={1} value={value} aria-valuetext={String(value)} onChange={(event) => onChange?.(Number(event.target.value))} />
    </label>
  )
}

export default function ImplantationMarkSettings({ style, onChange, textInheritLabel = 'Couleur principale' }) {
  function patch(next) {
    onChange?.({ ...style, ...next })
  }
  return (
    <div className="flex flex-col gap-3">
      <ColorRow label="Couleur principale">
        <ImplantationColorPalette color={style.color} onChange={(color) => patch({ color: color || '#003170' })} />
      </ColorRow>
      <ColorRow label="Couleur de contour">
        <ImplantationColorPalette color={style.strokeColor} fallback={style.color} inheritLabel="Couleur principale" onChange={(strokeColor) => patch({ strokeColor })} />
      </ColorRow>
      <ColorRow label="Couleur de remplissage">
        <ImplantationColorPalette color={style.fillColor} fallback={style.color} inheritLabel="Couleur principale" onChange={(fillColor) => patch({ fillColor })} />
      </ColorRow>
      <ColorRow label="Couleur du texte">
        <ImplantationColorPalette color={style.textColor} fallback={style.color} inheritLabel={textInheritLabel} onChange={(textColor) => patch({ textColor })} />
      </ColorRow>
      <div className="grid grid-cols-2 gap-2">
        <RangeField label={`Taille ${style.size} px`} value={style.size} min={SCREEN_LIMITS.size.min} max={SCREEN_LIMITS.size.max} onChange={(size) => patch({ size })} />
        <RangeField label={`Contour ${style.strokeWidth}`} value={style.strokeWidth} min={SCREEN_LIMITS.strokeWidth.min} max={SCREEN_LIMITS.strokeWidth.max} onChange={(strokeWidth) => patch({ strokeWidth })} />
        <RangeField label={`Rotation ${style.rotation}°`} value={style.rotation} min={SCREEN_LIMITS.rotation.min} max={SCREEN_LIMITS.rotation.max} onChange={(rotation) => patch({ rotation })} />
        <RangeField label={`Texte ${style.textSize} px`} value={style.textSize} min={SCREEN_LIMITS.textSize.min} max={SCREEN_LIMITS.textSize.max} onChange={(textSize) => patch({ textSize })} />
        <RangeField label={`Rotation du texte ${style.textRotation}°`} value={style.textRotation} min={SCREEN_LIMITS.textRotation.min} max={SCREEN_LIMITS.textRotation.max} onChange={(textRotation) => patch({ textRotation })} />
        <RangeField label={`Décalage ${style.labelOffset} px`} value={style.labelOffset} min={SCREEN_LIMITS.labelOffset.min} max={SCREEN_LIMITS.labelOffset.max} onChange={(labelOffset) => patch({ labelOffset })} />
        <label className="flex items-center gap-2 text-[12px] text-[#172033]">
          <input type="checkbox" checked={style.filled !== false} onChange={(event) => patch({ filled: event.target.checked })} />
          Remplissage
        </label>
        <button type="button" className="rounded border border-border px-2 py-1 text-left text-[12px]" onClick={() => patch({ filled: null })}>
          Défaut du symbole
        </button>
        <label className="flex items-center gap-2 text-[12px] text-[#172033]">
          <input type="checkbox" checked={Boolean(style.labelVisible)} onChange={(event) => patch({ labelVisible: event.target.checked })} />
          Libellé visible
        </label>
      </div>
    </div>
  )
}

function ColorRow({ label, children }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-[12px] font-semibold text-[#172033]">{label}</span>
      {children}
    </div>
  )
}
