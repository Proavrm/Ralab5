import { useState } from 'react'
import { applyGraphicStyle, demonstrationStyles } from '@/lib/implantation/graphicStyle'
import { resetGraphicStyle } from '@/lib/implantation/symbolLibrary'
import SymbolGallery from '@/components/implantation/graphic/SymbolGallery'
import ImplantationMarkPreview from '@/components/implantation/graphic/ImplantationMarkPreview'
import ImplantationMarkSettings from '@/components/implantation/graphic/ImplantationMarkSettings'
import LabelPositionControl from '@/components/implantation/graphic/LabelPositionControl'
import ImplantationBoardPreview from '@/components/implantation/graphic/ImplantationBoardPreview'
import GraphicStyleList from '@/components/implantation/graphic/GraphicStyleList'

const STYLES = demonstrationStyles()

export default function ImplantationGraphicDemo() {
  const [style, setStyle] = useState(() => resetGraphicStyle())
  const [activeLabel, setActiveLabel] = useState('Standard')
  const companions = STYLES.filter((item) => item.label !== 'Standard').slice(0, 2)
  const marks = [
    style,
    { ...companions[0], identification: 'A2', labelVisible: true, realized: true, persistence: 'demonstration' },
    { ...companions[1], identification: 'B3', labelVisible: true, persistence: 'demonstration' },
  ]
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-3 p-3 text-[#172033]">
      <h1 className="text-[16px] font-semibold">Propriétés graphiques — démonstration</h1>
      <ImplantationMarkPreview style={style} />
      <ImplantationBoardPreview marks={marks} />
      <GraphicStyleList
        styles={STYLES}
        activeLabel={activeLabel}
        onApply={(next) => {
          setActiveLabel(next.label)
          setStyle((current) => ({ ...applyGraphicStyle(next, current), persistence: 'demonstration' }))
        }}
      />
      <SymbolGallery symbol={style.symbol} onChange={(symbol) => { setActiveLabel(''); setStyle((current) => ({ ...current, symbol })) }} />
      <ImplantationMarkSettings style={style} onChange={(next) => { setActiveLabel(''); setStyle(next) }} />
      <LabelPositionControl position={style.labelPosition} onChange={(labelPosition) => { setActiveLabel(''); setStyle((current) => ({ ...current, labelPosition })) }} />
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
      <button
        type="button"
        className="rounded border border-border px-2 py-1 text-[13px]"
        onClick={() => { setActiveLabel('Standard'); setStyle(resetGraphicStyle()) }}
      >
        Réinitialiser les propriétés graphiques
      </button>
    </div>
  )
}
