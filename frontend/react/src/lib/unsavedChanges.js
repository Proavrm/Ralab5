/** Protection commune des modifications non enregistrées. Aucune publication n'est déclenchée. */

const guards = new Map()
const listeners = new Set()
let pending = null

function notify() {
  listeners.forEach((listener) => listener())
}

export function registerUnsaved(id, guard) {
  if (!guard?.dirty) guards.delete(id)
  else guards.set(id, { dirty: true, save: typeof guard.save === 'function' ? guard.save : null })
  notify()
}

export function subscribeUnsaved(listener) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function unsavedState() {
  const active = [...guards.values()]
  return {
    dirty: active.length > 0,
    canSave: active.length > 0 && active.every((item) => typeof item.save === 'function'),
  }
}

export function leaveDecision(choice, state = unsavedState()) {
  if (!state.dirty || choice === 'cancel') return 'stay'
  if (choice === 'quit') return 'quit'
  if (choice === 'save' && state.canSave) return 'save'
  return 'stay'
}

export function requestLeave() {
  const state = unsavedState()
  if (!state.dirty) return Promise.resolve('quit')
  return new Promise((resolve) => {
    pending = { resolve, canSave: state.canSave }
    notify()
  })
}

export function currentLeaveRequest() {
  return pending ? { canSave: pending.canSave } : null
}

export function saveUnsaved() {
  return Promise.all([...guards.values()].filter((item) => item.save).map((item) => item.save()))
}

export async function chooseLeave(choice) {
  if (!pending) return 'stay'
  const decision = leaveDecision(choice, { dirty: true, canSave: pending.canSave })
  if (decision === 'save') {
    await saveUnsaved()
  }
  const resolve = pending.resolve
  pending = null
  notify()
  resolve(decision)
  return decision
}

export async function confirmLogout(logout) {
  const choice = await requestLeave()
  if (choice === 'stay') return
  logout()
}
