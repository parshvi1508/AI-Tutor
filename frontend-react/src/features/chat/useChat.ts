import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../../lib/api'
import { getPreferences } from '../../lib/preferences'
import type { AnswerSummary, Citation, TutorMode } from '../../lib/types'
import { fromSummary, parseDraft } from './answer'
import { isPending, loadConversation, newConversation, saveConversation, type Message } from './conversations'

/** Conversation with one textbook. Remount (via `key`) to switch textbooks. */
export function useChat(documentId: string) {
  const [conversation, setConversation] = useState(() => loadConversation(documentId) ?? newConversation())
  const controller = useRef<AbortController | null>(null)
  const { messages, sessionId } = conversation
  const busy = messages.some(isPending)

  // Lets the actions below stay referentially stable, so memoised bubbles do
  // not all re-render for every streamed token.
  const latest = useRef(messages)
  useEffect(() => {
    latest.current = messages
  }, [messages])

  useEffect(() => () => controller.current?.abort(), [])

  useEffect(() => {
    if (conversation.updatedAt && !busy) saveConversation(documentId, conversation)
  }, [documentId, conversation, busy])

  const update = useCallback((change: (messages: Message[]) => Message[]) => {
    setConversation((c) => ({ ...c, updatedAt: Date.now(), messages: change(c.messages) }))
  }, [])

  const ask = useCallback(
    async (question: string, mode: TutorMode = 'answer') => {
      const query = question.trim()
      if (!query || latest.current.some(isPending)) return
      const abort = new AbortController()
      controller.current = abort
      const id = crypto.randomUUID()
      const patch = (change: (m: Message) => Message) =>
        update((all) => all.map((m) => (m.id === id ? change(m) : m)))

      update((all) => [
        ...all,
        { id: crypto.randomUUID(), role: 'user', text: query, mode },
        { id, role: 'assistant', text: '', state: 'searching' },
      ])

      let raw = ''
      const citations: Citation[] = []
      let finished = false
      try {
        const events = await api.askStream(
          { document_id: documentId, query, mode, session_id: sessionId, learning_level: getPreferences().level },
          AbortSignal.any([abort.signal, AbortSignal.timeout(180000)]),
        )
        for await (const { event, data } of events) {
          if (event === 'retrieval_done') patch((m) => ({ ...m, state: 'writing' }))
          else if (event === 'llm_chunk') {
            raw += (data.text as string) ?? ''
            patch((m) => ({ ...m, state: 'writing', ...parseDraft(raw) }))
          } else if (event === 'citation') {
            citations.push(data as unknown as Citation)
          } else if (event === 'error') {
            throw new ApiError((data.message as string) || 'The tutor could not answer that.', 503)
          } else if (event === 'done') {
            finished = true
            patch((m) => fromSummary(data as AnswerSummary, { ...m, citations }))
            break
          }
        }
        if (!finished) throw new ApiError('The connection dropped before the answer was complete.', 0)
      } catch (err) {
        if (abort.signal.aborted) patch((m) => ({ ...m, state: 'stopped' }))
        else {
          const text = err instanceof Error ? err.message : 'Something went wrong.'
          patch((m) => ({ id: m.id, role: 'assistant', state: 'failed', text }))
        }
      }
    },
    [documentId, sessionId, update],
  )

  const stop = useCallback(() => controller.current?.abort(), [])

  const retry = useCallback(() => {
    const question = latest.current.findLast((m) => m.role === 'user')
    if (!question) return
    update((all) => all.slice(0, all.indexOf(question)))
    void ask(question.text, question.mode)
  }, [ask, update])

  const clear = useCallback(() => {
    const fresh = newConversation()
    saveConversation(documentId, fresh)
    setConversation(fresh)
  }, [documentId])

  return { messages, busy, ask, stop, retry, clear }
}
