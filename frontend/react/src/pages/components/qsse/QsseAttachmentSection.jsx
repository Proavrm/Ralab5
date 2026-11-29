function formatFileSize(value) {
  const size = Number(value || 0)
  if (!Number.isFinite(size) || size <= 0) return '—'
  return `${Math.max(1, Math.round(size / 1024))} Ko`
}

function buildDocumentPreviewHref(doc) {
  const params = new URLSearchParams({
    src: doc.url || '',
    name: doc.original_name || doc.stored_name || 'Document QSSE',
    embed: '1',
  })
  return `/qualite/qsse/documents/view?${params.toString()}`
}

export default function QsseAttachmentSection({
  label = 'QSSE',
  documentReference = '',
  documents = [],
  loading = false,
  error = '',
  drag = false,
  uploadPending = false,
  deletePending = false,
  inputRef,
  onFile,
  onDelete,
  onDragChange,
}) {
  return (
    <section className="detail-card" id="qsse-documents-section">
      <div className="detail-card-title">Documents</div>
      {documentReference ? <p className="qsse-fnc-read">Référence document : {documentReference}</p> : null}
      <div
        className={`fnc-dropzone ${drag ? 'active' : ''} ${uploadPending ? 'busy' : ''}`}
        onDragOver={(event) => {
          event.preventDefault()
          onDragChange?.(true)
        }}
        onDragEnter={(event) => {
          event.preventDefault()
          onDragChange?.(true)
        }}
        onDragLeave={(event) => {
          event.preventDefault()
          onDragChange?.(false)
        }}
        onDrop={(event) => {
          event.preventDefault()
          onFile?.(event.dataTransfer?.files?.[0] || null)
        }}
        onClick={() => inputRef?.current?.click()}
      >
        <strong>{uploadPending ? 'Chargement en cours...' : 'Glisser un PDF ici'}</strong>
        <span>{`Ou cliquer pour choisir un PDF à associer à cet enregistrement ${label}.`}</span>
        <input
          ref={inputRef}
          hidden
          type="file"
          accept=".pdf,application/pdf"
          onChange={(event) => {
            const file = event.target.files?.[0] || null
            onFile?.(file)
            event.target.value = ''
          }}
        />
      </div>
      {error ? <div className="fnc-upload-error">{error}</div> : null}
      <div className="fnc-doc-list">
        {loading ? <div className="empty">Chargement des annexes...</div> : null}
        {!loading && !documents.length ? <div className="empty">Aucune annexe associée.</div> : null}
        {documents.map((doc) => (
          <div key={doc.id} className="fnc-doc-row">
            <div className="fnc-doc-main">
              <strong>{doc.original_name}</strong>
              <span>{(doc.extension || '').replace('.', '').toUpperCase() || 'DOC'} - {formatFileSize(doc.file_size)}</span>
            </div>
            <div className="fnc-doc-actions">
              <a className="btn" href={buildDocumentPreviewHref(doc)} target="_blank" rel="noreferrer">Prévisualiser</a>
              <button
                className="btn"
                type="button"
                onClick={() => onDelete?.(doc.id)}
                disabled={deletePending}
              >
                Suppr.
              </button>
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}
