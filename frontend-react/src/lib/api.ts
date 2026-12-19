export const BASE = import.meta.env.VITE_API_URL ?? ''

function getToken(): string | null {
  const raw = localStorage.getItem('auth')
  if (!raw) return null
  try {
    return JSON.parse(raw).access_token
  } catch {
    return null
  }
}

async function request<T>(
  path: string,
  opts: RequestInit = {},
): Promise<T> {
  const token = getToken()
  const headers: Record<string, string> = {
    ...(opts.headers as Record<string, string> || {}),
  }
  if (token) headers['Authorization'] = `Bearer ${token}`
  if (!(opts.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json'
  }

  const res = await fetch(`${BASE}${path}`, { ...opts, headers })
  const isAuthEndpoint = path.startsWith('/v1/auth/login') || path.startsWith('/v1/auth/register')

  if (res.status === 401 && !isAuthEndpoint) {
    localStorage.removeItem('auth')
    window.location.href = '/login'
    throw new Error('Unauthorized')
  }

  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(body.message || `Request failed: ${res.status}`)
  }

  if (res.status === 204) return undefined as T
  return res.json()
}

export const api = {
  register(email: string, password: string) {
    return request('/v1/auth/register', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    })
  },

  login(email: string, password: string) {
    return request('/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    })
  },

  me() {
    return request('/v1/auth/me')
  },

  listDocuments() {
    return request<{ documents: import('./types').Document[] }>('/v1/documents')
  },

  uploadDocument(file: File) {
    const form = new FormData()
    form.append('file', file)
    return request<{ document_id: string; status: string; status_url: string }>(
      '/v1/documents/upload',
      { method: 'POST', body: form },
    )
  },

  documentStatus(id: string) {
    return request<import('./types').DocumentStatus>(`/v1/documents/${id}/status`)
  },

  deleteDocument(id: string) {
    return request(`/v1/documents/${id}`, { method: 'DELETE' })
  },

  query(documentId: string, query: string, sessionId?: string) {
    return request<import('./types').QueryResponse>('/v1/query', {
      method: 'POST',
      body: JSON.stringify({
        document_id: documentId,
        query,
        session_id: sessionId || undefined,
      }),
    })
  },

  queryStream(
    documentId: string,
    query: string,
    sessionId?: string,
  ): EventSource | ReadableStream {
    const token = getToken()
    const body = JSON.stringify({
      document_id: documentId,
      query,
      session_id: sessionId || undefined,
    })

    return fetch(`${BASE}/v1/query/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body,
    }).then(res => {
      if (!res.ok) throw new Error(`Stream failed: ${res.status}`)
      return res.body!
    }) as unknown as ReadableStream
  },

  transcribe(audioBlob: Blob) {
    const form = new FormData()
    form.append('audio', audioBlob, 'recording.webm')
    return request<import('./types').TranscriptionResult>(
      '/v1/voice/transcribe',
      { method: 'POST', body: form },
    )
  },

  synthesize(text: string) {
    const token = getToken()
    const headers: Record<string, string> = { 'Content-Type': 'application/json' }
    if (token) headers['Authorization'] = `Bearer ${token}`
    return fetch(`${BASE}/v1/voice/synthesize`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ text }),
    })
  },
}
