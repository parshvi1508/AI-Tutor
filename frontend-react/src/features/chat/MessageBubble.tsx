import { BookOpen, Lightbulb, RotateCcw, Search } from 'lucide-react'
import { lazy, memo, Suspense } from 'react'
import { Button } from '../../components/ui/Button'
import { Notice } from '../../components/ui/Feedback'
import { usePreferences } from '../../lib/preferences'
import { SpeechControls } from '../voice/SpeechControls'
import { AnswerDetails } from './AnswerDetails'
import { toSpeech } from './answer'
import { isPending, type Message } from './conversations'

// Markdown and KaTeX are the heaviest code in the app; load them with the
// first answer rather than with the page.
const Markdown = lazy(() => import('./Markdown'))

export interface AnswerActions {
  onPage: (page: number, message?: Message) => void
  onAsk: (question: string) => void
  onRetry: () => void
}

function Working({ label }: { label: string }) {
  return (
    <p role="status" className="flex items-center gap-2 text-sm text-muted">
      <Search aria-hidden className="size-4 animate-pulse text-violet" />
      {label}
    </p>
  )
}

function Sources({ message, onPage }: { message: Message; onPage: (page: number) => void }) {
  const pages = [...new Set(message.citations?.flatMap((c) => c.page_numbers))].sort((a, b) => a - b)
  if (pages.length === 0) return null
  return (
    <div className="flex flex-wrap items-center gap-2">
      <BookOpen aria-hidden className="size-4 text-violet" />
      <span className="text-sm text-muted">From your textbook</span>
      {pages.map((page) => (
        <button
          key={page}
          type="button"
          onClick={() => onPage(page)}
          className="min-h-8 rounded-lg border border-line bg-paper px-2.5 font-mono text-xs transition duration-150 hover:border-violet"
        >
          Page {page}
        </button>
      ))}
    </div>
  )
}

function Answer({ message, isLast, actions }: { message: Message; isLast: boolean; actions: AnswerActions }) {
  const { voice } = usePreferences()
  const { onAsk, onRetry } = actions
  const onPage = (page: number) => actions.onPage(page, message)

  if (message.state === 'failed') return <Notice onRetry={isLast ? onRetry : undefined}>{message.text}</Notice>
  if (isPending(message) && !message.text) {
    return <Working label={message.state === 'searching' ? 'Searching your textbook' : 'Writing an explanation'} />
  }
  return (
    <div aria-busy={isPending(message)} className="space-y-4 rounded-2xl border border-line bg-paper p-4 shadow-card sm:p-5">
      <Suspense fallback={<p className="whitespace-pre-wrap">{message.text}</p>}>
        <Markdown text={message.text || 'Stopped before an answer was written.'} onPage={onPage} />
        {!!message.explanation?.length && (
          <section>
            <h3 className="mb-1.5 text-sm font-bold">Step by step</h3>
            <Markdown text={message.explanation.map((p) => `- ${p}`).join('\n')} onPage={onPage} />
          </section>
        )}
        {message.example && (
          <section className="rounded-xl bg-mint p-4">
            <h3 className="mb-1 text-sm font-bold">Example</h3>
            <Markdown text={message.example} onPage={onPage} />
          </section>
        )}
      </Suspense>

      {message.state === 'stopped' && (
        <p className="flex flex-wrap items-center gap-2 text-sm text-muted">
          This answer was stopped early.
          {isLast && (
            <Button variant="ghost" size="sm" onClick={onRetry}>
              <RotateCcw aria-hidden className="size-4" /> Ask again
            </Button>
          )}
        </p>
      )}
      {message.grounding === 'insufficient' && (
        <p className="rounded-xl bg-peach/25 px-4 py-3 text-sm">
          Your textbook may not cover this fully. Try naming a chapter or topic from it.
        </p>
      )}
      {message.grounding === 'partial' && (
        <p className="rounded-xl bg-peach/25 px-4 py-3 text-sm">
          Some claims lack verified support. Check it against your textbook.
        </p>
      )}

      {!isPending(message) && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
          <Sources message={message} onPage={onPage} />
          {voice && message.text && <SpeechControls text={toSpeech(message)} />}
        </div>
      )}
      {!message.state && <AnswerDetails result={message.result} onPage={onPage} />}
      {!isPending(message) && message.followUp && (
        <div className="rounded-xl bg-lavender/25 p-4">
          <p className="flex items-center gap-2 text-sm font-bold">
            <Lightbulb aria-hidden className="size-4" /> {message.grounding === 'insufficient' ? 'Clarify your question' : 'Check your understanding'}
          </p>
          <div className="mt-1">
            <Suspense fallback={<p>{message.followUp}</p>}>
              <Markdown text={message.followUp} onPage={onPage} />
            </Suspense>
          </div>
          {isLast && message.grounding !== 'insufficient' && (
            <Button variant="secondary" size="sm" className="mt-3" onClick={() => onAsk(message.followUp!)}>
              Show me the answer
            </Button>
          )}
        </div>
      )}
    </div>
  )
}

/** One turn. Memoised: while an answer streams, only its own bubble renders. */
export const MessageBubble = memo(function MessageBubble(props: {
  message: Message
  isLast: boolean
  actions: AnswerActions
}) {
  if (props.message.role === 'user') {
    return (
      <div className="flex animate-message justify-end">
        <p className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-ink px-4 py-3 font-reading leading-relaxed text-ivory wrap-anywhere">
          <span className="sr-only">You asked: </span>
          {props.message.text}
        </p>
      </div>
    )
  }
  return (
    <div className="animate-message">
      <span className="sr-only">ELYRA answered: </span>
      <Answer {...props} />
    </div>
  )
})
