function formatDateShort(value) {
  const raw = String(value || '').trim()
  if (!raw) return '—'
  const iso = raw.match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (iso) return `${iso[3]}/${iso[2]}/${iso[1]}`
  return raw
}

export default function QsseRexSection({
  entry,
  data,
  loading = false,
  error = '',
  pending = false,
  onGenerate,
}) {
  return (
    <section className="detail-card" id="qsse-rex-section">
      <div className="rex-assist-toolbar">
        <div>
          <div className="detail-card-title">REX associé</div>
          <div className="rex-assist-note">Brouillon construit à partir des champs de la fiche et des documents associés.</div>
        </div>
        <button className="btn" type="button" onClick={onGenerate} disabled={pending}>
          {pending ? 'Génération...' : entry ? 'Régénérer le brouillon' : 'Générer le brouillon'}
        </button>
      </div>
      {entry ? (
        <div className="rex-draft-meta">
          <div className="df"><label>Confiance</label><span>{`${Number(entry.confidence_score || 0)}%`}</span></div>
          <div className="df"><label>Généré le</label><span>{formatDateShort(entry.generated_at)}</span></div>
          <div className="df"><label>Statut</label><span>{entry.status || 'draft'}</span></div>
        </div>
      ) : null}
      {error ? <div className="fnc-upload-error">{error}</div> : null}
      {loading && !entry ? <div className="empty">Chargement du brouillon REX...</div> : null}
      {!loading && !entry && !error ? <div className="empty">Aucun brouillon REX pour cette fiche.</div> : null}
      {data ? (
        <>
          {data.headline ? <div className="df"><label>Titre proposé</label><span>{data.headline}</span></div> : null}
          {data.summary ? <div className="text-block"><label>Résumé</label><p>{data.summary}</p></div> : null}
          {data.root_cause_synthesis ? <div className="text-block"><label>Synthèse cause racine</label><p>{data.root_cause_synthesis}</p></div> : null}
          {data.lesson_learned ? <div className="text-block"><label>Leçon apprise</label><p>{data.lesson_learned}</p></div> : null}
          {data.preventive_action ? <div className="text-block"><label>Action préventive</label><p>{data.preventive_action}</p></div> : null}
          {data.diffusion_message ? <div className="text-block"><label>Message de diffusion</label><p>{data.diffusion_message}</p></div> : null}
          {Array.isArray(data.target_audience) && data.target_audience.length > 0 ? (
            <div className="rex-list-block">
              <label>Public cible</label>
              <div className="chips">{data.target_audience.map((item) => <span key={item} className="chip">{item}</span>)}</div>
            </div>
          ) : null}
          {Array.isArray(data.missing_information) && data.missing_information.length > 0 ? (
            <div className="rex-list-block">
              <label>Informations à compléter</label>
              <div className="chips">{data.missing_information.map((item) => <span key={item} className="chip">{item}</span>)}</div>
            </div>
          ) : null}
          {Array.isArray(data.evidence) && data.evidence.length > 0 ? (
            <div className="rex-list-block">
              <label>Éléments pris en compte</label>
              <div className="rex-evidence-list">
                {data.evidence.map((item) => <div key={item} className="rex-evidence-item">{item}</div>)}
              </div>
            </div>
          ) : null}
        </>
      ) : null}
    </section>
  )
}
