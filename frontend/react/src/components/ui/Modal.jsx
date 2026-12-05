/**
 * components/ui/Modal.jsx
 */
import { useEffect } from 'react'
import { X } from 'lucide-react'
import { cn } from '@/lib/utils'
import { requestLeave } from '@/lib/unsavedChanges'

export default function Modal({ open, onClose, title, children, size = 'md' }) {
  const sizes = {
    sm: 'max-w-sm',
    md: 'max-w-lg',
    lg: 'max-w-2xl',
    xl: 'max-w-4xl',
    '2xl': 'max-w-6xl',
    '3xl': 'max-w-7xl',
    '4xl': 'max-w-[min(96vw,90rem)]',
  }

  async function askClose() {
    const choice = await requestLeave()
    if (choice === 'stay') return
    onClose()
  }

  // Close on Escape
  useEffect(() => {
    if (!open) return
    function onKey(e) { if (e.key === 'Escape') askClose() }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open, onClose])

  if (!open) return null

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/40"
        onClick={askClose}
      />
      {/* Panel */}
      <div className={cn(
        'relative w-full bg-surface rounded-lg shadow-xl border border-border z-10',
        'max-h-[90vh] flex flex-col',
        sizes[size]
      )}>
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-border shrink-0">
          <h2 className="text-sm font-semibold text-text">{title}</h2>
          <button
            onClick={askClose}
            className="p-1 rounded hover:bg-bg text-text-muted hover:text-text transition-colors"
          >
            <X size={16} />
          </button>
        </div>
        {/* Content */}
        <div className="overflow-y-auto flex-1 p-5">
          {children}
        </div>
      </div>
    </div>
  )
}
