import { useState } from 'react'
import { resetGraphicStyle } from '@/lib/implantation/symbolLibrary'
import SymbolGallery from '@/components/implantation/graphic/SymbolGallery'
import ImplantationColorPalette from '@/components/implantation/graphic/ImplantationColorPalette'
import ImplantationMarkPreview from '@/components/implantation/graphic/ImplantationMarkPreview'
import ImplantationMarkSettings from '@/components/implantation/graphic/ImplantationMarkSettings'
import LabelPositionControl from '@/components/implantation/graphic/LabelPositionControl'

export default function ImplantationGraphicDemo() {
  const [style, setStyle] = useState(() => resetGraphicStyle())
  return (
    <div className="flex flex-col gap-3 p-3 text-[#172033]">
      <ImplantationMarkPreview style={style} />
      <SymbolGallery symbol={style.symbol} onChange={(symbol) => setStyle((current) => ({ ...current, symbol }))} />
      <ImplantationColorPalette color={style.color} onChange={(color) => setStyle((current) => ({ ...current, color }))} />
      <ImplantationMarkSettings style={style} onChange={setStyle} />
      <LabelPositionControl position={style.labelPosition} onChange={(labelPosition) => setStyle((current) => ({ ...current, labelPosition }))} />
      <label className="flex flex-col gap-1 text-[12px]">
        Identification
        <input className="rounded border border-border px-2 py-1" value={style.identification} onChange={(event) => setStyle((current) => ({ ...current, identification: event.target.value }))} />
      </label>
      <label className="flex items-center gap-2 text-[12px]">
        <input type="checkbox" checked={Boolean(style.realized)} onChange={(event) => setStyle((current) => ({ ...current, realized: event.target.checked }))} />
        Réalisée
      </label>
      <label className="flex items-center gap-2 text-[12px]">
        <input type="checkbox" checked={Boolean(style.selected)} onChange={(event) => setStyle((current) => ({ ...current, selected: event.target.checked }))} />
        Sélectionnée
      </label>
      <button type="button" className="rounded border border-border px-2 py-1 text-[13px]" onClick={() => setStyle(resetGraphicStyle())}>
        Réinitialiser les propriétés graphiques
      </button>
    </div>
  )
}
