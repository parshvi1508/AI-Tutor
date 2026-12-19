import { Loader2 } from 'lucide-react'
import type { Citation } from '../lib/types'
import { CitationChip } from './CitationChip'
import { VoicePlayback } from './VoicePlayback'

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  text: string
  streaming?: boolean
  explanation?: string[]
  example?: string | null
  citations?: Citation[]
  followUp?: string | null
  groundingStatus?: string
}

export function MessageBubble({
  message,
  onFollowUpClick,
  onCitationClick,
}: {
  message: ChatMessage
  onFollowUpClick?: (q: string) => void
  onCitationClick?: (pageNumbers: number[]) => void
}) {
  const isUser = message.role === 'user'

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[75%] rounded-2xl rounded-br-sm bg-ink px-4 py-2.5 text-sm text-ivory">
          {message.text}
        </div>
      </div>
    )
  }

  return (
    <div className="flex justify-start">
      <div className="max-w-[80%] rounded-2xl rounded-bl-sm border border-ink/10 bg-white px-4 py-3 text-sm text-ink shadow-sm">
        {/* Answer */}
        <p className="whitespace-pre-wrap leading-relaxed">
          {message.text}
          {message.streaming && (
            <Loader2 className="ml-1 inline h-3.5 w-3.5 animate-spin text-lavender" />
          )}
        </p>

        {/* Explanation bullets */}
        {message.explanation && message.explanation.length > 0 && (
          <div className="mt-3 space-y-1.5 border-l-2 border-lavender/30 pl-3">
            {message.explanation.map((point, i) => (
              <p key={i} className="text-sm text-ink/70">
                {point}
              </p>
            ))}
          </div>
        )}

        {/* Example */}
        {message.example && (
          <div className="mt-3 rounded-lg bg-peach/15 px-3 py-2 text-sm text-ink">
            <span className="font-semibold">Example: </span>
            {message.example}
          </div>
        )}

        {/* Citations */}
        {message.citations && message.citations.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {message.citations.map((c, i) => (
              <CitationChip key={i} citation={c} onClick={() => onCitationClick?.(c.page_numbers)} />
            ))}
          </div>
        )}

        {/* Voice playback */}
        {!message.streaming && message.text && <VoicePlayback text={message.text} />}

        {/* Grounding warning */}
        {message.groundingStatus === 'insufficient' && (
          <p className="mt-2 text-xs italic text-peach">
            This answer may be incomplete based on available textbook content.
          </p>
        )}

        {/* Follow-up */}
        {message.followUp && (
          <button
            onClick={() => onFollowUpClick?.(message.followUp!)}
            className="mt-3 block text-left text-sm italic text-lavender hover:text-ink hover:underline"
          >
            {message.followUp}
          </button>
        )}
      </div>
    </div>
  )
}
