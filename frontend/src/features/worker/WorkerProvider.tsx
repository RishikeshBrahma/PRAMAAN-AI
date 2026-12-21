import { createContext, useContext, useRef, useState, useSyncExternalStore, type ReactNode } from 'react'
import { MockFailure, type Command, type Scenario } from './fixtures'
import { MockWorkerStore } from './mockStore'

type WorkerContextValue = {
  scope: 'app' | 'public'
  taskRoot: string
  path: (id: string, view: string, params?: Record<string, string>) => string
  tasks: ReturnType<MockWorkerStore['snapshot']>
  store: MockWorkerStore
  scenario: Scenario
  setScenario: (scenario: Scenario) => void
  busy: boolean
  error: MockFailure | null
  clearError: () => void
  execute: (id: string, command: Command) => Promise<boolean>
}
const Context = createContext<WorkerContextValue | null>(null)

export function WorkerProvider({ children, scope = 'app' }: { children: ReactNode; scope?: 'app' | 'public' }) {
  const [store] = useState(() => new MockWorkerStore(scope === 'app'))
  const taskRoot = scope === 'public' ? '/demo/tasks' : '/tasks'
  function path(id: string, view: string, params: Record<string, string> = {}) {
    const query = new URLSearchParams(params).toString()
    return taskRoot + '/' + id + '/' + view + (query ? '?' + query : '')
  }
  const tasks = useSyncExternalStore(store.subscribe, store.snapshot, store.snapshot)
  const [scenario, updateScenario] = useState<Scenario>('normal')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<MockFailure | null>(null)
  const lock = useRef(false)
  function setScenario(value: Scenario) {
    store.setScenario(value)
    updateScenario(value)
    setError(null)
  }
  async function execute(id: string, command: Command) {
    if (lock.current) return false
    lock.current = true
    setBusy(true)
    setError(null)
    try {
      await store.execute(id, command, scenario)
      return true
    } catch (e) {
      setError(e instanceof MockFailure ? e : new MockFailure('unavailable', 'The action could not be completed. Try again.'))
      return false
    } finally {
      lock.current = false
      setBusy(false)
    }
  }
  return <Context.Provider value={{ scope, taskRoot, path, tasks, store, scenario, setScenario, busy, error,
    clearError: () => setError(null), execute }}>{children}</Context.Provider>
}
export function useWorker() {
  const context = useContext(Context)
  if (!context) throw new Error('WorkerProvider is required')
  return context
}
