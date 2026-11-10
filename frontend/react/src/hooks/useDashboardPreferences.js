import { useEffect, useMemo, useRef, useState } from 'react'
import {
  getAvailableDashboardWidgets,
  getDefaultDashboardWidgetIds,
} from '@/lib/dashboardWidgets'

function buildStorageKey(user) {
  const email = String(user?.email || '').trim().toLowerCase()
  return email ? `ralab_dashboard_preferences:${email}` : ''
}

function sanitizeWidgetIds(widgetIds, availableIds) {
  return widgetIds.filter((widgetId) => availableIds.has(widgetId))
}

function readStoredPreferences(storageKey, availableIds) {
  if (!storageKey) return null

  try {
    const raw = localStorage.getItem(storageKey)
    if (!raw) return null

    const parsed = JSON.parse(raw)
    const visibleWidgetIds = Array.isArray(parsed?.visibleWidgetIds)
      ? parsed.visibleWidgetIds
      : []

    return sanitizeWidgetIds(visibleWidgetIds, availableIds)
  } catch {
    return null
  }
}

export function useDashboardPreferences(user, authorizations) {
  const availableWidgets = useMemo(
    () => getAvailableDashboardWidgets(user, authorizations),
    [user, authorizations],
  )
  const availableWidgetIds = useMemo(
    () => new Set(availableWidgets.map((widget) => widget.id)),
    [availableWidgets]
  )
  const defaultWidgetIds = useMemo(
    () => getDefaultDashboardWidgetIds(user, authorizations),
    [user, authorizations]
  )
  const storageKey = useMemo(() => buildStorageKey(user), [user])
  const catalogReady = !user?.email || authorizations !== undefined

  const [visibleWidgetIds, setVisibleWidgetIds] = useState(defaultWidgetIds)
  const skipPersist = useRef(true)

  useEffect(() => {
    if (!catalogReady) return
    const storedWidgetIds = readStoredPreferences(storageKey, availableWidgetIds)
    skipPersist.current = true
    setVisibleWidgetIds(storedWidgetIds !== null ? storedWidgetIds : defaultWidgetIds)
  }, [availableWidgetIds, catalogReady, defaultWidgetIds, storageKey])

  useEffect(() => {
    if (!catalogReady || !storageKey) return
    if (skipPersist.current) {
      skipPersist.current = false
      return
    }

    const sanitizedVisibleWidgetIds = sanitizeWidgetIds(visibleWidgetIds, availableWidgetIds)
    localStorage.setItem(
      storageKey,
      JSON.stringify({ visibleWidgetIds: sanitizedVisibleWidgetIds })
    )
  }, [availableWidgetIds, catalogReady, storageKey, visibleWidgetIds])

  function toggleWidget(widgetId) {
    if (!availableWidgetIds.has(widgetId)) return

    setVisibleWidgetIds((currentIds) => {
      if (currentIds.includes(widgetId)) {
        return currentIds.filter((currentId) => currentId !== widgetId)
      }

      return [...currentIds, widgetId]
    })
  }

  function resetWidgets() {
    setVisibleWidgetIds(defaultWidgetIds)
  }

  function isWidgetVisible(widgetId) {
    return visibleWidgetIds.includes(widgetId)
  }

  return {
    availableWidgets,
    defaultWidgetIds,
    visibleWidgetIds,
    isWidgetVisible,
    resetWidgets,
    toggleWidget,
  }
}