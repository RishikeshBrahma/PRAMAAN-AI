import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Dialog } from 'radix-ui'
import { apiPost } from '../../api/client'
import type { components } from '../../api/generated'
import { Button, TextArea } from '../../components/controls'
import { describeError, useLiveContext } from './liveHooks'

const prompts = ['What should I do next?', 'What evidence is missing?', 'Why does this need confirmation?',
  'How do I resolve a conflict?', 'What is the task checklist?']

function Conversation({ sessionId, revision }: { sessionId: string; revision: number }) {
  const { token } = useLiveContext()
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<components['schemas']['CopilotAnswer'] | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const request = useRef<AbortController | null>(null)
  useEffect(() => () => { request.current?.abort() }, [])
  async function ask(text: string) {
    if (request.current || !text.trim()) return
    const controller = new AbortController()
    request.current = controller
    setBusy(true); setError(''); setAnswer(null)
    try {
      const result = await apiPost('/sessions/{session_id}/copilot',
        { question: text.trim(), expected_revision: revision },
        { token, params: { session_id: sessionId }, signal: controller.signal })
      if (!controller.signal.aborted) setAnswer(result)
    } catch (e) { if (!controller.signal.aborted) setError(describeError(e)) }
    finally { request.current = null; if (!controller.signal.aborted) setBusy(false) }
  }
  function submit(event: FormEvent) { event.preventDefault(); void ask(question) }
  return <>
    <p className="muted">Mock answer mode: read-only checklist guidance. No model calls, evidence changes or professional decisions. Questions are not saved. Do not include personal data.</p>
    <div className="stack-sm">{prompts.map(text => <Button key={text} variant="secondary" disabled={busy} onClick={() => void ask(text)}>{text}</Button>)}</div>
    <form className="stack-sm" onSubmit={submit}>
      <TextArea label="Ask about this task" value={question} onChange={e => setQuestion(e.target.value)} maxLength={500} required />
      <Button type="submit" disabled={busy || !question.trim()}>Ask</Button>
    </form>
    {busy && <p role="status">Reading the authorized task state…</p>}
    {error && <p role="alert">{error}</p>}
    {answer && <section className="stack-sm" aria-live="polite">
      <h3>Mock answer</h3>
      {answer.revision !== revision ? <p>Task changed. Ask again for current guidance.</p> : <>
        <p>{answer.answer}</p>
        <details><summary>Source references · revision {answer.revision}</summary>
          <ul>{answer.references.map(ref => <li key={ref.kind + ref.id}>{ref.kind}: {ref.id}</li>)}</ul>
        </details>
      </>}
    </section>}
  </>
}

export function TaskCopilot(props: { sessionId: string; revision: number }) {
  return <Dialog.Root>
    <Dialog.Trigger asChild><Button variant="secondary">Ask PRAMAAN</Button></Dialog.Trigger>
    <Dialog.Portal><Dialog.Overlay className="dialog-overlay" />
      <Dialog.Content className="dialog-content copilot-dialog panel stack">
        <Dialog.Title>Ask PRAMAAN</Dialog.Title>
        <Dialog.Description>Guidance for this assigned task only. Unsupported questions go to your supervisor or expert.</Dialog.Description>
        <Conversation {...props} />
        <Dialog.Close asChild><Button variant="secondary">Close task copilot</Button></Dialog.Close>
      </Dialog.Content>
    </Dialog.Portal>
  </Dialog.Root>
}
