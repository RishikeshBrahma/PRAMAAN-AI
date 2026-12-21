import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button, Checkbox, Select, TextArea, TextInput } from '../../components/controls'
import { Notice } from '../../components/feedback'
import { WorkerShell, PageHeading } from '../../layouts/Layouts'
import { type CaptureKind, type FieldKey, type WorkerTask } from './fixtures'
import { useWorker } from './WorkerProvider'
import { ActionLink, Guidance, path, WorkerError } from './WorkerComponents'

async function fingerprint(file: File) {
  const bytes = await file.arrayBuffer()
  const digest = await crypto.subtle.digest('SHA-256', bytes)
  return 'file:' + Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, '0')).join('')
}
export function CaptureView({ task, kind, initialField }: { task: WorkerTask; kind: CaptureKind; initialField: FieldKey }) {
  const { execute, busy } = useWorker()
  const navigate = useNavigate()
  const [field, setField] = useState<FieldKey>(initialField)
  const [value, setValue] = useState('')
  const [transcript, setTranscript] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<string | null>(null)
  const previewRef = useRef<string | null>(null)
  const [readable, setReadable] = useState(false)
  const [unreadable, setUnreadable] = useState(false)
  const [error, setError] = useState('')
  const [preparing, setPreparing] = useState(false)
  const needsFile = kind === 'image' || kind === 'document'
  useEffect(() => () => { if (previewRef.current) URL.revokeObjectURL(previewRef.current) }, [])
  function chooseFile(next: File | null) {
    setError(''); setReadable(false); setUnreadable(false)
    if (previewRef.current) URL.revokeObjectURL(previewRef.current)
    previewRef.current = null
    setPreview(null)
    if (next && (!(kind === 'image' ? ['image/jpeg', 'image/png'] : ['application/pdf']).includes(next.type) ||
        next.size === 0 || next.size > 10 * 1024 * 1024)) {
      setFile(null)
      setError('Choose a non-empty ' + (kind === 'image' ? 'JPEG or PNG' : 'PDF') + ' file up to 10 MB.')
      return
    }
    setFile(next)
    if (next) {
      previewRef.current = URL.createObjectURL(next)
      setPreview(previewRef.current)
    }
  }
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    if (!value.trim()) { setError('Enter the value you observed in the source.'); return }
    if (needsFile && (!file || !readable || unreadable)) { setError('Choose a readable file and confirm you checked it.'); return }
    if (kind === 'audio' && !transcript.trim()) { setError('Load and review the synthetic transcript first.'); return }
    setPreparing(true)
    try {
      const hash = file ? await fingerprint(file) : kind + ':' + (kind === 'audio' ? transcript.trim() : value.trim())
      const ok = await execute(task.order.id, { type: 'record', expected: task.session!.revision, field, value,
        kind, label: file?.name ?? (kind === 'audio' ? 'Synthetic transcript · locally reviewed' : 'Typed note'),
        fingerprint: hash, ...(kind === 'audio' ? { transcript } : {}) })
      if (ok) navigate(path(task.order.id, 'confirm', { field }))
    } catch {
      setError('The local file could not be prepared. Choose it again or use a typed note.')
    } finally { setPreparing(false) }
  }
  const titles: Record<CaptureKind, string> = { text: 'Type a note', audio: 'Voice transcript',
    image: 'Review photo evidence', document: 'Review document evidence' }
  return <WorkerShell actions={<>
    <ActionLink secondary to={path(task.order.id, 'work')}>Cancel</ActionLink>
    <Button type="submit" form="worker-capture" disabled={busy || preparing}>Save for confirmation</Button>
  </>}>
    <PageHeading context={task.label + ' · Synthetic example'} title={titles[kind]}
      description="Review the source and enter the value you observed." />
    <WorkerError />
    <form id="worker-capture" className="stack" onSubmit={(e) => void save(e)} noValidate>
      {kind === 'audio' && <>
        <Guidance title="Microphone capture unavailable" tone="warning">Hardware recording is not connected. Use a clearly labeled sample transcript or type a note.</Guidance>
        <Button variant="secondary" onClick={() => {
          setTranscript('Synthetic width is 2.80 metres.'); setField('width'); setValue('2.80')
        }}>Load synthetic transcript</Button>
        {transcript && <TextArea label="Synthetic transcript" value={transcript} onChange={(e) => setTranscript(e.target.value)} />}
      </>}
      {needsFile && <>
        {kind === 'image' && <Guidance title="Camera capture unavailable" tone="warning">Choose an existing photo. Camera hardware is not connected.</Guidance>}
        <label className="field"><span>{kind === 'image' ? 'Choose photo file' : 'Choose PDF file'}</span>
          <input className="control file-control" type="file" accept={kind === 'image' ? 'image/jpeg,image/png' : 'application/pdf'}
            onChange={(e) => chooseFile(e.target.files?.[0] ?? null)} />
        </label>
        {file && <section className="panel stack-sm">
          <h2>Local preview</h2><p className="source-text">{file.name}</p>
          {kind === 'image' && preview && <img className="worker-image" src={preview} alt="Selected photo preview" />}
          {kind === 'document' && preview && <a className="text-button" href={preview} target="_blank" rel="noreferrer">Open local PDF preview</a>}
          <p className="muted">This file stays in the browser and is not uploaded. Automated quality checks are unavailable.</p>
          <Checkbox label="I checked that the source is readable" checked={readable} onChange={(e) => setReadable(e.target.checked)} disabled={unreadable} />
          <Button variant="secondary" onClick={() => { setUnreadable(true); setReadable(false) }}>Mark unreadable</Button>
          {unreadable && <Guidance title="Recapture required" tone="warning">Choose a clearer file or enter a typed note.</Guidance>}
        </section>}
      </>}
      <Select label="Checklist item" value={field} onChange={(e) => setField(e.target.value as FieldKey)}>
        {task.checklist.map((r) => <option key={r.key} value={r.key}>{r.label}</option>)}
      </Select>
      <TextInput label={field === 'length' || field === 'width' ? 'Observed value (m)' : 'Observed value'}
        value={value} onChange={(e) => setValue(e.target.value)} />
      {error && <Notice error>{error}</Notice>}
      <p className="muted">Local mock only. Use synthetic data. Notes and filenames may remain in this tab until sign-out. No transcription, extraction or upload service is connected.</p>
    </form>
  </WorkerShell>
}
