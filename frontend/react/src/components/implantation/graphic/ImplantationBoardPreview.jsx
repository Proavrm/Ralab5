import { contrastRatio, resolveGraphicColors, textIsReadable } from '@/lib/implantation/graphicStyle'
import ImplantationMark from '@/components/implantation/ImplantationMark'

const PLACEMENTS = [
  { left: '22%', top: '42%' },
  { left: '50%', top: '48%' },
  { left: '78%', top: '58%' },
]

export default function ImplantationBoardPreview({ marks }) {
  return (
    <div className="grid gap-2 md:grid-cols-2">
      <Board title="Fond clair" background="#f4f7fb" marks={marks} />
      <Board title="Fond foncé" background="#172033" marks={marks} />
    </div>
  )
}

function Board({ title, background, marks }) {
  return (
    <section className="flex flex-col gap-1">
      <h3 className="text-[12px] font-semibold text-[#172033]">{title}</h3>
      <div className="relative h-40 overflow-visible rounded border border-border" style={{ background }}>
        {marks.map((mark, index) => {
          const place = PLACEMENTS[index % PLACEMENTS.length]
          return (
            <span key={`${mark.identification}-${index}`} className="absolute" style={{ left: place.left, top: place.top, transform: 'translate(-50%, -50%)' }}>
              <ImplantationMark {...mark} labelBackdrop={false} />
            </span>
          )
        })}
      </div>
      <ul className="flex flex-col gap-0.5 text-[11px] text-[#172033]">
        {marks.map((mark) => {
          const colors = resolveGraphicColors(mark)
          const ratio = contrastRatio(colors.text, background)
          return (
            <li key={`${mark.identification}-lisibilite`}>
              {mark.identification} · texte {ratio.toFixed(1)}:1 · {textIsReadable(colors.text, background) ? 'lisible' : 'contraste faible'}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
