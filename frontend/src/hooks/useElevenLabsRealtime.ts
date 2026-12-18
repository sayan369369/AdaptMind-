import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { localRecognition, postTranscription } from '../services/voice'
import { useVoiceStatus } from './useVoiceStatus'

type Capture = { stop: () => void; cancel: () => void }

export function useElevenLabsRealtime(opts: {
  onFinal: (text: string) => void
  onStart?: () => void
  onEnd?: () => void
}) {
  const cloud = useVoiceStatus()
  const local = useQuery({
    queryKey: ['local-dictation'], queryFn: localRecognition,
    enabled: !cloud.isPending && !cloud.data?.stt, retry: false, staleTime: Infinity,
  })
  const useCloud = cloud.data?.stt === true
  const available = useCloud
    ? !!navigator.mediaDevices?.getUserMedia && window.MediaRecorder?.isTypeSupported('audio/webm')
    : !!local.data
  const active = useRef<Capture | null>(null)
  const [recording, setRecording] = useState(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => () => { active.current?.cancel() }, [])

  const start = async () => {
    if (active.current || !available) return
    const controller = new AbortController()
    const { signal } = controller
    let stream: MediaStream | undefined
    let cleanup = () => {}
    const release = () => stream?.getTracks().forEach(track => track.stop())
    const finish = (message = '') => {
      if (signal.aborted) return
      controller.abort()
      active.current = null
      release()
      cleanup()
      setRecording(false)
      setPending(false)
      setError(message)
      opts.onEnd?.()
    }
    const fail = () => finish('Could not record your answer. Check microphone permissions or type your answer.')
    active.current = { stop: () => finish(), cancel: () => finish() }
    opts.onStart?.()
    setPending(true)
    setError('')
    try {
      if (useCloud) {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true })
        if (signal.aborted) { release(); return }
        const recorder = new MediaRecorder(stream, { mimeType: 'audio/webm' })
        const chunks: Blob[] = []
        recorder.ondataavailable = event => { if (event.data.size) chunks.push(event.data) }
        recorder.onerror = fail
        recorder.onstop = async () => {
          release()
          if (signal.aborted) return
          setRecording(false)
          setPending(true)
          try {
            if (!chunks.length) throw new Error('No audio recorded.')
            const text = await postTranscription(new Blob(chunks, { type: 'audio/webm' }), signal)
            if (!signal.aborted) opts.onFinal(text)
            finish()
          } catch (err) {
            finish(err instanceof Error ? err.message : 'Transcription failed.')
          }
        }
        active.current.stop = () => recorder.stop()
        recorder.start()
      } else if (local.data) {
        const recognition = local.data()
        let heard = false
        recognition.onresult = event => {
          const text = event.results[0]?.[0]?.transcript?.trim()
          if (text && !signal.aborted) { heard = true; opts.onFinal(text) }
        }
        recognition.onerror = fail
        recognition.onend = () => finish(heard ? '' : 'No speech detected. Try again or type your answer.')
        active.current.stop = () => recognition.stop()
        cleanup = () => recognition.abort()
        recognition.start()
      } else { fail(); return }
      setPending(false)
      setRecording(true)
    } catch { fail() }
  }

  const stop = () => {
    if (!recording) return
    setRecording(false)
    setPending(true)
    try { active.current?.stop() } catch { active.current?.cancel() }
  }

  return { start, stop, isRecording: recording, pending, available, useCloud, error,
    checking: cloud.isPending || (!useCloud && local.isPending) }
}
