import { Component, type ReactNode } from 'react'

export class RouteErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (this.state.failed) return <main className="route-loading">
      <div className="stack" role="alert">
        <h1>View unavailable</h1>
        <p>Reload the page to try again. Unsaved preview changes may be lost.</p>
        <button className="button primary" onClick={() => window.location.reload()}>Reload page</button>
      </div>
    </main>
    return this.props.children
  }
}
