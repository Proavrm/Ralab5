import ImplantationMark from '@/components/implantation/ImplantationMark'

export default function ImplantationMarkPreview({ style }) {
  return (
    <div className="flex flex-col gap-2">
      {style?.persistence === 'demonstration' ? (
        <p className="rounded border border-[#d4a000] bg-[#fff8e1] px-2 py-1 text-[12px] font-semibold text-[#7a5b00]">
          Démonstration graphique. Ces réglages ne sont pas enregistrés.
        </p>
      ) : null}
      <div className="grid h-28 place-items-center rounded border border-border bg-[#e7edf5]">
        <ImplantationMark {...style} />
      </div>
    </div>
  )
}
