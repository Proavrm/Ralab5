import { useState } from 'react'
import GraphicStyleList from '@/components/implantation/graphic/GraphicStyleList'
import ImplantationMarkPreview from '@/components/implantation/graphic/ImplantationMarkPreview'
import ImplantationMarkSettings from '@/components/implantation/graphic/ImplantationMarkSettings'
import LabelPositionControl from '@/components/implantation/graphic/LabelPositionControl'
import SymbolGallery from '@/components/implantation/graphic/SymbolGallery'
import {
  applyGraphicStyle,
  coordinateEditValue,
  demonstrationStyles,
  editorStyleFromPoint,
  formatCoordinate,
  markPropsFromPoint,
  pointGraphicPatch,
} from '@/lib/implantation/graphicStyle'
import { publicationOptionLabel } from '@/lib/implantation/publicationLabel'
import { shownPointIdentification } from '@/lib/pointMetier'
import { symbolById } from '@/lib/implantation/symbolLibrary'

const STYLES = demonstrationStyles()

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
  associationLabel = 'Sondage existant',
  onAssociate,
  onPrepare,
  error = '',
  notice = '',
  saving = false,
  spatialLocked = false,
  showRevision = true,
  showList = true,
}) {
  const selected = points.find((point) => point.id === selectedId) || null
  const [open, setOpen] = useState({
    identification: true,
    position: true,
    symbole: true,
    couleurs: false,
    libelle: false,
    styles: false,
    associations: true,
  })
  const [gallery, setGallery] = useState(false)
  const editor = selected ? editorStyleFromPoint(selected) : null
  function toggle(id) {
    setOpen((current) => ({ ...current, [id]: !current[id] }))
  }
  function commitStyle(next) {
    if (!selected) return
    onChange?.(selected, pointGraphicPatch(next))
  }
  return (
    <div className="flex flex-col gap-2 px-2 py-2 text-[13px] text-[#172033]">
      {showRevision ? (
        <label className="flex flex-col gap-1">
          Révision publiée
          <select className="rounded border border-border bg-white px-2 py-1" value={revisionId || ''} onChange={(event) => onRevision?.(Number(event.target.value))}>
            {publications.map((item) => (
              <option key={item.id} value={item.id}>{publicationOptionLabel(item)}</option>
            ))}
          </select>
        </label>
      ) : null}
      <p>Le fond publié n’est pas modifiable. Le zoom ne change pas les coordonnées.</p>
      <p className="text-[12px] font-semibold">{saving ? 'Enregistrement…' : error ? 'Non enregistré' : 'Enregistré'}</p>
      {notice ? <p>{notice}</p> : null}
      {error ? <p className="font-semibold text-red-800">{error}</p> : null}
      {showList ? (
        <ul className="flex max-h-40 flex-col gap-1 overflow-auto">
          {points.length === 0 ? <li className="text-text-muted">Aucun point.</li> : null}
          {points.map((point) => (
            <li key={point.id}>
              <button type="button" className={`w-full rounded px-2 py-1 text-left ${point.id === selectedId ? 'bg-[#e7eef8]' : 'bg-white'}`} onClick={() => onSelect?.(point.id)}>
                {shownPointIdentification(point) || 'Sans nom'} · {formatCoordinate(point.x)}, {formatCoordinate(point.y)}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      {selected && editor ? (
        <div className="flex flex-col">
          <Section title="Identification" open={open.identification} onToggle={() => toggle('identification')}>
            <label className="flex flex-col gap-1">
              Identification
              {selected.objet_kind === 'pmt_ligne' ? (
                <p className="rounded border border-border px-2 py-1 font-semibold">{shownPointIdentification(selected) || 'Sans nom'}</p>
              ) : (
                <input key={`name-${selected.id}-${selected.identification}`} className="rounded border border-border px-2 py-1" defaultValue={selected.identification} onBlur={(event) => onChange?.(selected, { identification: event.target.value })} />
              )}
              {selected.intervention_reference ? <span className="text-[11px] text-text-muted">Intervention {selected.intervention_reference}</span> : null}
            </label>
            <label className="flex flex-col gap-1">
              Implantation
              <select className="rounded border border-border bg-white px-2 py-1" value={selected.etat} onChange={(event) => onChange?.(selected, { etat: event.target.value })}>
                <option value="previsionnel">Prévisionnelle</option>
                <option value="realise">Réalisée</option>
              </select>
            </label>
          </Section>
          <Section title="Position" open={open.position} onToggle={() => toggle('position')}>
            <div className="grid grid-cols-2 gap-2">
              <CoordinateField label="X" point={selected} axis="x" onChange={onChange} disabled={spatialLocked} />
              <CoordinateField label="Y" point={selected} axis="y" onChange={onChange} disabled={spatialLocked} />
            </div>
          </Section>
          <Section title="Symbole" open={open.symbole} onToggle={() => toggle('symbole')}>
            <ImplantationMarkPreview style={markPropsFromPoint(selected)} />
            <button type="button" className="rounded border border-border px-2 py-1 text-left" aria-expanded={gallery} onClick={() => setGallery((current) => !current)}>
              {symbolById(editor.symbol).label}
            </button>
            {gallery ? (
              <div className="max-h-56 overflow-auto rounded border border-border p-1">
                <SymbolGallery symbol={editor.symbol} onChange={(symbol) => { commitStyle({ ...editor, symbol }); setGallery(false) }} />
              </div>
            ) : null}
          </Section>
          <Section title="Couleurs" open={open.couleurs} onToggle={() => toggle('couleurs')}>
            <ImplantationMarkSettings style={editor} textInheritLabel="Texte du plan" onChange={commitStyle} />
          </Section>
          <Section title="Libellé" open={open.libelle} onToggle={() => toggle('libelle')}>
            <LabelPositionControl position={editor.labelPosition} onChange={(labelPosition) => commitStyle({ ...editor, labelPosition })} />
          </Section>
          <Section title="Styles graphiques" open={open.styles} onToggle={() => toggle('styles')}>
            <GraphicStyleList
              styles={STYLES}
              onApply={(style) => commitStyle(applyGraphicStyle(style, editor))}
            />
          </Section>
          <Section title="Associations métier" open={open.associations} onToggle={() => toggle('associations')}>
            {onPrepare ? <button type="button" className="rounded border border-border px-2 py-1 disabled:opacity-50" disabled={spatialLocked || saving} onClick={onPrepare}>Préparer la restitution du rapport</button> : null}
            {sondages.length ? (
              <label className="flex flex-col gap-1">
                {associationLabel}
                <select className="rounded border border-border bg-white px-2 py-1" defaultValue="" onChange={(event) => { if (event.target.value) onAssociate?.(selected, event.target.value); event.target.value = '' }}>
                  <option value="">Associer…</option>
                  {sondages.map((row) => <option key={row.cle} value={row.cle}>{shownPointIdentification(row) || row.identification}</option>)}
                </select>
              </label>
            ) : null}
            <button
              type="button"
              className="rounded border border-border px-2 py-1"
              disabled={Boolean(selected.objet_kind)}
              title={selected.objet_kind ? `Ce point est associé à un ${associationLabel.toLowerCase()}.` : 'Supprimer ce point'}
              onClick={() => onDelete?.(selected)}
            >
              Supprimer
            </button>
          </Section>
        </div>
      ) : null}
    </div>
  )
}

function Section({ title, open, onToggle, children }) {
  return (
    <section className="border-t border-border">
      <button type="button" className="flex w-full items-center justify-between py-2 text-left text-[12px] font-semibold" aria-expanded={open} onClick={onToggle}>
        {title}
        <span>{open ? '−' : '+'}</span>
      </button>
      {open ? <div className="flex flex-col gap-2 pb-2">{children}</div> : null}
    </section>
  )
}

function CoordinateField({ label, point, axis, onChange, disabled = false }) {
  return (
    <label className="flex flex-col gap-1">
      {label}
      <input
        key={`${axis}-${point.id}-${point[axis]}`}
        className="rounded border border-border px-2 py-1 disabled:opacity-50"
        disabled={disabled}
        defaultValue={formatCoordinate(point[axis])}
        onBlur={(event) => {
          const value = coordinateEditValue(event.target.value, point[axis])
          if (value == null) return
          onChange?.(point, { [axis]: value })
        }}
      />
    </label>
  )
}
