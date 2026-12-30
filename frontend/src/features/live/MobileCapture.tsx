import { useEffect, useRef, useState } from 'react'
import { Button } from '../../components/controls'

export function validateCapture(file: File, kind: 'image' | 'document' | 'audio') {
  const types = { image: ['image/jpeg', 'image/png'], document: ['application/pdf'],
    audio: ['audio/wav', 'audio/x-wav'] }
  if (!types[kind].includes(file.type) || !file.size || file.size > 10 * 1024 * 1024)
    return 'Choose a supported, nonempty file up to 10 MB.'
  return ''
}

export function encodeWav(buffer: AudioBuffer, trimRecording = false): Blob {
  const rate = 16000
  const count = Math.floor(Math.min(buffer.duration, 30) * rate)
  if (!count || (!trimRecording && buffer.duration > 30)) throw new Error('Audio must be up to 30 seconds.')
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

type Kind = 'image' | 'document' | 'audio'
type Stage = 'idle' | 'permission' | 'recording' | 'converting' | 'camera'
export function captureError(error: unknown, device: string) {
  const name = error instanceof DOMException ? error.name : ''
  if (name === 'NotAllowedError' || name === 'SecurityError') return device + ' permission denied or dismissed. Allow access in browser settings and retry, or choose a file.'
  if (name === 'NotFoundError' || name === 'OverconstrainedError') return 'No suitable ' + device.toLowerCase() + ' is available. Choose a file instead.'
  if (name === 'NotReadableError') return device + ' is busy or unavailable. Close other capture apps and retry.'
  return device + ' capture failed. Retry or choose a file.'
}

export function MobileCapture({ onFile, busy }: { onFile: (file: File | null, kind: Kind) => void; busy: boolean }) {
  const [kind, setKind] = useState<Kind>('image')
  const [url, setUrl] = useState('')
  const [filename, setFilename] = useState('')
  const [error, setError] = useState('')
  const [stage, setStage] = useState<Stage>('idle')
  const [fileVersion, setFileVersion] = useState(0)
  const recorder = useRef<MediaRecorder | null>(null)
  const stream = useRef<MediaStream | null>(null)
  const video = useRef<HTMLVideoElement | null>(null)
  const alive = useRef(true)
  const generation = useRef(0)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  function stopStreams() {
    if (timer.current) clearTimeout(timer.current)
    if (recorder.current?.state === 'recording') recorder.current.stop()
    stream.current?.getTracks().forEach(t => t.stop())
    stream.current = null
  }
  useEffect(() => {
    alive.current = true
    const refs = { generation, recorder, stream, timer }
    return () => {
      alive.current = false
      refs.generation.current++
      if (refs.timer.current) clearTimeout(refs.timer.current)
      if (refs.recorder.current?.state === 'recording') refs.recorder.current.stop()
      refs.stream.current?.getTracks().forEach(t => t.stop())
    }
  }, [])
  useEffect(() => () => { if (url) URL.revokeObjectURL(url) }, [url])
  function choose(file: File | null, next: Kind) {
    const issue = file ? validateCapture(file, next) : ''
    setError(issue)
    setFilename(file && !issue ? file.name : '')
    setUrl(file && !issue ? URL.createObjectURL(file) : '')
    onFile(issue ? null : file, next)
  }
  function discard() {
    generation.current++
    stopStreams()
    setStage('idle')
    setFileVersion(v => v + 1)
    choose(null, kind)
  }
  async function start(device: 'audio' | 'video') {
    if (!navigator.mediaDevices?.getUserMedia || (device === 'audio' && typeof MediaRecorder === 'undefined')) {
      setError((device === 'audio' ? 'Microphone' : 'Camera') + ' capture is unsupported. Use localhost or HTTPS, or choose a file.'); return
    }
    discard()
    const id = ++generation.current
    setStage('permission')
    const current = () => alive.current && id === generation.current
    try {
      const input = await navigator.mediaDevices.getUserMedia(device === 'audio'
        ? { audio: { channelCount: 1 }, video: false } : { video: { facingMode: { ideal: 'environment' } }, audio: false })
      if (!current()) { input.getTracks().forEach(t => t.stop()); return }
      stream.current = input
      if (device === 'video') { setStage('camera'); return }
      const r = new MediaRecorder(input)
      recorder.current = r
      const chunks: Blob[] = []
      r.ondataavailable = e => { if (e.data.size && current()) chunks.push(e.data) }
      r.onstop = () => {
        input.getTracks().forEach(t => t.stop())
        if (timer.current) clearTimeout(timer.current)
        if (!current()) return
        setStage('converting')
        void (async () => {
          let context: AudioContext | undefined
          try {
            context = new AudioContext()
            const decoded = await context.decodeAudioData(await new Blob(chunks, { type: r.mimeType }).arrayBuffer())
            // Encoder padding can extend beyond the timer; retain at most 30 seconds.
            const wav = encodeWav(decoded, true)
            if (current()) choose(new File([wav], 'recording.wav', { type: 'audio/wav' }), 'audio')
          } catch {
            if (current()) setError('Recording could not be converted. Retry or choose a WAV file.')
          } finally {
            if (context) void context.close()
            if (current()) setStage('idle')
          }
        })()
      }
      r.onerror = () => { if (current()) { discard(); setError('Recording failed. Retry or choose a file.') } }
      r.start()
      setStage('recording')
      timer.current = setTimeout(() => { if (r.state === 'recording') r.stop() }, 30000)
    } catch (e) {
      if (current()) { stopStreams(); setStage('idle'); setError(captureError(e, device === 'audio' ? 'Microphone' : 'Camera')) }
    }
  }
  function takePhoto() {
    const source = video.current
    if (!source?.videoWidth) { setError('Camera image is not ready. Wait and retry, or choose a file.'); return }
    const id = generation.current
    const canvas = document.createElement('canvas')
    const scale = Math.min(1, 1920 / source.videoWidth)
    canvas.width = Math.round(source.videoWidth * scale); canvas.height = Math.round(source.videoHeight * scale)
    const ctx = canvas.getContext('2d')
    if (!ctx) { setError('Camera capture failed. Choose a file instead.'); return }
    ctx.drawImage(source, 0, 0, canvas.width, canvas.height)
    canvas.toBlob(blob => {
      if (!alive.current || generation.current !== id) return
      if (!blob) { setError('Camera capture failed. Try again.'); return }
      stopStreams(); setStage('idle')
      choose(new File([blob], 'capture.jpg', { type: 'image/jpeg' }), 'image')
    }, 'image/jpeg', 0.9)
  }
  const active = stage !== 'idle'
  return <div className="stack-sm">
    <p className="muted">Only capture synthetic test material. Starting a device requests capture permission; it does not authorize external AI processing.</p>
    <label className="field">Capture type
      <select value={kind} disabled={busy || active} onChange={e => {
        const next = e.target.value as Kind
        discard(); setKind(next); onFile(null, next)
      }}>
        <option value="image">Photo</option><option value="document">PDF</option><option value="audio">Audio</option>
      </select>
    </label>
    {kind === 'audio' && <div className="stack-sm">
      <Button disabled={busy || active} onClick={() => void start('audio')}>Start microphone</Button>
      {stage === 'recording' && <Button onClick={() => { if (recorder.current?.state === 'recording') recorder.current.stop() }}>Stop recording</Button>}
    </div>}
    {kind === 'image' && <>
      <Button disabled={busy || active} onClick={() => void start('video')}>Open camera</Button>
      {stage === 'camera' && <>
        <video aria-label="Camera preview" autoPlay muted playsInline className="capture-preview"
          ref={el => { video.current = el; if (el) el.srcObject = stream.current }} />
        <Button onClick={takePhoto}>Capture photo</Button>
      </>}
    </>}
    {active && <>
      <p role="status">{stage === 'permission' ? 'Waiting for device permission. You can cancel without waiting for the browser.'
        : stage === 'recording' ? 'Recording locally. Maximum 30 seconds.' : stage === 'converting' ? 'Preparing mono 16 kHz WAV…' : 'Camera active. Nothing has been uploaded.'}</p>
      <Button variant="secondary" onClick={discard}>Cancel capture</Button>
    </>}
    {!active && <label className="field">Choose {kind} file
      <input key={kind + fileVersion} type="file" disabled={busy} accept={kind === 'image' ? 'image/jpeg,image/png' : kind === 'document' ? 'application/pdf' : 'audio/wav'}
        onChange={e => { if (e.target.files?.[0]) choose(e.target.files[0], kind) }} />
    </label>}
    {kind === 'image' && !active && <label className="field">Take photo
      <input key={fileVersion} type="file" accept="image/jpeg,image/png" capture="environment" disabled={busy}
        onChange={e => { if (e.target.files?.[0]) choose(e.target.files[0], kind) }} />
    </label>}
    {url && <>
      <p role="status">Selected locally · {filename} · not uploaded</p>
      {kind === 'image' ? <img src={url} alt="Selected evidence preview" className="capture-preview" />
        : kind === 'audio' ? <audio controls src={url} aria-label="Recording playback" /> : <a href={url} target="_blank" rel="noreferrer">Preview PDF</a>}
      <Button variant="secondary" disabled={busy} onClick={discard}>Discard</Button>
      {kind !== 'document' && <Button variant="secondary" disabled={busy} onClick={() => void start(kind === 'audio' ? 'audio' : 'video')}>{kind === 'audio' ? 'Re-record' : 'Retake photo'}</Button>}
    </>}
    {error && <p role="alert">{error}</p>}
  </div>
}
