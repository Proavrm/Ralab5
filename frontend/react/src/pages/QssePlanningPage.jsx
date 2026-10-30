import TabQSSE from './components/TabQSSE'

export default function QssePlanningPage() {
  return (
    <div className="flex flex-col h-full -m-6 overflow-hidden">
      <div className="flex flex-1 overflow-hidden min-h-0">
        <TabQSSE
          forcedWorkspaceMode="planning"
          registerHref="/qualite?tab=qsse"
          analysisHref="/qualite/qsse/analyse"
        />
      </div>
    </div>
  )
}
