import { useState } from 'react'
import VoiceRecordControl from '../voice/VoiceRecordControl'
import { useElevenLabsRealtime } from '../../hooks/useElevenLabsRealtime'
import Spinner from '../ui/Spinner'

type AnswerFormProps = {
  responseType: string
  onSubmit: (answer: string) => void
  disabled: boolean
  isSubmitPending: boolean
  onVoiceStart?: () => void
  onVoiceEnd?: () => void
}

export default function AnswerForm({ responseType, onSubmit, disabled, isSubmitPending, onVoiceStart, onVoiceEnd }: AnswerFormProps) {
  const [answerInput, setAnswerInput] = useState('')
  const voice = useElevenLabsRealtime({
    onStart: onVoiceStart,
    onEnd: onVoiceEnd,
    onFinal: (t) => setAnswerInput((prev) => (prev ? `${prev} ${t}` : t)),
  })

  const canShowQuickYesNo = !(responseType === 'descriptive' || responseType === 'quantity' || responseType === 'choice')

  return (
    <div className="space-y-3">
      {canShowQuickYesNo && (
        <div className="grid grid-cols-2 gap-2">
          <button onClick={() => !disabled && onSubmit('Yes')} className="rounded-md bg-raised px-3 py-2 text-ink transition hover:bg-track disabled:opacity-50 cursor-pointer" disabled={disabled}>
            Yes
          </button>
          <button onClick={() => !disabled && onSubmit('No')} className="rounded-md bg-raised px-3 py-2 text-ink transition hover:bg-track disabled:opacity-50 cursor-pointer" disabled={disabled}>
            No
          </button>
        </div>
      )}

      <textarea className="min-h-28 w-full rounded-md border border-edge bg-field px-3 py-2 outline-none focus:border-focus disabled:bg-subtle" disabled={disabled} value={answerInput} onChange={(e) => setAnswerInput(e.target.value)} placeholder="Your answer" />
      {voice.available ? <>
        <VoiceRecordControl recording={voice.isRecording} disabled={disabled || voice.pending}
          onStart={voice.start} onStop={voice.stop} />
        <p className="text-sm text-muted">
          {voice.useCloud ? 'Recordings are sent to ElevenLabs for transcription.' : 'Dictation runs on this device.'}
          {' '}Review your answer before submitting.
        </p>
      </> : !voice.checking && (
        <p className="text-sm text-muted">Dictation unavailable. Type your answer or use a quick response if offered.</p>
      )}
      {voice.pending && <p role="status">Waiting for microphone or transcript...</p>}
      {voice.error && <p role="alert" className="text-sm text-danger">{voice.error}</p>}
      <div className="grid grid-cols-2 gap-2">
        <button onClick={() => setAnswerInput('')} className="rounded-md border border-line px-3 py-2 text-ink disabled:opacity-50 cursor-pointer" disabled={disabled}>
          Cancel / Reset
        </button>
        <button onClick={() => answerInput.trim() && onSubmit(answerInput.trim())} className="flex items-center justify-center gap-2 rounded-md bg-primary px-3 py-2 font-medium text-on-primary shadow-sm transition hover:bg-primary-hover disabled:opacity-50 cursor-pointer" disabled={disabled || !answerInput.trim()}>
          {isSubmitPending && <Spinner className="h-4 w-4" />} Submit answer
        </button>
      </div>
    </div>
  )
}


