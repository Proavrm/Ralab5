const EXPORT_CLASS = 'rapport-dossier-export'

export function enableRapportDossierExport() {
  document.documentElement.classList.add(EXPORT_CLASS)
  document.body.classList.add(EXPORT_CLASS)
}

export function disableRapportDossierExport() {
  document.documentElement.classList.remove(EXPORT_CLASS)
  document.body.classList.remove(EXPORT_CLASS)
}

/** Impression / PDF dossier TV : masque le chrome RaLab et force la mise en page A4. */
export function printRapportDossier() {
  enableRapportDossierExport()
  window.requestAnimationFrame(() => {
    try {
      window.focus()
      window.print()
    } catch {
      disableRapportDossierExport()
    }
  })
}
