import { useState } from 'react'
import Button from '@/components/ui/Button'
import TablePrintPreview from './TablePrintPreview'

export default function TablePrintButton({ model, className = '' }) {
  const [open, setOpen] = useState(false)

  return (
    <>
      <Button size="sm" className={className} onClick={() => setOpen(true)}>Imprimer</Button>
      {open ? <TablePrintPreview model={model} onClose={() => setOpen(false)} /> : null}
    </>
  )
}
