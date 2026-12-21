import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Plus } from 'lucide-react'
import {
  Button,
  Checkbox,
  ConfirmDialog,
  IconButton,
  Modal,
  Select,
  TextArea,
  TextInput,
  Tip,
} from '../../components/controls'
import {
  EmptyState,
  ErrorState,
  Notice,
  Progress,
  Skeleton,
  StatusBadge,
  Toast,
  type Status,
} from '../../components/feedback'
import { DataTable, EvidenceListItem, FileUpload, ObservationRow } from '../../components/data'
import { TabGroup } from '../../components/Tabs'
import { OperationsShell, PageHeading } from '../../layouts/Layouts'
import { OperationsContent } from './OperationsContent'

export function Showcase() {
  const [confirmed, setConfirmed] = useState(false)
  const [file, setFile] = useState<File | null>(null)
  const [message, setMessage] = useState('')
  return (
    <main className="content stack">
      <PageHeading
        context="Development only"
        title="Component showcase"
        description="Local component interaction previews."
      />
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => setMessage('Primary action previewed.')}>Primary</Button>
        <Button variant="secondary" onClick={() => setMessage('Secondary action previewed.')}>
          Secondary
        </Button>
        <Button disabled>Working</Button>
        <Tip text="Add item">
          <IconButton label="Add item" onClick={() => setMessage('Add action previewed.')}>
            <Plus size={18} />
          </IconButton>
        </Tip>
      </div>
      {message && <Toast message={message} onDismiss={() => setMessage('')} />}
      <section className="panel stack">
        <h2>Fields</h2>
        <TextInput label="Email address" placeholder="name@company.com" />
        <TextArea label="Remarks" />
        <Select label="Language">
          <option>English</option>
          <option>हिन्दी</option>
          <option>ଓଡ଼ିଆ</option>
        </Select>
        <Checkbox label="Confirm selection" />
      </section>
      <section className="panel stack">
        <h2>States</h2>
        <div className="flex flex-wrap gap-2">
          {(
            [
              'confirmed',
              'attention',
              'invalid',
              'processing',
              'unconfirmed',
              'escalated',
            ] as Status[]
          ).map((s) => (
            <StatusBadge key={s} status={s} />
          ))}
        </div>
        <Progress value={3} total={5} />
        <Notice>Source retained for review.</Notice>
        <Skeleton />
        <ErrorState message="Example error state." />
        <EmptyState title="No assigned tasks">New assignments will appear here.</EmptyState>
        <ObservationRow label="Length" value="4.20 m" status="confirmed" />
        <ul>
          <EvidenceListItem title="Original source" source="Audio · EV-018" />
        </ul>
        <FileUpload label="Select local file" accept="image/*,application/pdf" onChange={setFile} />
        <p>{file ? file.name : 'No file selected'}</p>
        <Modal
          trigger={<Button variant="secondary">Open dialog</Button>}
          title="Source details"
          description="Local preview only."
        >
          <p>Evidence source information.</p>
        </Modal>
        <ConfirmDialog
          trigger={<Button variant="secondary">Confirm example</Button>}
          title="Confirm example"
          description="Update the local preview?"
          onConfirm={() => setConfirmed(true)}
        />
        {confirmed && <Notice>Local example confirmed.</Notice>}
      </section>
      <TabGroup
        defaultValue="one"
        items={[
          { value: 'one', label: 'First', content: <p>First tab</p> },
          { value: 'two', label: 'Second', content: <p>Second tab</p> },
        ]}
      />
      <DataTable
        caption="Example orders"
        rows={[{ id: 'WO-1042', site: 'Site A' }]}
        rowKey={(r) => r.id}
        columns={[
          { heading: 'Order', cell: (r) => r.id },
          { heading: 'Site', cell: (r) => r.site },
        ]}
      />
      <nav className="flex flex-wrap gap-4">
        <Link to="/preview/supervisor">Supervisor shell</Link>
        <Link to="/preview/expert">Expert shell</Link>
        <Link to="/">Sign in</Link>
      </nav>
    </main>
  )
}

export function OperationsPreview() {
  const { role } = useParams()
  const expert = role === 'expert'
  const title = expert ? 'Review queue' : 'Work orders'
  return (
    <OperationsShell
      role={expert ? 'Expert' : 'Supervisor'}
      links={[
        { label: title, to: expert ? '/preview/expert' : '/preview/supervisor' },
        { label: 'Component showcase', to: '/showcase' },
      ]}
    >
      <PageHeading
        context={(expert ? 'Expert' : 'Supervisor') + ' / ' + title}
        title={title}
        description="Development shell preview."
      />
      <OperationsContent expert={expert} />
    </OperationsShell>
  )
}
