import { useState } from 'react'
import { Link, Outlet, useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { PublicDemoContext } from '../../app/PublicDemoContext'
import { WorkerProvider } from '../worker/WorkerProvider'

export function PublicDemo() {
  const [generation, setGeneration] = useState(0)
  const navigate = useNavigate()
  const queries = useQueryClient()
  function reset() {
    queries.removeQueries({ queryKey: ['worker-tasks', 'public'] })
    setGeneration((value) => value + 1)
    navigate('/demo', { replace: true })
  }
  return <PublicDemoContext.Provider value>
    <div className="public-demo">
      <div className="demo-banner" role="region" aria-label="Public demo controls">
        <strong>Public demo · Synthetic data only</strong>
        <div><button type="button" onClick={reset}>Reset demo</button><Link to="/">Landing page</Link></div>
      </div>
      <WorkerProvider key={generation} scope="public"><Outlet /></WorkerProvider>
    </div>
  </PublicDemoContext.Provider>
}
