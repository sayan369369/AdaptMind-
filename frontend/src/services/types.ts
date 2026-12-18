export type ScreeningGroup = {
  diagnosis: boolean
  reasoning: string
  timeFrame?: string | null
  insight?: string | null
  ticRelated?: boolean | null
  fearRestricted?: boolean | null
}

export type ModuleInfo = {
  id: string
  name: string
  displayText: string
  path: string
}

export type CreateSessionRequest = {
  modulePath: string
}

export type CreateSessionResponse = {
  threadId: string
  question: string
  responseType: string
  progress: number
  questionId: string
  moduleName: string
}

export type AnswerResponse = {
  classification: string
  reasoning: string
  humanReviewRequired?: boolean
  redFlag: boolean
  redFlagMessage?: string
  redacted?: boolean
  originalResponse?: string
  redactedResponse?: string | null
}

export type NextResponse = {
  finished: boolean
  question?: string
  responseType?: string
  progress?: number
  questionId?: string
  moduleName?: string
  diagnosis?: Record<string, ScreeningGroup>
}

