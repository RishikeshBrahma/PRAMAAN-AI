import { useEffect, useRef, useState } from 'react'

export function validateCapture(file: File, kind: 'image' | 'document' | 'audio') {
  const types = { image: ['image/jpeg', 'image/png'], document: ['application/pdf'],
    audio: ['audio/wav', 'audio/x-wav'] }
  if (!types[kind].includes(file.type) || !file.size || file.size > 10 * 1024 * 1024)
    return 'Choose a supported, nonempty file up to 10 MB.'
  return ''
}

export function encodeWav(buffer: AudioBuffer): Blob {
  const rate = 16000
  const count = Math.floor(buffer.duration * rate)
  if (!count || buffer.duration > 30) throw new Error('Audio must be up to 30 seconds.')
  const bytes = new ArrayBuffer(44 + count * 2)
  const view = new DataView(bytes)
  const write = (offset: number, text: string) => [...text].forEach((c, i) => view.setUint8(offset + i, c.charCodeAt(0)))
  write(0, 'RIFF'); view.setUint32(4, 36 + count * 2, true); write(8, 'WAVE'); write(12, 'fmt ')
  view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true)
  view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true); view.setUint16(32, 2, true)
  view.setUint16(34, 16, true); write(36, 'data'); view.setUint32(40, count * 2, true)
  const channels = Array.from({ length: buffer.numberOfChannels }, (_, i) => buffer.getChannelData(i))
  for (let i = 0; i < count; i++) {
    const position = i * buffer.sampleRate / rate
    const index = Math.floor(position)
    const sample = channels.reduce((sum, channel) => sum + (channel[index] ?? 0) * (1 - position + index)
      + (channel[Math.min(index + 1, channel.length - 1)] ?? 0) * (position - index), 0) / channels.length
    view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, sample)) * (sample < 0 ? 32768 : 32767), true)
  }
  return new Blob([bytes], { type: 'audio/wav' })
}

export function MobileCapture({ onFile, busy }: { onFile: (file: File | null, kind: 'image' | 'document' | 'audio') => void; busy: boolean }) {
  const [kind, setKind] = useState<'image' | 'document' | 'audio'>('image')
  const [url, setUrl] = useState('')
  const [error, setError] = useState('')
  const [recording, setRecording] = useState(false)
  const recorder = useRef<MediaRecorder | null>(null)
  const stream = useRef<MediaStream | null>(null)
  const alive = useRef(true)
  const generation = useRef(0)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  useEffect(() => {
    alive.current = true
    const generationRef = generation
    const recorderRef = recorder
    const streamRef = stream
    const timerRef = timer
    return () => {
      alive.current = false
      generationRef.current++
      if (timerRef.current) clearTimeout(timerRef.current)
      if (recorderRef.current?.state === 'recording') recorderRef.current.stop()
      streamRef.current?.getTracks().forEach(t => t.stop())
    }
  }, [])
  useEffect(() => () => { if (url) URL.revokeObjectURL(url) }, [url])
  function choose(file: File | null, next: typeof kind) {
    const issue = file ? validateCapture(file, next) : ''
    setError(issue)
    setUrl(file && !issue ? URL.createObjectURL(file) : '')
    onFile(issue ? null : file, next)
  }
  function discard() {
    generation.current++
    choose(null, kind)
  }
  async function start() {
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setError('Microphone recording is unsupported. Choose an audio file instead.'); return
    }
    setError('')
    const id = ++generation.current
    try {
      const input = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (!alive.current || id !== generation.current) { input.getTracks().forEach(t => t.stop()); return }
      stream.current = input
      const r = new MediaRecorder(input)
      recorder.current = r
      const chunks: Blob[] = []
      r.ondataavailable = e => { if (e.data.size) chunks.push(e.data) }
      r.onstop = () => {
        input.getTracks().forEach(t => t.stop())
        if (timer.current) clearTimeout(timer.current)
        if (!alive.current || id !== generation.current) return
        setRecording(false)
        setRecording(true)
        void (async () => {
          let context: AudioContext | undefined
          try {
            context = new AudioContext()
            const decoded = await context.decodeAudioData(await new Blob(chunks, { type: r.mimeType }).arrayBuffer())
            const wav = encodeWav(decoded)
            if (alive.current && id === generation.current)
              choose(new File([wav], 'recording.wav', { type: 'audio/wav' }), 'audio')
          } catch {
            if (alive.current) setError('Recording could not be converted. Choose a WAV file instead.')
          } finally {
            if (context) void context.close()
            if (alive.current) setRecording(false)
          }
        })()
      }
      r.onerror = () => {
        input.getTracks().forEach(t => t.stop())
        if (timer.current) clearTimeout(timer.current)
        if (alive.current) { setRecording(false); setError('Recording failed. Choose a file or try again.') }
      }
      r.start()
      setRecording(true)
      timer.current = setTimeout(() => { if (r.state === 'recording') r.stop() }, 30000)
    } catch {
      stream.current?.getTracks().forEach(t => t.stop())
      if (alive.current) setError('Microphone access was denied or unavailable. Choose an audio file instead.')
    }
  }
  return <div className="stack-sm">
    <label className="field">Capture type
      <select value={kind} disabled={busy || recording} onChange={e => {
        const next = e.target.value as typeof kind
        discard(); setKind(next); onFile(null, next)
      }}>
        <option value="image">Photo</option><option value="document">PDF</option><option value="audio">Audio</option>
      </select>
    </label>
    {kind === 'audio' && <div className="stack-sm">
      <button type="button" disabled={busy || recording} onClick={() => void start()}>Start microphone</button>
      <button type="button" disabled={!recording} onClick={() => recorder.current?.stop()}>Stop recording</button>
    </div>}
    {!recording && <label className="field">Choose {kind} file
      <input key={kind} type="file" disabled={busy} accept={kind === 'image' ? 'image/jpeg,image/png' : kind === 'document' ? 'application/pdf' : 'audio/wav'}
        onChange={e => choose(e.target.files?.[0] ?? null, kind)} />
    </label>}
    {kind === 'image' && <label className="field">Take photo
      <input type="file" accept="image/jpeg,image/png" capture="environment" disabled={busy}
        onChange={e => choose(e.target.files?.[0] ?? null, kind)} />
    </label>}
    {url && (kind === 'image' ? <img src={url} alt="Selected evidence preview" style={{ maxWidth: '100%', maxHeight: 320 }} />
      : kind === 'audio' ? <audio controls src={url} /> : <a href={url} target="_blank" rel="noreferrer">Preview PDF</a>)}
    {url && <button type="button" disabled={busy} onClick={discard}>Discard</button>}
    {error && <p role="alert">{error}</p>}
  </div>
}
