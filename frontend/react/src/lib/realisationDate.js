export const REALISATION_DATE_REQUIRED = "La date de réalisation de l'essai est obligatoire."

export function realisationDateMissing(value) {
  return !String(value || '').trim()
}
