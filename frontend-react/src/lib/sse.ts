export interface ServerEvent {
  event: string
  data: Record<string, unknown>
}

function parseEvent(block: string): ServerEvent | null {
  const event = block.match(/^event:\s*(.+)$/m)?.[1].trim()
  const data = block.match(/^data:\s*(.+)$/m)?.[1]
  if (!event || !data) return null
  try {
    return { event, data: JSON.parse(data) }
  } catch {
    return null
  }
}

/** Yields server-sent events from a fetch body (EventSource cannot POST). */
export async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<ServerEvent> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) return
      buffer += decoder.decode(value, { stream: true })
      const blocks = buffer.split('\n\n')
      buffer = blocks.pop() ?? ''
      for (const block of blocks) {
        const parsed = parseEvent(block)
        if (parsed) yield parsed
      }
    }
  } finally {
    reader.cancel().catch(() => {})
  }
}
