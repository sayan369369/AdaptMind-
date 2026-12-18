import type {
  ModuleInfo,
  CreateSessionRequest,
  CreateSessionResponse,
  AnswerResponse,
  NextResponse,
} from './types'

export const BASE_URL = import.meta.env.VITE_API_URL || ''

export const agentNames: Record<string, string> = {
  default: 'Shared defaults', questioner: 'Questioner', evaluator: 'Evaluator',
  navigator: 'Navigator', diagnoser: 'Diagnoser', patient: 'Patient simulator', safety: 'Red flag detector',
}

export class ApiError extends Error {
  readonly status: number
  readonly agent?: string

  constructor(status: number, message: string, agent?: string) {
    const known = agent && Object.hasOwn(agentNames, agent) ? agent : undefined
    super(known ? `${agentNames[known]} · ${message}` : message)
    this.status = status
    this.agent = known
  }
}

export async function http<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!res.ok) {
    const text = await res.text()
    let body: { detail?: string; agent?: string } = {}
    try { body = JSON.parse(text) ?? {} } catch { /* Do not echo raw proxy responses. */ }
    const detail = typeof body.detail === 'string' ? body.detail : res.statusText
    throw new ApiError(res.status, detail, body.agent)
  }
  const ct = res.headers.get('content-type') || ''
  if (ct.includes('application/json')) return res.json() as Promise<T>
  // @ts-expect-error non-json
  return undefined
}

export const api = {
  async login(password: string) {
    return http<{ ok: boolean }>(`/auth/login`, {
      method: 'POST',
      body: JSON.stringify({ password }),
    })
  },

  async listModules(): Promise<ModuleInfo[]> {
    return http(`/modules`)
  },

  async createSession(payload: CreateSessionRequest): Promise<CreateSessionResponse> {
    return http(`/sessions`, { method: 'POST', body: JSON.stringify(payload) })
  },

  async submitAnswer(threadId: string, answer: string): Promise<AnswerResponse> {
    return http(`/sessions/${threadId}/answer`, { method: 'POST', body: JSON.stringify({ answer }) })
  },

  async goNext(threadId: string): Promise<NextResponse> {
    return http(`/sessions/${threadId}/next`, { method: 'POST' })
  },
}
