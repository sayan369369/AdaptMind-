import type { AnswerResponse, ScreeningGroup } from '../../services/types'
import { BASE_URL } from '../../services/api'

type FinishedViewProps = {
  latest: AnswerResponse | null
  threadId: string
  diagnosis: Record<string, ScreeningGroup> | null
}

export default function FinishedView({ latest, threadId, diagnosis }: FinishedViewProps) {
  if (latest?.humanReviewRequired || latest?.redFlag) {
    return (
      <div className="space-y-3">
        <div className="rounded-lg border border-danger-line bg-danger-soft p-4">
          <h2 className="text-xl font-semibold text-danger">Human review required</h2>
          <p className="mt-1 text-body">{latest.redFlagMessage || latest.reasoning || 'Routine screening has stopped.'}</p>
          <p className="mt-2 text-body">A qualified clinician must review this session before any further screening. If there is immediate danger, contact local emergency services.</p>
        </div>
        <a
          className="inline-block rounded-md bg-secondary-hover px-3 py-2 text-white"
          href={`${BASE_URL}/sessions/${threadId}/log.csv`}
        >
          Download conversation log (CSV)
        </a>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div className="rounded-md border border-success-line bg-success-soft p-3 text-success">Research screening completed. Clinician review is required.</div>

      {diagnosis && (
        <div className="space-y-4">
          <h2 className="text-2xl font-bold tracking-tight text-ink">Screening report</h2>

          {(() => {
            const entries = Object.entries(diagnosis)
            const allMet = entries.every(([, d]) => Boolean(d?.diagnosis))
            const msg = allMet
              ? 'Meets all required criteria based on interview responses.'
              : 'Does not meet all required criteria based on interview responses.'
            return <div className="rounded-md border border-info-line bg-info-soft p-3 text-info">{msg}</div>
          })()}

          <div className="space-y-6">
            {Object.entries(diagnosis).map(([group, data]) => (
              <div key={group} className="space-y-3">
                <h3 className="text-xl font-semibold text-ink">{group}</h3>
                <ul className="list-disc space-y-1 pl-6 text-ink">
                  <li>
                    <span className="font-semibold">Result:</span> {data.diagnosis ? 'Met' : 'Not met'}
                  </li>
                  {data.timeFrame && (
                    <li>
                      <span className="font-semibold">Time frame:</span> {data.timeFrame}
                    </li>
                  )}
                </ul>
                <div className="space-y-2">
                  <div className="font-semibold text-ink">Reasoning:</div>
                  <p className="whitespace-pre-wrap text-body">{data.reasoning}</p>
                </div>
                <hr className="border-line" />
              </div>
            ))}
          </div>
        </div>
      )}

      <a
        className="inline-block rounded-md border border-edge bg-panel px-3 py-2 text-body shadow-sm hover:bg-subtle"
        href={`${BASE_URL}/sessions/${threadId}/log.csv`}
      >
        Download conversation log (CSV)
      </a>
    </div>
  )
}


