import { useEffect, useState } from 'react'
import Button from '@/components/ui/Button'
import {
  chooseLeave,
  currentLeaveRequest,
  requestLeave,
  subscribeUnsaved,
  unsavedState,
} from '@/lib/unsavedChanges'

export default function UnsavedChangesGuard() {
  const [, setTick] = useState(0)
  const request = currentLeaveRequest()

  useEffect(() => subscribeUnsaved(() => setTick((value) => value + 1)), [])

  useEffect(() => {
    function onBeforeUnload(event) {
      if (!unsavedState().dirty) return
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', onBeforeUnload)
    return () => window.removeEventListener('beforeunload', onBeforeUnload)
  }, [])

  useEffect(() => {
    function onClick(event) {
      if (!unsavedState().dirty || currentLeaveRequest()) return
      const link = event.target.closest?.('a[href]')
      if (!link || link.target === '_blank' || link.hasAttribute('download')) return
      const url = new URL(link.href, window.location.href)
      if (url.origin !== window.location.origin) return
      if (`${url.pathname}${url.search}` === `${window.location.pathname}${window.location.search}`) return
      event.preventDefault()
      event.stopPropagation()
      requestLeave().then((choice) => {
        if (choice === 'stay') return
        window.location.assign(url.href)
      })
    }
    document.addEventListener('click', onClick, true)
    return () => document.removeEventListener('click', onClick, true)
  }, [])

  useEffect(() => {
    let armed = false
    function disarm() {
      if (!armed) return
      armed = false
      if (window.history.state?.ralabUnsaved) window.history.back()
    }
    function arm() {
      if (armed || !unsavedState().dirty || currentLeaveRequest()) return
      window.history.pushState({ ralabUnsaved: true }, '')
      armed = true
    }
    const timer = window.setInterval(() => {
      if (unsavedState().dirty) arm()
      else disarm()
    }, 500)
    function onPop() {
      if (!unsavedState().dirty) {
        armed = false
        return
      }
      window.history.pushState({ ralabUnsaved: true }, '')
      armed = true
      requestLeave().then((choice) => {
        if (choice === 'stay') return
        armed = false
        window.history.go(-2)
      })
    }
    window.addEventListener('popstate', onPop)
    return () => {
      window.clearInterval(timer)
      window.removeEventListener('popstate', onPop)
      disarm()
    }
  }, [])

  if (!request) return null
  return (
    <div className="fixed inset-0 z-[80] flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/40" />
      <div className="relative w-full max-w-md rounded-lg border border-border bg-surface p-5 shadow-xl">
        <h2 className="text-sm font-semibold">Modifications non enregistrées</h2>
        <p className="mt-2 text-sm text-text-muted">Ces modifications seront perdues si vous quittez maintenant. Rien n’est publié ni validé.</p>
        <div className="mt-4 flex flex-wrap justify-end gap-2">
          <Button type="button" onClick={() => chooseLeave('cancel')}>Annuler</Button>
          <Button type="button" onClick={() => chooseLeave('quit')}>Quitter sans enregistrer</Button>
          {request.canSave ? <Button type="button" onClick={() => chooseLeave('save')}>Enregistrer et quitter</Button> : null}
        </div>
      </div>
    </div>
  )
}
