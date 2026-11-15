import { useEffect, useState } from 'react'
import { fetchAuthorizedBlobUrl } from '@/services/api'

function revokeBlobUrl(url) {
  if (url && String(url).startsWith('blob:')) {
    URL.revokeObjectURL(url)
  }
}

export function useAuthorizedBlobUrl(sourceUrl) {
  const [blobUrl, setBlobUrl] = useState('')
  const [status, setStatus] = useState(sourceUrl ? 'loading' : 'empty')
  const [error, setError] = useState(null)

  useEffect(() => {
    const target = String(sourceUrl || '').trim()
    let cancelled = false
    let created = ''

    if (!target) {
      setBlobUrl('')
      setStatus('empty')
      setError(null)
      return undefined
    }

    if (target.startsWith('blob:') || target.startsWith('data:')) {
      setBlobUrl(target)
      setStatus('ready')
      setError(null)
      return undefined
    }

    setBlobUrl('')
    setStatus('loading')
    setError(null)

    ;(async () => {
      try {
        const url = await fetchAuthorizedBlobUrl(target)
        if (cancelled) {
          revokeBlobUrl(url)
          return
        }
        created = url
        setBlobUrl(url)
        setStatus('ready')
      } catch (err) {
        if (!cancelled) {
          setStatus('error')
          setError(err)
        }
      }
    })()

    return () => {
      cancelled = true
      revokeBlobUrl(created)
    }
  }, [sourceUrl])

  return { blobUrl, status, error }
}

export function photosPendingInDocument(root = typeof document !== 'undefined' ? document : null) {
  if (!root) return false
  return Boolean(root.querySelector('.rapport-photo-pending'))
}

export default function AuthorizedReportPhoto({
  src = '',
  alt = '',
  className = '',
  placeholder = 'Photo indisponible',
  style,
  ...imgProps
}) {
  const { blobUrl, status, error } = useAuthorizedBlobUrl(src)
  const httpStatus = Number(error?.status || 0)
  const message = httpStatus === 401
    ? 'Session expirée'
    : httpStatus === 403
      ? 'Accès refusé'
      : httpStatus === 404
        ? 'Fichier introuvable'
        : (error?.message || placeholder)

  if (!src || status === 'empty') {
    return (
      <div className={`rapport-photo-placeholder ${className}`.trim()} style={style}>
        {placeholder}
      </div>
    )
  }

  if (status === 'loading') {
    return (
      <div className={`rapport-photo-placeholder rapport-photo-pending ${className}`.trim()} style={style}>
        Chargement de la photographie…
      </div>
    )
  }

  if (status === 'error' || !blobUrl) {
    return (
      <div className={`rapport-photo-placeholder rapport-photo-error ${className}`.trim()} style={style}>
        {message}
      </div>
    )
  }

  return (
    <img
      src={blobUrl}
      alt={alt}
      className={className}
      style={style}
      {...imgProps}
    />
  )
}
