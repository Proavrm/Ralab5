const STATUS_LABELS = {
  draft: 'Préparation',
  review: 'En revue',
  validated: 'Validé',
  diffused: 'Diffusé',
}

export default function QsseRexList({
  items = [],
  selectedId,
  onSelect,
  drafts = [],
  ready = true,
}) {
  const draftCount = drafts.reduce((sum, item) => sum + Number(item.count || 0), 0)
  return (
    <div>
      <p className="qsse-rex-note" style={{ padding: '8px 12px 0' }}>
        {ready
          ? `${draftCount} brouillon${draftCount > 1 ? 's' : ''} individuel${draftCount > 1 ? 's' : ''} conservé${draftCount > 1 ? 's' : ''}. Ils ne sont pas convertis en REX.`
          : 'Les identités permanentes ne sont pas encore en place sur cette base. Les brouillons existants restent consultables depuis la fiche FNC.'}
      </p>
      {!items.length ? <div className="empty">Aucun REX dans cette vue.</div> : null}
      {items.map((item) => (
        <button
          key={item.id}
          type="button"
          className={`qsse-rex-item ${Number(selectedId) === Number(item.id) ? 'active' : ''}`}
          onClick={() => onSelect(item.id)}
        >
          <strong>{item.title}</strong>
          <span>
            {`${STATUS_LABELS[item.status] || item.status} · ${item.member_count} FNC`}
            {item.family ? ` · ${item.family}` : ''}
          </span>
        </button>
      ))}
    </div>
  )
}
