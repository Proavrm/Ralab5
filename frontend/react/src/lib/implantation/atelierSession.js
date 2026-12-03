const CALAGE_TOOLS = new Set(['repere', 'mesure'])

export function panelForTool(tool) {
  return CALAGE_TOOLS.has(tool) ? 'calage' : 'proprietes'
}

export function chooseTool(session, requested) {
  const tool = session.tool === requested ? 'select' : requested
  const stayingInCalage = tool === 'repere' && session.tool === 'repere'
  return {
    tool,
    rightTab: panelForTool(tool),
    splitCalage: stayingInCalage ? Boolean(session.splitCalage) : false,
    isolateCalage: stayingInCalage ? Boolean(session.isolateCalage) : false,
  }
}

export function toggleSplit(session) {
  if (session.tool !== 'repere') {
    return { ...session, splitCalage: false }
  }
  return { ...session, splitCalage: !session.splitCalage }
}

export function finishCalage() {
  return {
    tool: 'select',
    rightTab: 'proprietes',
    splitCalage: false,
    isolateCalage: false,
  }
}

export function escapeOperation(session) {
  if (!session || session.tool === 'select') {
    return {
      tool: 'select',
      rightTab: session?.rightTab || 'proprietes',
      splitCalage: false,
      isolateCalage: false,
      abandon: null,
    }
  }
  return {
    ...finishCalage(),
    abandon: session.tool,
  }
}

export function framingOnSplitChange({ split = false, held = null } = {}) {
  if (split) return { action: 'hold' }
  const scale = Number(held?.scale)
  if (Number.isFinite(scale) && scale > 0) {
    return {
      action: 'restore',
      view: {
        scale,
        x: Number(held.x) || 0,
        y: Number(held.y) || 0,
      },
    }
  }
  return { action: 'settle' }
}
