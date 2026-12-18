import { useEffect, useRef, useState } from 'react'
import { useVoiceStatus } from '../../hooks/useVoiceStatus'
import { requestTTS } from '../../services/voice'

type Props = {
  text: string
  uiLocked?: boolean
  onLock?: () => void
  onUnlock?: () => void
  label?: string
}

export default function AudioPlayControl({ text, uiLocked, onLock, onUnlock, label }: Props) {
  const { data, isPending } = useVoiceStatus()
  const [voice, setVoice] = useState<SpeechSynthesisVoice>()
  const [playing, setPlaying] = useState(false)
  const [error, setError] = useState('')
  const cancel = useRef<(() => void) | null>(null)
  const [progress, setProgress] = useState(0)

  useEffect(() => {
    const synth = window.speechSynthesis
    if (!synth || data?.tts) return
    const load = () => setVoice(synth.getVoices().find(v => v.localService && /^en([-_]|$)/i.test(v.lang)))
    load()
    synth.addEventListener('voiceschanged', load)
    return () => synth.removeEventListener('voiceschanged', load)
  }, [data?.tts])

  useEffect(() => () => { cancel.current?.() }, [text])

  if (isPending) return null
  if (!data?.tts && !voice) return <p className="text-sm text-muted">Read-aloud unavailable. No local English voice or configured speech service.</p>

  const handleClick = async () => {
    if (cancel.current) { cancel.current(); return }
    if (uiLocked || !text) return
    setError('')
    setProgress(0)
    const controller = new AbortController()
    let audio: HTMLAudioElement | undefined
    let utterance: SpeechSynthesisUtterance | undefined
    const finish = (message = '') => {
      if (controller.signal.aborted) return
      controller.abort()
      cancel.current = null
      if (audio) {
        audio.pause()
        URL.revokeObjectURL(audio.src)
      }
      if (utterance) window.speechSynthesis.cancel()
      setPlaying(false)
      setError(message)
      onUnlock?.()
    }
    cancel.current = finish
    setPlaying(true)
    onLock?.()
    const failed = () => finish('Playback failed. You can continue by reading the text.')
    try {
      if (data?.tts) {
        audio = await requestTTS(text, controller.signal)
        if (controller.signal.aborted) { URL.revokeObjectURL(audio.src); return }
        audio.onended = () => finish()
        audio.onerror = failed
        audio.ontimeupdate = () => {
          if (audio?.duration) setProgress(100 * audio.currentTime / audio.duration)
        }
        await audio.play()
      } else if (voice) {
        utterance = new SpeechSynthesisUtterance(text)
        utterance.voice = voice
        utterance.lang = voice.lang
        utterance.onend = () => finish()
        utterance.onerror = failed
        utterance.onboundary = event => setProgress(100 * event.charIndex / text.length)
        window.speechSynthesis.speak(utterance)
      } else failed()
    } catch (err) {
      finish(err instanceof Error ? err.message : 'Playback failed.')
    }
  }

  return <div className="space-y-2 rounded-md border border-line p-3">
    <button type="button" onClick={handleClick} disabled={!!uiLocked && !playing}
      className="text-sm font-medium text-body disabled:opacity-50">
      {playing ? 'Stop playback' : (label || 'Read aloud')} &middot; {data?.tts ? 'ElevenLabs' : 'On device'}
    </button>
    {playing && <progress className="block h-1 w-full" max="100" value={progress || undefined} aria-label="Playback" />}
    {error && <p role="alert" className="text-sm text-danger">{error}</p>}
  </div>
}
