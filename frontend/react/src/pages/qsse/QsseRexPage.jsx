import QsseRexWorkspace from '@/pages/components/qsse/rex/QsseRexWorkspace'
import '@/pages/components/TabQSSE.css'
import '@/pages/components/qsse/rex/qsse-rex.css'

export default function QsseRexPage() {
  return (
    <div className="flex flex-col h-full -m-6 overflow-hidden">
      <div className="flex flex-1 overflow-hidden min-h-0">
        <QsseRexWorkspace />
      </div>
    </div>
  )
}
