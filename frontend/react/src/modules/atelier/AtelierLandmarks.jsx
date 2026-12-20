import { useMemo, useState } from 'react'
import {
  PALETTE_NGE,
  SYMBOL_CATALOG,
  glyphMarkup,
  refStyle,
  symbolById,
} from './atelierSymbolCatalog'
import { canConfirmLandmark, landmarkWorldScale } from './atelierB21'

export function LandmarkMarker({ point, name, style, zoom, active = false, draft = false }) {
  if (!point) return null
  const st = refStyle(style)
  const { shape } = glyphMarkup(st)
  const scale = landmarkWorldScale(zoom)
  const off = st.size / 2 + st.offset
  const x = st.pos.includes('E') ? off : st.pos.includes('W') ? -off : 0
  const y = st.pos.includes('N') ? -off : st.pos.includes('S') ? off + st.font : st.font / 3
  const anchor = st.pos.includes('E') ? 'start' : st.pos.includes('W') ? 'end' : 'middle'
  return (
    <g transform={`translate(${point.x} ${point.y}) scale(${scale})`} pointerEvents="none">
      {active ? <circle r={st.size / 2 + 5} stroke="#F6BE00" strokeWidth="2" fill="none" /> : null}
      <g transform={`rotate(${st.rotation}) scale(${st.size / 48})`} fill="none" stroke={st.stroke} strokeWidth={st.thickness * 48 / st.size} strokeLinejoin="round" strokeLinecap="round" dangerouslySetInnerHTML={{ __html: shape }} />
      {st.label ? (
        <text x={x} y={y} transform={`rotate(${st.labelRotation} ${x} ${y})`} textAnchor={anchor} fontSize={st.font} fontWeight="600" fill={st.text} stroke="white" strokeWidth="3" paintOrder="stroke">
          {name || (draft ? 'Repère provisoire' : '')}
        </text>
      ) : null}
    </g>
  )
}

export function LandmarkOverlay({
  reperes,
  draft,
  draftName,
  draftStyle,
  editingId,
  selectedId,
  zoom,
  showNames,
}) {
  return (
    <g data-landmarks="1">
      {(reperes || []).filter((item) => item.id !== editingId).map((item) => (
        <LandmarkMarker
          key={item.identite || item.id}
          point={item}
          name={showNames ? item.nom : ''}
          style={item.style}
          zoom={zoom}
          active={item.id === selectedId}
        />
      ))}
      {draft ? (
        <LandmarkMarker point={draft} name={draftName || 'Repère provisoire'} style={draftStyle} zoom={zoom} active draft />
      ) : null}
    </g>
  )
}

function GraphicsPanel({ style, name, onChange, disabled }) {
  const groups = useMemo(() => [...new Set(SYMBOL_CATALOG.map((item) => item.group))], [])
  const st = refStyle(style)
  const [group, setGroup] = useState(symbolById(st.symbol).group)
  const preview = glyphMarkup(st)
  return (
    <details className="v11graphics">
      <summary>Propriétés graphiques</summary>
      <div className="v11preview">
        <svg viewBox="-95 -48 190 96">
          <g transform={`rotate(${st.rotation}) scale(${st.size / 48})`} fill="none" stroke={st.stroke} strokeWidth={st.thickness * 48 / st.size} dangerouslySetInnerHTML={{ __html: preview.shape }} />
          <text x={st.size / 2 + st.offset} y="-8" fontSize={st.font} fill={st.text}>{st.label ? name : ''}</text>
        </svg>
      </div>
      <div className="field">
        <label>Famille de symboles</label>
        <select value={group} disabled={disabled} onChange={(event) => setGroup(event.target.value)}>
          {groups.map((item) => <option key={item}>{item}</option>)}
        </select>
      </div>
      <div className="v11gallery">
        {SYMBOL_CATALOG.filter((item) => item.group === group).map((item) => (
          <button key={item.id} type="button" disabled={disabled} className={item.id === st.symbol ? 'chosen' : ''} title={item.name} onClick={() => onChange({ symbol: item.id, stroke: item.color, fill: item.color, text: item.color })}>
            <svg viewBox="-25 -25 50 50">
              <g fill="none" stroke={item.color} strokeWidth="2" dangerouslySetInnerHTML={{ __html: glyphMarkup(refStyle({ symbol: item.id })).shape }} />
            </svg>
            <span>{item.name}</span>
          </button>
        ))}
      </div>
      {[['stroke', 'Contour'], ['fill', 'Remplissage'], ['background', 'Fond'], ['text', 'Texte']].map(([key, label]) => (
        <div key={key}>
          <div className="row v11color">
            <label>{label}</label>
            <span className="spacer" />
            <input type="color" value={st[key]} disabled={disabled} onChange={(event) => onChange({ [key]: event.target.value })} />
          </div>
          <div className="v11palette">
            {PALETTE_NGE.map((color) => (
              <button key={color} type="button" disabled={disabled} title={color} className={st[key] === color ? 'chosen' : ''} style={{ background: color }} onClick={() => onChange({ [key]: color })} />
            ))}
          </div>
        </div>
      ))}
      <label className="row"><input type="checkbox" checked={Boolean(st.filled)} disabled={disabled} onChange={(event) => onChange({ filled: event.target.checked })} /> Remplissage actif</label>
      <div className="fields">
        {[['size', 'Taille (px)', 8, 64], ['thickness', 'Trait (px)', 0.5, 6], ['rotation', 'Rotation (°)', -360, 360], ['font', 'Texte (px)', 8, 32], ['offset', 'Décalage (px)', 0, 40], ['labelRotation', 'Rotation texte (°)', -360, 360]].map(([key, label, min, max]) => (
          <div className="field" key={key}>
            <label>{label}</label>
            <input type="number" min={min} max={max} step={key === 'thickness' ? 0.5 : 1} value={st[key]} disabled={disabled} onChange={(event) => onChange({ [key]: Number(event.target.value) })} />
          </div>
        ))}
      </div>
      <label className="row"><input type="checkbox" checked={Boolean(st.label)} disabled={disabled} onChange={(event) => onChange({ label: event.target.checked })} /> Afficher l’identification</label>
      <div className="row">
        <label>Position du texte</label>
        <span className="spacer" />
        <select value={st.pos} disabled={disabled} onChange={(event) => onChange({ pos: event.target.value })}>
          {['NW', 'N', 'NE', 'W', 'E', 'SW', 'S', 'SE'].map((item) => <option key={item}>{item}</option>)}
        </select>
      </div>
      <button type="button" className="btn wide" disabled={disabled} onClick={() => onChange(null)}>Réinitialiser le style</button>
    </details>
  )
}

