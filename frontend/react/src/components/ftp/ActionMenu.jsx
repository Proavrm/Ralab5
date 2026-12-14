import { useEffect, useId, useRef, useState } from 'react'

export default function ActionMenu({ label, children }) {
  const [open, setOpen] = useState(false)
  const root = useRef(null)
  const menuId = useId()

  useEffect(() => {
    if (!open) return undefined
    function closeOnOutside(event) {
      if (!root.current?.contains(event.target)) setOpen(false)
    }
    function closeOnEscape(event) {
      if (event.key === 'Escape') setOpen(false)
    }
    function closeOnOther(event) {
      if (event.detail !== menuId) setOpen(false)
    }
    document.addEventListener('pointerdown', closeOnOutside)
    document.addEventListener('keydown', closeOnEscape)
    document.addEventListener('ftp-menu-open', closeOnOther)
    return () => {
      document.removeEventListener('pointerdown', closeOnOutside)
      document.removeEventListener('keydown', closeOnEscape)
      document.removeEventListener('ftp-menu-open', closeOnOther)
    }
  }, [menuId, open])

  function toggle() {
    setOpen((value) => {
      const next = !value
      if (next) document.dispatchEvent(new CustomEvent('ftp-menu-open', { detail: menuId }))
      return next
    })
  }

  return (
    <div ref={root} className="relative">
      <button type="button" className="cursor-pointer rounded-full border border-[#dbe1ea] bg-white px-3 py-1 text-sm text-[#172033]" aria-expanded={open} onClick={toggle}>{label}</button>
      {open ? (
        <div className="absolute right-0 z-30 mt-1 flex min-w-[12rem] flex-col gap-1 rounded-[14px] border border-[#dbe1ea] bg-white p-2 shadow-[0_8px_24px_rgba(0,49,112,0.08)]" onClick={() => setOpen(false)}>
          {children}
        </div>
      ) : null}
    </div>
  )
}
