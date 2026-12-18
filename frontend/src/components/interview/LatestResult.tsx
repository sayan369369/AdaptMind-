import { useState } from 'react'
import type { AnswerResponse } from '../../services/types'
import Skeleton from '../ui/Skeleton'
import AudioPlayControl from '../voice/AudioPlayControl'
import Spinner from '../ui/Spinner'

type LatestResultProps = {
  latest: AnswerResponse
  submittedAnswer: string
  disabled: boolean
  isSubmitPending: boolean
  isNextPending: boolean
  onNext: () => void
  onCrisisContinue: () => void
  uiLocked?: boolean
  onLock?: () => void
  onUnlock?: () => void
}

export default function LatestResult({ latest, submittedAnswer, disabled, isSubmitPending, isNextPending, onNext, onCrisisContinue, uiLocked, onLock, onUnlock }: LatestResultProps) {
  const [analysisOpen, setAnalysisOpen] = useState(false)
  const [redactionOpen, setRedactionOpen] = useState(false)

  if (isSubmitPending) {
    return (
      <div className="space-y-2">
        <Skeleton className="h-16" />
      </div>
    )
  }

  if (latest.humanReviewRequired || latest.redFlag) {
    const incomplete = latest.classification === 'human_review'
    return (
      <div className="space-y-3">
        <div role="alert" className="rounded-lg border border-danger-line bg-danger-soft p-4">
          <h2 className="text-xl font-semibold text-danger">
            {incomplete ? 'Safety check incomplete. Screening stopped.' : 'Safety concern detected. Screening stopped.'}
          </h2>
          <p className="mt-1 text-sm text-danger">{latest.redFlagMessage || latest.reasoning}</p>
          {incomplete && <p className="mt-2 text-sm text-body">
            No safety decision was made. Human review is required. An administrator can test the Red Flag Detector in Model Configuration.
          </p>}
        </div>
        <button onClick={onCrisisContinue} className="w-full rounded-md bg-red-600 px-3 py-2 text-white disabled:opacity-50" disabled={disabled}>
          View review notice
        </button>
      </div>
    )
  }

  const accepted = String(latest.classification || '').toLowerCase().includes('yes')

  return (
    <>
      <div className={`rounded-md border p-4 ${accepted ? 'border-success-line bg-success-soft' : 'border-warning-line bg-warning-soft'}`}>
        <div className={`flex items-center gap-2 font-semibold ${accepted ? 'text-success' : 'text-warning'}`}>
          <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M20 6 9 17l-5-5" />
          </svg>
          <span>
            Evaluator Decision: {String(latest.classification).toUpperCase()}
            {accepted && ' - Answer accepted'}
          </span>
        </div>
      </div>

      {/* Allow playing agent's reasoning via TTS */}
      {latest.reasoning && (
        <div className="mt-2">
          <AudioPlayControl key={latest.reasoning} text={latest.reasoning} uiLocked={uiLocked} onLock={onLock} onUnlock={onUnlock} label="Hear evaluator reasoning" />
        </div>
      )}

      {latest.redacted && (
        <div className="rounded-md border border-warning-line bg-warning-soft p-4 text-ink">
          <div className="font-semibold text-warning">Privacy Notice: Sensitive Information Detected</div>
          <div className="text-sm text-body">We detected potentially sensitive information in your response. For your privacy, this information has been redacted before processing.</div>
          <div className="mt-3 overflow-hidden rounded-md border border-line">
            <button className="flex w-full items-center justify-between gap-2 bg-panel px-4 py-3 text-left text-body" onClick={() => setRedactionOpen((v) => !v)}>
              <span className="font-medium">See what was redacted</span>
              <svg viewBox="0 0 24 24" className={`h-5 w-5 text-muted transition-transform ${redactionOpen ? 'rotate-90' : ''}`} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="m9 18 6-6-6-6" />
              </svg>
            </button>
            {redactionOpen && (
              <div className="border-t border-line bg-panel px-4 py-4 text-sm text-body space-y-3">
                <div>
                  <div className="font-semibold">Original response:</div>
                  <div className="rounded-md bg-subtle p-3">{latest.originalResponse}</div>
                </div>
                <div>
                  <div className="font-semibold">Redacted version (used for processing):</div>
                  <div className="rounded-md bg-subtle p-3">{latest.redactedResponse}</div>
                </div>
                <div className="text-muted">Note: Only the redacted version is stored and processed by our system.</div>
              </div>
            )}
          </div>
        </div>
      )}

      <div className="overflow-hidden rounded-md border border-line">
        <button className="flex w-full items-center justify-between gap-2 bg-panel px-4 py-3 text-left text-body" onClick={() => setAnalysisOpen((v) => !v)}>
          <div className="flex items-center gap-2">
            <span className="font-medium">See evaluator analysis</span>
          </div>
          <svg viewBox="0 0 24 24" className={`h-5 w-5 text-muted transition-transform ${analysisOpen ? 'rotate-90' : ''}`} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="m9 18 6-6-6-6" />
          </svg>
        </button>
        {analysisOpen && (
          <div className="border-t border-line bg-panel px-4 py-4 text-body">
            {submittedAnswer && <div className="mb-3"><span className="font-semibold">Your answer:</span> "{submittedAnswer}"</div>}
            {latest.reasoning && (
              <div>
                <span className="font-semibold">Evaluator reasoning:</span> {latest.reasoning}
              </div>
            )}
          </div>
        )}
      </div>

      <button onClick={onNext} className="flex w-full items-center justify-center gap-2 rounded-md bg-primary px-3 py-2 font-medium text-on-primary shadow-sm transition hover:bg-primary-hover disabled:opacity-50" disabled={disabled}>
        {isNextPending && <Spinner className="h-4 w-4" />} Next Question
      </button>
    </>
  )
}


