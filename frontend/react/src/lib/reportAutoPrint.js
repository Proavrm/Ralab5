import { useEffect } from 'react'

export function useOfficialReportDistribution(allowed) {
  useEffect(() => {
    if (allowed) {
      document.body.classList.remove('rapport-print-locked')
      document.body.dataset.rapportDistribution = 'allowed'
    } else {
      document.body.classList.add('rapport-print-locked')
      document.body.dataset.rapportDistribution = 'locked'
    }
    return () => {
      document.body.classList.remove('rapport-print-locked')
      delete document.body.dataset.rapportDistribution
    }
  }, [allowed])
}

export function officialPrintIsAllowed() {
  return document.body?.dataset?.rapportDistribution === 'allowed'
}

export function requestOfficialReportPrint(action) {
  if (!officialPrintIsAllowed()) {
    window.alert("Impression et export PDF indisponibles : le rapport consulté n'est pas approuvé.")
    return false
  }
  const filename = String(document.body?.dataset?.rapportFilename || '').trim()
  const previous = document.title
  if (filename) document.title = filename.replace(/\.pdf$/i, '')
  const restore = () => {
    document.title = previous
    window.removeEventListener('afterprint', restore)
  }
  window.addEventListener('afterprint', restore)
  if (typeof action === 'function') action()
  return true
}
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
      requestOfficialReportPrint(() => {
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
      })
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
