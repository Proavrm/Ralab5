import { useEffect } from 'react'
import {
  disableRapportDossierExport,
  enableRapportDossierExport,
  printRapportDossier,
} from '@/lib/rapportDossierExport'

export function useReportAutoPrint(searchParams, ready = true, options = {}) {
  const dossier = Boolean(options.dossier)

  useEffect(() => {
    if (!ready) {
      return undefined
    }

    if (String(searchParams.get('autoprint') || '').trim() !== '1') {
      return undefined
    }

    const timer = window.setTimeout(() => {
      if (dossier) {
        printRapportDossier()
        return
      }
      try {
        window.focus()
        window.print()
      } catch {
        // Le navigateur peut bloquer print() si la page n'est pas prête.
      }
    }, 900)

    return () => window.clearTimeout(timer)
  }, [searchParams, ready, dossier])
}

export function useRapportDossierExport() {
  useEffect(() => {
    const onBeforePrint = () => enableRapportDossierExport()
    const onAfterPrint = () => disableRapportDossierExport()
    window.addEventListener('beforeprint', onBeforePrint)
    window.addEventListener('afterprint', onAfterPrint)
    return () => {
      window.removeEventListener('beforeprint', onBeforePrint)
      window.removeEventListener('afterprint', onAfterPrint)
      disableRapportDossierExport()
    }
  }, [])
}
