import type { AnswerSummary, Citation } from '../../lib/types'

export interface Message {
  mode?: AnswerSummary['mode']
  result?: AnswerSummary
  id: string
  role: 'user' | 'assistant'
  text: string
  /** Only on assistant messages; absent once an answer is complete. */
  state?: 'searching' | 'writing' | 'stopped' | 'failed'
  explanation?: string[]
  example?: string | null
  citations?: Citation[]
  followUp?: string | null
  grounding?: AnswerSummary['grounding_status']
}

export interface Conversation {
  sessionId: string
  updatedAt: number
  messages: Message[]
}

const PREFIX = 'elyra:chat:'
const MAX_SAVED = 60

export const isPending = (m: Message) => m.state === 'searching' || m.state === 'writing'

export const newConversation = (): Conversation => ({
  sessionId: crypto.randomUUID(),
  updatedAt: 0,
  messages: [],
})

/** The API keeps tutor context per session but has no endpoint to read a
 * transcript back, so it is kept in this browser and cleared on sign-out. */
export function loadConversation(documentId: string): Conversation | null {
  try {
    const saved: Conversation | null = JSON.parse(localStorage.getItem(PREFIX + documentId) ?? 'null')
    if (!saved) return null
    // A reload mid-answer leaves a message that nothing will ever finish.
    const messages = saved.messages.map((m) => (isPending(m) ? { ...m, state: 'stopped' as const } : m))
    return { ...saved, messages }
  } catch {
    return null
  }
}

export function saveConversation(documentId: string, conversation: Conversation) {
  const messages = conversation.messages.slice(-MAX_SAVED)
  try {
    localStorage.setItem(PREFIX + documentId, JSON.stringify({ ...conversation, messages }))
  } catch {
    // Storage full or blocked: the open conversation still works.
  }
}

export const removeConversation = (documentId: string) => localStorage.removeItem(PREFIX + documentId)

export function clearConversations() {
  Object.keys(localStorage)
    .filter((key) => key.startsWith(PREFIX))
    .forEach((key) => localStorage.removeItem(key))
}
