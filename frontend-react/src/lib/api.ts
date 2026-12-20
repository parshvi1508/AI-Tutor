import { readEvents, type ServerEvent } from './sse'
import type {
  AuthTokens,
  DocumentStatus,
  Heading,
  Textbook,
  TranscriptionResult,
  UploadResult,
  User,
} from './types'

const BASE = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')
const AUTH_KEY = 'auth'
export const AUTH_EXPIRED_EVENT = 'elyra:auth-expired'

/** status 0 means the request never reached the server. */
export class ApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export function readTokens(): AuthTokens | null {
  try {
    return JSON.parse(localStorage.getItem(AUTH_KEY) ?? 'null')
  } catch {
    return null
  }
}

export function writeTokens(tokens: AuthTokens | null) {
  if (tokens) localStorage.setItem(AUTH_KEY, JSON.stringify(tokens))
  else localStorage.removeItem(AUTH_KEY)
}

async function send(path: string, init: RequestInit): Promise<Response> {
  try {
    if (!init.signal) init.signal = AbortSignal.timeout(90000)
    return await fetch(`${BASE}${path}`, init)
  } catch (err) {
    if (err instanceof DOMException && err.name === 'TimeoutError') throw new ApiError('ELYRA took too long to respond. Please retry.', 408)
    if (err instanceof DOMException && err.name === 'AbortError') throw err
    throw new ApiError('Could not reach ELYRA. Check your connection and try again.', 0)
  }
}

async function toError(res: Response): Promise<ApiError> {
  const body = await res.json().catch(() => ({}))
  if (res.status === 429 && body.retry_after) {
    return new ApiError(`${body.message}. Try again in ${body.retry_after} seconds.`, 429)
  }
  return new ApiError(body.message || `Something went wrong (error ${res.status}).`, res.status)
}

// Concurrent requests that 401 together share one refresh call instead of
// racing each other on localStorage.
let refreshing: Promise<boolean> | null = null

function refreshAccessToken(): Promise<boolean> {
  refreshing ??= (async () => {
    const tokens = readTokens()
    if (!tokens?.refresh_token) return false
    const res = await send('/v1/auth/refresh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: tokens.refresh_token }),
    })
    if (res.status >= 500) throw await toError(res)
    if (!res.ok) return false
    writeTokens({ ...tokens, access_token: (await res.json()).access_token })
    return true
  })().finally(() => {
    refreshing = null
  })
  return refreshing
}

/** Authenticated fetch used by every call below, streams and files included,
 * so an expired access token is refreshed once wherever it surfaces. */
async function authFetch(path: string, init: RequestInit = {}, mayRefresh = true): Promise<Response> {
  const headers = new Headers(init.headers)
  const token = readTokens()?.access_token
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (typeof init.body === 'string') headers.set('Content-Type', 'application/json')

  const res = await send(path, { ...init, headers })
  if (res.ok) return res
  if (res.status === 401) {
    if (mayRefresh && (await refreshAccessToken())) return authFetch(path, init, false)
    window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT))
  }
  throw await toError(res)
}

async function authenticate(
  action: 'login' | 'register',
  email: string,
  password: string,
  extra?: Record<string, unknown>,
): Promise<AuthTokens> {
  const res = await send(`/v1/auth/${action}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password, ...extra }),
  })
  if (!res.ok) throw await toError(res)
  return res.json()
}

const json = async <T>(path: string, init?: RequestInit): Promise<T> => (await authFetch(path, init)).json()

export const api = {
  login: (email: string, password: string) => authenticate('login', email, password),
  register: (email: string, password: string, acceptedTerms: boolean) =>
    authenticate('register', email, password, { accepted_terms: acceptedTerms }),
  legal: (kind: 'terms' | 'privacy') => json<{ title: string; content: string; effective_date: string }>(`/v1/legal/${kind}`),
  deleteAccount: async () => { await authFetch('/v1/auth/account', { method: 'DELETE' }) },
  diagnostics: () => json<{ stt: string; tts: string; llm: string }>('/v1/health/deep'),
  me: () => json<User>('/v1/auth/me'),

  listDocuments: async () => (await json<{ documents: Textbook[] }>('/v1/documents')).documents,
  documentStatus: (id: string) => json<DocumentStatus>(`/v1/documents/${id}/status`),
  documentOutline: async (id: string) =>
    (await json<{ headings: Heading[] }>(`/v1/documents/${id}/outline`)).headings,
  deleteDocument: async (id: string) => {
    await authFetch(`/v1/documents/${id}`, { method: 'DELETE' })
  },
  documentFile: async (id: string) => (await authFetch(`/v1/documents/${id}/file`)).blob(),

  // XMLHttpRequest because fetch has no upload-progress event.
  async uploadDocument(file: File, onProgress: (fraction: number) => void): Promise<UploadResult> {
    // Refreshes an expired token first: XHR bypasses authFetch's retry, and
    // failing after a 100MB upload would be the worst time to find out.
    await api.me()
    return new Promise((resolve, reject) => {
      const form = new FormData()
      form.append('file', file)
      const xhr = new XMLHttpRequest()
      xhr.open('POST', `${BASE}/v1/documents/upload`)
      xhr.setRequestHeader('Authorization', `Bearer ${readTokens()?.access_token ?? ''}`)
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total)
      xhr.timeout = 180000
      xhr.ontimeout = () => reject(new ApiError('Upload timed out. Check your library before retrying.', 408))
      xhr.onerror = () => reject(new ApiError('The upload was interrupted. Check your connection and try again.', 0))
      xhr.onload = () => {
        let body: Partial<UploadResult> & { message?: string } = {}
        try {
          body = JSON.parse(xhr.responseText)
        } catch {
          // Not JSON (a proxy error page): handled by the status check below.
        }
        // 409: this user already uploaded the same file, so just open that one.
        if ((xhr.status < 300 || xhr.status === 409) && body.document_id) resolve(body as UploadResult)
        else reject(new ApiError(body.message || `The upload failed (error ${xhr.status}).`, xhr.status))
      }
      xhr.send(form)
    })
  },

  async askStream(
    body: { document_id: string; query: string; session_id: string; mode: import("./types").TutorMode; learning_level: string },
    signal: AbortSignal,
  ): Promise<AsyncGenerator<ServerEvent>> {
    const res = await authFetch('/v1/query/stream', { method: 'POST', body: JSON.stringify(body), signal })
    return readEvents(res.body!)
  },

  async transcribe(audio: Blob, signal: AbortSignal): Promise<TranscriptionResult> {
    const form = new FormData()
    form.append('audio', audio, audio.type.includes('mp4') ? 'recording.m4a' : 'recording.webm')
    return json('/v1/voice/transcribe', { method: 'POST', body: form, signal: AbortSignal.any([signal, AbortSignal.timeout(90000)]) })
  },

  /** Null when the server has no speech model available. */
  async synthesize(text: string, signal: AbortSignal): Promise<Blob | null> {
    const res = await authFetch('/v1/voice/synthesize', { method: 'POST', body: JSON.stringify({ text }), signal: AbortSignal.any([signal, AbortSignal.timeout(60000)]) })
    return res.headers.get('content-type')?.includes('audio') ? res.blob() : null
  },
}
