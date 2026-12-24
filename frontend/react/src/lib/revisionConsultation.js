export function unwrapRevisionSnapshot(revision) {
  const payload = revision?.payload && typeof revision.payload === 'object' && !Array.isArray(revision.payload)
    ? revision.payload
    : {}
  if (payload.subject_row || payload.related || payload.captured_at) {
    return payload
  }
  const view = revision?.report_view && typeof revision.report_view === 'object' ? revision.report_view : null
  if (view) {
    return {
      subject_row: view.subject_row || {},
      payload: view.resultats || {},
      related: view.related || {},
      photos: view.photos || [],
      context: view.context || revision.context || {},
      equipment_snapshots: revision.equipment_snapshots || [],
      norme_snapshot: revision.norme_snapshot || {},
      normative_references: view.normative_references || revision.normative_references || null,
    }
  }
  return {
    subject_row: {},
    payload,
    related: {},
    photos: [],
    context: revision?.context || {},
    equipment_snapshots: revision?.equipment_snapshots || [],
    norme_snapshot: revision?.norme_snapshot || {},
    normative_references: revision?.normative_references || null,
  }
}

function text(value) {
  return String(value ?? '').trim()
}

export function consultFrozenRevision(revision) {
  const snapshot = unwrapRevisionSnapshot(revision)
  const results = snapshot.payload && typeof snapshot.payload === 'object' && !Array.isArray(snapshot.payload)
    ? snapshot.payload
    : {}
  const related = snapshot.related && typeof snapshot.related === 'object' ? snapshot.related : {}
  const row = snapshot.subject_row && typeof snapshot.subject_row === 'object' ? snapshot.subject_row : {}
  const context = revision?.context && typeof revision.context === 'object'
    ? revision.context
    : (snapshot.context && typeof snapshot.context === 'object' ? snapshot.context : {})
  const meta = results.meta && typeof results.meta === 'object' ? results.meta : {}
  const signatures = results.document_signatures && typeof results.document_signatures === 'object'
    ? results.document_signatures
    : null
  const restitution = related.implantation && typeof related.implantation === 'object'
    ? related.implantation
    : { absent: true }
  return {
    results,
    signatures,
    documentary: {
      dateEssai: text(meta.date_essai),
      lieuFabrication: text(meta.lieu_fabrication),
      lieuDesignation: text(meta.lieu_fabrication_designation),
      chantier: text(context.chantier || row.chantier),
      reference: text(revision?.reference || row.reference),
    },
    restitution,
  }
}
