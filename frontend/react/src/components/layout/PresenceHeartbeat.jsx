import { useEffect } from 'react'
import { authApi } from '@/services/api'
import { readProgrammingReturn } from '@/lib/sessionPreview'

const BEAT_MS = 60_000

function actorToken() {
  return readProgrammingReturn()?.token || ''
}

function leavePresence() {
  const token = localStorage.getItem('ralab_token')
  if (!token) return
  const headers = { Authorization: `Bearer ${token}` }
  const actor = actorToken()
  if (actor) headers['X-RaLab-Actor-Token'] = actor
  fetch('/api/auth/presence', {
    method: 'DELETE',
    headers,
    credentials: 'same-origin',
    keepalive: true,
  }).catch(() => {})
}

export default function PresenceHeartbeat() {
  useEffect(() => {
    let stopped = false

    const beat = () => {
      if (stopped) return
      authApi.touchPresence(actorToken()).catch(() => {})
    }

    beat()
    const timer = window.setInterval(beat, BEAT_MS)
    window.addEventListener('pagehide', leavePresence)
    return () => {
      stopped = true
      window.clearInterval(timer)
      window.removeEventListener('pagehide', leavePresence)
    }
  }, [])

  return null
}
