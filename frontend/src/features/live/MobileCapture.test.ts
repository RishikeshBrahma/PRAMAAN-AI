import { describe, expect, it } from 'vitest'
import { encodeWav, validateCapture } from './MobileCapture'

describe('local capture', () => {
  it('rejects unsupported and empty files', () => {
    expect(validateCapture(new File([], 'empty.png', { type: 'image/png' }), 'image')).toBeTruthy()
    expect(validateCapture(new File(['data'], 'x.exe', { type: 'application/octet-stream' }), 'document')).toBeTruthy()
    expect(validateCapture(new File(['%PDF-1.4'], 'x.pdf', { type: 'application/pdf' }), 'document')).toBe('')
  })
  it('encodes mono 16 kHz PCM WAV', async () => {
    const buffer = { duration: 0.1, sampleRate: 48000, numberOfChannels: 2,
      getChannelData: () => new Float32Array(4800).fill(0.25) } as unknown as AudioBuffer
    const wav = await new Promise<ArrayBuffer>((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(reader.result as ArrayBuffer)
      reader.onerror = reject
      reader.readAsArrayBuffer(encodeWav(buffer))
    })
    const view = new DataView(wav)
    expect(view.getUint16(22, true)).toBe(1)
    expect(view.getUint32(24, true)).toBe(16000)
    expect(view.getUint16(34, true)).toBe(16)
    expect(view.getUint32(40, true)).toBe(3200)
    expect(() => encodeWav({ ...buffer, duration: 31 } as AudioBuffer)).toThrow()
  })
})
