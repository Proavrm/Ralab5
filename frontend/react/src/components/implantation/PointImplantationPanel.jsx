const SYMBOLS = [
  ['cercle', 'Cercle'],
  ['carre', 'Carré'],
  ['triangle', 'Triangle'],
  ['croix', 'Croix'],
]
const COLORS = ['#003170', '#1f8a4c', '#7a5b00', '#9b1c1c', '#172033']

export default function PointImplantationPanel({
  points = [],
  selectedId = null,
  publications = [],
  revisionId = null,
  onRevision,
  onSelect,
  onChange,
  onDelete,
  sondages = [],
  onAssociate,
  onPrepare,
  error = '',
  notice = '',
  showRevision = true,
  showList = true,
}) {
  const selected = points.find((point) => point.id === selectedId) || null
  return (
    <div className="flex flex-col gap-2 px-2 py-2 text-[13px] text-[#172033]">
      {showRevision ? (
        <label className="flex flex-col gap-1">
          Révision publiée
          <select className="rounded border border-border bg-white px-2 py-1" value={revisionId || ''} onChange={(event) => onRevision?.(Number(event.target.value))}>
            {publications.map((item) => (
              <option key={item.id} value={item.id}>{`Publiée n° ${item.numero}`}</option>
            ))}
          </select>
        </label>
      ) : null}
      <p>Le fond publié n’est pas modifiable. Le zoom ne change pas les coordonnées.</p>
      {notice ? <p>{notice}</p> : null}
      {error ? <p className="font-semibold text-red-800">{error}</p> : null}
      {onPrepare ? <button type="button" className="rounded border border-border px-2 py-1" onClick={onPrepare}>Préparer la restitution du rapport</button> : null}
      {showList ? (
        <ul className="flex max-h-40 flex-col gap-1 overflow-auto">
          {points.length === 0 ? <li className="text-text-muted">Aucun point.</li> : null}
          {points.map((point) => (
            <li key={point.id}>
              <button type="button" className={`w-full rounded px-2 py-1 text-left ${point.id === selectedId ? 'bg-[#e7eef8]' : 'bg-white'}`} onClick={() => onSelect?.(point.id)}>
                {point.identification || 'Sans nom'} · {point.x.toFixed(1)}, {point.y.toFixed(1)}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      {selected ? (
        <div className="flex flex-col gap-2 border-t border-border pt-2">
          <label className="flex flex-col gap-1">
            Identification
            <input key={`name-${selected.id}-${selected.identification}`} className="rounded border border-border px-2 py-1" defaultValue={selected.identification} onBlur={(event) => onChange?.(selected, { identification: event.target.value })} />
          </label>
          <label className="flex flex-col gap-1">
            Symbole
            <select className="rounded border border-border bg-white px-2 py-1" value={selected.symbole} onChange={(event) => onChange?.(selected, { symbole: event.target.value })}>
              {SYMBOLS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <div className="flex gap-1">
            {COLORS.map((color) => (
              <button key={color} type="button" aria-label={color} className="h-6 w-6 rounded-full border-2" style={{ background: color, borderColor: selected.couleur === color ? '#ffcc00' : '#fff' }} onClick={() => onChange?.(selected, { couleur: color })} />
            ))}
          </div>
          <label className="flex flex-col gap-1">
            Implantation
            <select className="rounded border border-border bg-white px-2 py-1" value={selected.etat} onChange={(event) => onChange?.(selected, { etat: event.target.value })}>
              <option value="previsionnel">Prévisionnelle</option>
              <option value="realise">Réalisée</option>
            </select>
          </label>
          <div className="grid grid-cols-2 gap-2">
            <label className="flex flex-col gap-1">
              X
              <input key={`x-${selected.id}-${selected.x}`} className="rounded border border-border px-2 py-1" defaultValue={selected.x} onBlur={(event) => { const value = Number(event.target.value); if (Number.isFinite(value)) onChange?.(selected, { x: value }) }} />
            </label>
            <label className="flex flex-col gap-1">
              Y
              <input key={`y-${selected.id}-${selected.y}`} className="rounded border border-border px-2 py-1" defaultValue={selected.y} onBlur={(event) => { const value = Number(event.target.value); if (Number.isFinite(value)) onChange?.(selected, { y: value }) }} />
            </label>
          </div>
          {sondages.length ? (
            <label className="flex flex-col gap-1">
              Sondage existant
              <select className="rounded border border-border bg-white px-2 py-1" defaultValue="" onChange={(event) => { if (event.target.value) onAssociate?.(selected, event.target.value); event.target.value = '' }}>
                <option value="">Associer…</option>
                {sondages.map((row) => <option key={row.cle} value={row.cle}>{row.identification}</option>)}
              </select>
            </label>
          ) : null}
          <button
            type="button"
            className="rounded border border-border px-2 py-1"
            disabled={Boolean(selected.objet_kind)}
            title={selected.objet_kind ? 'Ce point est associé à un sondage.' : 'Supprimer ce point'}
            onClick={() => onDelete?.(selected)}
          >
            Supprimer
          </button>
        </div>
      ) : null}
    </div>
  )
}
