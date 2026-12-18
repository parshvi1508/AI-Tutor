import { Loader2 } from 'lucide-react'
import type { Citation } from '../lib/types'
import { CitationChip } from './CitationChip'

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
}: {
  message: ChatMessage
  onFollowUpClick?: (q: string) => void
}) {
  const isUser = message.role === 'user'

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[75%] rounded-2xl rounded-br-sm bg-indigo-500 px-4 py-2.5 text-sm text-white">
          {message.text}
        </div>
      </div>
    )
  }

  return (
    <div className="flex justify-start">
      <div className="max-w-[80%] rounded-2xl rounded-bl-sm border border-slate-200 bg-white px-4 py-3 text-sm text-slate-800 shadow-sm">
        {/* Answer */}
        <p className="whitespace-pre-wrap leading-relaxed">
          {message.text}
          {message.streaming && (
            <Loader2 className="ml-1 inline h-3.5 w-3.5 animate-spin text-indigo-400" />
          )}
        </p>

        {/* Explanation bullets */}
        {message.explanation && message.explanation.length > 0 && (
          <div className="mt-3 space-y-1.5 border-l-2 border-indigo-200 pl-3">
            {message.explanation.map((point, i) => (
              <p key={i} className="text-sm text-slate-600">
                {point}
              </p>
            ))}
          </div>
        )}

        {/* Example */}
        {message.example && (
          <div className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
            <span className="font-semibold">Example: </span>
            {message.example}
          </div>
        )}

        {/* Citations */}
        {message.citations && message.citations.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {message.citations.map((c, i) => (
              <CitationChip key={i} citation={c} />
            ))}
          </div>
        )}

        {/* Grounding warning */}
        {message.groundingStatus === 'insufficient' && (
          <p className="mt-2 text-xs italic text-amber-600">
            This answer may be incomplete based on available textbook content.
          </p>
        )}

        {/* Follow-up */}
        {message.followUp && (
          <button
            onClick={() => onFollowUpClick?.(message.followUp!)}
            className="mt-3 block text-left text-sm italic text-indigo-500 hover:text-indigo-600 hover:underline"
          >
            {message.followUp}
          </button>
        )}
      </div>
    </div>
  )
}
