/** Règles du sélecteur FTP. Aucune donnée n’est écrite ici. */

export const NO_ACTIVE_DOCUMENT = 'Aucun document actif. Le résultat ne peut pas être associé à un fichier d’origine. Revenez au dépôt pour reprendre le parcours. Rien n’est intégré.'

export function associationRefusal(activeFileName, citedFileName) {
  const active = String(activeFileName || '').trim()
  const cited = String(citedFileName || '').trim()
  if (!active) return NO_ACTIVE_DOCUMENT
  if (cited && cited.toLowerCase() !== active.toLowerCase()) {
    return `Le résultat cite « ${cited} ». Le document actif est « ${active} ». L’association est refusée et rien n’est intégré.`
  }
  return ''
}

export function knownDocumentResume(document) {
  if (!document) return null
  const identity = `${document.fileName} · empreinte ${document.hash}`
  if (document.status === 'en_attente') {
    return {
      step: 'prompt',
      message: `${identity}. Ce document est déjà connu par son empreinte et son traitement n’est pas terminé. Le fichier n’est pas dupliqué. Le parcours reprend au prompt.`,
    }
  }
  if (document.status === 'extrait' && document.detected?.length) {
    return {
      step: 'verification',
      message: `${identity}. Ce document est connu, son extraction n’est pas terminée et il décrit plusieurs produits. Le fichier n’est pas recopié. Cochez les produits à intégrer.`,
    }
  }
  if (document.status === 'extrait') {
    return {
      step: 'verification',
      message: `${identity}. Ce document est connu et son traitement n’est pas terminé. Le fichier n’est pas dupliqué. Aucune nouvelle copie n’est créée.`,
    }
  }
  if (document.status === 'verifie') {
    return {
      step: 'verification',
      message: `${identity}. Ce document est déjà connu et son traitement est terminé. Le fichier n’est pas dupliqué.`,
    }
  }
  return {
    step: 'prompt',
    message: `${identity}. Ce document est déjà connu. Le fichier n’est pas dupliqué.`,
  }
}
