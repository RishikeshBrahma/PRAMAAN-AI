import type { Order, Profile, Template } from '../../api/types'
import type { components } from '../../api/generated'

type Session = components['schemas']['Session']
const templateId = '00000000-0000-4000-8000-000000000001'
export const demoProfile: Profile = {
  id: '00000000-0000-4000-8000-000000000002',
  role: 'worker',
  display_name: 'Demo worker',
}
export const demoTemplate: Template = {
  id: templateId,
  version: 1,
  name: 'Rooftop survey',
  simulated: true,
  fields: [],
  rules: [],
  actions: [],
}

// Synthetic fixtures for the local showcase. Display labels are never API identifiers.
const orders: Order[] = [
  {
    id: '00000000-0000-4000-8000-000000000101',
    template_id: templateId,
    site: 'Site A',
    status: 'in_progress',
    worker_id: demoProfile.id,
    revision: 2,
  },
  {
    id: '00000000-0000-4000-8000-000000000102',
    template_id: templateId,
    site: 'Site C',
    status: 'submitted',
    worker_id: demoProfile.id,
    revision: 5,
  },
]
const sessions: Session[] = [
  {
    id: '00000000-0000-4000-8000-000000000201',
    order_id: orders[0]!.id,
    status: 'in_progress',
    revision: 2,
    completed: 3,
    required: 5,
    issues: [],
  },
  {
    id: '00000000-0000-4000-8000-000000000202',
    order_id: orders[1]!.id,
    status: 'submitted',
    revision: 5,
    completed: 5,
    required: 5,
    issues: [],
  },
]
export type DemoTask = { order: Order; session: Session; label: string; template: Template }
export const demoTasks: DemoTask[] = orders.map((order, index) => ({
  order,
  session: sessions[index]!,
  label: index === 0 ? 'WO-1042' : 'WO-1044',
  template: demoTemplate,
}))
