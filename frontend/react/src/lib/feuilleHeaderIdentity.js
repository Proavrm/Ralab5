function text(value) {
  return String(value ?? '').trim()
}

export function feuilleHeaderIdentity(source) {
  if (!source || typeof source !== 'object') return null
  const identity = {
    chantier: text(source.chantier || source.affaire_chantier),
    affaireRst: text(source.affaire_reference || source.affaire_ref),
    demande: text(source.demande_reference || source.demande_ref),
    affaireNge: text(source.affaire_nge),
    numeroEtude: text(source.numero_etude),
  }
  if (!identity.chantier && !identity.affaireRst && !identity.demande && !identity.affaireNge && !identity.numeroEtude) {
    return null
  }
  return identity
}
