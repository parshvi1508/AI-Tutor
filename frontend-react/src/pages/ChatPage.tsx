import { Send } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { type ChatMessage, MessageBubble } from '../components/MessageBubble'
import { VoiceButton } from '../components/VoiceButton'
import { api, BASE } from '../lib/api'
import type { Citation } from '../lib/types'

function sessionKeyFor(docId: string) {
  return `chat_session_${docId}`
}

function getOrCreateSessionId(docId: string): string {
  const key = sessionKeyFor(docId)
  let id = localStorage.getItem(key)
  if (!id) {
    id = crypto.randomUUID()
    localStorage.setItem(key, id)
  }
  return id
}

export function ChatPage() {
  const { documentId } = useParams<{ documentId: string }>()
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [pendingTranscript, setPendingTranscript] = useState<string | null>(null)
  const [sending, setSending] = useState(false)
  const scrollRef = useRef<HTMLDivElement>(null)
  const sessionId = useRef<string>('')
  const abortRef = useRef<AbortController | null>(null)
  const pdfUrlRef = useRef<Promise<string> | null>(null)

  useEffect(() => {
    if (documentId) sessionId.current = getOrCreateSessionId(documentId)
    setMessages([])
    pdfUrlRef.current = null
    return () => {
      // Switching documents mid-stream must not let the old textbook's
      // response keep arriving (and its "done" clearing `sending`) after
      // the new chat has already started.
      abortRef.current?.abort()
    }
  }, [documentId])

  async function handleCitationClick(pageNumbers: number[]) {
    if (!documentId) return
    // Fetched once per document, then reused for every citation clicked.
    if (!pdfUrlRef.current) pdfUrlRef.current = api.documentFileUrl(documentId)
    try {
      const url = await pdfUrlRef.current
      const page = pageNumbers[0] ?? 1
      window.open(`${url}#page=${page}`, '_blank')
    } catch {
      pdfUrlRef.current = null
    }
  }

  useEffect(() => {
    scrollRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  async function sendQuery(query: string) {
    if (!documentId || !query.trim() || sending) return
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller
    setSending(true)
    setInput('')

    const userMsg: ChatMessage = { id: crypto.randomUUID(), role: 'user', text: query }
    const assistantId = crypto.randomUUID()
    const assistantMsg: ChatMessage = {
      id: assistantId,
      role: 'assistant',
      text: '',
      streaming: true,
    }
    setMessages(prev => [...prev, userMsg, assistantMsg])

    try {
      const token = (() => {
        const raw = localStorage.getItem('auth')
        if (!raw) return null
        try { return JSON.parse(raw).access_token } catch { return null }
      })()

      const res = await fetch(`${BASE}/v1/query/stream`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({
          document_id: documentId,
          query,
          session_id: sessionId.current,
          learning_level: localStorage.getItem('learning_level') || undefined,
        }),
        signal: controller.signal,
      })

      if (!res.ok || !res.body) throw new Error('Stream request failed')

      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let answerText = ''
      const citations: Citation[] = []

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })

        const blocks = buffer.split('\n\n')
        buffer = blocks.pop() || ''

        for (const block of blocks) {
          const eventMatch = block.match(/^event:\s*(.+)$/m)
          const dataMatch = block.match(/^data:\s*(.+)$/m)
          if (!eventMatch || !dataMatch) continue

          const eventType = eventMatch[1].trim()
          let payload: Record<string, unknown>
          try {
            payload = JSON.parse(dataMatch[1])
          } catch {
            continue
          }

          if (eventType === 'llm_chunk') {
            answerText += (payload.text as string) || ''
            setMessages(prev =>
              prev.map(m => (m.id === assistantId ? { ...m, text: answerText } : m)),
            )
          } else if (eventType === 'citation') {
            citations.push(payload as unknown as Citation)
            setMessages(prev =>
              prev.map(m => (m.id === assistantId ? { ...m, citations: [...citations] } : m)),
            )
          } else if (eventType === 'error') {
            answerText = (payload.message as string) || 'Something went wrong.'
            setMessages(prev =>
              prev.map(m => (m.id === assistantId ? { ...m, text: answerText, streaming: false } : m)),
            )
          } else if (eventType === 'done') {
            // The streamed text is the raw, pre-validation answer; `done`
            // carries the same grounding-checked/citation-stripped answer
            // and structured fields the non-streaming endpoint returns, so
            // swap to those instead of leaving the two paths inconsistent.
            setMessages(prev =>
              prev.map(m =>
                m.id === assistantId
                  ? {
                      ...m,
                      text: typeof payload.answer === 'string' ? payload.answer : m.text,
                      explanation: (payload.explanation as string[] | undefined) ?? m.explanation,
                      example: (payload.example as string | null | undefined) ?? m.example,
                      followUp: (payload.follow_up_question as string | null | undefined) ?? m.followUp,
                      groundingStatus: (payload.grounding_status as string | undefined) ?? m.groundingStatus,
                      streaming: false,
                    }
                  : m,
              ),
            )
          }
        }
      }
    } catch (err) {
      // An aborted fetch (doc switch, or a newer query superseding this
      // one) is an intentional cancel, not a failure -- don't show an error
      // for it, and don't let it touch state a newer request now owns.
      if (err instanceof DOMException && err.name === 'AbortError') return
      setMessages(prev =>
        prev.map(m =>
          m.id === assistantId
            ? { ...m, text: 'Failed to get a response. Please try again.', streaming: false }
            : m,
        ),
      )
    } finally {
      if (abortRef.current === controller) setSending(false)
    }
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    sendQuery(input)
  }

  return (
    <div className="mx-auto flex h-full max-w-3xl flex-col font-jakarta">
      {/* Messages */}
      <div className="flex-1 space-y-4 overflow-y-auto p-6">
        {messages.length === 0 && (
          <div className="flex h-full items-center justify-center text-center text-ink/40">
            <div>
              <p className="font-display text-base italic">Ask a question about this textbook to get started.</p>
            </div>
          </div>
        )}
        {messages.map(m => (
          <MessageBubble key={m.id} message={m} onFollowUpClick={sendQuery} onCitationClick={handleCitationClick} />
        ))}
        <div ref={scrollRef} />
      </div>

      {/* Transcript correction */}
      {pendingTranscript !== null && (
        <div className="mx-6 mb-2 rounded-lg border border-peach/40 bg-peach/10 p-3">
          <p className="mb-2 font-editorial text-[11px] uppercase tracking-wider text-peach">Review your question before sending:</p>
          <textarea
            value={pendingTranscript}
            onChange={e => setPendingTranscript(e.target.value)}
            className="w-full rounded-md border border-peach/30 bg-white p-2 text-sm outline-none focus:ring-2 focus:ring-peach/30"
            rows={2}
          />
          <div className="mt-2 flex justify-end gap-2">
            <button
              onClick={() => setPendingTranscript(null)}
              className="rounded-md px-3 py-1 text-xs font-medium text-ink/50 hover:bg-ink/5"
            >
              Cancel
            </button>
            <button
              onClick={() => {
                const q = pendingTranscript
                setPendingTranscript(null)
                sendQuery(q)
              }}
              className="rounded-md bg-ink px-3 py-1 text-xs font-medium text-ivory hover:bg-ink/90"
            >
              Send
            </button>
          </div>
        </div>
      )}

      {/* Input bar */}
      <form onSubmit={handleSubmit} className="flex items-center gap-2 border-t border-ink/10 bg-white p-4">
        <VoiceButton onTranscript={text => setPendingTranscript(text)} />
        <input
          value={input}
          onChange={e => setInput(e.target.value)}
          placeholder="Ask a question about this textbook..."
          disabled={sending}
          className="flex-1 rounded-full border border-ink/15 px-4 py-2.5 text-sm outline-none focus:border-lavender focus:ring-2 focus:ring-lavender/30 disabled:bg-ivory"
        />
        <button
          type="submit"
          disabled={sending || !input.trim()}
          className="flex h-10 w-10 items-center justify-center rounded-full bg-ink text-ivory transition hover:bg-ink/90 disabled:opacity-40"
        >
          <Send className="h-4 w-4" />
        </button>
      </form>
    </div>
  )
}
