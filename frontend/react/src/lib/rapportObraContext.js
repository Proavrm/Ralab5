import { valueOrEmpty } from '@/components/rapports/RapportLaboShell'

/**
 * Contexte chantier / client partagé entre la synthèse TV et chaque rapport d'essai.
 */
export function buildRapportObraContext({ essai, echantillon } = {}) {
  const ech = echantillon || {}
  const meta = essai || {}
  return {
    client: meta.client || ech.client,
    chantier: meta.chantier || ech.chantier || meta.site || ech.site,
    affaire_rst: ech.affaire_ref || ech.affaire_reference || meta.affaire_ref || meta.affaire_reference,
    affaire_nge: meta.affaire_nge || ech.affaire_nge,
    demande_ref: ech.demande_ref || ech.demande_reference || meta.demande_ref || meta.demande_reference,
    echantillon_ref: ech.reference || meta.ech_ref || meta.echantillon_reference,
    materiau: ech.designation || meta.designation,
    provenance: ech.localisation || meta.localisation || meta.echantillon_localisation,
    destination: ech.destination || meta.destination || meta.finalite || '',
  }
}
