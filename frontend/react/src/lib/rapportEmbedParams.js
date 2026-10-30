/**
 * Parâmetros de pré-visualização embebida (iframe Valider rapports, etc.).
 * URL: ?embed=1&hide_toolbar=1
 */
export function readRapportEmbedParams(searchParams) {
  const params = searchParams || new URLSearchParams()
  return {
    isEmbed: String(params.get('embed') || '').trim() === '1',
    hideToolbar: String(params.get('hide_toolbar') || '').trim() === '1',
  }
}
