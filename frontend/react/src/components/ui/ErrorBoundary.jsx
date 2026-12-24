import React from 'react'
import Button from '@/components/ui/Button'

function currentPath() {
  if (typeof window === 'undefined') return ''
  return `${window.location.pathname || ''}${window.location.search || ''}`
}

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = {
      hasError: false,
      name: '',
      message: '',
      stack: '',
      componentStack: '',
      path: '',
      capturedAt: '',
    }
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      name: error?.name || 'Error',
      message: error?.message || 'Erreur inattendue.',
      stack: error?.stack || '',
    }
  }

  componentDidCatch(error, info) {
    const path = currentPath()
    const capturedAt = new Date().toISOString()
    this.setState({
      componentStack: info?.componentStack || '',
      path,
      capturedAt,
    })
    console.error('ErrorBoundary', {
      name: error?.name || 'Error',
      message: error?.message || 'Erreur inattendue.',
      path,
      capturedAt,
      stack: error?.stack || '',
      componentStack: info?.componentStack || '',
    })
  }

  render() {
    if (this.state.hasError) {
      const technical = [
        this.state.name,
        this.state.path ? `Route : ${this.state.path}` : '',
        this.state.capturedAt ? `Horodatage : ${this.state.capturedAt}` : '',
        this.state.stack,
        this.state.componentStack,
      ].filter(Boolean).join('\n\n')

      return (
        <div className="min-h-screen flex items-center justify-center bg-[#f3f6fb] px-6">
          <div className="max-w-lg w-full rounded-2xl border border-[#dbe1ea] bg-white p-6 shadow-sm">
            <h1 className="text-lg font-black text-[#172033] mb-2">Erreur d&apos;affichage</h1>
            <p className="text-[13px] text-[#69758a] mb-4 leading-relaxed">
              {this.state.message}
            </p>
            {technical ? (
              <details className="mb-4 rounded-lg border border-[#dbe1ea] bg-[#f8fafc] px-3 py-2">
                <summary className="cursor-pointer text-[12px] font-medium text-[#172033]">
                  Détail technique
                </summary>
                <pre className="mt-2 max-h-56 overflow-auto whitespace-pre-wrap break-words text-[11px] leading-relaxed text-[#4b5568]">
                  {technical}
                </pre>
              </details>
            ) : null}
            <Button size="sm" onClick={() => window.location.reload()}>
              Recharger la page
            </Button>
          </div>
        </div>
      )
    }

    return this.props.children
  }
}