export function LandmarkPanel({
  fixe,
  lectureSeule,
  nom,
  draft,
  editing,
  moving,
  selected,
  reperes,
  style,
  titreListe,
  onNom,
  onConfirm,
  onCancel,
  onSelect,
  onEdit,
  onMove,
  onDelete,
  onStyle,
}) {
  const creating = !selected && !editing
  const editable = Boolean(editing) && !lectureSeule
  const canConfirm = canConfirmLandmark({ nom, draft, editing, moving, selected })
  return (
    <>
      <div className="intro"><strong>Repères de terrain</strong><div className="name">Points fixes identifiables, indépendants des essais</div></div>
      <section className="section">
        <h3>Référentiel</h3>
        {fixe ? <span className="tag ok">Référentiel fixé · Repères autorisés</span> : <div className="notice warn">Fixer la position du Plan général, ou le publier.</div>}
      </section>
      <section className="section">
        <h3>{titreListe || 'Repères de l’affaire'}</h3>
        {(reperes || []).length ? (reperes || []).map((item) => (
          <div className={`measure-entry${selected?.id === item.id ? ' selected' : ''}`} key={item.identite || item.id}>
            <div className="row">
              <button type="button" className="btn small" onClick={() => onSelect(item)}>{item.nom}</button>
              {fixe && !lectureSeule ? (
                <>
                  <button type="button" className="btn small" onClick={() => onEdit(item)}>Modifier</button>
                  <button type="button" className="btn small" onClick={() => onDelete(item)}>Supprimer</button>
                </>
              ) : null}
            </div>
          </div>
        )) : <p className="help">Aucun repère.</p>}
      </section>
      <section className="section">
        <h3>{editing ? 'Modifier le repère' : selected ? 'Repère sélectionné' : 'Nouveau repère'}</h3>
        {selected && !editing ? (
          <>
            <div className="row"><span>Identification</span><span className="spacer" /><strong>{selected.nom}</strong></div>
            <div className="row"><span>Position</span><span className="spacer" /><strong>{Number(selected.x).toFixed(1)} · {Number(selected.y).toFixed(1)}</strong></div>
            <p className="help">La sélection n’autorise pas la modification. Utiliser Modifier ou Déplacer le repère.</p>
            {fixe && !lectureSeule ? (
              <div className="row">
                <button type="button" className="btn small" onClick={() => onEdit(selected)}>Modifier</button>
                <button type="button" className="btn small" onClick={() => onMove(selected)}>Déplacer</button>
                <button type="button" className="btn small" onClick={() => onDelete(selected)}>Supprimer</button>
              </div>
            ) : null}
          </>
        ) : (
          <>
            <div className="field">
              <label>Identification</label>
              <input placeholder="Ex. Regard EP" value={nom} disabled={!fixe || lectureSeule || (!creating && !editable)} onChange={(event) => onNom(event.target.value)} />
            </div>
            <p className="help">
              {moving
                ? 'Déplacer le repère, puis enregistrer. Un simple clic hors déplacement ne change pas la position.'
                : draft
                  ? 'Position provisoire définie. Glisser le repère ou cliquer pour l’ajuster.'
                  : 'Saisir le nom avant ou après avoir cliqué sur le plan.'}
            </p>
            {fixe && !lectureSeule && (creating || editing || moving) ? (
              <div className="row">
                <button type="button" className="btn primary wide" disabled={!canConfirm} onClick={onConfirm}>
                  {editing || moving ? 'Enregistrer le repère' : 'Ajouter le repère'}
                </button>
                {editing && !moving ? <button type="button" className="btn small" onClick={() => onMove(editing)}>Déplacer le repère</button> : null}
                <button type="button" className="btn small" onClick={onCancel}>Annuler</button>
              </div>
            ) : null}
          </>
        )}
      </section>
      {(editing || draft) ? (
        <GraphicsPanel
          style={style}
          name={nom || selected?.nom || ''}
          disabled={!fixe || lectureSeule || !(editing || (creating && draft))}
          onChange={onStyle}
        />
      ) : selected ? (
        <section className="section">
          <h3>Propriétés graphiques</h3>
          <div className="row"><span>Symbole</span><span className="spacer" /><strong>{selected.style?.symbol || '—'}</strong></div>
        </section>
      ) : null}
    </>
  )
}
