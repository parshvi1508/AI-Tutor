export const BASE = import.meta.env.VITE_API_URL ?? ''

interface StoredAuth {
  access_token: string
  refresh_token: string
  [key: string]: unknown
}

function getAuth(): StoredAuth | null {
  const raw = localStorage.getItem('auth')
  if (!raw) return null
  try {
    return JSON.parse(raw)
  } catch {
    return null
  }
}

function getToken(): string | null {
  return getAuth()?.access_token ?? null
}

// Concurrent requests that 401 at the same time must share one refresh call,
// not each trigger their own (which would race on localStorage and burn the
// refresh token's single use against the backend's /auth/refresh endpoint).
let refreshPromise: Promise<string | null> | null = null

async function refreshAccessToken(): Promise<string | null> {
  const auth = getAuth()
  if (!auth?.refresh_token) return null

  if (!refreshPromise) {
    refreshPromise = (async () => {
      try {
        const res = await fetch(`${BASE}/v1/auth/refresh`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refresh_token: auth.refresh_token }),
        })
        if (!res.ok) return null
        const data = await res.json()
        localStorage.setItem('auth', JSON.stringify({ ...auth, access_token: data.access_token }))
        return data.access_token as string
      } catch {
        return null
      }
    })().finally(() => {
      refreshPromise = null
    })
  }
  return refreshPromise
}

async function request<T>(
  path: string,
  opts: RequestInit = {},
  isRetry = false,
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
  const isAuthEndpoint =
    path.startsWith('/v1/auth/login') ||
    path.startsWith('/v1/auth/register') ||
    path.startsWith('/v1/auth/refresh')

  if (res.status === 401 && !isAuthEndpoint) {
    // An expired access token shouldn't force a re-login if the refresh
    // token is still good: try one silent refresh-and-retry before giving up.
    if (!isRetry) {
      const newToken = await refreshAccessToken()
      if (newToken) {
        return request<T>(path, opts, true)
      }
    }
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

  // XMLHttpRequest, not fetch: fetch has no upload-progress event, and a
  // 100MB PDF upload over a slow connection is exactly the case where a real
  // percentage (not a guessed one) matters most.
  uploadDocumentWithProgress(
    file: File,
    onProgress: (fraction: number) => void,
  ): Promise<{ document_id: string; status: string; status_url: string }> {
    return new Promise((resolve, reject) => {
      const form = new FormData()
      form.append('file', file)

      const xhr = new XMLHttpRequest()
      xhr.open('POST', `${BASE}/v1/documents/upload`)
      const token = getToken()
      if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`)

      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable) onProgress(e.loaded / e.total)
      }
      xhr.onerror = () => reject(new Error('Upload failed'))
      xhr.onload = () => {
        let body: Record<string, unknown> = {}
        try {
          body = JSON.parse(xhr.responseText)
        } catch {
          // non-JSON body falls through to the status-based error below
        }
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(body as { document_id: string; status: string; status_url: string })
        } else {
          reject(new Error((body.message as string) || `Upload failed: ${xhr.status}`))
        }
      }
      xhr.send(form)
    })
  },

  documentStatus(id: string) {
    return request<import('./types').DocumentStatus>(`/v1/documents/${id}/status`)
  },

  async documentFileUrl(id: string): Promise<string> {
    const token = getToken()
    const res = await fetch(`${BASE}/v1/documents/${id}/file`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
    if (!res.ok) throw new Error(`Failed to load PDF: ${res.status}`)
    const blob = await res.blob()
    return URL.createObjectURL(blob)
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
        learning_level: localStorage.getItem('learning_level') || undefined,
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
