import { Component, type ErrorInfo, type ReactNode } from 'react'
import { Button } from './ui/Button'

export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('Unhandled render error', error, info.componentStack)
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div role="alert" className="mx-auto flex h-dvh max-w-md flex-col items-center justify-center gap-4 p-6 text-center">
        <h1 className="font-display text-3xl">This page stopped working</h1>
        <p className="text-muted">Your textbooks are safe. Reloading usually fixes it.</p>
        <Button onClick={() => window.location.assign('/')}>Reload ELYRA</Button>
      </div>
    )
  }
}
