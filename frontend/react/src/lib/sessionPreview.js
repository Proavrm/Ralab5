import { getUserHomeConfig } from '@/lib/userHome'
import { setAuthTokenCookie } from '@/services/api'

const RETURN_KEY = 'ralab_programming_return'

function readJson(storage, key) {
  try {
    const raw = storage.getItem(key)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

export function readProgrammingReturn() {
  return readJson(sessionStorage, RETURN_KEY)
}

export function clearProgrammingReturn() {
  sessionStorage.removeItem(RETURN_KEY)
}

function userInfoFromLogin(data) {
  const user = data.user || {}
  return {
    email: user.email,
    display_name: user.display_name,
    role: user.role_code,
    role_code: user.role_code,
    service: user.service_code,
    service_code: user.service_code,
    employment_level_code: user.employment_level_code || '',
    employment_level_label: user.employment_level_label || '',
    permissions: user.permissions || [],
  }
}

function writeActiveSession(token, userInfo) {
  localStorage.setItem('ralab_token', token)
  localStorage.setItem('ralab_user', JSON.stringify(userInfo))
  setAuthTokenCookie(token)
}

export function openPreparedSession(data) {
  if (!readProgrammingReturn()) {
    const token = localStorage.getItem('ralab_token')
    const user = readJson(localStorage, 'ralab_user')
    if (token && user?.email) {
      sessionStorage.setItem(RETURN_KEY, JSON.stringify({ token, user }))
    }
  }
  const userInfo = userInfoFromLogin(data)
  writeActiveSession(data.token, userInfo)
  window.location.assign(getUserHomeConfig(userInfo).path)
}

export function returnToProgrammingSession() {
  const stored = readProgrammingReturn()
  if (!stored?.token || !stored?.user?.email) return false
  clearProgrammingReturn()
  writeActiveSession(stored.token, stored.user)
  window.location.assign(getUserHomeConfig(stored.user).path)
  return true
}
