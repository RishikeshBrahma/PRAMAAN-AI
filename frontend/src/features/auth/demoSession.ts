const AUTH_KEY = 'pramaan-demo-auth-v1'
const ROLE_KEY = 'pramaan-demo-role-v1'
export const TASKS_KEY = 'pramaan-demo-tasks-v1'

export function demoStorage(): Storage | undefined {
  try { return window.sessionStorage } catch { return undefined }
}
export function demoSignedIn() {
  try { return demoStorage()?.getItem(AUTH_KEY) === 'yes' } catch { return false }
}
export function markDemoSignedIn(role = 'worker') {
  try { demoStorage()?.setItem(AUTH_KEY, 'yes'); demoStorage()?.setItem(ROLE_KEY, role) } catch { /* Memory only. */ }
}
export function readDemoRole() {
  try { return demoStorage()?.getItem(ROLE_KEY) } catch { return undefined }
}
export function clearDemoSession() {
  try {
    demoStorage()?.removeItem(AUTH_KEY)
    demoStorage()?.removeItem(ROLE_KEY)
    demoStorage()?.removeItem(TASKS_KEY)
  } catch { /* Storage unavailable. */ }
}
