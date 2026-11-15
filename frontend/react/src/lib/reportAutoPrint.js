import { useEffect } from 'react'
import {
  disableRapportDossierExport,
  enableRapportDossierExport,
  printRapportDossier,
} from '@/lib/rapportDossierExport'
import { photosPendingInDocument } from '@/components/rapports/AuthorizedReportPhoto'

export function useReportAutoPrint(searchParams, ready = true, options = {}) {
  const dossier = Boolean(options.dossier)

  useEffect(() => {
    if (!ready) {
      return undefined
    }

    if (String(searchParams.get('autoprint') || '').trim() !== '1') {
      return undefined
    }

    let cancelled = false
    let attempts = 0

    function tryPrint() {
      if (cancelled) return
      if (photosPendingInDocument() && attempts < 20) {
        attempts += 1
        window.setTimeout(tryPrint, 250)
        return
      }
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
    }

    const timer = window.setTimeout(tryPrint, 900)

    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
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
