import { BASE_URL, http } from './api'

export async function voiceStatus() {
  // Older backends may serve the SPA instead of a JSON status response.
  return await http<{ tts: boolean; stt: boolean }>('/api/voice/status') ?? { tts: false, stt: false }
}

async function check(response: Response) {
  if (response.ok) return
  const data = await response.json().catch(() => null)
  throw new Error(typeof data?.detail === 'string' ? data.detail : 'Speech service unavailable.')
}

export async function requestTTS(text: string, signal: AbortSignal): Promise<HTMLAudioElement> {
  const res = await fetch(BASE_URL + '/api/voice/tts', {
    method: 'POST', signal, credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  })
  await check(res)
  const blob = await res.blob()
  if (!blob.size || !blob.type.startsWith('audio/')) throw new Error('No playable audio received.')
  return new Audio(URL.createObjectURL(blob))
}

export async function postTranscription(blob: Blob, signal: AbortSignal): Promise<string> {
  const fd = new FormData()
  fd.append('file', blob, 'audio.webm')
  const res = await fetch(BASE_URL + '/api/voice/transcribe', {
    method: 'POST', credentials: 'include', body: fd, signal,
  })
  await check(res)
  const data = await res.json()
  if (!data?.text?.trim()) throw new Error('No speech detected.')
  return data.text
}

export interface LocalRecognition {
  processLocally: boolean
  lang: string
  onresult: (event: {results: ArrayLike<ArrayLike<{ transcript: string }>>}) => void
  onerror: () => void
  onend: () => void
  start(): void
  stop(): void
  abort(): void
}

interface RecognitionConstructor {
  new(): LocalRecognition
  available?: (options: {langs: string[]; processLocally: true}) => Promise<string>
}

export async function localRecognition() {
  const browser = window as Window & {
    SpeechRecognition?: RecognitionConstructor
    webkitSpeechRecognition?: RecognitionConstructor
  }
  const Recognition = browser.SpeechRecognition ?? browser.webkitSpeechRecognition
  if (!Recognition?.available || !('processLocally' in Recognition.prototype)) return null
  const lang = 'en-US'
  const status = await Recognition.available({ langs: [lang], processLocally: true })
  if (status !== 'available') return null
  return () => {
    const recognition = new Recognition()
    recognition.processLocally = true
    if (recognition.processLocally !== true) throw new Error('On-device dictation unavailable.')
    recognition.lang = lang
    return recognition
  }
}
